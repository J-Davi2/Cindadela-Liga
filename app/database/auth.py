from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

from werkzeug.security import generate_password_hash

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None


DATABASE_PATH = Path(__file__).with_name("dadosform.db")
DATABASE_URL = os.environ.get("DATABASE_URL")
DATABASE_ERRORS = (sqlite3.Error, psycopg.Error) if psycopg else (sqlite3.Error,)
INTEGRITY_ERRORS = (
    (sqlite3.IntegrityError, psycopg.IntegrityError)
    if psycopg
    else (sqlite3.IntegrityError,)
)


class _ConnectionAdapter:
    def __init__(self, connection, uses_postgres):
        self._connection = connection
        self._uses_postgres = uses_postgres

    def execute(self, query, parameters=()):
        if self._uses_postgres:
            query = query.replace("?", "%s")
        return self._connection.execute(query, parameters)

    def executemany(self, query, parameter_sets):
        if self._uses_postgres:
            query = query.replace("?", "%s")
        return self._connection.executemany(query, parameter_sets)

    def __getattr__(self, name):
        return getattr(self._connection, name)


@contextmanager
def get_connection():
    uses_postgres = bool(DATABASE_URL)
    if uses_postgres:
        if psycopg is None:
            raise RuntimeError("Instale psycopg para conectar ao banco PostgreSQL.")
        connection = psycopg.connect(
            DATABASE_URL,
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=10,
        )
    else:
        connection = sqlite3.connect(DATABASE_PATH)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield _ConnectionAdapter(connection, uses_postgres)
    finally:
        connection.close()


def init_auth_db():
    uses_postgres = bool(DATABASE_URL)
    primary_key = (
        "BIGSERIAL PRIMARY KEY"
        if uses_postgres
        else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )
    foreign_key_type = "BIGINT" if uses_postgres else "INTEGER"
    case_insensitive_collation = "" if uses_postgres else " COLLATE NOCASE"
    with get_connection() as connection:
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS usuarios (
                id {primary_key},
                nome TEXT NOT NULL,
                usuario TEXT NOT NULL{case_insensitive_collation} UNIQUE,
                email TEXT NOT NULL{case_insensitive_collation} UNIQUE,
                senha_hash TEXT NOT NULL,
                papel TEXT NOT NULL DEFAULT 'usuario',
                foto_perfil TEXT,
                data_nascimento TEXT NOT NULL DEFAULT '',
                sexo TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                funcao TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Calmo'
            )
        """)
        if uses_postgres:
            columns = {
                row["column_name"]
                for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'usuarios'"
                )
            }
        else:
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(usuarios)")
            }
        migrations = {
            "papel": "TEXT NOT NULL DEFAULT 'usuario'",
            "foto_perfil": "TEXT",
            "data_nascimento": "TEXT NOT NULL DEFAULT ''",
            "sexo": "TEXT NOT NULL DEFAULT ''",
            "bio": "TEXT NOT NULL DEFAULT ''",
            "funcao": "TEXT NOT NULL DEFAULT ''",
            "status": "TEXT NOT NULL DEFAULT 'Calmo'",
        }
        for column, definition in migrations.items():
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE usuarios ADD COLUMN {column} {definition}"
                )
        if uses_postgres:
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_usuario_ci ON usuarios (lower(usuario))"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_email_ci ON usuarios (lower(email))"
            )
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_unico_mestre
            ON usuarios (papel) WHERE papel = 'mestre'
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS eventos (
                id {primary_key},
                nome TEXT NOT NULL,
                local TEXT NOT NULL,
                tipo TEXT NOT NULL,
                data TEXT NOT NULL,
                resumo TEXT NOT NULL,
                imagem TEXT NOT NULL DEFAULT ''
            )
        """)
        if uses_postgres:
            event_columns = {
                row["column_name"]
                for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'eventos'"
                )
            }
        else:
            event_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(eventos)")
            }
        if "imagem" not in event_columns:
            connection.execute(
                "ALTER TABLE eventos ADD COLUMN imagem TEXT NOT NULL DEFAULT ''"
            )
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS avisos (
                id {primary_key},
                titulo TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS enquetes (
                id {primary_key},
                evento_id {foreign_key_type} UNIQUE REFERENCES eventos(id) ON DELETE CASCADE,
                aviso_id {foreign_key_type} UNIQUE REFERENCES avisos(id) ON DELETE CASCADE,
                pergunta TEXT NOT NULL,
                CHECK (
                    (evento_id IS NOT NULL AND aviso_id IS NULL)
                    OR (evento_id IS NULL AND aviso_id IS NOT NULL)
                )
            )
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS enquete_opcoes (
                id {primary_key},
                enquete_id {foreign_key_type} NOT NULL
                    REFERENCES enquetes(id) ON DELETE CASCADE,
                texto TEXT NOT NULL,
                posicao INTEGER NOT NULL,
                UNIQUE (enquete_id, id)
            )
        """)
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS enquete_votos (
                enquete_id {foreign_key_type} NOT NULL,
                opcao_id {foreign_key_type} NOT NULL,
                usuario_id {foreign_key_type} NOT NULL
                    REFERENCES usuarios(id) ON DELETE CASCADE,
                PRIMARY KEY (enquete_id, usuario_id),
                FOREIGN KEY (enquete_id, opcao_id)
                    REFERENCES enquete_opcoes(enquete_id, id) ON DELETE CASCADE
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_enquete_opcoes_ordem "
            "ON enquete_opcoes (enquete_id, posicao)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_enquete_votos_opcao "
            "ON enquete_votos (enquete_id, opcao_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_enquete_votos_usuario "
            "ON enquete_votos (usuario_id)"
        )
        connection.commit()


def create_user(nome, usuario, email, senha, papel="usuario"):
    senha_hash = generate_password_hash(senha)
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO usuarios (nome, usuario, email, senha_hash, papel) VALUES (?, ?, ?, ?, ?)",
            (nome, usuario, email, senha_hash, papel),
        )
        connection.commit()


def get_user_by_username(usuario):
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, nome, usuario, email, senha_hash, papel FROM usuarios WHERE usuario = ?",
            (usuario,),
        ).fetchone()


def get_user_by_id(user_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT id, nome, usuario, email, papel, foto_perfil,
                   data_nascimento, sexo, bio, funcao, status
            FROM usuarios WHERE id = ?
            """,
            (user_id,),
        ).fetchone()


