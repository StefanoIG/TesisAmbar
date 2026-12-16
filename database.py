"""
Configuración de base de datos - Soporta SQLite y PostgreSQL
"""
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit, urlunsplit
from dotenv import load_dotenv

load_dotenv()


def resolve_sqlite_url(sqlite_path: Optional[str] = None, *, ensure_parent: bool = True) -> str:
    """Normaliza SQLITE_PATH a una URL SQLAlchemy y crea la carpeta padre cuando aplica."""
    raw = (sqlite_path or "").strip() or "./students.db"
    if raw == ":memory:":
        return "sqlite:///:memory:"
    if raw.startswith("sqlite:"):
        return raw

    if ensure_parent:
        parent = Path(raw).parent
        if str(parent) not in ("", "."):
            parent.mkdir(parents=True, exist_ok=True)

    normalized = raw.replace("\\", "/")
    return f"sqlite:///{normalized}"


def configure_sqlite_engine(target_engine, database_url: str) -> None:
    """Activa integridad referencial (foreign_keys=ON) y WAL en SQLite de archivo (omite WAL en :memory:)."""
    is_memory = ":memory:" in database_url or database_url.rstrip("/") == "sqlite:"

    @event.listens_for(target_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL")
        finally:
            cursor.close()


def mask_database_url(url: str) -> str:
    """Enmascara cualquier credencial presente en una URL de base de datos."""
    parts = urlsplit(url)
    if not parts.username and not parts.password:
        return url
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port is not None else ""
    user = parts.username or ""
    if parts.password is not None:
        netloc = f"{user}:***@{host}{port}"
    else:
        netloc = f"{user}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


# Detectar qué BD usar
DB_TYPE = os.getenv("DB_TYPE", "sqlite")  # "sqlite" o "postgresql"

if DB_TYPE == "sqlite":
    # SQLite - Sin servidor, archivo local (ideal para desarrollo y contenedor único)
    DATABASE_URL = resolve_sqlite_url(os.getenv("SQLITE_PATH"))
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False
    )
    configure_sqlite_engine(engine, DATABASE_URL)
elif DB_TYPE == "postgresql":
    # PostgreSQL - Servidor remoto o local
    # Variables de entorno o valores por defecto
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "password")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME", "agente_educativo")
    
    DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    engine = create_engine(DATABASE_URL, echo=False)
else:
    raise ValueError(f"DB_TYPE no válido: {DB_TYPE}. Usa 'sqlite' o 'postgresql'")

# Sesión
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base para modelos
Base = declarative_base()

def get_db():
    """Dependencia para obtener sesión en FastAPI"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """Crear tablas y migrar la memoria conversacional existente."""
    existing_tables = inspect(engine).get_table_names()
    if "chat_messages" in existing_tables and "agent_messages" not in existing_tables:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE chat_messages RENAME TO agent_messages"))

    Base.metadata.create_all(bind=engine)

# Información de conexión
def get_db_info():
    """Retorna información de conexión actual con credenciales enmascaradas."""
    return {
        "tipo": DB_TYPE,
        "url": mask_database_url(DATABASE_URL),
    }
