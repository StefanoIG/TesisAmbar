"""Run with python tests/test_carga_excel.py; never uses the application database."""
import io
import os
import sys
from datetime import datetime
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"
os.environ["CORS_ORIGINS"] = "http://localhost:5500"

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
import main
from database import Base, get_db
from models import AccountUser, AttemptHistory, UserSession


def _xlsx_bytes(filas):
    wb = openpyxl.Workbook()
    hoja = wb.active
    hoja.append(["student_id", "nombre", "materia", "tema", "puntaje", "tiempo_respuesta", "errores"])
    for fila in filas:
        hoja.append(fila)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _xlsx_bytes_con_fecha(filas):
    wb = openpyxl.Workbook()
    hoja = wb.active
    hoja.append(["student_id", "nombre", "materia", "tema", "puntaje", "tiempo_respuesta", "errores", "fecha"])
    for fila in filas:
        hoja.append(fila)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _csv_bytes(filas):
    lineas = ["student_id,nombre,materia,tema,puntaje,tiempo_respuesta,errores"]
    for fila in filas:
        lineas.append(",".join(str(v) for v in fila))
    return ("\n".join(lineas)).encode("utf-8")


FILAS_VALIDAS = [
    ["A01", "Juan Pérez", "Matemáticas", "Ecuaciones", 85, 42.5, ""],
    ["A02", "Ana Gómez", "Matemáticas", "Ecuaciones", 63, 58.0, "Signos"],
    ["A03", "Luis Torres", "Historia", "Revolución Francesa", 91, 30.2, ""],
]


class CargaExcelTests(unittest.TestCase):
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
        self.addCleanup(self._limpiar_cuentas)
        password_hash, password_salt = auth.create_password("clave-test")
        with self.factory() as session:
            session.add(AccountUser(
                username="admin-carga", password_hash=password_hash,
                password_salt=password_salt, role="admin", activo=True,
            ))
            session.commit()
        login = self.client.post(
            "/auth/login", json={"username": "admin-carga", "password": "clave-test"}
        )
        self.token = login.json()["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def _limpiar_cuentas(self):
        with self.factory() as session:
            session.query(UserSession).delete()
            session.query(AccountUser).delete()
            session.query(AttemptHistory).delete()
            session.commit()

    def _subir(self, filename, contenido, content_type, headers=None):
        return self.client.post(
            "/docente/carga-masiva",
            files={"archivo": (filename, contenido, content_type)},
            headers=self.headers if headers is None else headers,
        )

    def test_xlsx_valido_procesa_las_tres_filas(self):
        response = self._subir(
            "resultados.xlsx",
            _xlsx_bytes(FILAS_VALIDAS),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_filas"], 3)
        self.assertEqual(data["exitosas"], 3)
        self.assertEqual(data["fallidas"], 0)
        self.assertEqual(data["errores"], [])

    def test_csv_valido_procesa_las_filas(self):
        response = self._subir("resultados.csv", _csv_bytes(FILAS_VALIDAS), "text/csv")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_filas"], 3)
        self.assertEqual(data["exitosas"], 3)
        self.assertEqual(data["fallidas"], 0)

    def test_fila_con_puntaje_invalido_no_aborta_el_resto(self):
        filas = [
            ["A01", "Juan Pérez", "Matemáticas", "Ecuaciones", 85, 42.5, ""],
            ["A02", "Ana Gómez", "Matemáticas", "Ecuaciones", 150, 58.0, ""],  # fuera de rango
            ["A03", "Luis Torres", "Historia", "Revolución Francesa", 91, 30.2, ""],
        ]
        response = self._subir(
            "resultados.xlsx",
            _xlsx_bytes(filas),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_filas"], 3)
        self.assertEqual(data["exitosas"], 2)
        self.assertEqual(data["fallidas"], 1)
        self.assertEqual(data["errores"][0]["fila"], 2)

    def test_subir_el_mismo_archivo_dos_veces_no_duplica(self):
        contenido = _xlsx_bytes(FILAS_VALIDAS)
        primera = self._subir(
            "resultados.xlsx", contenido,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        segunda = self._subir(
            "resultados.xlsx", contenido,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(primera.json()["exitosas"], 3)
        self.assertEqual(segunda.json()["exitosas"], 3)
        with self.factory() as session:
            total = session.query(AttemptHistory).filter(
                AttemptHistory.student_id.in_(["A01", "A02", "A03"])
            ).count()
        self.assertEqual(total, 3)

    def test_fila_con_fecha_usa_esa_fecha_no_ahora(self):
        filas = [["A01", "Juan Pérez", "Matemáticas", "Ecuaciones", 85, 42.5, "", "2020-01-15"]]
        wb_contenido = _xlsx_bytes_con_fecha(filas)
        response = self._subir(
            "resultados.xlsx", wb_contenido,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["exitosas"], 1)

        with self.factory() as session:
            intento = session.query(AttemptHistory).filter(
                AttemptHistory.student_id == "A01"
            ).first()
        self.assertEqual(intento.fecha.date(), datetime(2020, 1, 15).date())

    def test_sin_sesion_devuelve_401(self):
        response = self._subir(
            "resultados.xlsx",
            _xlsx_bytes(FILAS_VALIDAS),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={},
        )
        self.assertIn(response.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
