"""
Lógica de cursos y matrículas (sin HTTP): códigos de inscripción, validación y serialización.
"""
import secrets
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import AccountUser, Curso, Matricula, PeriodoAcademico

# Sin 0/O/1/I para que el código se pueda dictar y leer sin confusiones.
ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LARGO_CODIGO = 6
MAX_NOMBRE = 80
MAX_PARALELO = 20
MAX_PERIODO = 40


def normalizar_codigo(codigo: Optional[str]) -> str:
    return (codigo or "").strip().upper()


def generar_codigo_unico(db: Session) -> str:
    for _ in range(200):
        codigo = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(LARGO_CODIGO))
        if not db.query(Curso).filter(Curso.codigo_inscripcion == codigo).first():
            return codigo
    raise RuntimeError("No se pudo generar un código de inscripción único")


def validar_datos(nombre: Optional[str], paralelo: Optional[str], periodo: Optional[str]) -> Optional[str]:
    """Mensaje de error (en español) o None."""
    if not (nombre or "").strip():
        return "El nombre del curso es obligatorio"
    if len(nombre.strip()) > MAX_NOMBRE:
        return f"El nombre del curso es demasiado largo (máximo {MAX_NOMBRE} caracteres)"
    if paralelo and len(paralelo.strip()) > MAX_PARALELO:
        return f"El paralelo es demasiado largo (máximo {MAX_PARALELO} caracteres)"
    if periodo and len(periodo.strip()) > MAX_PERIODO:
        return f"El período es demasiado largo (máximo {MAX_PERIODO} caracteres)"
    return None


def limpiar(valor: Optional[str]) -> Optional[str]:
    valor = (valor or "").strip()
    return valor or None


def buscar_por_codigo(db: Session, codigo: Optional[str]) -> Optional[Curso]:
    codigo = normalizar_codigo(codigo)
    if not codigo:
        return None
    return db.query(Curso).filter(Curso.codigo_inscripcion == codigo).first()


def matricular(db: Session, curso_id: int, student_id: str, *, commit: bool = True) -> bool:
    """Matricula (idempotente). Devuelve True si la matrícula es nueva, False si ya existía."""
    if db.query(Matricula).filter(Matricula.curso_id == curso_id, Matricula.student_id == student_id).first():
        return False
    db.add(Matricula(curso_id=curso_id, student_id=student_id))
    if commit:
        db.commit()
    return True


def esta_matriculado(db: Session, curso_id: int, student_id: str) -> bool:
    return db.query(Matricula.id).filter(
        Matricula.curso_id == curso_id, Matricula.student_id == student_id
    ).first() is not None


def ids_matriculados(db: Session, curso_id: int) -> list[str]:
    return [m.student_id for m in db.query(Matricula).filter(Matricula.curso_id == curso_id).all()]


def serializar(db: Session, cursos: list[Curso]) -> list[dict]:
    """Cursos con el username del docente, período académico y cantidad de estudiantes."""
    if not cursos:
        return []
    docente_ids = {c.docente_id for c in cursos if c.docente_id}
    docentes = {
        u.id: u.username
        for u in db.query(AccountUser).filter(AccountUser.id.in_(docente_ids)).all()
    } if docente_ids else {}
    periodo_ids = {c.periodo_id for c in cursos if c.periodo_id}
    periodos_map = {
        p.id: p
        for p in db.query(PeriodoAcademico).filter(PeriodoAcademico.id.in_(periodo_ids)).all()
    } if periodo_ids else {}
    conteos = dict(
        db.query(Matricula.curso_id, func.count(Matricula.id))
        .filter(Matricula.curso_id.in_([c.id for c in cursos])).group_by(Matricula.curso_id).all()
    )
    resultado = []
    for c in cursos:
        periodo_obj = periodos_map.get(c.periodo_id) if c.periodo_id is not None else None
        resultado.append({
            "id": c.id, "nombre": c.nombre, "paralelo": c.paralelo, "periodo": c.periodo,
            "periodo_id": c.periodo_id,
            "periodo_activo": bool(periodo_obj.activo) if periodo_obj is not None else None,
            "codigo_inscripcion": c.codigo_inscripcion, "activo": bool(c.activo),
            "docente_id": c.docente_id, "docente": docentes.get(c.docente_id),
            "estudiantes": conteos.get(c.id, 0),
            "creado_en": c.creado_en.isoformat() if c.creado_en else None,
        })
    return resultado


def resumen(c: Curso) -> dict:
    """Forma corta para listados de partidas: {id, nombre, paralelo}."""
    return {"id": c.id, "nombre": c.nombre, "paralelo": c.paralelo}
