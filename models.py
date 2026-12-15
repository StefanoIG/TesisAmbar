"""
Modelos SQLAlchemy para la base de datos
"""
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean, JSON, UniqueConstraint,
    event, inspect, text,
)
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
    origen = Column(String, nullable=True)  # None = manual/API; "juego_en_vivo" = carga automática de una partida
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
    """Memoria conversacional del agente por usuario (`student_id` o `staff_{id}`)."""
    __tablename__ = "agent_messages"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String, index=True)
    rol = Column(String, default="user")  # user | assistant
    mensaje = Column(Text)
    fecha = Column(DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f"<AgentMessage {self.student_id} - {self.rol}>"


class AccountUser(Base):
    """Cuenta de usuario humano (estudiante/docente/admin) con login real."""
    __tablename__ = "account_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password_hash = Column(String)
    password_salt = Column(String)
    role = Column(String)  # "estudiante", "docente" o "admin"
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, default=datetime.utcnow)
    # Columnas agregadas después (ver migrate_account_users): nullable para BDs existentes.
    cedula = Column(String, unique=True, index=True, nullable=True)  # única cuando no es NULL
    correo = Column(String, nullable=True)
    debe_cambiar_password = Column(Boolean, nullable=True, default=False)  # contraseña temporal de la carga masiva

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
    """Sala de juego en vivo tipo Kahoot. Jugadores/respuestas en curso son estado efímero
    en memoria (ver main.py); acá se persiste lo necesario para controlarla entre
    reinicios/reconexiones del host y el snapshot de las preguntas con las que se jugó
    (editar o borrar el cuestionario después no cambia partidas pasadas)."""
    __tablename__ = "game_sessions"

    id = Column(String, primary_key=True)  # el PIN, 6 dígitos
    creado_por = Column(String, nullable=False)  # username del docente/admin
    estado = Column(String, default="lobby")  # lobby | jugando | terminado
    pregunta_actual_index = Column(Integer, default=0)
    creado_en = Column(DateTime, default=datetime.utcnow)
    # Columnas agregadas después (ver migrate_game_sessions): nullable para BDs existentes.
    docente_id = Column(Integer, nullable=True)
    cuestionario_id = Column(Integer, nullable=True)
    titulo = Column(String, nullable=True)
    materia = Column(String, nullable=True)
    preguntas_json = Column(Text, nullable=True)  # snapshot: [{enunciado, opciones, correcta_index, tema}]
    tiempo_por_pregunta = Column(Integer, nullable=True)
    permitir_invitados = Column(Boolean, nullable=True, default=False)
    iniciado_en = Column(DateTime, nullable=True)
    terminado_en = Column(DateTime, nullable=True)
    curso_id = Column(Integer, nullable=True, index=True)  # si está, solo entran estudiantes matriculados

    def __repr__(self):
        return f"<GameSession {self.id} - {self.estado}>"


