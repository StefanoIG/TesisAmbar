"""
Esquemas Pydantic para validación de datos
"""
from pydantic import BaseModel, Field, model_validator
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


class IntentoEstudianteRequest(BaseModel):
    """Intento enviado por un estudiante con sesión: el student_id sale de la sesión, no del body."""
    puntaje: float = Field(..., ge=0, le=100, example=75)
    tiempo_respuesta: Optional[float] = Field(None, ge=0, example=3.5, description="Segundos")
    errores: Optional[List[str]] = Field(None, example=["Ecuaciones lineales"])
    tema: Optional[str] = Field(None, example="Matemática")
    materia: Optional[str] = Field(None, min_length=1)


class LoginRequest(BaseModel):
    """Request de login para docente/admin"""
    username: str = Field(..., min_length=1, example="admin")
    password: str = Field(..., min_length=1, example="changeme123")


class LoginResponse(BaseModel):
    """Respuesta de login/registro exitoso. `nombre` y `student_id` solo para estudiantes."""
    token: str
    role: str
    username: str
    nombre: Optional[str] = None
    student_id: Optional[str] = None
    debe_cambiar_password: bool = False


class RegistroEstudianteRequest(BaseModel):
    """Registro público de un estudiante. Los campos se validan a mano para dar mensajes claros.
    `codigo_curso` (opcional) matricula al estudiante en el curso; si no es válido no se crea la cuenta."""
    nombre: str = ""
    usuario: str = ""
    password: str = ""
    codigo_curso: Optional[str] = None


class CambiarPasswordRequest(BaseModel):
    password_actual: str = Field(..., min_length=1)
    password_nueva: str = Field(..., min_length=1)


class VerificarPasswordRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class MeResponse(BaseModel):
    """Usuario actual a partir de la sesión"""
    username: str
    role: str
    nombre: Optional[str] = None
    student_id: Optional[str] = None
    debe_cambiar_password: bool = False


class CrearDocenteRequest(BaseModel):
    """Request de admin para crear una cuenta de docente/admin"""
    username: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=6, max_length=128)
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
    ai_system_prompt: Optional[str] = None
    ai_system_prompt_default: str = ""
    ai_system_prompt_efectivo: str = ""


class LlmConfigUpdateRequest(BaseModel):
    """Actualización parcial de config de IA. api_key es opcional: solo si se quiere cambiar."""
    ai_enabled: Optional[bool] = None
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_base_url: Optional[str] = None
    api_key: Optional[str] = Field(None, min_length=1)
    ai_system_prompt: Optional[str] = Field(None, max_length=4000)


class ChatMessageRequest(BaseModel):
    """Request para conversar con el agente educativo"""
    mensaje: str = Field(..., min_length=1, max_length=2000, example="¿Qué debo repasar de Matemática?")


class ChatMessageResponse(BaseModel):
    """Respuesta del agente educativo con memoria"""
    student_id: str
    respuesta: str
    fuente: str
    historial_usado: int
    contexto: Optional[str] = None


class AsistenteMensajeRequest(BaseModel):
    """Request para conversar con el asistente multi-rol del espacio de trabajo."""
    mensaje: str = Field(..., min_length=1, max_length=2000)
    curso_id: Optional[int] = None
    seccion_actual: Optional[str] = Field(None, max_length=60)


class AsistenteMensajeResponse(BaseModel):
    """Respuesta del asistente multi-rol (estudiante, docente o admin)."""
    respuesta: str
    fuente: str
    rol: str
    historial_usado: int
    contexto: str
    prompt_personalizado: bool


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


class CrearJuegoRequest(BaseModel):
    """Body para crear una sala de juego en vivo a partir de un cuestionario.
    Con `curso_id` solo entran los estudiantes matriculados en ese curso."""
    cuestionario_id: int
    curso_id: Optional[int] = None
    tiempo_por_pregunta: int = Field(20, ge=5, le=120, description="Segundos por pregunta")
    permitir_invitados: bool = False


class CrearJuegoResponse(BaseModel):
    """Respuesta al crear una sala de juego en vivo"""
    pin: str
    link: str


