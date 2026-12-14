"""Base común para tests de API: app real + SQLite en memoria (nunca students.db), sin LLM."""
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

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
from models import AccountUser


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.factory = sessionmaker(bind=cls.engine)

        def test_db():
            with cls.factory() as session:
                yield session

        main.app.dependency_overrides[get_db] = test_db
        cls.client = TestClient(main.app)  # sin `with`: no corre el startup real (no toca students.db)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        main.app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self):
        # Evitar falsos 429 entre tests (en especial bajo unittest, sin PYTEST_CURRENT_TEST).
        main.reset_rate_limiter()
        rl_patcher = mock.patch.dict(os.environ, {"RATE_LIMIT_ENABLED": "0"})
        rl_patcher.start()
        self.addCleanup(rl_patcher.stop)
        self.addCleanup(main.reset_rate_limiter)
        # Sin red ni LLM: el feedback sale de las reglas base.
        ai = mock.Mock()
        ai.generar_feedback.side_effect = lambda **kw: {
            "mensaje": kw["mensaje_base"], "recomendacion": kw["recomendacion_base"], "fuente": "reglas",
        }
        ai.generar_respuesta_chat.return_value = {"respuesta": "Hola, estudiante", "fuente": "reglas"}
        patcher = mock.patch.object(main, "get_ai_engine", return_value=ai)
        patcher.start()
        self.addCleanup(patcher.stop)
        # PBKDF2 con pocas iteraciones: la carga masiva crea decenas de cuentas y la suite debe ser rápida.
        rapido = mock.patch.object(auth, "PBKDF2_ITERATIONS", 1000)
        rapido.start()
        self.addCleanup(rapido.stop)
        self.addCleanup(self._limpiar)

    def _limpiar(self):
        with self.factory() as session:
            for tabla in reversed(Base.metadata.sorted_tables):
                session.execute(tabla.delete())
            session.commit()

    # ---------- helpers ----------

    def h(self, token):
        return {"Authorization": f"Bearer {token}"}

    def crear_cuenta(self, username, role="docente", password="claveclave"):
        password_hash, password_salt = auth.create_password(password)
        with self.factory() as session:
            session.add(AccountUser(
                username=username, password_hash=password_hash, password_salt=password_salt,
                role=role, activo=True,
            ))
            session.commit()
        r = self.client.post("/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200)
        return r.json()["token"]

    def registrar(self, usuario, nombre="Ana Pérez", password="secreto1"):
        r = self.client.post("/auth/registro", json={"nombre": nombre, "usuario": usuario, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def cuestionario_payload(self, titulo="Mi cuestionario", n=2, **extra):
        return {
            "titulo": titulo, "descripcion": "desc", "materia": "Matemáticas",
            "preguntas": [
                {"enunciado": f"Pregunta {i + 1}", "opciones": ["a", "b", "c"], "correcta_index": i % 3, "tema": f"Tema {i + 1}"}
                for i in range(n)
            ],
            **extra,
        }

    def crear_curso(self, token, nombre="Matemáticas 1", expected=201, **extra):
        r = self.client.post("/docente/cursos", headers=self.h(token), json={"nombre": nombre, **extra})
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def xlsx_estudiantes(self, filas, encabezados=("cedula", "nombres", "apellidos", "correo", "usuario")):
        import openpyxl

        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.title = "Estudiantes"
        hoja.append(list(encabezados))
        for fila in filas:
            hoja.append(fila)
        buffer = io.BytesIO()
        libro.save(buffer)
        return buffer.getvalue()

    def subir_estudiantes(self, token, curso_id, contenido, nombre="estudiantes.xlsx", expected=200):
        r = self.client.post(
            f"/docente/cursos/{curso_id}/estudiantes/carga", headers=self.h(token),
            files={"archivo": (nombre, contenido, "application/octet-stream")},
        )
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()
