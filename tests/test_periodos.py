"""Períodos académicos: semilla inicial, migración segura, CRUD admin, RBAC e integración con cursos."""
from datetime import datetime
import unittest

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from base_api import ApiTestCase
from database import Base
from models import Curso, PeriodoAcademico
import periodos as periodos_svc


class PeriodoSeedYMigracionTests(ApiTestCase):
    def test_seed_periodo_inicial_crea_vigente_es_idempotente_y_vincula_cursos_legados(self):
        ahora = datetime.utcnow()
        esperado = f"{ahora.year}-{1 if ahora.month <= 6 else 2}"
        docente = self.crear_cuenta("profe_seed")
        c_match = self.crear_curso(docente, nombre="Mate", periodo=esperado.upper())
        c_otro = self.crear_curso(docente, nombre="Historia", periodo="2020-1")
        self.assertIsNone(c_match["periodo_id"])

        with self.factory() as db:
            periodos_svc.seed_periodo_inicial(db)
            periodos_svc.seed_periodo_inicial(db)  # idempotente: no duplica

            todos = db.query(PeriodoAcademico).all()
            self.assertEqual(len(todos), 1)
            p = todos[0]
            self.assertEqual(p.nombre, esperado)
            self.assertTrue(p.es_vigente)
            self.assertTrue(p.activo)

            curso_vinculado = db.query(Curso).filter(Curso.id == c_match["id"]).first()
            curso_no_vinculado = db.query(Curso).filter(Curso.id == c_otro["id"]).first()
            self.assertEqual(curso_vinculado.periodo_id, p.id)
            self.assertEqual(curso_vinculado.periodo, esperado)
            self.assertIsNone(curso_no_vinculado.periodo_id)
            self.assertEqual(curso_no_vinculado.periodo, "2020-1")

    def test_migracion_agrega_periodo_id_a_cursos_existente_sin_perder_datos(self):
        engine = create_engine("sqlite://")
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "CREATE TABLE cursos ("
                        "id INTEGER PRIMARY KEY, "
                        "nombre VARCHAR NOT NULL, "
                        "paralelo VARCHAR, "
                        "periodo VARCHAR, "
                        "codigo_inscripcion VARCHAR(6) NOT NULL UNIQUE, "
                        "docente_id INTEGER, "
                        "activo BOOLEAN DEFAULT 1, "
                        "creado_en DATETIME)"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO cursos (id, nombre, paralelo, periodo, codigo_inscripcion, activo) "
                        "VALUES (1, 'Física', 'A', '2025-2', 'ABC234', 1)"
                    )
                )

            Base.metadata.create_all(engine)
            Base.metadata.create_all(engine)  # segunda corrida idempotente

            columnas = {c["name"] for c in inspect(engine).get_columns("cursos")}
            self.assertIn("periodo_id", columnas)
            self.assertIn("periodos_academicos", inspect(engine).get_table_names())

            SessionTmp = sessionmaker(bind=engine)
            with SessionTmp() as db:
                curso = db.query(Curso).filter(Curso.id == 1).first()
                self.assertIsNotNone(curso)
                self.assertEqual((curso.nombre, curso.periodo, curso.periodo_id), ("Física", "2025-2", None))
        finally:
            engine.dispose()


class PeriodosAdminCrudTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.crear_cuenta("admin_per", role="admin")
        self.docente = self.crear_cuenta("docente_per", role="docente")

    def crear_periodo(self, nombre="2026-1", expected=201, **extra):
        r = self.client.post(
            "/admin/periodos",
            headers=self.h(self.admin),
            json={"nombre": nombre, **extra},
        )
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def test_crear_duplicado_case_insensitive_y_validaciones_400(self):
        p1 = self.crear_periodo(
            "  Período 2026-I  ",
            fecha_inicio="2026-01-15",
            fecha_fin="2026-06-30",
        )
        self.assertEqual(p1["nombre"], "Período 2026-I")
        self.assertEqual((p1["fecha_inicio"], p1["fecha_fin"]), ("2026-01-15", "2026-06-30"))
        # Primer período activo queda vigente automáticamente
        self.assertTrue(p1["es_vigente"])
        self.assertTrue(p1["activo"])
        self.assertEqual(p1["cursos"], 0)

        # Duplicado sin distinguir mayúsculas/minúsculas -> 409
        for dup in ("período 2026-i", "PERÍODO 2026-I", "  período 2026-i "):
            with self.subTest(dup=dup):
                r = self.crear_periodo(dup, expected=409)
                self.assertIn("existe", r["detail"].lower())

        # Validaciones -> 400
        casos_invalidos = [
            {"nombre": ""},
            {"nombre": "   "},
            {"nombre": "x" * 41},
            {"nombre": "2026-2", "fecha_inicio": "2026-99-01"},
            {"nombre": "2026-2", "fecha_inicio": "15/01/2026"},
            {"nombre": "2026-2", "fecha_fin": "2026-02-30"},
            {"nombre": "2026-2", "fecha_inicio": "2026-06-30", "fecha_fin": "2026-01-01"},
        ]
        for body in casos_invalidos:
            with self.subTest(body=body):
                r = self.client.post("/admin/periodos", headers=self.h(self.admin), json=body)
                self.assertEqual(r.status_code, 400, r.text)
                self.assertIsInstance(r.json()["detail"], str)

    def test_actualizar_sincroniza_nombre_en_cursos_y_rechaza_combinaciones_invalidas(self):
        p1 = self.crear_periodo("2026-1", fecha_inicio="2026-01-10", fecha_fin="2026-05-30")
        p2 = self.crear_periodo("2026-2")
        self.assertFalse(p2["es_vigente"])

        c1 = self.crear_curso(self.docente, nombre="Cálculo", periodo_id=p1["id"])
        c2 = self.crear_curso(self.docente, nombre="Álgebra", periodo_id=p1["id"])
        self.assertEqual(c1["periodo"], "2026-1")

        # Renombrar p1 sincroniza Curso.periodo en todos los cursos vinculados
        r = self.client.put(
            f"/admin/periodos/{p1['id']}",
            headers=self.h(self.admin),
            json={"nombre": "2026-I", "fecha_fin": "2026-06-15"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["nombre"], "2026-I")
        self.assertEqual(r.json()["cursos"], 2)

        for cid in (c1["id"], c2["id"]):
            curso = self.client.get(f"/docente/cursos/{cid}", headers=self.h(self.docente)).json()
            self.assertEqual(curso["periodo"], "2026-I")
            self.assertEqual(curso["periodo_id"], p1["id"])

        # Renombrar a un nombre existente (case-insensitive) -> 409
        r_dup = self.client.put(
            f"/admin/periodos/{p2['id']}",
            headers=self.h(self.admin),
            json={"nombre": "2026-i"},
        )
        self.assertEqual(r_dup.status_code, 409)

        # Orden de fechas inválido al actualizar -> 400
        r_fecha = self.client.put(
            f"/admin/periodos/{p1['id']}",
            headers=self.h(self.admin),
            json={"fecha_fin": "2025-12-31"},
        )
        self.assertEqual(r_fecha.status_code, 400)

        # No puede ser es_vigente=True y activo=False simultáneamente -> 400
        r_contra = self.client.put(
            f"/admin/periodos/{p2['id']}",
            headers=self.h(self.admin),
            json={"es_vigente": True, "activo": False},
        )
        self.assertEqual(r_contra.status_code, 400)

        # Período inexistente -> 404
        self.assertEqual(
            self.client.put("/admin/periodos/99999", headers=self.h(self.admin), json={"nombre": "X"}).status_code,
            404,
        )

    def test_marcar_vigente_cerrar_y_reabrir(self):
        p1 = self.crear_periodo("2026-1")
        p2 = self.crear_periodo("2026-2")
        self.assertTrue(p1["es_vigente"])
        self.assertFalse(p2["es_vigente"])

        # Marcar p2 como vigente apaga p1
        r = self.client.post(f"/admin/periodos/{p2['id']}/vigente", headers=self.h(self.admin))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["es_vigente"])
        self.assertTrue(r.json()["activo"])

        data = self.client.get("/admin/periodos", headers=self.h(self.admin)).json()
        self.assertEqual(data["vigente_id"], p2["id"])
        por_id = {p["id"]: p for p in data["periodos"]}
        self.assertFalse(por_id[p1["id"]]["es_vigente"])
        self.assertTrue(por_id[p2["id"]]["es_vigente"])
        # El vigente va primero en el orden
        self.assertEqual(data["periodos"][0]["id"], p2["id"])

        # Cerrar p2 limpia es_vigente y activo
        r_cerrar = self.client.post(f"/admin/periodos/{p2['id']}/cerrar", headers=self.h(self.admin))
        self.assertEqual(r_cerrar.status_code, 200, r_cerrar.text)
        self.assertFalse(r_cerrar.json()["activo"])
        self.assertFalse(r_cerrar.json()["es_vigente"])

        data_tras_cierre = self.client.get("/admin/periodos", headers=self.h(self.admin)).json()
        self.assertIsNone(data_tras_cierre["vigente_id"])

        # En PUT no se puede activar es_vigente sobre un período cerrado sin reabrirlo
        r_err = self.client.put(
            f"/admin/periodos/{p2['id']}",
            headers=self.h(self.admin),
            json={"es_vigente": True},
        )
        self.assertEqual(r_err.status_code, 400)

        # Reabrir p2 lo deja activo (sin restaurar es_vigente automáticamente)
        r_reabrir = self.client.post(f"/admin/periodos/{p2['id']}/reabrir", headers=self.h(self.admin))
        self.assertEqual(r_reabrir.status_code, 200, r_reabrir.text)
        self.assertTrue(r_reabrir.json()["activo"])
        self.assertFalse(r_reabrir.json()["es_vigente"])

        # Marcar vigente sobre un período cerrado también lo reactiva
        self.client.post(f"/admin/periodos/{p1['id']}/cerrar", headers=self.h(self.admin))
        r_vig_cerrado = self.client.post(f"/admin/periodos/{p1['id']}/vigente", headers=self.h(self.admin))
        self.assertEqual(r_vig_cerrado.status_code, 200)
        self.assertTrue(r_vig_cerrado.json()["activo"])
        self.assertTrue(r_vig_cerrado.json()["es_vigente"])


