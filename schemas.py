"""
Esquemas Pydantic para validación de datos
"""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime

# ============ INPUT SCHEMAS ============

class StudentAttemptRequest(BaseModel):
    """Request cuando el estudiante hace un intento"""
    student_id: str = Field(..., example="A01")
    nombre: Optional[str] = Field(None, example="Juan Pérez")
    puntaje: float = Field(..., ge=0, le=100, example=75)
    tiempo_respuesta: Optional[float] = Field(None, ge=0, example=3.5, description="Segundos")
    errores: Optional[List[str]] = Field(None, example=["Ecuaciones lineales", "Comprensión lectora"])
    tema: Optional[str] = Field(None, example="Matemática")
    
    materia: Optional[str] = Field(None, min_length=1)
    external_event_id: Optional[str] = Field(None, min_length=1)
    fecha: Optional[datetime] = Field(None, description="Fecha del intento (carga manual de datos históricos). Si se omite, se usa la fecha actual.")
    device_key: Optional[str] = Field(None, min_length=1, description="Secreto opaco guardado por el navegador para 'reclamar' el student_id")

    class Config:
        json_schema_extra = {
            "example": {
                "student_id": "A01",
                "nombre": "Juan Pérez",
                "puntaje": 75,
                "tiempo_respuesta": 3.2,
                "errores": ["Ecuaciones de primer grado"],
                "tema": "Álgebra"
            }
        }


class LoginRequest(BaseModel):
    """Request de login para docente/admin"""
    username: str = Field(..., min_length=1, example="admin")
    password: str = Field(..., min_length=1, example="changeme123")


class LoginResponse(BaseModel):
    """Respuesta de login exitoso"""
    token: str
    role: str
    username: str


class MeResponse(BaseModel):
    """Usuario actual a partir de la sesión"""
    username: str
    role: str


class CrearDocenteRequest(BaseModel):
    """Request de admin para crear una cuenta de docente/admin"""
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    role: str = Field("docente", pattern="^(docente|admin)$")


class DocenteResponse(BaseModel):
    """Cuenta de docente/admin, nunca expone hash/salt"""
    id: int
    username: str
    role: str
    activo: bool
    creado_en: datetime

    class Config:
        from_attributes = True


class ActualizarDocenteRequest(BaseModel):
    """Request de admin para activar/desactivar una cuenta"""
    activo: bool


class CrearIntegrationTokenRequest(BaseModel):
    """Request de admin para emitir un token de servicio para webhooks de integración"""
    label: str = Field(..., min_length=1)
    ttl_horas: int = Field(..., gt=0)


class IntegrationTokenCreatedResponse(BaseModel):
    """Token recién creado: el valor en texto plano solo se devuelve acá, una única vez"""
    id: int
    label: str
    token: str
    expira_en: datetime


class IntegrationTokenResponse(BaseModel):
    """Token de integración listado, sin el valor en texto plano"""
    id: int
    label: str
    creado_en: datetime
    expira_en: datetime
    revocado: bool
    expirado: bool

    class Config:
        from_attributes = True


class ActualizarIntegrationTokenRequest(BaseModel):
    """Request de admin para revocar un token de integración"""
    revocado: bool


class LlmConfigResponse(BaseModel):
    """Config actual del motor de IA. Las API keys van enmascaradas, nunca en texto plano."""
    ai_enabled: bool
    ai_provider: str
    ai_model: str
    ai_base_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    ai_api_key: Optional[str] = None


class LlmConfigUpdateRequest(BaseModel):
    """Actualización parcial de config de IA. api_key es opcional: solo si se quiere cambiar."""
    ai_enabled: Optional[bool] = None
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_base_url: Optional[str] = None
    api_key: Optional[str] = Field(None, min_length=1)


class ChatMessageRequest(BaseModel):
    """Request para conversar con el agente educativo"""
    student_id: str = Field(..., example="A01")
    mensaje: str = Field(..., min_length=1, example="¿Qué debo repasar de Matemática?")
    nombre: Optional[str] = Field(None, example="Juan Pérez")
    device_key: Optional[str] = Field(None, min_length=1, description="Secreto opaco guardado por el navegador para 'reclamar' el student_id")


