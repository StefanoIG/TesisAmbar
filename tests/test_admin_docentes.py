"""Run with python tests/test_admin_docentes.py; never uses the application database."""
import os
import sys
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


class AdminDocentesTests(unittest.TestCase):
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
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        main.app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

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

    def _login(self, username, password):
        response = self.client.post("/auth/login", json={"username": username, "password": password})
        self.assertEqual(response.status_code, 200)
        return response.json()["token"]

    def _auth_headers(self, token):
        return {"Authorization": f"Bearer {token}"}

    def test_admin_puede_crear_docente(self):
        self._create_user("admin1", "secreta123", role="admin")
        token = self._login("admin1", "secreta123")

        response = self.client.post(
            "/admin/docentes",
            json={"username": "nuevo_profe", "password": "otraClave123", "role": "docente"},
            headers=self._auth_headers(token),
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["username"], "nuevo_profe")
        self.assertEqual(body["role"], "docente")
        self.assertTrue(body["activo"])
        self.assertNotIn("password_hash", body)
        self.assertNotIn("password_salt", body)

    def test_docente_no_puede_crear_cuentas(self):
        self._create_user("profe1", "secreta123", role="docente")
        token = self._login("profe1", "secreta123")

        response = self.client.post(
            "/admin/docentes",
            json={"username": "otro", "password": "claveclave", "role": "docente"},
            headers=self._auth_headers(token),
        )
        self.assertEqual(response.status_code, 403)

    def test_crear_con_username_duplicado_da_409(self):
        self._create_user("admin2", "secreta123", role="admin")
        token = self._login("admin2", "secreta123")
        self._create_user("yaexiste", "claveclave")

        response = self.client.post(
            "/admin/docentes",
            json={"username": "yaexiste", "password": "otraClave123", "role": "docente"},
            headers=self._auth_headers(token),
        )
        self.assertEqual(response.status_code, 409)

    def test_admin_puede_listar_sin_exponer_hash_o_salt(self):
        self._create_user("admin3", "secreta123", role="admin")
        token = self._login("admin3", "secreta123")
        self._create_user("profe3", "claveclave", role="docente")

        response = self.client.get("/admin/docentes", headers=self._auth_headers(token))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        usernames = {u["username"] for u in body}
        self.assertIn("admin3", usernames)
        self.assertIn("profe3", usernames)
        for u in body:
            self.assertNotIn("password_hash", u)
            self.assertNotIn("password_salt", u)

    def test_desactivar_cuenta_impide_login_posterior(self):
        self._create_user("admin4", "secreta123", role="admin")
        token = self._login("admin4", "secreta123")
        profe_id = self._create_user("profe4", "claveclave", role="docente")

        response = self.client.patch(
            f"/admin/docentes/{profe_id}",
            json={"activo": False},
            headers=self._auth_headers(token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["activo"])

        login = self.client.post("/auth/login", json={"username": "profe4", "password": "claveclave"})
        self.assertEqual(login.status_code, 401)

    def test_admin_no_puede_desactivarse_si_es_el_unico_admin_activo(self):
        admin_id = self._create_user("admin5", "secreta123", role="admin")
        token = self._login("admin5", "secreta123")

        response = self.client.patch(
            f"/admin/docentes/{admin_id}",
            json={"activo": False},
            headers=self._auth_headers(token),
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