class PeriodosRbacTests(ApiTestCase):
    def test_permisos_de_docente_estudiante_y_anonimo(self):
        admin = self.crear_cuenta("admin_rbac", role="admin")
        docente = self.crear_cuenta("profe_rbac", role="docente")
        est = self.registrar("ana_rbac")

        p_activo = self.client.post(
            "/admin/periodos", headers=self.h(admin), json={"nombre": "2026-1"}
        ).json()
        p_cerrado = self.client.post(
            "/admin/periodos", headers=self.h(admin), json={"nombre": "2025-2"}
        ).json()
        self.client.post(f"/admin/periodos/{p_cerrado['id']}/cerrar", headers=self.h(admin))

        # Docente puede consultar GET /periodos: activos por defecto, todos con incluir_cerrados=true
        r_activos = self.client.get("/periodos", headers=self.h(docente))
        self.assertEqual(r_activos.status_code, 200)
        self.assertEqual([p["id"] for p in r_activos.json()["periodos"]], [p_activo["id"]])
        self.assertEqual(r_activos.json()["vigente_id"], p_activo["id"])

        r_todos = self.client.get("/periodos?incluir_cerrados=true", headers=self.h(docente))
        self.assertEqual(r_todos.status_code, 200)
        self.assertEqual([p["id"] for p in r_todos.json()["periodos"]], [p_activo["id"], p_cerrado["id"]])

        # Docente NO puede usar /admin/periodos*
        for metodo, ruta, kw in (
            ("get", "/admin/periodos", {}),
            ("post", "/admin/periodos", {"json": {"nombre": "2027-1"}}),
            ("put", f"/admin/periodos/{p_activo['id']}", {"json": {"nombre": "Cambio"}}),
            ("post", f"/admin/periodos/{p_activo['id']}/vigente", {}),
            ("post", f"/admin/periodos/{p_activo['id']}/cerrar", {}),
            ("post", f"/admin/periodos/{p_cerrado['id']}/reabrir", {}),
        ):
            with self.subTest(rol="docente", metodo=metodo, ruta=ruta):
                self.assertEqual(getattr(self.client, metodo)(ruta, headers=self.h(docente), **kw).status_code, 403)

        # Estudiante recibe 403 en /periodos y /admin/periodos*
        for metodo, ruta, kw in (
            ("get", "/periodos", {}),
            ("get", "/admin/periodos", {}),
            ("post", "/admin/periodos", {"json": {"nombre": "2027-1"}}),
        ):
            with self.subTest(rol="estudiante", metodo=metodo, ruta=ruta):
                self.assertEqual(getattr(self.client, metodo)(ruta, headers=self.h(est["token"]), **kw).status_code, 403)

        # Anónimo recibe 401
        self.assertEqual(self.client.get("/periodos").status_code, 401)
        self.assertEqual(self.client.get("/admin/periodos").status_code, 401)


class PeriodosCursosIntegracionTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.crear_cuenta("admin_int", role="admin")
        self.docente = self.crear_cuenta("profe_int", role="docente")

    def test_crear_editar_y_filtrar_cursos_por_periodo(self):
        p1 = self.client.post("/admin/periodos", headers=self.h(self.admin), json={"nombre": "2026-1"}).json()
        p2 = self.client.post("/admin/periodos", headers=self.h(self.admin), json={"nombre": "2026-2"}).json()
        p_cerrado = self.client.post("/admin/periodos", headers=self.h(self.admin), json={"nombre": "2025-1"}).json()
        self.client.post(f"/admin/periodos/{p_cerrado['id']}/cerrar", headers=self.h(self.admin))

        # Crear curso con periodo_id sincroniza `periodo` y reporta `periodo_activo: True`
        c1 = self.crear_curso(self.docente, nombre="Mate 1", periodo_id=p1["id"])
        self.assertEqual(c1["periodo_id"], p1["id"])
        self.assertEqual(c1["periodo"], "2026-1")
        self.assertTrue(c1["periodo_activo"])

        # Curso con período legado (solo texto, sin entidad) conserva periodo_activo=None
        c_legacy = self.crear_curso(self.docente, nombre="Taller", periodo="Verano-2024")
        self.assertIsNone(c_legacy["periodo_id"])
        self.assertEqual(c_legacy["periodo"], "Verano-2024")
        self.assertIsNone(c_legacy["periodo_activo"])

        c2 = self.crear_curso(self.docente, nombre="Física 2", periodo_id=p2["id"])

        # Crear en período inexistente -> 404
        self.crear_curso(self.docente, nombre="Malo", periodo_id=99999, expected=404)

        # Crear en período cerrado -> 409 con mensaje exacto
        r_cerrado = self.crear_curso(self.docente, nombre="Cerrado", periodo_id=p_cerrado["id"], expected=409)
        self.assertEqual(r_cerrado["detail"], "El período académico está cerrado")

        # Cambiar un curso existente a un período cerrado distinto -> 409
        r_put_cerrado = self.client.put(
            f"/docente/cursos/{c1['id']}",
            headers=self.h(self.docente),
            json={"periodo_id": p_cerrado["id"]},
        )
        self.assertEqual(r_put_cerrado.status_code, 409)
        self.assertEqual(r_put_cerrado.json()["detail"], "El período académico está cerrado")

        # Filtrar GET /docente/cursos?periodo_id=... devuelve solo los cursos de ese período
        solo_p1 = self.client.get(f"/docente/cursos?periodo_id={p1['id']}", headers=self.h(self.docente)).json()
        self.assertEqual([c["id"] for c in solo_p1], [c1["id"]])

        solo_p2 = self.client.get(f"/docente/cursos?periodo_id={p2['id']}", headers=self.h(self.docente)).json()
        self.assertEqual([c["id"] for c in solo_p2], [c2["id"]])

        # Cerrar p1 hace que c1 muestre periodo_activo=False, pero aún se puede editar el nombre de c1
        self.client.post(f"/admin/periodos/{p1['id']}/cerrar", headers=self.h(self.admin))
        c1_actual = self.client.get(f"/docente/cursos/{c1['id']}", headers=self.h(self.docente)).json()
        self.assertFalse(c1_actual["periodo_activo"])

        r_edit_mismo = self.client.put(
            f"/docente/cursos/{c1['id']}",
            headers=self.h(self.docente),
            json={"nombre": "Mate 1 Actualizado", "periodo_id": p1["id"]},
        )
        self.assertEqual(r_edit_mismo.status_code, 200, r_edit_mismo.text)
        self.assertEqual(r_edit_mismo.json()["nombre"], "Mate 1 Actualizado")
        self.assertEqual(r_edit_mismo.json()["periodo_id"], p1["id"])
        self.assertFalse(r_edit_mismo.json()["periodo_activo"])

        # Conteo de cursos en /admin/periodos refleja los cursos vinculados
        lista_admin = self.client.get("/admin/periodos", headers=self.h(self.admin)).json()["periodos"]
        por_id = {p["id"]: p for p in lista_admin}
        self.assertEqual(por_id[p1["id"]]["cursos"], 1)
        self.assertEqual(por_id[p2["id"]]["cursos"], 1)
        self.assertEqual(por_id[p_cerrado["id"]]["cursos"], 0)


if __name__ == "__main__":
    unittest.main()
