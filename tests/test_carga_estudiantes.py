"""Carga masiva de estudiantes por curso: cédula, plantilla, validación por fila, credenciales de un
solo uso y cambio forzado de contraseña."""
import io
import unittest
from datetime import datetime, timedelta

import openpyxl

import estudiantes_carga as ec
from base_api import ApiTestCase
from models import AccountUser, Matricula

VALIDAS = ["1710034065", "1713175071", "1104680135", "0102030400", "0102030418", "0912345618", "0912345626", "3000000004"]


class CedulaTests(unittest.TestCase):
    def test_cedulas_validas(self):
        for c in VALIDAS:
            with self.subTest(c=c):
                self.assertTrue(ec.validar_cedula(c))

    def test_cedulas_invalidas(self):
        casos = {
            "1710034066": "dígito verificador",
            "1710034060": "dígito verificador",
            "2510034065": "provincia 25",
            "0010034065": "provincia 00",
            "3110034065": "provincia 31",
            "1760034065": "tercer dígito 6",
            "1790034065": "tercer dígito 9",
            "171003406": "9 dígitos",
            "17100340650": "11 dígitos",
            "17100340a5": "letras",
            "": "vacía",
            "0000000000": "ceros",
            "١٧١٠٠٣٤٠٦٥": "dígitos no ASCII",
        }
        for c, motivo in casos.items():
            with self.subTest(motivo=motivo):
                self.assertFalse(ec.validar_cedula(c))
        self.assertFalse(ec.validar_cedula(1710034065))  # tipo equivocado

    def test_normalizar_cedula(self):
        self.assertEqual(ec.normalizar_cedula(102030400), "0102030400")  # Excel se comió el cero
        self.assertEqual(ec.normalizar_cedula(1710034065.0), "1710034065")
        self.assertEqual(ec.normalizar_cedula(" 171003406-5 "), "1710034065")
        self.assertEqual(ec.normalizar_cedula("102030400"), "0102030400")
        self.assertEqual(ec.normalizar_cedula("1710034065.0"), "1710034065")
        self.assertEqual(ec.normalizar_cedula(None), "")
        self.assertEqual(ec.normalizar_cedula("abc"), "abc")

    def test_usuario_base_y_unico(self):
        self.assertEqual(ec.usuario_base("María Fernanda", "Pérez Loor"), "mperez")
        self.assertEqual(ec.usuario_base("José Ángel", "De la Cruz"), "jcruz")
        self.assertEqual(ec.usuario_base("Ñandú", "Ñ.Ö"), "nno")
        self.assertGreaterEqual(len(ec.usuario_base("A", "B")), 3)
        self.assertLessEqual(len(ec.usuario_base("X" * 60, "Y" * 60)), 26)
        self.assertEqual(ec.usuario_unico("mperez", set()), "mperez")
        self.assertEqual(ec.usuario_unico("mperez", {"mperez", "mperez2"}), "mperez3")

    def test_password_legible(self):
        for _ in range(50):
            p = ec.generar_password()
            self.assertEqual(len(p), 8)
            self.assertFalse(set(p) & set("0O1Il"))


class PlantillaTests(ApiTestCase):
    def test_estructura_de_la_plantilla(self):
        docente = self.crear_cuenta("profe")
        curso = self.crear_curso(docente)
        r = self.client.get(f"/docente/cursos/{curso['id']}/estudiantes/plantilla", headers=self.h(docente))
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["content-disposition"])
        libro = openpyxl.load_workbook(io.BytesIO(r.content))
        self.assertEqual(libro.sheetnames, ["Estudiantes", "Instrucciones"])
        hoja = libro["Estudiantes"]
        self.assertEqual([c.value for c in hoja[1]], ["cedula", "nombres", "apellidos", "correo", "usuario"])
        self.assertTrue(hoja["A1"].font.bold)
        self.assertEqual(hoja["A1"].fill.start_color.rgb[-6:], "3D6B52")
        self.assertEqual(hoja.freeze_panes, "A2")
        self.assertEqual(hoja["A2"].number_format, "@")  # texto: conserva el cero inicial
        self.assertEqual(hoja["A501"].number_format, "@")
        self.assertIsNone(hoja["A2"].value)  # el ejemplo NO está en la hoja que se importa
        self.assertEqual(len(hoja.data_validations.dataValidation), 3)
        texto = " ".join(str(c.value) for fila in libro["Instrucciones"].iter_rows() for c in fila if c.value)
        for frase in ("500", "cédula", "contraseña temporal", "1710034065"):
            self.assertIn(frase, texto)
        self.assertNotIn("vos", texto.lower().split())

    def test_la_plantilla_vacia_se_puede_subir(self):
        docente = self.crear_cuenta("profe")
        curso = self.crear_curso(docente)
        plantilla = self.client.get(f"/docente/cursos/{curso['id']}/estudiantes/plantilla", headers=self.h(docente)).content
        r = self.subir_estudiantes(docente, curso["id"], plantilla, expected=200)
        self.assertEqual((r["total_filas"], r["creados"], r["errores"]), (0, 0, []))


class CargaTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.docente = self.crear_cuenta("profe")
        self.curso = self.crear_curso(self.docente, nombre="Matemáticas 1")
        self.cid = self.curso["id"]

    def usuarios(self):
        with self.factory() as db:
            return {u.username: u for u in db.query(AccountUser).filter(AccountUser.role == "estudiante").all()}

    def test_filas_mixtas_validas_e_invalidas(self):
        contenido = self.xlsx_estudiantes([
            ["1710034065", "María Fernanda", "Pérez Loor", "maria@correo.com", None],   # 2 ok
            ["1710034066", "Luis", "Mora", None, None],                                  # 3 dígito verificador
            ["1713175071", "", "Sin nombre", None, None],                                # 4 nombres
            ["1104680135", "Ana", "Torres", "correo-malo", None],                        # 5 correo
            ["1710034065", "Repetida", "Cédula", None, None],                            # 6 duplicada en el archivo
            [None, "Sin", "Cédula", None, None],                                         # 7 cédula vacía
            ["0102030400", "Pedro", "Salas", None, "Pe"],                                # 8 usuario inválido
            ["0102030418", "Rosa", "Vega", "rosa@correo.com", "rvega"],                  # 9 ok
        ])
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        self.assertEqual((r["total_filas"], r["creados"], r["matriculados_existentes"], r["ya_matriculados"]), (8, 2, 0, 0))
        errores = {e["fila"]: e for e in r["errores"]}
        self.assertEqual(sorted(errores), [3, 4, 5, 6, 7, 8])
        self.assertIn("no es válida", errores[3]["motivo"])
        self.assertEqual(errores[3]["cedula"], "1710034066")
        self.assertIn("nombres", errores[4]["motivo"].lower())
        self.assertIn("correo", errores[5]["motivo"].lower())
        self.assertIn("fila 2", errores[6]["motivo"])
        self.assertIn("obligatoria", errores[7]["motivo"])
        self.assertIn("usuario", errores[8]["motivo"].lower())
        self.assertTrue(r["credenciales_id"])
        self.assertNotIn("_credenciales", r)
        self.assertNotIn("password", str(r))

        usuarios = self.usuarios()
        self.assertEqual(sorted(usuarios), ["mperez", "rvega"])
        maria = usuarios["mperez"]
        self.assertEqual((maria.cedula, maria.correo, maria.debe_cambiar_password), ("1710034065", "maria@correo.com", True))
        lista = self.client.get(f"/docente/cursos/{self.cid}/estudiantes", headers=self.h(self.docente)).json()
        por_usuario = {f["usuario"]: f for f in lista}
        self.assertEqual(por_usuario["mperez"]["nombre"], "María Fernanda Pérez Loor")
        self.assertEqual(por_usuario["mperez"]["cedula"], "1710034065")

    def test_cedula_numerica_y_con_cero_inicial(self):
        contenido = self.xlsx_estudiantes([
            [102030400, "Pedro", "Salas", None, None],           # Excel la guardó como número
            ["0102030418", "Rosa", "Vega", None, None],
            [1710034065.0, "Eva", "Luna", None, None],
            [" 171-3175071 ", "Iván", "Ríos", None, None],
        ])
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        self.assertEqual((r["creados"], r["errores"]), (4, []))
        with self.factory() as db:
            self.assertEqual(
                sorted(u.cedula for u in db.query(AccountUser).filter(AccountUser.role == "estudiante")),
                ["0102030400", "0102030418", "1710034065", "1713175071"],
            )

    def test_estudiante_existente_solo_se_matricula(self):
        ana = self.registrar("ana", nombre="Ana")
        with self.factory() as db:
            db.query(AccountUser).filter(AccountUser.username == "ana").first().cedula = "1710034065"
            db.commit()
        contenido = self.xlsx_estudiantes([["1710034065", "Ana", "Otra", None, None]])
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        self.assertEqual((r["creados"], r["matriculados_existentes"], r["ya_matriculados"]), (0, 1, 0))
        self.assertIsNone(r["credenciales_id"])
        self.assertEqual(list(self.usuarios()), ["ana"])
        # idempotente: repetir la carga la cuenta como ya matriculada
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        self.assertEqual((r["creados"], r["matriculados_existentes"], r["ya_matriculados"]), (0, 0, 1))
        with self.factory() as db:
            self.assertEqual(db.query(Matricula).filter(Matricula.student_id == "est-ana").count(), 1)
        # y la contraseña de Ana NO se tocó
        self.assertEqual(self.client.post("/auth/login", json={"username": "ana", "password": "secreto1"}).status_code, 200)
        self.assertEqual(self.client.get("/estudiante/cursos", headers=self.h(ana["token"])).json()[0]["id"], self.cid)

    def test_cedula_de_una_cuenta_que_no_es_estudiante_es_error(self):
        with self.factory() as db:
            self.crear_cuenta("otro_profe")
            db.query(AccountUser).filter(AccountUser.username == "otro_profe").first().cedula = "1710034065"
            db.commit()
        r = self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes([["1710034065", "X", "Y", None, None]]))
        self.assertEqual((r["creados"], len(r["errores"])), (0, 1))
        self.assertIn("no es de estudiante", r["errores"][0]["motivo"])

    def test_usuarios_generados_son_unicos(self):
        self.registrar("mperez")  # ya ocupado por otra persona
        contenido = self.xlsx_estudiantes([
            ["1710034065", "María", "Pérez", None, None],   # mperez ocupado -> mperez2
            ["1713175071", "Mario", "Pérez", None, None],   # mperez, mperez2 ocupados -> mperez3
            ["1104680135", "Ana", "Torres", None, "mperez"],  # pidió uno ocupado -> variante
            ["0102030400", "Luis", "Mora", None, "lmora"],  # lo pedido se respeta
            ["0102030418", "Laura", "Mora", None, None],    # lmora ocupado en este mismo archivo -> lmora2
        ])
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        self.assertEqual((r["creados"], r["errores"]), (5, []))
        usuarios = set(self.usuarios())
        self.assertEqual(len(usuarios), 6)
        self.assertTrue({"mperez", "mperez2", "mperez3", "lmora", "lmora2"} <= usuarios)
        self.assertTrue(any(u.startswith("mperez") and u not in {"mperez", "mperez2", "mperez3"} for u in usuarios))

    def test_credenciales_se_descargan_una_sola_vez(self):
        contenido = self.xlsx_estudiantes([
            ["1710034065", "María", "Pérez", None, None], ["1713175071", "Luis", "Mora", None, None],
        ])
        r = self.subir_estudiantes(self.docente, self.cid, contenido)
        url = f"/docente/cargas-estudiantes/{r['credenciales_id']}/credenciales"
        # solo el docente que hizo la carga
        otro = self.crear_cuenta("profe_b")
        self.assertEqual(self.client.get(url, headers=self.h(otro)).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 401)
        est = self.registrar("ana")
        self.assertEqual(self.client.get(url, headers=self.h(est["token"])).status_code, 403)

        d = self.client.get(url, headers=self.h(self.docente))
        self.assertEqual(d.status_code, 200)
        self.assertIn("attachment", d.headers["content-disposition"])
        hoja = openpyxl.load_workbook(io.BytesIO(d.content)).active
        filas = [[c.value for c in fila] for fila in hoja.iter_rows()]
        self.assertEqual(filas[0], ["cedula", "nombres", "apellidos", "usuario", "contraseña temporal", "curso"])
        self.assertEqual(len(filas), 3)
        por_usuario = {f[3]: f for f in filas[1:]}
        self.assertEqual(por_usuario["mperez"][:3], ["1710034065", "María", "Pérez"])
        self.assertEqual(por_usuario["mperez"][5], "Matemáticas 1")
        self.assertEqual(len(por_usuario["mperez"][4]), 8)
        # esas credenciales sirven para iniciar sesión
        login = self.client.post("/auth/login", json={"username": "mperez", "password": por_usuario["mperez"][4]})
        self.assertEqual(login.status_code, 200)
        # ...y ya no se pueden volver a bajar
        self.assertEqual(self.client.get(url, headers=self.h(self.docente)).status_code, 404)

    def test_credenciales_vencen_a_los_30_minutos(self):
        r = self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes([["1710034065", "María", "Pérez", None, None]]))
        self.assertEqual(ec.TTL_CREDENCIALES, timedelta(minutes=30))
        ec._credenciales[r["credenciales_id"]]["expira"] = datetime.utcnow() - timedelta(seconds=1)
        d = self.client.get(f"/docente/cargas-estudiantes/{r['credenciales_id']}/credenciales", headers=self.h(self.docente))
        self.assertEqual(d.status_code, 404)
        self.assertNotIn(r["credenciales_id"], ec._credenciales)

    def test_cambio_forzado_de_contraseña(self):
        r = self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes([["1710034065", "María", "Pérez", None, None]]))
        d = self.client.get(f"/docente/cargas-estudiantes/{r['credenciales_id']}/credenciales", headers=self.h(self.docente))
        temporal = [c.value for c in openpyxl.load_workbook(io.BytesIO(d.content)).active[2]][4]

        login = self.client.post("/auth/login", json={"username": "mperez", "password": temporal})
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()["debe_cambiar_password"])
        h = self.h(login.json()["token"])
        self.assertTrue(self.client.get("/auth/me", headers=h).json()["debe_cambiar_password"])

        bloqueados = [
            ("post", "/estudiante/inicio", None), ("post", "/estudiante/intento", {"puntaje": 50}),
            ("get", "/estudiante/historial", None), ("get", "/estudiante/estadisticas", None),
            ("get", "/estudiante/cursos", None), ("post", "/estudiante/cursos/unirse", {"codigo": self.curso["codigo_inscripcion"]}),
            ("post", "/chatbot/mensaje", {"mensaje": "hola"}),
        ]
        for metodo, ruta, body in bloqueados:
            with self.subTest(ruta=ruta):
                resp = getattr(self.client, metodo)(ruta, headers=h, **({"json": body} if body is not None else {}))
                self.assertEqual(resp.status_code, 403)
                self.assertEqual(resp.json(), {"detail": "Debes cambiar tu contraseña temporal"})

        # validaciones del cambio
        malos = [
            ({"password_actual": "mala", "password_nueva": "nuevaclave"}, 400),
            ({"password_actual": temporal, "password_nueva": "123"}, 422),
            ({"password_actual": temporal, "password_nueva": temporal}, 422),
        ]
        for body, codigo in malos:
            with self.subTest(body=body):
                resp = self.client.post("/auth/cambiar-password", headers=h, json=body)
                self.assertEqual(resp.status_code, codigo)
                self.assertIsInstance(resp.json()["detail"], str)
        self.assertEqual(self.client.post("/estudiante/inicio", headers=h).status_code, 403)

        ok = self.client.post("/auth/cambiar-password", headers=h,
                              json={"password_actual": temporal, "password_nueva": "nuevaclave"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.client.post("/estudiante/inicio", headers=h).status_code, 200)
        self.assertEqual(self.client.post("/auth/login", json={"username": "mperez", "password": temporal}).status_code, 401)
        nuevo = self.client.post("/auth/login", json={"username": "mperez", "password": "nuevaclave"})
        self.assertFalse(nuevo.json()["debe_cambiar_password"])

    def test_cambiar_password_sirve_para_cualquier_rol(self):
        r = self.client.post("/auth/cambiar-password", headers=self.h(self.docente),
                             json={"password_actual": "claveclave", "password_nueva": "otraclave"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.post("/auth/login", json={"username": "profe", "password": "otraclave"}).status_code, 200)
        self.assertEqual(self.client.post("/auth/cambiar-password", json={"password_actual": "a", "password_nueva": "bbbbbbb"}).status_code, 401)

    def test_login_normal_no_pide_cambio(self):
        self.assertFalse(self.registrar("ana")["debe_cambiar_password"])
        self.assertFalse(self.client.post("/auth/login", json={"username": "profe", "password": "claveclave"}).json()["debe_cambiar_password"])

    def test_estudiante_con_clave_temporal_no_entra_a_una_partida(self):
        self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes([["1710034065", "María", "Pérez", None, None]]))
        from auth import create_password
        with self.factory() as db:
            u = db.query(AccountUser).filter(AccountUser.username == "mperez").first()
            u.password_hash, u.password_salt = create_password("temporal1")
            db.commit()
        token = self.client.post("/auth/login", json={"username": "mperez", "password": "temporal1"}).json()["token"]
        cuestionario = self.client.post("/docente/cuestionarios", headers=self.h(self.docente), json=self.cuestionario_payload())
        juego = self.client.post(
            "/juegos", headers=self.h(self.docente), json={"cuestionario_id": cuestionario.json()["id"]}
        )
        self.assertEqual(juego.status_code, 200, juego.text)
        with self.client.websocket_connect(f"/ws/juegos/{juego.json()['pin']}/jugador") as ws:
            ws.send_json({"apodo": "Maria", "token": token})
            self.assertEqual(ws.receive_json()["mensaje"], "Debes cambiar tu contraseña temporal")

    def test_csv(self):
        csv_texto = "cedula;nombres;apellidos;correo;usuario\n1710034065;María;Pérez;;\n0102030400;Luis;Mora;;\n"
        r = self.subir_estudiantes(self.docente, self.cid, csv_texto.encode("utf-8-sig"), nombre="lista.csv")
        self.assertEqual((r["creados"], r["errores"]), (2, []))
        csv_coma = "Cédula,Nombres,Apellidos\n1713175071,Eva,Luna\n"
        r = self.subir_estudiantes(self.docente, self.cid, csv_coma.encode(), nombre="otra.csv")
        self.assertEqual(r["creados"], 1)

    def test_archivos_invalidos(self):
        casos = [
            (b"no es excel", "x.xlsx"), (b"a,b\n1,2\n", "x.csv"), (b"", "x.csv"), (b"zzz", "x.txt"),
            (self.xlsx_estudiantes([], encabezados=("documento", "nombre")), "x.xlsx"),
        ]
        for contenido, nombre in casos:
            with self.subTest(nombre=nombre, inicio=contenido[:6]):
                r = self.subir_estudiantes(self.docente, self.cid, contenido, nombre=nombre, expected=400)
                self.assertIsInstance(r["detail"], str)

    def test_maximo_500_filas(self):
        filas = [["1", "A", "B", None, None] for _ in range(501)]
        r = self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes(filas), expected=400)
        self.assertIn("500", r["detail"])
        # 500 filas con datos (todas inválidas, no crea cuentas) sí se procesan
        r = self.subir_estudiantes(self.docente, self.cid, self.xlsx_estudiantes(filas[:500]))
        self.assertEqual((r["total_filas"], len(r["errores"])), (500, 500))

    def test_permisos_y_estado_del_curso(self):
        contenido = self.xlsx_estudiantes([["1710034065", "María", "Pérez", None, None]])
        otro = self.crear_cuenta("profe_b")
        self.subir_estudiantes(otro, self.cid, contenido, expected=403)
        est = self.registrar("ana")
        self.subir_estudiantes(est["token"], self.cid, contenido, expected=403)
        self.subir_estudiantes(self.docente, 9999, contenido, expected=404)
        admin = self.crear_cuenta("jefe", role="admin")
        self.assertEqual(self.subir_estudiantes(admin, self.cid, contenido)["creados"], 1)
        self.client.delete(f"/docente/cursos/{self.cid}", headers=self.h(self.docente))
        self.subir_estudiantes(self.docente, self.cid, contenido, expected=409)
        self.assertEqual(self.client.get(f"/docente/cursos/{self.cid}/estudiantes/plantilla").status_code, 401)

    def test_texto_con_formula_no_se_ejecuta_en_las_credenciales(self):
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.append(["cedula", "nombres", "apellidos"])
        hoja.append(["1710034065", "x", "Pérez"])
        hoja["B2"].value = "=1+1"
        hoja["B2"].data_type = "s"  # texto literal que empieza con "=" (no una fórmula)
        buffer = io.BytesIO()
        libro.save(buffer)
        r = self.subir_estudiantes(self.docente, self.cid, buffer.getvalue())
        self.assertEqual(r["creados"], 1, r)
        d = self.client.get(f"/docente/cargas-estudiantes/{r['credenciales_id']}/credenciales", headers=self.h(self.docente))
        celda = openpyxl.load_workbook(io.BytesIO(d.content)).active["B2"]
        self.assertEqual((celda.value, celda.data_type), ("=1+1", "s"))
