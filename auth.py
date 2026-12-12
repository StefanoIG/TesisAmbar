"""
Capa de servicio de autenticación (login real para docente/admin).
Solo stdlib: hashlib, secrets, hmac.
"""
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import AccountUser, UserSession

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


def login(db: Session, username: str, password: str) -> Optional[AccountUser]:
    """Valida credenciales; no revela si el usuario existe."""
    user = db.query(AccountUser).filter(AccountUser.username == username).first()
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
            "Definí ADMIN_SEED_USERNAME y ADMIN_SEED_PASSWORD en producción."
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
