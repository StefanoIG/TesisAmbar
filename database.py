"""
Configuración de base de datos - Soporta SQLite y PostgreSQL
"""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

load_dotenv()

# Detectar qué BD usar
DB_TYPE = os.getenv("DB_TYPE", "sqlite")  # "sqlite" o "postgresql"

if DB_TYPE == "sqlite":
    # SQLite - Sin servidor, archivo local (ideal para desarrollo)
    DATABASE_URL = "sqlite:///./students.db"
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False
    )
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
    """Retorna información de conexión actual"""
    password = os.getenv("DB_PASSWORD", "")
    url = DATABASE_URL.replace(password, "***") if password else DATABASE_URL
    return {
        "tipo": DB_TYPE,
        "url": url
    }
