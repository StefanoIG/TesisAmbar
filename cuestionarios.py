"""
Lógica de cuestionarios (sin FastAPI): validación con mensajes en español, serialización,
y el cuestionario de ejemplo que se siembra al arrancar.
"""
from typing import Optional

from sqlalchemy.orm import Session

from models import Cuestionario, PreguntaCuestionario
from schemas import CuestionarioIn

MAX_PREGUNTAS = 50
MIN_OPCIONES, MAX_OPCIONES = 2, 4
MAX_TITULO = 150

TITULO_EJEMPLO = "Cuestionario de ejemplo"

# Banco que antes era fijo en main.py (PREGUNTAS_JUEGO), ahora solo semilla del cuestionario de ejemplo.
PREGUNTAS_EJEMPLO = [
    {
        "tema": "Ecuaciones lineales",
        "enunciado": "¿Cuál es el valor de x en 2x + 4 = 10?",
        "opciones": ["x = 2", "x = 3", "x = 4", "x = 6"],
        "correcta_index": 1,
    },
    {
        "tema": "Sistema digestivo",
        "enunciado": "¿Qué órgano produce la bilis para digerir las grasas?",
        "opciones": ["Hígado", "Riñón", "Páncreas", "Bazo"],
        "correcta_index": 0,
    },
    {
        "tema": "Comprensión lectora",
        "enunciado": "¿Cómo se llama la idea principal que resume el contenido de un texto?",
        "opciones": ["Tesis", "Rima", "Metáfora", "Prólogo"],
        "correcta_index": 0,
    },
    {
        "tema": "Estructuras de control",
        "enunciado": "¿Qué palabra clave de JavaScript repite un bloque mientras se cumple una condición?",
        "opciones": ["if", "while", "switch", "catch"],
        "correcta_index": 1,
    },
    {
        "tema": "SQL JOIN",
        "enunciado": "¿Qué cláusula SQL combina filas de dos tablas según una condición en común?",
        "opciones": ["WHERE", "JOIN", "GROUP BY", "ORDER BY"],
        "correcta_index": 1,
    },
    {
        "tema": "Razonamiento lógico",
        "enunciado": "Si todos los perros ladran y Rex es un perro, ¿qué se puede concluir?",
        "opciones": ["Rex ladra", "Rex maúlla", "Rex vuela", "No se puede saber"],
        "correcta_index": 0,
    },
]


def validar_cuestionario(datos: CuestionarioIn) -> tuple[dict, list[dict]]:
    """Devuelve (campos, preguntas normalizadas) o lanza ValueError con un mensaje claro."""
    titulo = (datos.titulo or "").strip()
    if not titulo:
        raise ValueError("El título es obligatorio")
    if len(titulo) > MAX_TITULO:
        raise ValueError(f"El título es demasiado largo (máximo {MAX_TITULO} caracteres)")
    if not datos.preguntas:
        raise ValueError("El cuestionario debe tener al menos una pregunta")
    if len(datos.preguntas) > MAX_PREGUNTAS:
        raise ValueError(f"El cuestionario puede tener como máximo {MAX_PREGUNTAS} preguntas")

    preguntas = []
    for n, p in enumerate(datos.preguntas, start=1):
        enunciado = (p.enunciado or "").strip()
        if not enunciado:
            raise ValueError(f"Pregunta {n}: el enunciado es obligatorio")
        opciones = [(o or "").strip() for o in (p.opciones or [])]
        if not (MIN_OPCIONES <= len(opciones) <= MAX_OPCIONES):
            raise ValueError(f"Pregunta {n}: debe tener entre {MIN_OPCIONES} y {MAX_OPCIONES} opciones")
        if any(not o for o in opciones):
            raise ValueError(f"Pregunta {n}: las opciones no pueden estar vacías")
        if p.correcta_index is None or not (0 <= p.correcta_index < len(opciones)):
            raise ValueError(f"Pregunta {n}: la respuesta correcta debe ser una de las opciones")
        preguntas.append({
            "enunciado": enunciado,
            "opciones": opciones,
            "correcta_index": p.correcta_index,
            "tema": (p.tema or "").strip() or None,
        })

    campos = {
        "titulo": titulo,
        "descripcion": (datos.descripcion or "").strip() or None,
        "materia": (datos.materia or "").strip() or None,
    }
    return campos, preguntas


def reemplazar_preguntas(cuestionario: Cuestionario, preguntas: list[dict]) -> None:
    """Reemplaza la lista completa de preguntas (delete-orphan borra las anteriores)."""
    cuestionario.preguntas = [
        PreguntaCuestionario(orden=i, **p) for i, p in enumerate(preguntas)
    ]


def pregunta_dict(p: PreguntaCuestionario) -> dict:
    return {
        "enunciado": p.enunciado,
        "opciones": list(p.opciones),
        "correcta_index": p.correcta_index,
        "tema": p.tema,
    }


def snapshot_preguntas(cuestionario: Cuestionario) -> list[dict]:
    """Copia de las preguntas para congelarlas dentro de una partida."""
    return [pregunta_dict(p) for p in cuestionario.preguntas]


def serializar(c: Cuestionario, docente_username: Optional[str], detalle: bool) -> dict:
    datos = {
        "id": c.id,
        "titulo": c.titulo,
        "descripcion": c.descripcion,
        "materia": c.materia,
        "es_ejemplo": bool(c.es_ejemplo),
        "docente_id": c.docente_id,
        "docente": docente_username,
        "total_preguntas": len(c.preguntas),
        "creado_en": c.creado_en.isoformat() if c.creado_en else None,
        "actualizado_en": c.actualizado_en.isoformat() if c.actualizado_en else None,
    }
    if detalle:
        datos["preguntas"] = [pregunta_dict(p) for p in c.preguntas]
    return datos


def seed_cuestionario_ejemplo(db: Session) -> None:
    """Crea el cuestionario de ejemplo del sistema si todavía no existe (idempotente)."""
    existe = db.query(Cuestionario).filter(
        Cuestionario.es_ejemplo.is_(True), Cuestionario.titulo == TITULO_EJEMPLO
    ).first()
    if existe:
        return
    c = Cuestionario(
        titulo=TITULO_EJEMPLO,
        descripcion="Preguntas de muestra de varias materias para probar el juego en vivo.",
        materia="General",
        docente_id=None,
        es_ejemplo=True,
    )
    reemplazar_preguntas(c, PREGUNTAS_EJEMPLO)
    db.add(c)
    db.commit()
