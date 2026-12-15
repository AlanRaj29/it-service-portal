import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()
BASE_DIR = Path(__file__).resolve().parent.parent
SQLITE_PATH = BASE_DIR / "it_service_portal.db"


class DBWrapper:
    """Unified database wrapper supporting both MySQL and SQLite."""

    def __init__(self, conn, is_mysql: bool):
        self.conn = conn
        self.is_mysql = is_mysql

    def execute(self, query: str, params: tuple = ()):
        if not self.is_mysql:
            query = query.replace("%s", "?")
        cursor = self.conn.cursor(dictionary=True) if self.is_mysql else self.conn.cursor()
        cursor.execute(query, params)
        return cursor

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


def get_db() -> DBWrapper:
    """Return a database connection based on DB_TYPE in .env."""
    if DB_TYPE == "mysql":
        import mysql.connector

        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE", "it_service_portal"),
        )
        return DBWrapper(conn, is_mysql=True)

    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return DBWrapper(conn, is_mysql=False)


def row_to_dict(row) -> dict:
    """Convert a database row to a standard Python dictionary."""
    if row is None:
        return None
    return dict(row)


def _ensure_column(db: DBWrapper, table: str, column: str, col_def: str):
    """Safely add a column if upgrading from an older database file."""
    try:
        db.execute(f"SELECT {column} FROM {table} LIMIT 1").fetchall()
    except Exception:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def init_db():
    """Create tables if they do not exist and seed default role users."""
    if DB_TYPE == "mysql":
        import mysql.connector

        root_conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", ""),
        )
        root_cursor = root_conn.cursor()
        db_name = os.getenv("MYSQL_DATABASE", "it_service_portal")
        root_cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}")
        root_conn.commit()
        root_conn.close()

    db = get_db()
    auto_inc = "INT AUTO_INCREMENT PRIMARY KEY" if db.is_mysql else "INTEGER PRIMARY KEY AUTOINCREMENT"

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS users (
            id {auto_inc},
            username VARCHAR(100) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            role VARCHAR(50) DEFAULT 'Caller',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS incidents (
            id {auto_inc},
            incident_number VARCHAR(30),
            caller VARCHAR(100) DEFAULT 'caller_user',
            short_description VARCHAR(255),
            title VARCHAR(200) NOT NULL,
            category VARCHAR(100) NOT NULL,
            priority VARCHAR(50) NOT NULL,
            status VARCHAR(50) DEFAULT 'Open',
            assigned_to VARCHAR(100) DEFAULT 'Unassigned',
            description TEXT,
            resolution_code VARCHAR(100) DEFAULT '',
            resolution_notes TEXT DEFAULT '',
            created_by VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Upgrade existing incidents table if created before this version
    _ensure_column(db, "incidents", "incident_number", "VARCHAR(30)")
    _ensure_column(db, "incidents", "caller", "VARCHAR(100) DEFAULT 'caller_user'")
    _ensure_column(db, "incidents", "short_description", "VARCHAR(255)")
    _ensure_column(db, "incidents", "resolution_code", "VARCHAR(100) DEFAULT ''")
    _ensure_column(db, "incidents", "resolution_notes", "TEXT DEFAULT ''")

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS incident_notes (
            id {auto_inc},
            incident_id INT NOT NULL,
            author VARCHAR(100) NOT NULL,
            author_role VARCHAR(50) NOT NULL,
            note TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS problems (
            id {auto_inc},
            title VARCHAR(200) NOT NULL,
            root_cause TEXT,
            impact VARCHAR(50) NOT NULL,
            status VARCHAR(50) DEFAULT 'Investigating',
            related_incident VARCHAR(100),
            created_by VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS changes (
            id {auto_inc},
            title VARCHAR(200) NOT NULL,
            change_type VARCHAR(50) NOT NULL,
            risk_level VARCHAR(50) NOT NULL,
            status VARCHAR(50) DEFAULT 'Pending Approval',
            implementation_plan TEXT,
            file_name VARCHAR(255),
            file_path VARCHAR(500),
            created_by VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS ai_logs (
            id {auto_inc},
            username VARCHAR(100),
            prompt TEXT NOT NULL,
            response TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Seed default users for testing all 3 roles
    from backend.auth import hash_password

    seed_users = [
        ("admin", "admin123", "Admin"),
        ("itil_user", "itil123", "ITIL"),
        ("caller_user", "caller123", "Caller"),
    ]
    for uname, pwd, role in seed_users:
        existing = db.execute("SELECT id FROM users WHERE username = %s", (uname,)).fetchone()
        if not existing:
            db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
                (uname, hash_password(pwd), role),
            )

    db.commit()
    db.close()
