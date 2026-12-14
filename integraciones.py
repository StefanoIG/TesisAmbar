"""
Integraciones con plataformas gamificadas (Kahoot, Quizizz, Classcraft): catálogo, flags de
habilitación (AppConfig, apagadas por defecto) y búsqueda del estudiante por usuario o cédula.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

import estudiantes_carga
from models import AccountUser, AppConfig

_NOTA_COMUN = (
    "Esta ruta es una interfaz receptora preparada: no se conecta sola a la plataforma. "
    "Un servicio intermedio (script o middleware) debe consultar los resultados y reenviarlos aquí con un token de integración."
)

PLATAFORMAS: dict[str, dict] = {
    "kahoot": {
        "nombre": "Kahoot",
        "endpoint": "/integraciones/kahoot/webhook",
        "nota": (
            "La API de resultados de Kahoot requiere un plan Enterprise de pago y funciona consultando los resultados "
            "(OAuth2), no con webhooks. " + _NOTA_COMUN
        ),
        "formato_payload": {
            "usuario": "mperez", "cedula": None, "score": 75, "materia": "Matemáticas", "tema": "Ecuaciones",
            "correct_answers": 8, "incorrect_answers": 2, "time_spent": 120, "errors": ["operaciones", "signos"],
            "event_id": "kahoot-2026-001",
        },
    },
    "quizizz": {
        "nombre": "Quizizz",
        "endpoint": "/integraciones/quizizz/webhook",
        "nota": (
            "El acceso a la API de Quizizz depende del plan contratado y no está verificado en este proyecto. " + _NOTA_COMUN
        ),
        "formato_payload": {
            "cedula": "1710034065", "score": 72, "materia": "Ciencias Naturales", "tema": "Sistema digestivo",
            "quiz_id": "quiz_456", "time_spent": 150, "errors": ["conceptos", "lectura"], "event_id": "quizizz-2026-001",
        },
    },
    "classcraft": {
        "nombre": "Classcraft",
        "endpoint": "/integraciones/classcraft/resultado",
        "nota": (
            "El acceso a la API de Classcraft depende del plan contratado y no está verificado en este proyecto. " + _NOTA_COMUN
        ),
        "formato_payload": {"usuario": "mperez", "score": 80, "topic": "Fracciones", "event_id": "classcraft-2026-001"},
    },
}


def clave_config(plataforma: str) -> str:
    return f"integracion_{plataforma}_habilitada"


def esta_habilitada(db: Session, plataforma: str) -> bool:
    fila = db.query(AppConfig).filter(AppConfig.clave == clave_config(plataforma)).first()
    return bool(fila and (fila.valor or "").lower() == "true")


def definir_habilitada(db: Session, plataforma: str, habilitada: bool) -> None:
    fila = db.query(AppConfig).filter(AppConfig.clave == clave_config(plataforma)).first()
    valor = "true" if habilitada else "false"
    if fila:
        fila.valor = valor
        fila.actualizado_en = datetime.utcnow()
    else:
        db.add(AppConfig(clave=clave_config(plataforma), valor=valor, actualizado_en=datetime.utcnow()))
    db.commit()


def describir(db: Session, plataforma: str) -> dict:
    datos = PLATAFORMAS[plataforma]
    return {
        "plataforma": plataforma, "nombre": datos["nombre"], "habilitada": esta_habilitada(db, plataforma),
        "requiere_plan_pago": True, "nota": datos["nota"], "endpoint": datos["endpoint"],
        "formato_payload": datos["formato_payload"],
    }


def buscar_estudiante(db: Session, usuario: Optional[str], cedula: Optional[str]) -> Optional[AccountUser]:
    """Cuenta de ESTUDIANTE por usuario (sin distinguir mayúsculas) o por cédula. None si no existe."""
    q = db.query(AccountUser).filter(AccountUser.role == "estudiante", AccountUser.activo.is_(True))
    if (usuario or "").strip():
        return q.filter(func.lower(AccountUser.username) == usuario.strip().lower()).first()
    return q.filter(AccountUser.cedula == estudiantes_carga.normalizar_cedula(cedula)).first()
