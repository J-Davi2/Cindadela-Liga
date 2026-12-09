from datetime import datetime, time, timedelta
import random
from zoneinfo import ZoneInfo

from .auth import DATABASE_URL, get_connection


LOCAL_TIMEZONE = ZoneInfo("America/Sao_Paulo")
DRAW_DAYS = (2, 5)


def init_system_db():
    primary_key = (
        "BIGSERIAL PRIMARY KEY"
        if DATABASE_URL
        else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )
    foreign_key_type = "BIGINT" if DATABASE_URL else "INTEGER"
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS sistema_config (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            )
        """)
        connection.execute("""
            INSERT INTO sistema_config (chave, valor)
            VALUES ('enabled', '0')
            ON CONFLICT (chave) DO NOTHING
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS sistema_desafios (
                id {primary_key},
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                pontos INTEGER NOT NULL,
                criado_por {foreign_key_type}
                    REFERENCES usuarios(id) ON DELETE SET NULL,
                criado_em TEXT NOT NULL
            )
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS sistema_designacoes (
                id {primary_key},
                desafio_id {foreign_key_type} NOT NULL
                    REFERENCES sistema_desafios(id) ON DELETE RESTRICT,
                usuario_id {foreign_key_type} NOT NULL
                    REFERENCES usuarios(id) ON DELETE CASCADE,
                semana TEXT NOT NULL,
                data_sorteio TEXT NOT NULL,
                revela_em TEXT NOT NULL,
                prazo_em TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'agendado',
                visualizado_em TEXT,
                comprovado_em TEXT,
                eh_teste INTEGER NOT NULL DEFAULT 0,
                UNIQUE (semana, usuario_id)
            )
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS sistema_confirmacoes (
                designacao_id {foreign_key_type} NOT NULL
                    REFERENCES sistema_designacoes(id) ON DELETE CASCADE,
                usuario_id {foreign_key_type} NOT NULL
                    REFERENCES usuarios(id) ON DELETE CASCADE,
                confirmado_em TEXT NOT NULL,
                PRIMARY KEY (designacao_id, usuario_id)
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sistema_designacoes_data "
            "ON sistema_designacoes (data_sorteio, revela_em)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_sistema_designacoes_usuario "
            "ON sistema_designacoes (usuario_id, semana)"
        )
        connection.commit()


def system_is_enabled():
    with get_connection() as connection:
        row = connection.execute(
            "SELECT valor FROM sistema_config WHERE chave = 'enabled'"
        ).fetchone()
        return bool(row and row["valor"] == "1")


def set_system_enabled(enabled):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO sistema_config (chave, valor) VALUES ('enabled', ?)
            ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor
            """,
            ("1" if enabled else "0",),
        )
        connection.commit()


def list_system_challenges():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT id, titulo, descricao, pontos, criado_em
            FROM sistema_desafios
            ORDER BY id DESC
            """
        ).fetchall()


def create_system_challenge(title, description, points, creator_id, now=None):
    created_at = (now or datetime.now(LOCAL_TIMEZONE)).isoformat(timespec="seconds")
    with get_connection() as connection:
        query = """
            INSERT INTO sistema_desafios
                (titulo, descricao, pontos, criado_por, criado_em)
            VALUES (?, ?, ?, ?, ?)
        """
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(
            query, (title, description, points, creator_id, created_at)
        )
        challenge_id = cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid
        connection.commit()
        return challenge_id


def system_challenge_count():
    with get_connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM sistema_desafios"
        ).fetchone()
        return row["total"]


def system_user_count():
    with get_connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM usuarios"
        ).fetchone()
        return row["total"]


def _week_start(day):
    return (day - timedelta(days=day.weekday())).isoformat()


