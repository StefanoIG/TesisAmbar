"""Cursos y matrículas: CRUD, código de inscripción, registro con código, filtros y partidas por curso."""
from contextlib import contextmanager

from base_api import ApiTestCase
from cursos import ALFABETO_CODIGO
from models import AccountUser, Curso, Matricula


class CursosDocenteTests(ApiTestCase):
    def test_crud_basico_y_codigo_valido(self):
        docente = self.crear_cuenta("profe")
        curso = self.crear_curso(docente, nombre="  Álgebra  ", paralelo="A", periodo="2026-I")
        self.assertEqual((curso["nombre"], curso["paralelo"], curso["periodo"]), ("Álgebra", "A", "2026-I"))
        self.assertTrue(curso["activo"])
        self.assertEqual(curso["estudiantes"], 0)
        codigo = curso["codigo_inscripcion"]
        self.assertEqual(len(codigo), 6)
        self.assertTrue(set(codigo) <= set(ALFABETO_CODIGO))
        for ambiguo in "0O1I":
            self.assertNotIn(ambiguo, ALFABETO_CODIGO)

        lista = self.client.get("/docente/cursos", headers=self.h(docente)).json()
        self.assertEqual([c["id"] for c in lista], [curso["id"]])
        r = self.client.put(f"/docente/cursos/{curso['id']}", headers=self.h(docente),
                            json={"nombre": "Álgebra II", "paralelo": None})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["nombre"], r.json()["paralelo"], r.json()["periodo"]), ("Álgebra II", None, "2026-I"))
        self.assertEqual(r.json()["codigo_inscripcion"], codigo)

    def test_validaciones_con_mensajes_en_espanol(self):
        docente = self.crear_cuenta("profe")
        for body in ({"nombre": ""}, {"nombre": "   "}, {}, {"nombre": "x" * 81}, {"nombre": "ok", "paralelo": "p" * 21}):
            with self.subTest(body=body):
                r = self.client.post("/docente/cursos", headers=self.h(docente), json=body)
                self.assertEqual(r.status_code, 422)
                self.assertIsInstance(r.json()["detail"], str)

    def test_archivar_es_borrado_logico(self):
        docente = self.crear_cuenta("profe")
        curso = self.crear_curso(docente)
        r = self.client.delete(f"/docente/cursos/{curso['id']}", headers=self.h(docente))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.client.get(f"/docente/cursos/{curso['id']}", headers=self.h(docente)).json()["activo"])
        self.assertEqual(len(self.client.get("/docente/cursos?incluir_archivados=false", headers=self.h(docente)).json()), 0)
        with self.factory() as db:
            self.assertEqual(db.query(Curso).count(), 1)

    def test_regenerar_codigo_invalida_el_anterior(self):
        docente = self.crear_cuenta("profe")
        est = self.registrar("ana")
        curso = self.crear_curso(docente)
        r = self.client.post(f"/docente/cursos/{curso['id']}/regenerar-codigo", headers=self.h(docente))
        self.assertEqual(r.status_code, 200)
        nuevo = r.json()["codigo_inscripcion"]
        self.assertNotEqual(nuevo, curso["codigo_inscripcion"])
        viejo = self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]),
                                 json={"codigo": curso["codigo_inscripcion"]})
        self.assertEqual(viejo.status_code, 404)
        self.assertEqual(self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]),
                                          json={"codigo": nuevo}).status_code, 200)

    def test_un_docente_no_ve_ni_toca_cursos_ajenos(self):
        a, b = self.crear_cuenta("profe_a"), self.crear_cuenta("profe_b")
        curso = self.crear_curso(a)
        self.assertEqual(self.client.get("/docente/cursos", headers=self.h(b)).json(), [])
        base = f"/docente/cursos/{curso['id']}"
        for metodo, ruta, kw in (
            ("get", base, {}), ("put", base, {"json": {"nombre": "x"}}), ("delete", base, {}),
            ("post", base + "/regenerar-codigo", {}), ("get", base + "/estudiantes", {}),
            ("get", base + "/estudiantes/plantilla", {}), ("delete", base + "/estudiantes/est-x", {}),
        ):
            with self.subTest(ruta=ruta, metodo=metodo):
                self.assertEqual(getattr(self.client, metodo)(ruta, headers=self.h(b), **kw).status_code, 403)
        self.assertEqual(self.client.get("/docente/cursos/9999", headers=self.h(a)).status_code, 404)

    def test_admin_ve_todos_y_reasigna_docente(self):
        admin = self.crear_cuenta("jefe", role="admin")
        profe = self.crear_cuenta("profe")
        self.registrar("ana")
        curso = self.crear_curso(profe)
        ids_admin = [c["id"] for c in self.client.get("/docente/cursos", headers=self.h(admin)).json()]
        self.assertEqual(ids_admin, [curso["id"]])
        self.assertEqual(self.client.get("/docente/cursos", headers=self.h(profe)).json()[0]["docente"], "profe")

        otro = self.crear_cuenta("profe2")
        profe2_id = self.client.get("/admin/docentes", headers=self.h(admin)).json()
        profe2_id = next(d["id"] for d in profe2_id if d["username"] == "profe2")
        r = self.client.put(f"/docente/cursos/{curso['id']}", headers=self.h(admin), json={"docente_id": profe2_id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["docente"], "profe2")
        self.assertEqual(self.client.get("/docente/cursos", headers=self.h(profe)).json(), [])
        self.assertEqual(len(self.client.get("/docente/cursos", headers=self.h(otro)).json()), 1)

        with self.factory() as db:
            est_id = db.query(AccountUser).filter(AccountUser.username == "ana").first().id
        for malo in (est_id, 99999):
            r = self.client.put(f"/docente/cursos/{curso['id']}", headers=self.h(admin), json={"docente_id": malo})
            self.assertEqual(r.status_code, 422, r.text)
            self.assertIn("docente", r.json()["detail"])
        # un docente no puede reasignar su propio curso
        self.assertEqual(
            self.client.put(f"/docente/cursos/{curso['id']}", headers=self.h(otro), json={"docente_id": profe2_id + 5}).status_code,
            403,
        )
        # el admin crea un curso a nombre de un docente
        r = self.client.post("/docente/cursos", headers=self.h(admin), json={"nombre": "Física", "docente_id": profe2_id})
        self.assertEqual(r.json()["docente"], "profe2")

    def test_aislamiento_de_roles(self):
        docente = self.crear_cuenta("profe")
        est = self.registrar("ana")
        self.assertEqual(self.client.get("/docente/cursos", headers=self.h(est["token"])).status_code, 403)
        self.assertEqual(self.client.post("/docente/cursos", headers=self.h(est["token"]), json={"nombre": "x"}).status_code, 403)
        self.assertEqual(self.client.get("/estudiante/cursos", headers=self.h(docente)).status_code, 403)
        self.assertEqual(
            self.client.post("/estudiante/cursos/unirse", headers=self.h(docente), json={"codigo": "ABC234"}).status_code, 403
        )
        self.assertEqual(self.client.get("/docente/cursos").status_code, 401)


class MatriculaTests(ApiTestCase):
    def test_unirse_con_codigo_es_idempotente_y_sin_distinguir_mayusculas(self):
        docente = self.crear_cuenta("profe")
        est = self.registrar("ana")
        curso = self.crear_curso(docente, nombre="Lengua", paralelo="B")
        codigo = curso["codigo_inscripcion"]
        r = self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]), json={"codigo": f" {codigo.lower()} "})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["ya_matriculado"])
        self.assertEqual(r.json()["curso"]["nombre"], "Lengua")
        r = self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]), json={"codigo": codigo})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ya_matriculado"])
        with self.factory() as db:
            self.assertEqual(db.query(Matricula).count(), 1)
        mis = self.client.get("/estudiante/cursos", headers=self.h(est["token"])).json()
        self.assertEqual([(c["nombre"], c["paralelo"], c["docente"]) for c in mis], [("Lengua", "B", "profe")])
        self.assertNotIn("codigo_inscripcion", mis[0])

    def test_codigo_invalido_y_curso_archivado(self):
        docente = self.crear_cuenta("profe")
        est = self.registrar("ana")
        for codigo in ("", None, "ZZZZZZ", "   "):
            with self.subTest(codigo=codigo):
                r = self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]), json={"codigo": codigo})
                self.assertEqual(r.status_code, 404)
        curso = self.crear_curso(docente)
        self.client.delete(f"/docente/cursos/{curso['id']}", headers=self.h(docente))
        r = self.client.post("/estudiante/cursos/unirse", headers=self.h(est["token"]),
                             json={"codigo": curso["codigo_inscripcion"]})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.client.get("/estudiante/cursos", headers=self.h(est["token"])).json(), [])

    def test_registro_con_codigo_matricula(self):
        docente = self.crear_cuenta("profe")
        curso = self.crear_curso(docente)
        r = self.client.post("/auth/registro", json={
            "nombre": "Ana", "usuario": "ana", "password": "secreto1", "codigo_curso": curso["codigo_inscripcion"].lower(),
        })
        self.assertEqual(r.status_code, 200, r.text)
        mis = self.client.get("/estudiante/cursos", headers=self.h(r.json()["token"])).json()
        self.assertEqual([c["id"] for c in mis], [curso["id"]])

    def test_registro_con_codigo_invalido_no_crea_la_cuenta(self):
        docente = self.crear_cuenta("profe")
        archivado = self.crear_curso(docente)
        self.client.delete(f"/docente/cursos/{archivado['id']}", headers=self.h(docente))
        for codigo in ("ZZZZZZ", archivado["codigo_inscripcion"]):
            with self.subTest(codigo=codigo):
                r = self.client.post("/auth/registro", json={
                    "nombre": "Ana", "usuario": "ana", "password": "secreto1", "codigo_curso": codigo,
                })
                self.assertEqual(r.status_code, 422)
                self.assertIn("código", r.json()["detail"])
                self.assertEqual(self.client.post("/auth/login", json={"username": "ana", "password": "secreto1"}).status_code, 401)
        # sin código, el registro sigue siendo el de siempre
        self.registrar("ana")

    def test_listar_y_desmatricular_estudiantes(self):
        docente = self.crear_cuenta("profe")
        ana, luis = self.registrar("ana", nombre="Ana Pérez"), self.registrar("luis", nombre="Luis Mora")
        curso = self.crear_curso(docente)
        self.client.post("/estudiante/intento", headers=self.h(ana["token"]), json={"puntaje": 80})
        self.client.post("/estudiante/cursos/unirse", headers=self.h(ana["token"]), json={"codigo": curso["codigo_inscripcion"]})
        lista = self.client.get(f"/docente/cursos/{curso['id']}/estudiantes", headers=self.h(docente)).json()
        self.assertEqual(len(lista), 1)
        fila = lista[0]
        self.assertEqual((fila["nombre"], fila["usuario"], fila["intentos"], fila["promedio"]), ("Ana Pérez", "ana", 1, 80.0))
        for campo in ("cedula", "correo", "fecha_matricula", "student_id"):
            self.assertIn(campo, fila)
        self.assertEqual(self.client.get("/docente/cursos", headers=self.h(docente)).json()[0]["estudiantes"], 1)

        self.assertEqual(
            self.client.delete(f"/docente/cursos/{curso['id']}/estudiantes/est-luis", headers=self.h(docente)).status_code, 404
        )
        r = self.client.delete(f"/docente/cursos/{curso['id']}/estudiantes/est-ana", headers=self.h(docente))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/docente/cursos/{curso['id']}/estudiantes", headers=self.h(docente)).json(), [])
        # solo se quitó la matrícula: la cuenta y su progreso siguen
        self.assertEqual(self.client.get("/estudiante/historial", headers=self.h(ana["token"])).status_code, 200)
        self.assertEqual(self.client.get("/estudiante/cursos", headers=self.h(ana["token"])).json(), [])


class FiltrosPorCursoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.docente = self.crear_cuenta("profe")
        self.ana, self.luis = self.registrar("ana", nombre="Ana"), self.registrar("luis", nombre="Luis")
        self.curso = self.crear_curso(self.docente)
        self.otro = self.crear_curso(self.docente, nombre="Otro")
        for est in (self.ana, self.luis):
            self.client.post("/estudiante/intento", headers=self.h(est["token"]), json={"puntaje": 40})
        self.client.post("/estudiante/cursos/unirse", headers=self.h(self.ana["token"]),
                         json={"codigo": self.curso["codigo_inscripcion"]})

    def test_estudiantes_resumen_y_alertas_por_curso(self):
        h = self.h(self.docente)
        admin = self.crear_cuenta("jefe_filtros", role="admin")
        profe_b = self.crear_cuenta("profe_sin_matriculas", role="docente")

        # Docente solo ve estudiantes matriculados en SUS cursos (ana); admin ve todos (ana y luis); otro docente ve [].
        self.assertEqual([f["usuario"] for f in self.client.get("/docente/estudiantes", headers=h).json()], ["ana"])
        self.assertEqual(len(self.client.get("/docente/estudiantes", headers=self.h(admin)).json()), 2)
        self.assertEqual(self.client.get("/docente/estudiantes", headers=self.h(profe_b)).json(), [])

        self.assertEqual(
            [f["usuario"] for f in self.client.get(f"/docente/estudiantes?curso_id={self.curso['id']}", headers=h).json()], ["ana"]
        )
        self.assertEqual(self.client.get(f"/docente/estudiantes?curso_id={self.otro['id']}", headers=h).json(), [])
        resumen = self.client.get(f"/docente/resumen-curso?curso_id={self.curso['id']}", headers=h).json()
        self.assertEqual((resumen["total_estudiantes"], resumen["estudiantes"][0]["student_id"]), (1, "est-ana"))
        self.assertEqual(self.client.get("/docente/resumen-curso", headers=h).json()["total_estudiantes"], 1)
        self.assertEqual(self.client.get("/docente/resumen-curso", headers=self.h(admin)).json()["total_estudiantes"], 2)
        self.assertEqual(self.client.get("/docente/resumen-curso?student_ids=est-ana,est-luis", headers=self.h(profe_b)).json()["total_estudiantes"], 0)
        alertas = self.client.get(f"/docente/alertas?curso_id={self.curso['id']}", headers=h).json()
        self.assertEqual([a["student_id"] for a in alertas["estudiantes_en_riesgo"]], ["est-ana"])
        self.assertEqual(self.client.get("/docente/alertas?student_ids=est-ana,est-luis", headers=self.h(profe_b)).json()["total_alertas"], 0)
        # student_ids se acota a la matrícula
        r = self.client.get(f"/docente/resumen-curso?curso_id={self.curso['id']}&student_ids=est-ana,est-luis", headers=h).json()
        self.assertEqual(r["total_estudiantes"], 1)

    def test_filtrar_por_curso_ajeno_es_403(self):
        b = self.crear_cuenta("profe_b")
        for ruta in ("/docente/estudiantes", "/docente/resumen-curso", "/docente/alertas"):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(f"{ruta}?curso_id={self.curso['id']}", headers=self.h(b)).status_code, 403)
                self.assertEqual(self.client.get(f"{ruta}?curso_id=9999", headers=self.h(b)).status_code, 404)

    def test_carga_masiva_de_resultados_con_curso_valida_matricula(self):
        import io
        import openpyxl

        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.append(["student_id", "materia", "tema", "puntaje"])
        hoja.append(["est-ana", "Mat", "Sumas", 90])
        hoja.append(["est-luis", "Mat", "Sumas", 70])
        buffer = io.BytesIO()
        libro.save(buffer)
        r = self.client.post(
            f"/docente/carga-masiva?curso_id={self.curso['id']}", headers=self.h(self.docente),
            files={"archivo": ("r.xlsx", buffer.getvalue(), "application/octet-stream")},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["exitosas"], r.json()["fallidas"]), (1, 1))
        self.assertIn("matriculado", r.json()["errores"][0]["motivo"])


class JuegoPorCursoTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.docente = self.crear_cuenta("profe")
        self.curso = self.crear_curso(self.docente, nombre="Historia", paralelo="C")
        self.ana, self.luis = self.registrar("ana"), self.registrar("luis")
        self.client.post("/estudiante/cursos/unirse", headers=self.h(self.ana["token"]),
                         json={"codigo": self.curso["codigo_inscripcion"]})
        r = self.client.post("/docente/cuestionarios", headers=self.h(self.docente), json=self.cuestionario_payload())
        self.cuestionario_id = r.json()["id"]

    def crear_juego(self, token=None, expected=200, **extra):
        r = self.client.post("/juegos", headers=self.h(token or self.docente),
                             json={"cuestionario_id": self.cuestionario_id, **extra})
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    @contextmanager
    def unirse(self, pin, **mensaje):
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json(mensaje)
            ws.primero = ws.receive_json()
            yield ws

    def test_crear_juego_con_curso_valida_permisos_y_estado(self):
        otro = self.crear_cuenta("profe_b")
        self.crear_juego(token=otro, curso_id=self.curso["id"], expected=403)
        self.crear_juego(curso_id=9999, expected=404)
        archivado = self.crear_curso(self.docente, nombre="Viejo")
        self.client.delete(f"/docente/cursos/{archivado['id']}", headers=self.h(self.docente))
        self.crear_juego(curso_id=archivado["id"], expected=409)
        admin = self.crear_cuenta("jefe", role="admin")
        self.crear_juego(token=admin, curso_id=self.curso["id"])
        self.crear_juego(curso_id=self.curso["id"])

    def test_solo_matriculados_entran_a_una_partida_de_curso(self):
        pin = self.crear_juego(curso_id=self.curso["id"])["pin"]
        with self.unirse(pin, apodo="Luis", token=self.luis["token"]) as ws:
            self.assertEqual(ws.primero, {"tipo": "error", "mensaje": "No estás matriculado en este curso"})
        with self.unirse(pin, apodo="Ana", token=self.ana["token"]) as ws:
            self.assertEqual(ws.primero["tipo"], "bienvenida")
        # sin invitados permitidos, un invitado tampoco entra
        with self.unirse(pin, apodo="Invi") as ws:
            self.assertEqual(ws.primero["tipo"], "error")

    def test_invitados_siguen_regidos_por_permitir_invitados(self):
        pin = self.crear_juego(curso_id=self.curso["id"], permitir_invitados=True)["pin"]
        with self.unirse(pin, apodo="Invi") as ws:
            self.assertEqual(ws.primero["tipo"], "bienvenida")
        with self.unirse(pin, apodo="Luis", token=self.luis["token"]) as ws:  # con sesión, la matrícula sí cuenta
            self.assertEqual(ws.primero["mensaje"], "No estás matriculado en este curso")

    def test_partida_sin_curso_acepta_a_cualquier_estudiante(self):
        pin = self.crear_juego()["pin"]
        with self.unirse(pin, apodo="Luis", token=self.luis["token"]) as ws:
            self.assertEqual(ws.primero["tipo"], "bienvenida")

    def test_historial_incluye_curso_y_filtra(self):
        con_curso = self.crear_juego(curso_id=self.curso["id"])["pin"]
        sin_curso = self.crear_juego()["pin"]
        lista = self.client.get("/docente/juegos", headers=self.h(self.docente)).json()
        por_pin = {j["pin"]: j for j in lista}
        self.assertEqual(por_pin[con_curso]["curso"], {"id": self.curso["id"], "nombre": "Historia", "paralelo": "C"})
        self.assertIsNone(por_pin[sin_curso]["curso"])
        filtrada = self.client.get(f"/docente/juegos?curso_id={self.curso['id']}", headers=self.h(self.docente)).json()
        self.assertEqual([j["pin"] for j in filtrada], [con_curso])
        detalle = self.client.get(f"/docente/juegos/{con_curso}", headers=self.h(self.docente)).json()
        self.assertEqual(detalle["juego"]["curso"]["nombre"], "Historia")
        self.assertIsNone(self.client.get(f"/docente/juegos/{sin_curso}", headers=self.h(self.docente)).json()["juego"]["curso"])
        self.assertEqual(self.client.get(f"/juegos/{con_curso}").json()["curso_nombre"], "Historia")