class Cuestionario(Base):
    """Cuestionario creado por un docente (o el de ejemplo del sistema, `es_ejemplo`)."""
    __tablename__ = "cuestionarios"

    id = Column(Integer, primary_key=True, index=True)
    titulo = Column(String, nullable=False)
    descripcion = Column(Text, nullable=True)
    materia = Column(String, nullable=True)
    docente_id = Column(Integer, ForeignKey("account_users.id"), nullable=True, index=True)  # NULL = sistema
    es_ejemplo = Column(Boolean, default=False)
    creado_en = Column(DateTime, default=datetime.utcnow)
    actualizado_en = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    preguntas = relationship(
        "PreguntaCuestionario", back_populates="cuestionario",
        order_by="PreguntaCuestionario.orden", cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Cuestionario {self.id} - {self.titulo}>"


class PreguntaCuestionario(Base):
    __tablename__ = "preguntas_cuestionario"

    id = Column(Integer, primary_key=True, index=True)
    cuestionario_id = Column(Integer, ForeignKey("cuestionarios.id"), index=True, nullable=False)
    orden = Column(Integer, default=0)
    enunciado = Column(Text, nullable=False)
    opciones = Column(JSON, nullable=False)  # lista de 2 a 4 strings
    correcta_index = Column(Integer, nullable=False)
    tema = Column(String, nullable=True)

    cuestionario = relationship("Cuestionario", back_populates="preguntas")


class ParticipacionJuego(Base):
    """Un jugador (identificado o invitado) en una partida; se guarda al terminar."""
    __tablename__ = "participaciones_juego"

    id = Column(Integer, primary_key=True, index=True)
    pin = Column(String, ForeignKey("game_sessions.id"), index=True, nullable=False)
    student_id = Column(String, nullable=True, index=True)  # NULL para invitados
    apodo = Column(String, nullable=False)
    es_invitado = Column(Boolean, default=False)
    puntaje = Column(Integer, default=0)
    aciertos = Column(Integer, default=0)
    total_preguntas = Column(Integer, default=0)
    posicion = Column(Integer, nullable=True)
    unido_en = Column(DateTime, default=datetime.utcnow)


class RespuestaJuego(Base):
    __tablename__ = "respuestas_juego"

    id = Column(Integer, primary_key=True, index=True)
    participacion_id = Column(Integer, ForeignKey("participaciones_juego.id"), index=True, nullable=False)
    pregunta_index = Column(Integer, nullable=False)
    opcion_index = Column(Integer, nullable=True)
    correcta = Column(Boolean, default=False)
    tiempo_respuesta_ms = Column(Integer, nullable=True)


class PeriodoAcademico(Base):
    """Período académico institucional (semestre/trimestre/año lectivo) administrado por el admin."""
    __tablename__ = "periodos_academicos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(40), unique=True, index=True, nullable=False)
    fecha_inicio = Column(String(10), nullable=True)  # ISO YYYY-MM-DD
    fecha_fin = Column(String(10), nullable=True)  # ISO YYYY-MM-DD
    es_vigente = Column(Boolean, default=False, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)  # False = cerrado
    creado_en = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<PeriodoAcademico {self.id} - {self.nombre}>"


class Curso(Base):
    """Curso/paralelo de un docente. Los estudiantes se matriculan con `codigo_inscripcion`."""
    __tablename__ = "cursos"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    paralelo = Column(String, nullable=True)
    periodo = Column(String, nullable=True)
    periodo_id = Column(Integer, ForeignKey("periodos_academicos.id"), nullable=True, index=True)
    codigo_inscripcion = Column(String(6), unique=True, index=True, nullable=False)
    docente_id = Column(Integer, ForeignKey("account_users.id"), nullable=True, index=True)
    activo = Column(Boolean, default=True)  # False = archivado (borrado lógico)
    creado_en = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Curso {self.id} - {self.nombre}>"


class Matricula(Base):
    """Estudiante (por student_id, igual que el resto de tablas de progreso) inscrito en un curso."""
    __tablename__ = "matriculas"
    __table_args__ = (UniqueConstraint("curso_id", "student_id", name="uq_matricula_curso_student"),)

    id = Column(Integer, primary_key=True, index=True)
    curso_id = Column(Integer, ForeignKey("cursos.id"), index=True, nullable=False)
    student_id = Column(String, index=True, nullable=False)
    fecha = Column(DateTime, default=datetime.utcnow)


def _agregar_columnas_faltantes(connection, tabla: str, columnas: dict) -> None:
    """Migración idempotente (SQLite y PostgreSQL): ALTER TABLE ADD COLUMN solo si falta."""
    inspector = inspect(connection)
    if tabla not in inspector.get_table_names():
        return
    existentes = {c["name"] for c in inspector.get_columns(tabla)}
    for nombre, tipo_sql in columnas.items():
        if nombre not in existentes:
            connection.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo_sql}"))


