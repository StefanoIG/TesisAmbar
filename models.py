"""
Modelos SQLAlchemy para la base de datos
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean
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
    intentos_consecutivos = Column(Integer, default=1)
    tiempo_respuesta = Column(Float, nullable=True)  # En segundos
    errores = Column(Text, nullable=True)  # JSON: ["SQL JOIN", "Indexación"]
    tema = Column(String, nullable=True)  # Tema/área evaluada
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
