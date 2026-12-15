"""Run with python tests/test_auth_login.py; never uses the application database."""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"
os.environ["CORS_ORIGINS"] = "http://localhost:5500"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
import main
from database import Base, get_db
from models import AccountUser, UserSession


class LoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(cls.engine)
        cls.factory = sessionmaker(bind=cls.engine)

        def test_db():
            with cls.factory() as session:
                yield session

        main.app.dependency_overrides[get_db] = test_db
        # No context manager: do not run the application's database startup hook.
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        main.app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def _create_user(self, username, password, role="docente", activo=True):
        password_hash, password_salt = auth.create_password(password)
        with self.factory() as session:
            user = AccountUser(
                username=username,
                password_hash=password_hash,
                password_salt=password_salt,
                role=role,
                activo=activo,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            return user.id

    def setUp(self):
        main.reset_rate_limiter()
        rl = patch.dict(os.environ, {"RATE_LIMIT_ENABLED": "0"})
        rl.start()
        self.addCleanup(rl.stop)
        self.addCleanup(main.reset_rate_limiter)

    def tearDown(self):
        with self.factory() as session:
            session.query(UserSession).delete()
            session.query(AccountUser).delete()
            session.commit()

    def test_login_exitoso_devuelve_token_y_rol(self):
        self._create_user("profe1", "secreta123", role="docente")
        response = self.client.post("/auth/login", json={"username": "profe1", "password": "secreta123"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["token"])
        self.assertEqual(body["role"], "docente")
        self.assertEqual(body["username"], "profe1")

    def test_login_password_incorrecta_devuelve_401(self):
        self._create_user("profe2", "secreta123", role="docente")
        response = self.client.post("/auth/login", json={"username": "profe2", "password": "incorrecta"})
        self.assertEqual(response.status_code, 401)

    def test_usuario_inactivo_no_puede_loguearse(self):
        self._create_user("profe3", "secreta123", role="docente", activo=False)
        response = self.client.post("/auth/login", json={"username": "profe3", "password": "secreta123"})
        self.assertEqual(response.status_code, 401)

    def test_token_de_sesion_expirado_no_pasa_validacion(self):
        user_id = self._create_user("profe4", "secreta123", role="docente")
        with self.factory() as session:
            user = session.query(AccountUser).filter(AccountUser.id == user_id).first()
            token = auth.create_session(session, user)
            # Forzar expiración
            session.query(UserSession).update({UserSession.expira_en: datetime.utcnow() - timedelta(hours=1)})
            session.commit()

        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 401)

    def test_docente_resumen_curso_requiere_sesion_valida(self):
        response = self.client.get("/docente/resumen-curso")
        self.assertEqual(response.status_code, 401)

        self._create_user("profe5", "secreta123", role="docente")
        login = self.client.post("/auth/login", json={"username": "profe5", "password": "secreta123"})
        token = login.json()["token"]
        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 200)

        self._create_user("admin5", "secreta123", role="admin")
        login_admin = self.client.post("/auth/login", json={"username": "admin5", "password": "secreta123"})
        token_admin = login_admin.json()["token"]
        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token_admin}"}
        )
        self.assertEqual(response.status_code, 200)

    def test_logout_invalida_la_sesion(self):
        self._create_user("profe6", "secreta123", role="docente")
        login = self.client.post("/auth/login", json={"username": "profe6", "password": "secreta123"})
        token = login.json()["token"]

        logout = self.client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(logout.status_code, 200)

        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 401)

    def test_verificar_password_valida_devuelve_ok_sin_crear_sesion_extra(self):
        self._create_user("profe_verif", "secreta123", role="docente")
        login = self.client.post("/auth/login", json={"username": "profe_verif", "password": "secreta123"})
        self.assertEqual(login.status_code, 200)
        token = login.json()["token"]

        with self.factory() as session:
            sesiones_antes = session.query(UserSession).count()

        response = self.client.post(
            "/auth/verificar-password",
            json={"password": "secreta123"},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True})

        with self.factory() as session:
            sesiones_despues = session.query(UserSession).count()
        self.assertEqual(sesiones_despues, sesiones_antes)

    def test_verificar_password_incorrecta_devuelve_400_en_espanol(self):
        self._create_user("profe_verif_bad", "secreta123", role="docente")
        login = self.client.post("/auth/login", json={"username": "profe_verif_bad", "password": "secreta123"})
        token = login.json()["token"]

        response = self.client.post(
            "/auth/verificar-password",
            json={"password": "otra_password"},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "La contraseña no es correcta.")

    def test_verificar_password_requiere_sesion_valida(self):
        sin_token = self.client.post("/auth/verificar-password", json={"password": "secreta123"})
        self.assertEqual(sin_token.status_code, 401)

        token_invalido = self.client.post(
            "/auth/verificar-password",
            json={"password": "secreta123"},
            headers={"Authorization": "Bearer token-inexistente"},
        )
        self.assertEqual(token_invalido.status_code, 401)

    def test_verificar_password_funciona_para_docente_y_admin(self):
        for username, role in (("profe_ok", "docente"), ("admin_ok", "admin")):
            self._create_user(username, "claveSegura99", role=role)
            login = self.client.post("/auth/login", json={"username": username, "password": "claveSegura99"})
            self.assertEqual(login.status_code, 200)
            token = login.json()["token"]

            ok = self.client.post(
                "/auth/verificar-password",
                json={"password": "claveSegura99"},
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.json(), {"ok": True})


if __name__ == "__main__":
    unittest.main()