class JuegoEstadoResponse(BaseModel):
    """Consulta pública de disponibilidad de una sala (pantalla de 'unirse')"""
    existe: bool
    estado: Optional[str] = None
    jugadores_conectados: int = 0
    titulo: Optional[str] = None
    permitir_invitados: bool = False
    curso_nombre: Optional[str] = None


class PreguntaCuestionarioIn(BaseModel):
    """Pregunta de un cuestionario. Se valida a mano (ver cuestionarios.py) para dar mensajes claros."""
    enunciado: Optional[str] = None
    opciones: Optional[List[str]] = None
    correcta_index: Optional[int] = None
    tema: Optional[str] = None


class CuestionarioIn(BaseModel):
    titulo: Optional[str] = None
    descripcion: Optional[str] = None
    materia: Optional[str] = None
    preguntas: List[PreguntaCuestionarioIn] = []


class CrearPeriodoRequest(BaseModel):
    """Request de admin para crear un período académico."""
    nombre: str
    fecha_inicio: Optional[str] = None
    fecha_fin: Optional[str] = None
    es_vigente: bool = False


class ActualizarPeriodoRequest(BaseModel):
    """Actualización parcial de un período académico (admin)."""
    nombre: Optional[str] = None
    fecha_inicio: Optional[str] = None
    fecha_fin: Optional[str] = None
    es_vigente: Optional[bool] = None
    activo: Optional[bool] = None


class CursoIn(BaseModel):
    """Datos de un curso. Se validan a mano (ver cursos.py). `docente_id` solo lo usa el admin."""
    nombre: Optional[str] = None
    paralelo: Optional[str] = None
    periodo: Optional[str] = None
    periodo_id: Optional[int] = None
    docente_id: Optional[int] = None
    activo: Optional[bool] = None


class UnirseCursoRequest(BaseModel):
    codigo: Optional[str] = None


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


class ActualizarIntegrationTokenRequest(BaseModel):
    """Request de admin para revocar un token de integración"""
    revocado: bool


class IntegracionToggleRequest(BaseModel):
    habilitada: bool


class _WebhookBase(BaseModel):
    """El estudiante se identifica por `usuario` o `cedula` (al menos uno). `event_id` (opcional) hace
    el envío idempotente: repetirlo con los mismos datos devuelve el mismo resultado sin duplicar el intento."""
    usuario: Optional[str] = Field(None, example="mperez")
    cedula: Optional[str] = Field(None, example="1710034065")
    event_id: Optional[str] = Field(None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def _identifica_estudiante(self):
        if not (self.usuario or "").strip() and not (self.cedula or "").strip():
            raise ValueError("Indica el usuario o la cédula del estudiante")
        return self


class KahootWebhookRequest(_WebhookBase):
    """Payload tipo webhook para Kahoot"""
    score: float = Field(..., ge=0, le=100, example=75)
    materia: Optional[str] = Field(None, example="Matemáticas")
    tema: Optional[str] = Field(None, example="Ecuaciones")
    correct_answers: Optional[int] = Field(None, example=8)
    incorrect_answers: Optional[int] = Field(None, example=2)
    time_spent: Optional[float] = Field(None, ge=0, example=120)
    errors: Optional[List[str]] = Field(None, example=["operaciones", "signos"])


class QuizizzWebhookRequest(_WebhookBase):
    """Payload tipo webhook para Quizizz"""
    score: float = Field(..., ge=0, le=100, example=72)
    materia: Optional[str] = Field(None, example="Ciencias Naturales")
    tema: Optional[str] = Field(None, example="Sistema digestivo")
    quiz_id: Optional[str] = Field(None, example="quiz_456")
    time_spent: Optional[float] = Field(None, ge=0, example=150)
    errors: Optional[List[str]] = Field(None, example=["conceptos", "lectura"])


class ClasscraftWebhookRequest(_WebhookBase):
    """Payload para Classcraft"""
    score: float = Field(..., ge=0, le=100, example=80)
    topic: str = Field(..., min_length=1, example="Fracciones")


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


