import os
from pathlib import Path
import sqlite3

import psycopg
from psycopg.rows import dict_row

from app.database.auth import DATABASE_PATH, DATABASE_URL, init_auth_db
from app.database.system import init_system_db
from app.storage import save_image


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _read_rows(connection, query):
    return connection.execute(query).fetchall()


def _copy_image(bucket, filename):
    if not filename:
        return
    if Path(filename).name != filename:
        raise ValueError(f"Nome de imagem inválido no banco local: {filename}")
    image_path = PROJECT_ROOT / "app" / "static" / "uploads" / bucket / filename
    if not image_path.is_file():
        raise FileNotFoundError(f"Imagem local não encontrada: {image_path}")
    save_image(bucket, filename, image_path.read_bytes())


def migrate_local_data():
    if not DATABASE_URL:
        raise RuntimeError("Configure DATABASE_URL com a conexão PostgreSQL de destino.")
    if not os.environ.get("SUPABASE_URL") or not os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):
        raise RuntimeError("Configure as credenciais do Supabase Storage.")
    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(f"Banco SQLite não encontrado: {DATABASE_PATH}")

    init_auth_db()
    init_system_db()
    with sqlite3.connect(DATABASE_PATH) as local_connection:
        local_connection.row_factory = sqlite3.Row
        local_tables = {
            row["name"]
            for row in local_connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        users = _read_rows(
            local_connection,
            """
            SELECT id, nome, usuario, email, senha_hash, papel, foto_perfil,
                   data_nascimento, sexo, bio, funcao, status
            FROM usuarios
            """,
        )
        events = _read_rows(
            local_connection,
            "SELECT id, nome, local, tipo, data, resumo, imagem FROM eventos",
        )
        notices = _read_rows(
            local_connection,
            "SELECT id, titulo, mensagem, data FROM avisos",
        )
        challenges = (
            _read_rows(
                local_connection,
                """
                SELECT id, titulo, descricao, pontos, criado_por, criado_em
                FROM sistema_desafios
                """,
            )
            if "sistema_desafios" in local_tables
            else []
        )
        polls = (
            _read_rows(
                local_connection,
                "SELECT id, evento_id, aviso_id, pergunta FROM enquetes",
            )
            if "enquetes" in local_tables
            else []
        )
        poll_options = (
            _read_rows(
                local_connection,
                """
                SELECT id, enquete_id, texto, posicao
                FROM enquete_opcoes
                """,
            )
            if "enquete_opcoes" in local_tables
            else []
        )
        poll_votes = (
            _read_rows(
                local_connection,
                """
                SELECT enquete_id, opcao_id, usuario_id
                FROM enquete_votos
                """,
            )
            if "enquete_votos" in local_tables
            else []
        )

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as remote_connection:
        for table in (
            "usuarios",
            "eventos",
            "avisos",
            "sistema_desafios",
            "enquetes",
        ):
            exists = remote_connection.execute(
                f"SELECT EXISTS (SELECT 1 FROM {table} LIMIT 1)"
            ).fetchone()["exists"]
            if exists:
                raise RuntimeError(
                    f"A tabela {table} do destino já contém dados; migração cancelada."
                )

        for user in users:
            _copy_image("profiles", user["foto_perfil"])
            remote_connection.execute(
                """
                INSERT INTO usuarios
                    (id, nome, usuario, email, senha_hash, papel, foto_perfil,
                     data_nascimento, sexo, bio, funcao, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                tuple(user),
            )

        for event in events:
            _copy_image("events", event["imagem"])
            remote_connection.execute(
                """
                INSERT INTO eventos (id, nome, local, tipo, data, resumo, imagem)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                tuple(event),
            )

        for challenge in challenges:
            remote_connection.execute(
                """
                INSERT INTO sistema_desafios
                    (id, titulo, descricao, pontos, criado_por, criado_em)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                tuple(challenge),
            )

        for notice in notices:
            remote_connection.execute(
                """
                INSERT INTO avisos (id, titulo, mensagem, data)
                VALUES (%s, %s, %s, %s)
                """,
                tuple(notice),
            )

        for poll in polls:
            remote_connection.execute(
                """
                INSERT INTO enquetes (id, evento_id, aviso_id, pergunta)
                VALUES (%s, %s, %s, %s)
                """,
                tuple(poll),
            )

        for option in poll_options:
            remote_connection.execute(
                """
                INSERT INTO enquete_opcoes (id, enquete_id, texto, posicao)
                VALUES (%s, %s, %s, %s)
                """,
                tuple(option),
            )

        for vote in poll_votes:
            remote_connection.execute(
                """
                INSERT INTO enquete_votos (enquete_id, opcao_id, usuario_id)
                VALUES (%s, %s, %s)
                """,
                tuple(vote),
            )

        tables = (
            ("usuarios", users),
            ("eventos", events),
            ("avisos", notices),
            ("sistema_desafios", challenges),
            ("enquetes", polls),
            ("enquete_opcoes", poll_options),
        )
        for table, rows in tables:
            if rows:
                remote_connection.execute(
                    "SELECT setval(pg_get_serial_sequence(%s, 'id'), %s, true)",
                    (table, max(row["id"] for row in rows)),
                )

    print(
        f"Migração concluída: {len(users)} contas, {len(events)} eventos e "
        f"{len(notices)} avisos, {len(challenges)} desafios, {len(polls)} "
        f"enquetes, {len(poll_options)} opções e {len(poll_votes)} votos."
    )


if __name__ == "__main__":
    migrate_local_data()
