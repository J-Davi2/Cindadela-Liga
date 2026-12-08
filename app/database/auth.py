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


def list_events():
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, nome, local, tipo, data, resumo, imagem FROM eventos ORDER BY data ASC, id ASC"
        ).fetchall()


def get_event(event_id):
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, nome, local, tipo, data, resumo, imagem FROM eventos WHERE id = ?",
            (event_id,),
        ).fetchone()


def create_event(nome, local, tipo, data, resumo, imagem=""):
    with get_connection() as connection:
        query = "INSERT INTO eventos (nome, local, tipo, data, resumo, imagem) VALUES (?, ?, ?, ?, ?, ?)"
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(query, (nome, local, tipo, data, resumo, imagem))
        connection.commit()
        return cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid


def update_event(event_id, nome, local, tipo, data, resumo, imagem=None):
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
            "SELECT id, titulo, mensagem, data FROM avisos ORDER BY data DESC, id DESC"
        ).fetchall()


def get_notice(notice_id):
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, titulo, mensagem, data FROM avisos WHERE id = ?",
            (notice_id,),
        ).fetchone()


def create_notice(titulo, mensagem, data):
    with get_connection() as connection:
        query = "INSERT INTO avisos (titulo, mensagem, data) VALUES (?, ?, ?)"
        if DATABASE_URL:
            query += " RETURNING id"
        cursor = connection.execute(query, (titulo, mensagem, data))
        connection.commit()
        return cursor.fetchone()["id"] if DATABASE_URL else cursor.lastrowid


def update_notice(notice_id, titulo, mensagem, data):
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE avisos SET titulo = ?, mensagem = ?, data = ? WHERE id = ?",
            (titulo, mensagem, data, notice_id),
        )
        connection.commit()
        return cursor.rowcount > 0


def delete_notice(notice_id):
    with get_connection() as connection:
        cursor = connection.execute("DELETE FROM avisos WHERE id = ?", (notice_id,))
        connection.commit()
        return cursor.rowcount > 0