def list_public_members():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT nome, foto_perfil, data_nascimento, sexo, bio, funcao, status, papel
            FROM usuarios
            ORDER BY lower(nome)
            """
        ).fetchall()


def get_user_password_hash(user_id):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT senha_hash FROM usuarios WHERE id = ?", (user_id,)
        ).fetchone()
        return row["senha_hash"] if row else None


def update_user_profile(
    user_id,
    nome,
    data_nascimento,
    sexo,
    bio,
    funcao,
    status,
    foto_perfil=None,
    senha=None,
):
    with get_connection() as connection:
        values = [nome, data_nascimento, sexo, bio, funcao, status]
        fields = "nome = ?, data_nascimento = ?, sexo = ?, bio = ?, funcao = ?, status = ?"
        if foto_perfil is not None:
            fields += ", foto_perfil = ?"
            values.append(foto_perfil)
        if senha is not None:
            senha_hash = generate_password_hash(senha)
            fields += ", senha_hash = ?"
            values.append(senha_hash)
        values.append(user_id)
        cursor = connection.execute(
            f"UPDATE usuarios SET {fields} WHERE id = ?", values
        )
        connection.commit()
        return cursor.rowcount > 0


def has_master_user():
    with get_connection() as connection:
        return connection.execute(
            "SELECT 1 FROM usuarios WHERE papel = 'mestre' LIMIT 1"
        ).fetchone() is not None


def list_users():
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, nome, usuario, email, papel FROM usuarios ORDER BY lower(nome)"
        ).fetchall()


def update_user(user_id, nome, usuario, email, senha=None):
    with get_connection() as connection:
        if senha is None:
            cursor = connection.execute(
                "UPDATE usuarios SET nome = ?, usuario = ?, email = ? WHERE id = ?",
                (nome, usuario, email, user_id),
            )
        else:
            senha_hash = generate_password_hash(senha)
            cursor = connection.execute(
                "UPDATE usuarios SET nome = ?, usuario = ?, email = ?, senha_hash = ? WHERE id = ?",
                (nome, usuario, email, senha_hash, user_id),
            )
        connection.commit()
        return cursor.rowcount > 0


def update_user_role(user_id, papel):
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE usuarios SET papel = ? WHERE id = ? AND papel != 'mestre'",
            (papel, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0


def delete_user(user_id):
    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM usuarios WHERE id = ? AND papel != 'mestre'",
            (user_id,),
        )
        connection.commit()
        return cursor.rowcount > 0


def _save_poll(connection, event_id, notice_id, poll):
    item_column = "evento_id" if event_id is not None else "aviso_id"
    item_id = event_id if event_id is not None else notice_id
    existing = connection.execute(
        f"SELECT id FROM enquetes WHERE {item_column} = ?", (item_id,)
    ).fetchone()

    if poll is None:
        if existing:
            connection.execute("DELETE FROM enquetes WHERE id = ?", (existing["id"],))
        return

    if existing:
        poll_id = existing["id"]
        connection.execute(
            "UPDATE enquetes SET pergunta = ? WHERE id = ?",
            (poll["question"], poll_id),
        )
    else:
        query = (
            f"INSERT INTO enquetes ({item_column}, pergunta) VALUES (?, ?)"
        )
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(query, (item_id, poll["question"]))
        poll_id = cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid

    old_options = connection.execute(
        "SELECT id, texto FROM enquete_opcoes WHERE enquete_id = ? ORDER BY posicao, id",
        (poll_id,),
    ).fetchall()
    options_by_text = {option["texto"].casefold(): option for option in old_options}
    retained_option_ids = set()
    for position, text in enumerate(poll["options"]):
        existing_option = options_by_text.get(text.casefold())
        if existing_option:
            connection.execute(
                "UPDATE enquete_opcoes SET texto = ?, posicao = ? "
                "WHERE id = ? AND enquete_id = ?",
                (text, position, existing_option["id"], poll_id),
            )
            retained_option_ids.add(existing_option["id"])
        else:
            connection.execute(
                "INSERT INTO enquete_opcoes (enquete_id, texto, posicao) "
                "VALUES (?, ?, ?)",
                (poll_id, text, position),
            )
    for option in old_options:
        if option["id"] not in retained_option_ids:
            connection.execute(
                "DELETE FROM enquete_opcoes WHERE id = ? AND enquete_id = ?",
                (option["id"], poll_id),
            )


def get_poll_configuration(poll_id):
    with get_connection() as connection:
        poll = connection.execute(
            "SELECT id, pergunta FROM enquetes WHERE id = ?", (poll_id,)
        ).fetchone()
        if poll is None:
            return None
        options = connection.execute(
            "SELECT texto FROM enquete_opcoes WHERE enquete_id = ? "
            "ORDER BY posicao, id",
            (poll_id,),
        ).fetchall()
        return {
            "id": poll["id"],
            "question": poll["pergunta"],
            "options": [option["texto"] for option in options],
        }


def list_poll_configurations():
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT p.id, p.evento_id, p.aviso_id, p.pergunta, o.texto
            FROM enquetes p
            LEFT JOIN enquete_opcoes o ON o.enquete_id = p.id
            ORDER BY p.id, o.posicao, o.id
            """
        ).fetchall()
        polls = {}
        for row in rows:
            poll = polls.setdefault(
                row["id"],
                {
                    "id": row["id"],
                    "question": row["pergunta"],
                    "options": [],
                },
            )
            if row["texto"] is not None:
                poll["options"].append(row["texto"])
        return polls