@event.listens_for(Base.metadata, "before_create")
def migrate_game_sessions(metadata, connection, **kwargs):
    """Agrega las columnas del juego por cuestionario a una `game_sessions` ya existente."""
    _agregar_columnas_faltantes(connection, "game_sessions", {
        "docente_id": "INTEGER", "cuestionario_id": "INTEGER", "titulo": "VARCHAR", "materia": "VARCHAR",
        "preguntas_json": "TEXT", "tiempo_por_pregunta": "INTEGER", "permitir_invitados": "BOOLEAN",
        "iniciado_en": "TIMESTAMP", "terminado_en": "TIMESTAMP", "curso_id": "INTEGER",
    })


@event.listens_for(Base.metadata, "before_create")
def migrate_account_users(metadata, connection, **kwargs):
    """Agrega cedula/correo/debe_cambiar_password a una `account_users` ya existente. SQLite no
    permite ADD COLUMN ... UNIQUE, así que la unicidad de la cédula es un índice único aparte
    (admite varios NULL tanto en SQLite como en PostgreSQL)."""
    _agregar_columnas_faltantes(connection, "account_users", {
        "cedula": "VARCHAR", "correo": "VARCHAR", "debe_cambiar_password": "BOOLEAN",
    })
    if "account_users" in inspect(connection).get_table_names():
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_account_users_cedula ON account_users (cedula)"))


@event.listens_for(Base.metadata, "before_create")
def migrate_attempt_history(metadata, connection, **kwargs):
    """Add optional attempt fields when create_all opens an existing database."""
    inspector = inspect(connection)
    if "attempt_history" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("attempt_history")}
    for name, sql_type in (("materia", "VARCHAR"), ("external_event_id", "VARCHAR"), ("feedback_json", "TEXT"), ("origen", "VARCHAR")):
        if name not in columns:
            connection.execute(text(f"ALTER TABLE attempt_history ADD COLUMN {name} {sql_type}"))
    if "materia" not in columns:
        connection.execute(text("UPDATE attempt_history SET materia = tema WHERE tema IS NOT NULL"))
    for index in AttemptHistory.__table__.indexes:
        if index.name == "ix_attempt_history_external_event_id":
            index.create(bind=connection, checkfirst=True)


@event.listens_for(Base.metadata, "before_create")
def migrate_cursos_periodo(metadata, connection, **kwargs):
    """Agrega `periodo_id` a una tabla `cursos` ya existente (idempotente)."""
    _agregar_columnas_faltantes(connection, "cursos", {"periodo_id": "INTEGER"})
    if "cursos" in inspect(connection).get_table_names():
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_cursos_periodo_id ON cursos (periodo_id)"))


@event.listens_for(Base.metadata, "before_create")
def migrate_agent_messages(metadata, connection, **kwargs):
    """Elimina la FK heredada de `agent_messages.student_id` -> `student_profiles` para
    permitir historial conversacional de docentes y administradores (`staff_{id}`)."""
    inspector = inspect(connection)
    if "agent_messages" not in inspector.get_table_names():
        return
    fks = inspector.get_foreign_keys("agent_messages")
    if not fks:
        return
    if connection.dialect.name == "sqlite":
        connection.execute(text(
            "CREATE TABLE agent_messages_tmp ("
            "id INTEGER NOT NULL PRIMARY KEY, "
            "student_id VARCHAR, "
            "rol VARCHAR, "
            "mensaje TEXT, "
            "fecha DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO agent_messages_tmp (id, student_id, rol, mensaje, fecha) "
            "SELECT id, student_id, rol, mensaje, fecha FROM agent_messages"
        ))
        connection.execute(text("DROP TABLE agent_messages"))
        connection.execute(text("ALTER TABLE agent_messages_tmp RENAME TO agent_messages"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_agent_messages_id ON agent_messages (id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_agent_messages_student_id ON agent_messages (student_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_agent_messages_fecha ON agent_messages (fecha)"))
    else:
        for fk in fks:
            nombre = fk.get("name")
            if nombre:
                connection.execute(text(f'ALTER TABLE agent_messages DROP CONSTRAINT IF EXISTS "{nombre}"'))
