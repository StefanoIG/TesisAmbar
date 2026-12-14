"""
Modelos SQLAlchemy para la base de datos
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean, event, inspect, text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class StudentProfile(Base):
    """Perfil del estudiante"""
    __tablename__ = "student_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, unique=True, index=True)  # "A01", "A02", etc
    nombre = Column(String, nullable=True)
    nivel_actual = Column(String, default="principiante")  # principiante, intermedio, avanzado
    puntos_totales = Column(Integer, default=0)
    racha_dias = Column(Integer, default=0)
    ultima_interaccion = Column(DateTime, default=datetime.utcnow)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    device_key_hash = Column(String, nullable=True)  # hash de la device key que "reclamó" este student_id

    # Relaciones
    intentos = relationship("AttemptHistory", back_populates="estudiante")
    logros = relationship("Achievement", back_populates="estudiante")
    
    def __repr__(self):
        return f"<StudentProfile {self.student_id}>"


class AttemptHistory(Base):
    """Historial de intentos/respuestas"""
    __tablename__ = "attempt_history"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, ForeignKey("student_profiles.student_id"), index=True)
    puntaje = Column(Float)
    tiempo_respuesta = Column(Float, nullable=True)  # En segundos
    errores = Column(Text, nullable=True)  # JSON: ["SQL JOIN", "Indexación"]
    tema = Column(String, nullable=True)  # Tema/área evaluada
    materia = Column(String, nullable=True)
    external_event_id = Column(String, nullable=True, unique=True, index=True)
    feedback_json = Column(Text, nullable=True)
    fecha = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relación
    estudiante = relationship("StudentProfile", back_populates="intentos")
    
    def __repr__(self):
        return f"<AttemptHistory {self.student_id} - {self.puntaje}>"


class Achievement(Base):
    """Insignias y logros desbloqueados"""
    __tablename__ = "achievements"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, ForeignKey("student_profiles.student_id"), index=True)
    tipo_insignia = Column(String)  # "racha_3", "mejora_30pts", "experto_sql", etc
    descripcion = Column(String)
    puntos_premio = Column(Integer, default=10)
    fecha_desbloqueada = Column(DateTime, default=datetime.utcnow)
    
    # Relación
    estudiante = relationship("StudentProfile", back_populates="logros")
    
    def __repr__(self):
        return f"<Achievement {self.student_id} - {self.tipo_insignia}>"


class DailyStreak(Base):
    """Seguimiento de racha diaria"""
    __tablename__ = "daily_streaks"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, ForeignKey("student_profiles.student_id"), unique=True, index=True)
    dias_consecutivos = Column(Integer, default=0)
    ultima_fecha = Column(DateTime, default=datetime.utcnow)
    mejor_racha = Column(Integer, default=0)
    fecha_reset = Column(DateTime, nullable=True)
    
    def __repr__(self):
        return f"<DailyStreak {self.student_id} - {self.dias_consecutivos} días>"


class AgentMessage(Base):
    """Memoria conversacional del agente por estudiante"""
    __tablename__ = "agent_messages"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, ForeignKey("student_profiles.student_id"), index=True)
    rol = Column(String, default="user")  # user | assistant
    mensaje = Column(Text)
    fecha = Column(DateTime, default=datetime.utcnow, index=True)

    estudiante = relationship("StudentProfile")

    def __repr__(self):
        return f"<AgentMessage {self.student_id} - {self.rol}>"


class AccountUser(Base):
    """Cuenta de usuario humano (docente/admin) con login real."""
    __tablename__ = "account_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password_hash = Column(String)
    password_salt = Column(String)
    role = Column(String)  # "docente" o "admin"
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<AccountUser {self.username} - {self.role}>"


class UserSession(Base):
    """Sesión activa (token de sesión, se guarda su hash)."""
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("account_users.id"), index=True)
    expira_en = Column(DateTime)

    usuario = relationship("AccountUser")

    def __repr__(self):
        return f"<UserSession user_id={self.user_id}>"


class IntegrationToken(Base):
    """Token de servicio emitido por el admin para los webhooks de integración."""
    __tablename__ = "integration_tokens"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String, nullable=False)
    token_hash = Column(String, unique=True, index=True)
    creado_en = Column(DateTime, default=datetime.utcnow)
    expira_en = Column(DateTime, nullable=False)
    revocado = Column(Boolean, default=False)
    creado_por = Column(String, nullable=True)

    def __repr__(self):
        return f"<IntegrationToken {self.label}>"


class AppConfig(Base):
    """Configuración clave-valor editable por un admin, sin necesitar redeploy."""
    __tablename__ = "app_config"

    clave = Column(String, primary_key=True)
    valor = Column(String, nullable=True)
    actualizado_en = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AppConfig {self.clave}>"


class BannedNickname(Base):
    """Palabra prohibida en apodos del juego en vivo (CRUD de admin)."""
    __tablename__ = "banned_nicknames"

    id = Column(Integer, primary_key=True, index=True)
    palabra = Column(String, unique=True, index=True)  # siempre en minúscula
    creado_por = Column(String, nullable=True)
    creado_en = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<BannedNickname {self.palabra}>"


class GameSession(Base):
    """Sala de juego en vivo tipo Kahoot. Jugadores/respuestas son estado efímero
    en memoria (ver main.py); acá solo se persiste lo necesario para controlarla
    entre reinicios/reconexiones del host: el PIN, quién la creó y su estado."""
    __tablename__ = "game_sessions"

    id = Column(String, primary_key=True)  # el PIN, 6 dígitos
    creado_por = Column(String, nullable=False)
    estado = Column(String, default="lobby")  # lobby | jugando | terminado
    pregunta_actual_index = Column(Integer, default=0)
    creado_en = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<GameSession {self.id} - {self.estado}>"


@event.listens_for(Base.metadata, "before_create")
def migrate_attempt_history(metadata, connection, **kwargs):
    """Add optional attempt fields when create_all opens an existing database."""
    inspector = inspect(connection)
    if "attempt_history" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("attempt_history")}
    for name, sql_type in (("materia", "VARCHAR"), ("external_event_id", "VARCHAR"), ("feedback_json", "TEXT")):
        if name not in columns:
            connection.execute(text(f"ALTER TABLE attempt_history ADD COLUMN {name} {sql_type}"))
    if "materia" not in columns:
        connection.execute(text("UPDATE attempt_history SET materia = tema WHERE tema IS NOT NULL"))
    for index in AttemptHistory.__table__.indexes:
        if index.name == "ix_attempt_history_external_event_id":
            index.create(bind=connection, checkfirst=True)


@event.listens_for(Base.metadata, "before_create")
def migrate_student_profile(metadata, connection, **kwargs):
    """Add device_key_hash when create_all opens a database created before this column existed."""
    inspector = inspect(connection)
    if "student_profiles" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("student_profiles")}
    if "device_key_hash" not in columns:
        connection.execute(text("ALTER TABLE student_profiles ADD COLUMN device_key_hash VARCHAR"))
