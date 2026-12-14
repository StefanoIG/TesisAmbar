"""Cuentas de estudiante: registro, sesión, aislamiento de roles y endpoints de estudiante."""
from base_api import ApiTestCase


class RegistroTests(ApiTestCase):
    def test_registro_devuelve_payload_de_login_y_la_sesion_sirve(self):
        datos = self.registrar("Ana.Perez", nombre="  Ana Pérez ")
        self.assertEqual(datos["role"], "estudiante")
        self.assertEqual(datos["username"], "ana.perez")  # normalizado a minúscula
        self.assertEqual(datos["nombre"], "Ana Pérez")
        self.assertEqual(datos["student_id"], "est-ana.perez")
        self.assertTrue(datos["token"])
        me = self.client.get("/auth/me", headers=self.h(datos["token"]))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "estudiante")
        self.assertEqual(me.json()["student_id"], "est-ana.perez")

    def test_login_funciona_para_estudiante_sin_distinguir_mayusculas(self):
        self.registrar("luis_01")
        r = self.client.post("/auth/login", json={"username": "LUIS_01", "password": "secreto1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["role"], "estudiante")
        self.assertEqual(self.client.post("/auth/login", json={"username": "luis_01", "password": "mala"}).status_code, 401)

    def test_validaciones_con_mensajes_claros(self):
        casos = [
            ({"nombre": "", "usuario": "okuser", "password": "secreto1"}, "nombre"),
            ({"nombre": "   ", "usuario": "okuser", "password": "secreto1"}, "nombre"),
            ({"nombre": "A", "usuario": "ab", "password": "secreto1"}, "usuario"),
            ({"nombre": "A", "usuario": "x" * 31, "password": "secreto1"}, "usuario"),
            ({"nombre": "A", "usuario": "con espacio", "password": "secreto1"}, "usuario"),
            ({"nombre": "A", "usuario": "ñandú", "password": "secreto1"}, "usuario"),
            ({"nombre": "A", "usuario": "okuser", "password": "12345"}, "contraseña"),
            ({"nombre": "A", "usuario": "okuser"}, "contraseña"),
        ]
        for body, palabra in casos:
            with self.subTest(body=body):
                r = self.client.post("/auth/registro", json=body)
                self.assertEqual(r.status_code, 422)
                self.assertIn(palabra, r.json()["detail"].lower())

    def test_usuario_duplicado_o_de_docente_da_409(self):
        self.registrar("repetido")
        r = self.client.post("/auth/registro", json={"nombre": "Otra", "usuario": "REPETIDO", "password": "secreto1"})
        self.assertEqual(r.status_code, 409)
        self.crear_cuenta("profe.x", role="docente")
        r = self.client.post("/auth/registro", json={"nombre": "Otra", "usuario": "Profe.X", "password": "secreto1"})
        self.assertEqual(r.status_code, 409)

    def test_estudiantes_no_aparecen_en_admin_docentes(self):
        self.registrar("alumno1")
        admin = self.crear_cuenta("admin1", role="admin")
        nombres = [u["username"] for u in self.client.get("/admin/docentes", headers=self.h(admin)).json()]
        self.assertEqual(nombres, ["admin1"])


class EndpointsEstudianteTests(ApiTestCase):
    def test_sin_sesion_da_401(self):
        for metodo, path, body in (
            ("post", "/estudiante/inicio", None),
            ("post", "/estudiante/intento", {"puntaje": 80}),
            ("post", "/chatbot", {"puntaje": 80}),
            ("post", "/chatbot/mensaje", {"mensaje": "hola"}),
            ("get", "/estudiante/historial", None),
            ("get", "/estudiante/estadisticas", None),
        ):
            with self.subTest(path=path):
                r = getattr(self.client, metodo)(path, **({"json": body} if body else {}))
                self.assertEqual(r.status_code, 401)

    def test_intento_usa_la_sesion_e_ignora_student_id_del_body(self):
        ana = self.registrar("ana")
        luis = self.registrar("luis")
        r = self.client.post(
            "/estudiante/intento", headers=self.h(ana["token"]),
            json={"student_id": luis["student_id"], "puntaje": 90, "tema": "Álgebra"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("device_key", r.json())
        hist_ana = self.client.get("/estudiante/historial", headers=self.h(ana["token"])).json()
        hist_luis = self.client.get("/estudiante/historial", headers=self.h(luis["token"])).json()
        self.assertEqual(hist_ana["student_id"], "est-ana")
        self.assertEqual(hist_ana["ultimos_intentos"], 1)
        self.assertEqual(hist_luis["ultimos_intentos"], 0)

    def test_legacy_chatbot_y_inicio_usan_la_sesion(self):
        ana = self.registrar("ana")
        r = self.client.post("/chatbot", headers=self.h(ana["token"]), json={"puntaje": 70, "student_id": "otro"})
        self.assertEqual(r.status_code, 200)
        perfil = self.client.post("/estudiante/inicio?student_id=otro", headers=self.h(ana["token"]))
        self.assertEqual(perfil.status_code, 200)
        self.assertEqual(perfil.json()["student_id"], "est-ana")

    def test_estudiante_ignora_student_id_de_query_en_lecturas(self):
        ana = self.registrar("ana")
        self.registrar("luis")
        for path in ("/estudiante/historial", "/estudiante/estadisticas"):
            r = self.client.get(path, params={"student_id": "est-luis"}, headers=self.h(ana["token"]))
            self.assertEqual(r.status_code, 200)
        est = self.client.get("/estudiante/estadisticas", params={"student_id": "est-luis"}, headers=self.h(ana["token"]))
        self.assertEqual(est.json()["perfil"]["student_id"], "est-ana")

    def test_docente_solo_lee_estudiantes_de_sus_cursos_y_admin_lee_todos(self):
        ana = self.registrar("ana")
        self.client.post("/estudiante/intento", headers=self.h(ana["token"]), json={"puntaje": 60})

        admin = self.crear_cuenta("admin_x", role="admin")
        docente = self.crear_cuenta("docente_x", role="docente")
        otro_docente = self.crear_cuenta("docente_y", role="docente")

        # Antes de matricularse, un docente no puede ver a Ana (403); el admin sí (200).
        self.assertEqual(
            self.client.get("/estudiante/historial", params={"student_id": "est-ana"}, headers=self.h(docente)).status_code, 403
        )
        self.assertEqual(
            self.client.get("/estudiante/estadisticas", params={"student_id": "est-ana"}, headers=self.h(docente)).status_code, 403
        )

        # Al matricularse en un curso del docente, ese docente sí puede consultarla; otro docente sigue recibiendo 403.
        curso = self.crear_curso(docente, nombre="Matemáticas")
        self.client.post("/estudiante/cursos/unirse", headers=self.h(ana["token"]), json={"codigo": curso["codigo_inscripcion"]})

        for token in (docente, admin):
            r = self.client.get("/estudiante/historial", params={"student_id": "est-ana"}, headers=self.h(token))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["student_id"], "est-ana")
            r = self.client.get("/estudiante/estadisticas", params={"student_id": "est-ana"}, headers=self.h(token))
            self.assertEqual(r.json()["total_intentos"], 1)
            self.assertEqual(self.client.get("/estudiante/historial", headers=self.h(token)).status_code, 422)
            self.assertEqual(
                self.client.get("/estudiante/historial", params={"student_id": "nadie"}, headers=self.h(token)).status_code, 404
            )

        self.assertEqual(
            self.client.get("/estudiante/historial", params={"student_id": "est-ana"}, headers=self.h(otro_docente)).status_code, 403
        )

    def test_chat_mensaje_con_sesion(self):
        ana = self.registrar("ana")
        r = self.client.post("/chatbot/mensaje", headers=self.h(ana["token"]), json={"mensaje": "Hola"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["student_id"], "est-ana")
        self.assertNotIn("device_key", r.json())

    def test_docente_estudiantes_lista_con_intentos_y_promedio(self):
        ana = self.registrar("ana", nombre="Ana Pérez")
        luis = self.registrar("luis", nombre="Luis Mora")
        for p in (80, 60):
            self.client.post("/estudiante/intento", headers=self.h(ana["token"]), json={"puntaje": p})
        docente = self.crear_cuenta("profe", role="docente")
        otro_docente = self.crear_cuenta("profe_sin_cursos", role="docente")
        admin = self.crear_cuenta("admin_lista", role="admin")

        curso = self.crear_curso(docente, nombre="Álgebra")
        for est in (ana, luis):
            self.client.post(
                "/estudiante/cursos/unirse", headers=self.h(est["token"]),
                json={"codigo": curso["codigo_inscripcion"]},
            )

        r = self.client.get("/docente/estudiantes", headers=self.h(docente))
        self.assertEqual(r.status_code, 200)
        filas = {f["usuario"]: f for f in r.json()}
        self.assertEqual(filas["ana"], {
            "student_id": "est-ana", "nombre": "Ana Pérez", "usuario": "ana", "cedula": None, "correo": None,
            "intentos": 2, "promedio": 70.0,
        })
        self.assertEqual(filas["luis"]["intentos"], 0)
        self.assertEqual(self.client.get("/docente/estudiantes", headers=self.h(otro_docente)).json(), [])
        self.assertEqual(len(self.client.get("/docente/estudiantes", headers=self.h(admin)).json()), 2)
        self.assertEqual(self.client.get("/docente/estudiantes").status_code, 401)

    def test_cors_ya_no_acepta_device_key(self):
        r = self.client.options("/estudiante/historial", headers={
            "Origin": "http://localhost:5500", "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Device-Key",
        })
        self.assertEqual(r.status_code, 400)