class ChatMessageResponse(BaseModel):
    """Respuesta del agente educativo con memoria"""
    student_id: str
    respuesta: str
    fuente: str
    historial_usado: int
    contexto: Optional[str] = None
    device_key: Optional[str] = None


class KahootWebhookRequest(BaseModel):
    """Payload tipo webhook para Kahoot"""
    student_id: str = Field(..., example="A01")
    nombre: Optional[str] = Field(None, example="Juan Pérez")
    score: float = Field(..., ge=0, le=100, example=75)
    materia: Optional[str] = Field(None, example="Matemáticas")
    tema: Optional[str] = Field(None, example="Ecuaciones")
    correct_answers: Optional[int] = Field(None, example=8)
    incorrect_answers: Optional[int] = Field(None, example=2)
    time_spent: Optional[float] = Field(None, ge=0, example=120)
    errors: Optional[List[str]] = Field(None, example=["operaciones", "signos"])


class QuizizzWebhookRequest(BaseModel):
    """Payload tipo webhook para Quizizz"""
    student_id: str = Field(..., example="A01")
    nombre: Optional[str] = Field(None, example="Juan Pérez")
    score: float = Field(..., ge=0, le=100, example=72)
    materia: Optional[str] = Field(None, example="Ciencias Naturales")
    tema: Optional[str] = Field(None, example="Sistema digestivo")
    quiz_id: Optional[str] = Field(None, example="quiz_456")
    time_spent: Optional[float] = Field(None, ge=0, example=150)
    errors: Optional[List[str]] = Field(None, example=["conceptos", "lectura"])
    answers: Optional[List[dict]] = Field(None, example=[{"question": "¿Qué es SQL?", "correct": True}])


# ============ OUTPUT SCHEMAS ============

class FeedbackResponse(BaseModel):
    """Respuesta inteligente del agente"""
    mensaje: str
    recomendacion: str
    nivel: str  # "bajar", "mantener", "subir"
    nivel_actual: Optional[str] = None
    puntos_obtenidos: int
    insignias_desbloqueadas: Optional[List[str]] = None
    fuente: str = "reglas"  # "reglas" o "ia", según qué generó el feedback
    device_key: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "mensaje": "¡Excelente! Mejoraste 15 puntos respecto al intento anterior.",
                "recomendacion": "Sigue practicando ecuaciones lineales.",
                "nivel": "subir",
                "puntos_obtenidos": 85,
                "insignias_desbloqueadas": ["racha_3_dias"]
            }
        }


class StudentProgressResponse(BaseModel):
    """Progreso del estudiante"""
    student_id: str
    nombre: Optional[str]
    nivel_actual: str
    puntos_totales: int
    racha_dias: int
    promedio_puntaje: Optional[float] = None
    ultimos_intentos: int
    tendencia: str  # "mejorando", "estable", "bajando"


class CrearJuegoResponse(BaseModel):
    """Respuesta al crear una sala de juego en vivo"""
    pin: str
    link: str


class JuegoEstadoResponse(BaseModel):
    """Consulta pública de disponibilidad de una sala (pantalla de 'unirse')"""
    existe: bool
    estado: Optional[str] = None
    jugadores_conectados: int = 0


class BannedNicknameRequest(BaseModel):
    """Request de admin para agregar una palabra prohibida en apodos"""
    palabra: str = Field(..., min_length=1)


class BannedNicknameResponse(BaseModel):
    """Palabra prohibida, tal como queda en BD (siempre en minúscula)"""
    id: int
    palabra: str
    creado_por: Optional[str] = None
    creado_en: datetime

    class Config:
        from_attributes = True


class StudentProfileResponse(BaseModel):
    """Perfil completo del estudiante"""
    student_id: str
    nombre: Optional[str]
    nivel_actual: str
    puntos_totales: int
    racha_dias: int
    ultima_interaccion: datetime
    fecha_creacion: datetime
    
    class Config:
        from_attributes = True