def system_schedule_needed(now=None):
    current_time = now or datetime.now(LOCAL_TIMEZONE)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=LOCAL_TIMEZONE)
    if not system_is_enabled() or current_time.weekday() not in DRAW_DAYS:
        return False

    week = _week_start(current_time.date())
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT 1
            FROM usuarios u
            WHERE NOT EXISTS (
                SELECT 1 FROM sistema_designacoes a
                WHERE a.usuario_id = u.id AND a.semana = ? AND a.eh_teste = 0
            )
            LIMIT 1
            """,
            (week,),
        ).fetchone() is not None


def _create_assignments(now, force_test=False):
    if not system_is_enabled():
        return {"created": 0, "reason": "disabled"}
    if not force_test and now.weekday() not in DRAW_DAYS:
        return {"created": 0, "reason": "not_draw_day"}

    with get_connection() as connection:
        challenges = connection.execute(
            "SELECT id FROM sistema_desafios"
        ).fetchall()
        if not challenges:
            return {"created": 0, "reason": "no_challenges"}

        users = connection.execute(
            "SELECT id FROM usuarios ORDER BY id"
        ).fetchall()
        week = _week_start(now.date())
        is_test = bool(force_test)
        if is_test:
            week = f"test:{now.date().isoformat()}"
            existing_users = {
                row["usuario_id"]
                for row in connection.execute(
                    "SELECT usuario_id FROM sistema_designacoes WHERE semana = ?",
                    (week,),
                )
            }
            missing_users = [
                user for user in users if user["id"] not in existing_users
            ]
        else:
            existing_users = {
                row["usuario_id"]
                for row in connection.execute(
                    "SELECT usuario_id FROM sistema_designacoes WHERE semana = ?",
                    (week,),
                )
            }
            missing_users = [
                user for user in users if user["id"] not in existing_users
            ]

        if not missing_users:
            return {"created": 0, "reason": "already_drawn"}
        existing_assignment_count = connection.execute(
            "SELECT COUNT(*) AS total FROM sistema_designacoes WHERE semana = ?",
            (week,),
        ).fetchone()["total"]

        randomizer = random.SystemRandom()
        randomizer.shuffle(missing_users)
        if force_test or now.weekday() == DRAW_DAYS[1]:
            scheduled_dates = [now.date()] * len(missing_users)
        else:
            first_day_count = len(missing_users) // 2
            if len(missing_users) % 2 and randomizer.randrange(2):
                first_day_count += 1
            wednesday = now.date()
            saturday = wednesday + timedelta(days=3)
            scheduled_dates = (
                [wednesday] * first_day_count
                + [saturday] * (len(missing_users) - first_day_count)
            )

        assignments = []
        for user, scheduled_date in zip(missing_users, scheduled_dates):
            challenge = randomizer.choice(challenges)
            if force_test:
                reveal_at = now
            else:
                seconds_after_midnight = randomizer.randrange(8 * 60 * 60, 12 * 60 * 60)
                reveal_at = datetime.combine(
                    scheduled_date, time.min, tzinfo=LOCAL_TIMEZONE
                ) + timedelta(seconds=seconds_after_midnight)
            deadline = datetime.combine(
                scheduled_date, time(23, 59, 59), tzinfo=LOCAL_TIMEZONE
            )
            assignments.append(
                (
                    challenge["id"],
                    user["id"],
                    week,
                    scheduled_date.isoformat(),
                    reveal_at.isoformat(timespec="seconds"),
                    deadline.isoformat(timespec="seconds"),
                    "agendado",
                    1 if is_test else 0,
                )
            )

        connection.executemany(
            """
            INSERT INTO sistema_designacoes
                (desafio_id, usuario_id, semana, data_sorteio, revela_em,
                 prazo_em, status, eh_teste)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (semana, usuario_id) DO NOTHING
            """,
            assignments,
        )
        connection.commit()
        assigned_count = connection.execute(
            "SELECT COUNT(*) AS total FROM sistema_designacoes WHERE semana = ?",
            (week,),
        ).fetchone()["total"]
        return {
            "created": assigned_count - existing_assignment_count,
            "reason": "created",
            "test": is_test,
        }


def _publish_due_assignments(now):
    timestamp = now.isoformat(timespec="seconds")
    with get_connection() as connection:
        connection.execute(
            """
            UPDATE sistema_designacoes
            SET status = 'ativo'
            WHERE status = 'agendado' AND revela_em <= ? AND prazo_em >= ?
            """,
            (timestamp, timestamp),
        )
        connection.execute(
            """
            UPDATE sistema_designacoes
            SET status = 'expirado'
            WHERE status IN ('agendado', 'ativo') AND prazo_em < ?
            """,
            (timestamp,),
        )
        connection.commit()


def run_system_scheduler(now=None, force_test=False):
    current_time = now or datetime.now(LOCAL_TIMEZONE)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=LOCAL_TIMEZONE)
    result = _create_assignments(current_time, force_test=force_test)
    _publish_due_assignments(current_time)
    return result


def _assignment_rows(query, parameters):
    with get_connection() as connection:
        rows = connection.execute(query, parameters).fetchall()
        assignments = [dict(row) for row in rows]
        if not assignments:
            return assignments

        placeholders = ", ".join("?" for _ in assignments)
        assignment_ids = [assignment["id"] for assignment in assignments]
        confirmations = connection.execute(
            f"""
            SELECT c.designacao_id, c.usuario_id, u.nome, u.foto_perfil
            FROM sistema_confirmacoes c
            JOIN usuarios u ON u.id = c.usuario_id
            WHERE c.designacao_id IN ({placeholders})
            ORDER BY c.confirmado_em, c.usuario_id
            """,
            assignment_ids,
        ).fetchall()
        confirmations_by_assignment = {
            assignment_id: [] for assignment_id in assignment_ids
        }
        for confirmation in confirmations:
            confirmations_by_assignment[confirmation["designacao_id"]].append(
                {
                    "user_id": confirmation["usuario_id"],
                    "name": confirmation["nome"],
                    "photo": confirmation["foto_perfil"],
                }
            )
        for assignment in assignments:
            assignment["confirmations"] = confirmations_by_assignment[
                assignment["id"]
            ]
            assignment["confirmation_count"] = len(assignment["confirmations"])
        return assignments


def list_system_week_assignments(now=None):
    current_time = now or datetime.now(LOCAL_TIMEZONE)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=LOCAL_TIMEZONE)
    _publish_due_assignments(current_time)
    week = _week_start(current_time.date())
    return _assignment_rows(
        """
        SELECT a.id, a.usuario_id, a.semana, a.data_sorteio, a.revela_em,
               a.prazo_em, a.status, a.eh_teste, c.titulo, c.descricao,
               c.pontos, u.nome AS participante_nome,
               u.foto_perfil AS participante_foto
        FROM sistema_designacoes a
        JOIN sistema_desafios c ON c.id = a.desafio_id
        JOIN usuarios u ON u.id = a.usuario_id
        WHERE (
            (a.semana = ? AND a.eh_teste = 0)
            OR (a.eh_teste = 1 AND a.data_sorteio = ?)
        ) AND a.revela_em <= ?
        ORDER BY a.data_sorteio, a.revela_em, a.id
        """,
        (
            week,
            current_time.date().isoformat(),
            current_time.isoformat(timespec="seconds"),
        ),
    )


def get_pending_system_notification(user_id, now=None):
    current_time = now or datetime.now(LOCAL_TIMEZONE)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=LOCAL_TIMEZONE)
    _publish_due_assignments(current_time)
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT a.id, a.status, a.prazo_em, a.eh_teste, c.titulo,
                   c.descricao, c.pontos, u.nome AS participante_nome
            FROM sistema_designacoes a
            JOIN sistema_desafios c ON c.id = a.desafio_id
            JOIN usuarios u ON u.id = a.usuario_id
            WHERE a.usuario_id = ? AND a.visualizado_em IS NULL
              AND a.revela_em <= ? AND a.status IN ('ativo', 'expirado')
            ORDER BY a.revela_em, a.id
            LIMIT 1
            """,
            (user_id, current_time.isoformat(timespec="seconds")),
        ).fetchone()
        return dict(row) if row else None