def get_poll_results(poll_id, user_id):
    with get_connection() as connection:
        poll = connection.execute(
            "SELECT id, pergunta FROM enquetes WHERE id = ?", (poll_id,)
        ).fetchone()
        if poll is None:
            return None

        options = connection.execute(
            "SELECT id, texto FROM enquete_opcoes WHERE enquete_id = ? "
            "ORDER BY posicao, id",
            (poll_id,),
        ).fetchall()
        result_options = {
            option["id"]: {
                "id": option["id"],
                "text": option["texto"],
                "voters": [],
            }
            for option in options
        }
        votes = connection.execute(
            """
            SELECT v.opcao_id, v.usuario_id, u.nome, u.foto_perfil
            FROM enquete_votos v
            JOIN usuarios u ON u.id = v.usuario_id
            WHERE v.enquete_id = ?
            ORDER BY lower(u.nome), u.id
            """,
            (poll_id,),
        ).fetchall()
        selected_option_id = None
        for vote in votes:
            result_options[vote["opcao_id"]]["voters"].append(
                {
                    "name": vote["nome"],
                    "photo": vote["foto_perfil"],
                }
            )
            if vote["usuario_id"] == user_id:
                selected_option_id = vote["opcao_id"]
        options_with_counts = [
            {
                **option,
                "votes": len(option["voters"]),
            }
            for option in result_options.values()
        ]
        return {
            "id": poll["id"],
            "question": poll["pergunta"],
            "total_votes": len(votes),
            "selected_option_id": selected_option_id,
            "options": options_with_counts,
        }


