"""
Lógica de períodos académicos (sin HTTP): validación, vigencia, semilla inicial y serialización.
"""
from datetime import date, datetime
import re
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Curso, PeriodoAcademico

MAX_NOMBRE = 40
_FECHA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def limpiar_fecha(valor: Optional[str]) -> Optional[str]:
    """Recorta espacios en una fecha ISO o devuelve None si viene vacía."""
    limpia = (valor or "").strip()
    return limpia or None


def _parsear_fecha_iso(valor: str) -> Optional[date]:
    if not _FECHA_ISO_RE.fullmatch(valor):
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None


def validar_datos(
    nombre: Optional[str],
    fecha_inicio: Optional[str] = None,
    fecha_fin: Optional[str] = None,
) -> Optional[str]:
    """Devuelve un mensaje de error en español o None si los datos son válidos."""
    nombre_limpio = (nombre or "").strip()
    if not nombre_limpio:
        return "El nombre del período académico es obligatorio"
    if len(nombre_limpio) > MAX_NOMBRE:
        return f"El nombre del período académico es demasiado largo (máximo {MAX_NOMBRE} caracteres)"

    inicio_limpio = limpiar_fecha(fecha_inicio)
    fin_limpio = limpiar_fecha(fecha_fin)

    dt_inicio = None
    if inicio_limpio is not None:
        dt_inicio = _parsear_fecha_iso(inicio_limpio)
        if dt_inicio is None:
            return "La fecha de inicio debe tener formato YYYY-MM-DD"

    dt_fin = None
    if fin_limpio is not None:
        dt_fin = _parsear_fecha_iso(fin_limpio)
        if dt_fin is None:
            return "La fecha de fin debe tener formato YYYY-MM-DD"

    if dt_inicio is not None and dt_fin is not None and dt_fin < dt_inicio:
        return "La fecha de fin no puede ser anterior a la fecha de inicio"

    return None


def buscar_por_nombre(
    db: Session, nombre: Optional[str], *, excluir_id: Optional[int] = None
) -> Optional[PeriodoAcademico]:
    """Busca un período por nombre sin distinguir mayúsculas/minúsculas (Unicode-safe)."""
    objetivo = (nombre or "").strip().casefold()
    if not objetivo:
        return None
    q = db.query(PeriodoAcademico)
    if excluir_id is not None:
        q = q.filter(PeriodoAcademico.id != excluir_id)
    for periodo in q.all():
        if (periodo.nombre or "").strip().casefold() == objetivo:
            return periodo
    return None


def obtener_vigente(db: Session) -> Optional[PeriodoAcademico]:
    """Devuelve el período académico vigente activo, o None si no hay ninguno."""
    return (
        db.query(PeriodoAcademico)
        .filter(PeriodoAcademico.es_vigente.is_(True), PeriodoAcademico.activo.is_(True))
        .order_by(PeriodoAcademico.id.desc())
        .first()
    )


def marcar_vigente(db: Session, periodo: PeriodoAcademico, *, commit: bool = True) -> None:
    """Marca `periodo` como vigente y activo, apagando `es_vigente` en todos los demás."""
    q = db.query(PeriodoAcademico).filter(PeriodoAcademico.es_vigente.is_(True))
    if periodo.id is not None:
        q = q.filter(PeriodoAcademico.id != periodo.id)
    q.update({PeriodoAcademico.es_vigente: False}, synchronize_session="fetch")
    periodo.es_vigente = True
    periodo.activo = True
    if commit:
        db.commit()


def seed_periodo_inicial(db: Session) -> None:
    """Siembra el período del semestre actual si la tabla está vacía (idempotente)
    y vincula los cursos heredados cuyo texto `periodo` coincida sin distinguir mayúsculas."""
    if db.query(PeriodoAcademico.id).first() is not None:
        return

    ahora = datetime.utcnow()
    nombre = f"{ahora.year}-{1 if ahora.month <= 6 else 2}"
    periodo = PeriodoAcademico(
        nombre=nombre,
        es_vigente=True,
        activo=True,
    )
    db.add(periodo)
    db.flush()

    objetivo = nombre.casefold()
    cursos_sin_periodo = (
        db.query(Curso)
        .filter(Curso.periodo_id.is_(None), Curso.periodo.isnot(None))
        .all()
    )
    for curso in cursos_sin_periodo:
        if (curso.periodo or "").strip().casefold() == objetivo:
            curso.periodo_id = periodo.id
            curso.periodo = periodo.nombre

    db.commit()


def serializar(db: Session, periodos: list[PeriodoAcademico]) -> list[dict]:
    """Serializa períodos incluyendo la cantidad de cursos asociados en una sola consulta."""
    if not periodos:
        return []
    conteos = dict(
        db.query(Curso.periodo_id, func.count(Curso.id))
        .filter(Curso.periodo_id.in_([p.id for p in periodos]))
        .group_by(Curso.periodo_id)
        .all()
    )
    return [
        {
            "id": p.id,
            "nombre": p.nombre,
            "fecha_inicio": p.fecha_inicio,
            "fecha_fin": p.fecha_fin,
            "es_vigente": bool(p.es_vigente),
            "activo": bool(p.activo),
            "cursos": conteos.get(p.id, 0),
            "creado_en": p.creado_en.isoformat() if p.creado_en else None,
        }
        for p in periodos
    ]