def mark_system_notification_seen(assignment_id, user_id, now=None):
    timestamp = (now or datetime.now(LOCAL_TIMEZONE)).isoformat(timespec="seconds")
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE sistema_designacoes SET visualizado_em = ?
            WHERE id = ? AND usuario_id = ? AND visualizado_em IS NULL
              AND revela_em <= ? AND status IN ('ativo', 'expirado')
            """,
            (timestamp, assignment_id, user_id, timestamp),
        )
        connection.commit()
        return cursor.rowcount > 0


def submit_system_completion(assignment_id, user_id, now=None):
    current_time = now or datetime.now(LOCAL_TIMEZONE)
    timestamp = current_time.isoformat(timespec="seconds")
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE sistema_designacoes
            SET status = 'comprovado', comprovado_em = ?
            WHERE id = ? AND usuario_id = ? AND status = 'ativo' AND prazo_em >= ?
            """,
            (timestamp, assignment_id, user_id, timestamp),
        )
        if cursor.rowcount:
            connection.commit()
            return "submitted"
        connection.execute(
            """
            UPDATE sistema_designacoes SET status = 'expirado'
            WHERE id = ? AND usuario_id = ? AND status = 'ativo' AND prazo_em < ?
            """,
            (assignment_id, user_id, timestamp),
        )
        connection.commit()
        return "unavailable"


