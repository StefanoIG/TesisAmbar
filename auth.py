"""
Capa de servicio de autenticación (login real para estudiante/docente/admin).
Solo stdlib: hashlib, secrets, hmac.
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import AccountUser, IntegrationToken, StudentProfile, UserSession

logger = logging.getLogger("auth")

PBKDF2_ITERATIONS = 200_000
SESSION_TTL = timedelta(hours=12)


def hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS).hex()


def create_password(password: str) -> tuple[str, str]:
    """Devuelve (password_hash_hex, password_salt_hex) para guardar en AccountUser."""
    salt = secrets.token_bytes(16)
    return hash_password(password, salt), salt.hex()


def verify_password(password: str, password_hash_hex: str, password_salt_hex: str) -> bool:
    salt = bytes.fromhex(password_salt_hex)
    candidate = hash_password(password, salt)
    return hmac.compare_digest(candidate, password_hash_hex)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: AccountUser) -> str:
    """Crea una sesión nueva y devuelve el token en texto plano (solo una vez)."""
    token = secrets.token_urlsafe(32)
    session = UserSession(
        token_hash=_hash_token(token),
        user_id=user.id,
        expira_en=datetime.utcnow() + SESSION_TTL,
    )
    db.add(session)
    db.commit()
    return token


def validate_session(db: Session, token: str) -> Optional[AccountUser]:
    """Devuelve el AccountUser de la sesión si el token es válido y no expiró."""
    if not token:
        return None
    session = db.query(UserSession).filter(UserSession.token_hash == _hash_token(token)).first()
    if not session:
        return None
    if session.expira_en is None or session.expira_en < datetime.utcnow():
        return None
    user = db.query(AccountUser).filter(AccountUser.id == session.user_id).first()
    if not user or not user.activo:
        return None
    return user


def invalidate_session(db: Session, token: str) -> None:
    db.query(UserSession).filter(UserSession.token_hash == _hash_token(token)).delete()
    db.commit()


def revoke_user_sessions(
    db: Session, user_id: int, *, exclude_token: Optional[str] = None, commit: bool = True
) -> int:
    """Revoca todas las sesiones activas de un usuario (opcionalmente conservando la sesión actual)."""
    query = db.query(UserSession).filter(UserSession.user_id == user_id)
    if exclude_token:
        query = query.filter(UserSession.token_hash != _hash_token(exclude_token))
    eliminadas = query.delete(synchronize_session=False)
    if commit:
        db.commit()
    return eliminadas


def create_integration_token(db: Session, label: str, ttl_horas: int, creado_por: str) -> str:
    """Crea un token de servicio (webhooks de integración) y devuelve el texto plano (solo una vez)."""
    token = secrets.token_urlsafe(32)
    db.add(IntegrationToken(
        label=label,
        token_hash=_hash_token(token),
        expira_en=datetime.utcnow() + timedelta(hours=ttl_horas),
        creado_por=creado_por,
    ))
    db.commit()
    return token


def validate_integration_token(db: Session, token: str) -> Optional[IntegrationToken]:
    """Devuelve el IntegrationToken si es válido, no está revocado y no expiró."""
    if not token:
        return None
    registro = db.query(IntegrationToken).filter(IntegrationToken.token_hash == _hash_token(token)).first()
    if not registro or registro.revocado or registro.expira_en < datetime.utcnow():
        return None
    return registro


def revoke_integration_token(db: Session, token_id: int) -> bool:
    """Marca un token como revocado. Devuelve False si el id no existe."""
    registro = db.query(IntegrationToken).filter(IntegrationToken.id == token_id).first()
    if not registro:
        return False
    registro.revocado = True
    db.commit()
    return True


def cambiar_password(
    db: Session,
    user: AccountUser,
    password_actual: str,
    password_nueva: str,
    current_token: Optional[str] = None,
) -> Optional[str]:
    """Cambia la contraseña, apaga `debe_cambiar_password` y revoca otras sesiones activas.
    Devuelve un mensaje de error (en español) si no se pudo; None si se cambió."""
    if not verify_password(password_actual, user.password_hash, user.password_salt):
        return "La contraseña actual no es correcta"
    if len(password_nueva) < 6:
        return "La contraseña nueva debe tener al menos 6 caracteres"
    if len(password_nueva) > 128:
        return "La contraseña nueva es demasiado larga (máximo 128 caracteres)"
    if password_nueva == password_actual:
        return "La contraseña nueva debe ser distinta de la actual"
    user.password_hash, user.password_salt = create_password(password_nueva)
    user.debe_cambiar_password = False
    revoke_user_sessions(db, user.id, exclude_token=current_token, commit=False)
    db.commit()
    return None


def login(db: Session, username: str, password: str) -> Optional[AccountUser]:
    """Valida credenciales; no revela si el usuario existe."""
    user = db.query(AccountUser).filter(AccountUser.username == username).first()
    if user is None:
        # Los usuarios de estudiante se guardan en minúscula y se escriben sin distinguir mayúsculas.
        user = db.query(AccountUser).filter(
            func.lower(AccountUser.username) == username.lower(), AccountUser.role == "estudiante"
        ).first()
    if not user or not user.activo:
        return None
    if not verify_password(password, user.password_hash, user.password_salt):
        return None
    return user


def seed_admin_if_needed(db: Session) -> None:
    """Crea un admin inicial si no hay ninguna cuenta todavía."""
    if db.query(AccountUser).first() is not None:
        return

    username = os.getenv("ADMIN_SEED_USERNAME", "admin")
    password = os.getenv("ADMIN_SEED_PASSWORD", "changeme123")
    if username == "admin" and password == "changeme123":
        logger.warning(
            "Usando credenciales por defecto para el admin semilla (admin/changeme123). "
            "Define ADMIN_SEED_USERNAME y ADMIN_SEED_PASSWORD en producción."
        )

    password_hash, password_salt = create_password(password)
    db.add(AccountUser(
        username=username,
        password_hash=password_hash,
        password_salt=password_salt,
        role="admin",
        activo=True,
    ))
    try:
        db.commit()
    except IntegrityError:
        # Otro worker ganó la carrera y ya creó el admin semilla; no es un error real.
        db.rollback()


# ============ CUENTAS DE ESTUDIANTE ============

PREFIJO_STUDENT_ID = "est-"
USUARIO_PATRON = re.compile(r"^[a-z0-9._-]{3,30}$")


def student_id_de_usuario(usuario: str) -> str:
    """student_id determinista de la cuenta de un estudiante (único porque `usuario` lo es)."""
    return f"{PREFIJO_STUDENT_ID}{usuario}"


def usuario_de_student_id(student_id: str) -> Optional[str]:
    """Inverso de `student_id_de_usuario`; None si el id no viene de una cuenta de estudiante."""
    if student_id and student_id.startswith(PREFIJO_STUDENT_ID):
        return student_id[len(PREFIJO_STUDENT_ID):]
    return None


def validar_registro(nombre: str, usuario: str, password: str) -> Optional[str]:
    """Mensaje de error (en español) si los datos de registro no son válidos; None si lo son."""
    if not nombre.strip():
        return "El nombre es obligatorio"
    if len(nombre.strip()) > 60:
        return "El nombre es demasiado largo (máximo 60 caracteres)"
    if not USUARIO_PATRON.match(usuario):
        return "El usuario debe tener entre 3 y 30 caracteres: letras, números, punto, guion o guion bajo"
    if len(password) < 6:
        return "La contraseña debe tener al menos 6 caracteres"
    if len(password) > 128:
        return "La contraseña es demasiado larga (máximo 128 caracteres)"
    return None


def registrar_estudiante(db: Session, nombre: str, usuario: str, password: str) -> Optional[AccountUser]:
    """Crea la cuenta (rol estudiante) y su StudentProfile enlazado en una sola transacción.
    `usuario` ya viene normalizado en minúscula. Devuelve None si el usuario no está disponible."""
    student_id = student_id_de_usuario(usuario)
    existe = db.query(AccountUser).filter(func.lower(AccountUser.username) == usuario).first()
    if existe or db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first():
        return None
    password_hash, password_salt = create_password(password)
    user = AccountUser(
        username=usuario, password_hash=password_hash, password_salt=password_salt,
        role="estudiante", activo=True,
    )
    db.add(user)
    db.add(StudentProfile(student_id=student_id, nombre=nombre.strip()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # carrera: otro registro ganó el mismo usuario
        return None
    db.refresh(user)
    return user
