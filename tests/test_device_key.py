"""Run with python tests/test_device_key.py; never uses the application database."""
import os
from pathlib import Path
import sys
import unittest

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
from models import IntegrationToken, StudentProfile


class DeviceKeyTests(unittest.TestCase):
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
        self.addCleanup(self._limpiar)
        with self.factory() as session:
            self.service_token = auth.create_integration_token(
                session, "test-service", ttl_horas=1, creado_por="admin-seed"
            )

    def _limpiar(self):
        with self.factory() as session:
            session.query(StudentProfile).delete()
            session.query(IntegrationToken).delete()
            session.commit()

    # ---------- /estudiante/intento ----------

    def test_nuevo_student_id_devuelve_device_key_no_vacia(self):
        response = self.client.post(
            "/estudiante/intento", json={"student_id": "D01", "puntaje": 80}
        )
        self.assertEqual(response.status_code, 200)
        device_key = response.json()["device_key"]
        self.assertTrue(device_key)

    def test_mismo_dispositivo_reusando_device_key_sigue_funcionando(self):
        primera = self.client.post(
            "/estudiante/intento", json={"student_id": "D02", "puntaje": 80}
        )
        device_key = primera.json()["device_key"]
        segunda = self.client.post(
            "/estudiante/intento",
            json={"student_id": "D02", "puntaje": 90, "device_key": device_key},
        )
        self.assertEqual(segunda.status_code, 200)
        self.assertEqual(segunda.json()["device_key"], device_key)

    def test_sin_device_key_o_con_una_inventada_devuelve_403(self):
        self.client.post("/estudiante/intento", json={"student_id": "D03", "puntaje": 80})
        for payload in (
            {"student_id": "D03", "puntaje": 90},
            {"student_id": "D03", "puntaje": 90, "device_key": "inventada-no-real"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post("/estudiante/intento", json=payload)
                self.assertEqual(response.status_code, 403)

    def test_student_preexistente_sin_hash_se_reclama_en_la_primera_request(self):
        with self.factory() as session:
            session.add(StudentProfile(student_id="D04", nombre="Preexistente"))
            session.commit()

        response = self.client.post(
            "/estudiante/intento", json={"student_id": "D04", "puntaje": 80}
        )
        self.assertEqual(response.status_code, 200)
        device_key = response.json()["device_key"]
        self.assertTrue(device_key)

        # Ahora que está reclamado, otro dispositivo sin la key queda afuera.
        bloqueada = self.client.post(
            "/estudiante/intento", json={"student_id": "D04", "puntaje": 90}
        )
        self.assertEqual(bloqueada.status_code, 403)

    def test_webhook_sigue_funcionando_contra_student_id_ya_reclamado(self):
        """Crítico: el bypass para webhooks no se rompe con esta protección nueva."""
        self.client.post("/estudiante/intento", json={"student_id": "D05", "puntaje": 80})
        # D05 ya está reclamado por "otro dispositivo"; el webhook debe poder seguir
        # escribiendo en ese student_id sin la device key, porque usa otro mecanismo (token).
        response = self.client.post(
            "/integraciones/kahoot/webhook",
            json={"student_id": "D05", "score": 70},
            headers={"X-Role-Token": self.service_token},
        )
        self.assertEqual(response.status_code, 200)

    def test_query_param_enforce_device_key_false_no_tiene_efecto(self):
        self.client.post("/estudiante/intento", json={"student_id": "D06", "puntaje": 80})
        response = self.client.post(
            "/estudiante/intento?enforce_device_key=false",
            json={"student_id": "D06", "puntaje": 90},
        )
        self.assertEqual(response.status_code, 403)

    # ---------- /chatbot/mensaje ----------

    def test_chatbot_nuevo_student_id_devuelve_device_key(self):
        response = self.client.post(
            "/chatbot/mensaje", json={"student_id": "D07", "mensaje": "hola"}
        )
        self.assertEqual(response.status_code, 200)
        device_key = response.json()["device_key"]
        self.assertTrue(device_key)

    def test_chatbot_mismo_dispositivo_sigue_funcionando(self):
        primera = self.client.post(
            "/chatbot/mensaje", json={"student_id": "D08", "mensaje": "hola"}
        )
        device_key = primera.json()["device_key"]
        segunda = self.client.post(
            "/chatbot/mensaje",
            json={"student_id": "D08", "mensaje": "hola de nuevo", "device_key": device_key},
        )
        self.assertEqual(segunda.status_code, 200)

    def test_chatbot_sin_device_key_o_inventada_devuelve_403(self):
        self.client.post("/chatbot/mensaje", json={"student_id": "D09", "mensaje": "hola"})
        for payload in (
            {"student_id": "D09", "mensaje": "otro"},
            {"student_id": "D09", "mensaje": "otro", "device_key": "inventada-no-real"},
        ):
            with self.subTest(payload=payload):
                response = self.client.post("/chatbot/mensaje", json=payload)
                self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