def confirm_system_proof(assignment_id, user_id, now=None):
    timestamp = (now or datetime.now(LOCAL_TIMEZONE)).isoformat(timespec="seconds")
    with get_connection() as connection:
        query = """
            SELECT usuario_id, status FROM sistema_designacoes WHERE id = ?
        """
        if DATABASE_URL:
            query += " FOR UPDATE"
        else:
            connection.execute(
                "UPDATE sistema_designacoes SET status = status WHERE id = ?",
                (assignment_id,),
            )
        assignment = connection.execute(query, (assignment_id,)).fetchone()
        if assignment is None or assignment["usuario_id"] == user_id:
            return "unavailable"
        if assignment["status"] != "comprovado":
            return "unavailable"

        cursor = connection.execute(
            """
            INSERT INTO sistema_confirmacoes
                (designacao_id, usuario_id, confirmado_em)
            VALUES (?, ?, ?)
            ON CONFLICT (designacao_id, usuario_id) DO NOTHING
            """,
            (assignment_id, user_id, timestamp),
        )
        if not cursor.rowcount:
            return "already_confirmed"

        confirmation_count = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM sistema_confirmacoes WHERE designacao_id = ?
            """,
            (assignment_id,),
        ).fetchone()["total"]
        completed = confirmation_count >= 2
        if completed:
            connection.execute(
                """
                UPDATE sistema_designacoes SET status = 'concluido'
                WHERE id = ? AND status = 'comprovado'
                """,
                (assignment_id,),
            )
        connection.commit()
        return "completed" if completed else "confirmed"


def get_system_ranking():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT u.id, u.nome, u.foto_perfil,
                   COALESCE(SUM(c.pontos), 0) AS pontos,
                   COUNT(a.id) AS desafios_concluidos
            FROM usuarios u
            LEFT JOIN sistema_designacoes a
                ON a.usuario_id = u.id AND a.status = 'concluido'
                AND a.eh_teste = 0
            LEFT JOIN sistema_desafios c ON c.id = a.desafio_id
            GROUP BY u.id, u.nome, u.foto_perfil
            ORDER BY pontos DESC, desafios_concluidos DESC, lower(u.nome), u.id
            """
        ).fetchall()