def cast_poll_vote(poll_id, option_id, user_id):
    with get_connection() as connection:
        option = connection.execute(
            "SELECT id FROM enquete_opcoes WHERE id = ? AND enquete_id = ?",
            (option_id, poll_id),
        ).fetchone()
        if option is None:
            return False
        connection.execute(
            """
            INSERT INTO enquete_votos (enquete_id, opcao_id, usuario_id)
            VALUES (?, ?, ?)
            ON CONFLICT (enquete_id, usuario_id)
            DO UPDATE SET opcao_id = excluded.opcao_id
            """,
            (poll_id, option_id, user_id),
        )
        connection.commit()
        return True


def list_events():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT e.id, e.nome, e.local, e.tipo, e.data, e.resumo, e.imagem,
                   p.id AS poll_id
            FROM eventos e
            LEFT JOIN enquetes p ON p.evento_id = e.id
            ORDER BY e.data ASC, e.id ASC
            """
        ).fetchall()


def get_event(event_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT e.id, e.nome, e.local, e.tipo, e.data, e.resumo, e.imagem,
                   p.id AS poll_id
            FROM eventos e
            LEFT JOIN enquetes p ON p.evento_id = e.id
            WHERE e.id = ?
            """,
            (event_id,),
        ).fetchone()


def create_event(nome, local, tipo, data, resumo, imagem="", poll=None):
    with get_connection() as connection:
        query = "INSERT INTO eventos (nome, local, tipo, data, resumo, imagem) VALUES (?, ?, ?, ?, ?, ?)"
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(query, (nome, local, tipo, data, resumo, imagem))
        event_id = cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid
        if poll:
            _save_poll(connection, event_id, None, poll)
        connection.commit()
        return event_id


def update_event(
    event_id, nome, local, tipo, data, resumo, imagem=None, poll=None,
    update_poll=False,
):
    with get_connection() as connection:
        if imagem is None:
            cursor = connection.execute(
                "UPDATE eventos SET nome = ?, local = ?, tipo = ?, data = ?, resumo = ? WHERE id = ?",
                (nome, local, tipo, data, resumo, event_id),
            )
        else:
            cursor = connection.execute(
                "UPDATE eventos SET nome = ?, local = ?, tipo = ?, data = ?, resumo = ?, imagem = ? WHERE id = ?",
                (nome, local, tipo, data, resumo, imagem, event_id),
            )
        if cursor.rowcount > 0 and update_poll:
            _save_poll(connection, event_id, None, poll)
        connection.commit()
        return cursor.rowcount > 0


def delete_event(event_id):
    with get_connection() as connection:
        cursor = connection.execute("DELETE FROM eventos WHERE id = ?", (event_id,))
        connection.commit()
        return cursor.rowcount > 0


def list_notices():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT a.id, a.titulo, a.mensagem, a.data, p.id AS poll_id
            FROM avisos a
            LEFT JOIN enquetes p ON p.aviso_id = a.id
            ORDER BY a.data DESC, a.id DESC
            """
        ).fetchall()


def get_notice(notice_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT a.id, a.titulo, a.mensagem, a.data, p.id AS poll_id
            FROM avisos a
            LEFT JOIN enquetes p ON p.aviso_id = a.id
            WHERE a.id = ?
            """,
            (notice_id,),
        ).fetchone()


def create_notice(titulo, mensagem, data, poll=None):
    with get_connection() as connection:
        query = "INSERT INTO avisos (titulo, mensagem, data) VALUES (?, ?, ?)"
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(query, (titulo, mensagem, data))
        notice_id = cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid
        if poll:
            _save_poll(connection, None, notice_id, poll)
        connection.commit()
        return notice_id


def update_notice(notice_id, titulo, mensagem, data, poll=None, update_poll=False):
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE avisos SET titulo = ?, mensagem = ?, data = ? WHERE id = ?",
            (titulo, mensagem, data, notice_id),
        )
        if cursor.rowcount > 0 and update_poll:
            _save_poll(connection, None, notice_id, poll)
        connection.commit()
        return cursor.rowcount > 0


def delete_notice(notice_id):
    with get_connection() as connection:
        cursor = connection.execute("DELETE FROM avisos WHERE id = ?", (notice_id,))
        connection.commit()
        return cursor.rowcount > 0
