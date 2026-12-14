"""Integraciones (Kahoot/Quizizz/Classcraft): apagadas por defecto, controladas por el admin, el estudiante
se identifica por usuario o cédula. También la migración idempotente de las columnas nuevas."""
import unittest
from datetime import datetime, timedelta

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from base_api import ApiTestCase
from database import Base
from models import AccountUser, AttemptHistory, IntegrationToken

PLATAFORMAS = {
    "kahoot": ("/integraciones/kahoot/webhook", {"score": 80, "materia": "Mat", "tema": "Sumas", "errors": ["suma"]}),
    "quizizz": ("/integraciones/quizizz/webhook", {"score": 70, "materia": "Cien", "tema": "Celula", "quiz_id": "q1"}),
    "classcraft": ("/integraciones/classcraft/resultado", {"score": 90, "topic": "Fracciones"}),
}


class IntegracionesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.crear_cuenta("jefe", role="admin")
        self.ana = self.registrar("ana", nombre="Ana Pérez")
        with self.factory() as db:
            db.query(AccountUser).filter(AccountUser.username == "ana").first().cedula = "1710034065"
            db.commit()

    def habilitar(self, plataforma, valor=True):
        r = self.client.put(f"/admin/integraciones/{plataforma}", headers=self.h(self.admin), json={"habilitada": valor})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def token(self, ttl=24):
        r = self.client.post("/admin/integraciones/tokens", headers=self.h(self.admin), json={"label": "n8n", "ttl_horas": ttl})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def enviar(self, plataforma, token, expected=200, **datos):
        ruta, base = PLATAFORMAS[plataforma]
        headers = {"X-Role-Token": token} if token else {}
        r = self.client.post(ruta, headers=headers, json={**base, **datos})
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def intentos(self):
        with self.factory() as db:
            return db.query(AttemptHistory).all()

    # ---------- admin ----------

    def test_listado_apagado_por_defecto_con_notas_honestas(self):
        r = self.client.get("/admin/integraciones", headers=self.h(self.admin))
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual([d["plataforma"] for d in datos], ["kahoot", "quizizz", "classcraft"])
        for d in datos:
            with self.subTest(d["plataforma"]):
                self.assertFalse(d["habilitada"])
                self.assertTrue(d["requiere_plan_pago"])
                self.assertEqual(d["endpoint"], PLATAFORMAS[d["plataforma"]][0])
                self.assertTrue(d["nota"] and d["nombre"])
                self.assertTrue(d["formato_payload"].get("usuario") or d["formato_payload"].get("cedula"))
        kahoot = datos[0]
        self.assertIn("Enterprise", kahoot["nota"])
        self.assertIn("OAuth2", kahoot["nota"])

    def test_toggle_persiste_y_valida(self):
        self.assertTrue(self.habilitar("kahoot")["habilitada"])
        self.assertEqual({d["plataforma"]: d["habilitada"] for d in self.client.get("/admin/integraciones", headers=self.h(self.admin)).json()},
                         {"kahoot": True, "quizizz": False, "classcraft": False})
        self.assertFalse(self.habilitar("kahoot", False)["habilitada"])
        r = self.client.put("/admin/integraciones/zoom", headers=self.h(self.admin), json={"habilitada": True})
        self.assertEqual(r.status_code, 404)

    def test_solo_el_admin_administra(self):
        docente = self.crear_cuenta("profe")
        for token in (docente, self.ana["token"]):
            h = self.h(token)
            self.assertEqual(self.client.get("/admin/integraciones", headers=h).status_code, 403)
            self.assertEqual(self.client.put("/admin/integraciones/kahoot", headers=h, json={"habilitada": True}).status_code, 403)
            self.assertEqual(self.client.get("/admin/integraciones/tokens", headers=h).status_code, 403)
            self.assertEqual(self.client.post("/admin/integraciones/tokens", headers=h, json={"label": "x", "ttl_horas": 1}).status_code, 403)
        self.assertEqual(self.client.get("/admin/integraciones").status_code, 401)

    def test_crud_de_tokens(self):
        creado = self.token()
        self.assertTrue(creado["token"])
        lista = self.client.get("/admin/integraciones/tokens", headers=self.h(self.admin)).json()
        self.assertEqual(len(lista), 1)
        self.assertNotIn("token", lista[0])
        self.assertEqual((lista[0]["revocado"], lista[0]["expirado"]), (False, False))
        r = self.client.patch(f"/admin/integraciones/tokens/{creado['id']}", headers=self.h(self.admin), json={"revocado": True})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.client.get("/admin/integraciones/tokens", headers=self.h(self.admin)).json()[0]["revocado"])
        self.assertEqual(self.client.patch("/admin/integraciones/tokens/999", headers=self.h(self.admin), json={"revocado": True}).status_code, 404)
        # Revocation is final: asking to reactivate is rejected and the token stays revoked.
        r = self.client.patch(f"/admin/integraciones/tokens/{creado['id']}", headers=self.h(self.admin), json={"revocado": False})
        self.assertEqual(r.status_code, 422)
        self.assertTrue(self.client.get("/admin/integraciones/tokens", headers=self.h(self.admin)).json()[0]["revocado"])

    # ---------- webhooks ----------

    def test_plataforma_deshabilitada_responde_403_aun_con_token_valido(self):
        token = self.token()["token"]
        for plataforma, nombre in (("kahoot", "Kahoot"), ("quizizz", "Quizizz"), ("classcraft", "Classcraft")):
            with self.subTest(plataforma):
                for t in (token, None):  # se revisa antes que el token
                    r = self.enviar(plataforma, t, expected=403, usuario="ana")
                    self.assertEqual(r, {"detail": f"La integración con {nombre} está deshabilitada"})
        self.assertEqual(self.intentos(), [])

    def test_habilitada_exige_token_valido(self):
        self.habilitar("kahoot")
        self.enviar("kahoot", None, expected=401, usuario="ana")
        self.enviar("kahoot", "inventado", expected=401, usuario="ana")
        creado = self.token()
        self.client.patch(f"/admin/integraciones/tokens/{creado['id']}", headers=self.h(self.admin), json={"revocado": True})
        self.enviar("kahoot", creado["token"], expected=401, usuario="ana")
        with self.factory() as db:  # vencido
            nuevo = self.token()
            db.query(IntegrationToken).filter(IntegrationToken.id == nuevo["id"]).first().expira_en = datetime.utcnow() - timedelta(hours=1)
            db.commit()
        self.enviar("kahoot", nuevo["token"], expected=401, usuario="ana")
        # un token de sesión normal no sirve como token de integración
        self.enviar("kahoot", self.admin, expected=401, usuario="ana")
        self.assertEqual(self.intentos(), [])

    def test_cada_plataforma_crea_un_intento_con_su_origen(self):
        token = self.token()["token"]
        for plataforma in PLATAFORMAS:
            self.habilitar(plataforma)
        for plataforma in PLATAFORMAS:
            with self.subTest(plataforma):
                r = self.enviar(plataforma, token, usuario="ANA")  # usuario sin distinguir mayúsculas
                self.assertEqual((r["plataforma"], r["origen"], r["student_id"], r["usuario"]), (plataforma, plataforma, "est-ana", "ana"))
                self.assertIn("mensaje", r)
                self.assertGreater(r["puntos_obtenidos"], 0)
        intentos = self.intentos()
        self.assertEqual(sorted(i.origen for i in intentos), ["classcraft", "kahoot", "quizizz"])
        self.assertTrue(all(i.student_id == "est-ana" for i in intentos))
        kahoot = next(i for i in intentos if i.origen == "kahoot")
        self.assertEqual((kahoot.puntaje, kahoot.materia, kahoot.tema), (80, "Mat", "Sumas"))
        # los puntos y la analítica del estudiante se actualizaron por el pipeline común
        self.assertGreater(self.client.get("/estudiante/estadisticas", headers=self.h(self.ana["token"])).json()["perfil"]["puntos_totales"], 0)

    def test_identificacion_por_cedula(self):
        self.habilitar("quizizz")
        r = self.enviar("quizizz", self.token()["token"], cedula="1710034065")
        self.assertEqual(r["student_id"], "est-ana")
        r = self.enviar("quizizz", self.token()["token"], cedula=" 1710034065 ")
        self.assertEqual(r["usuario"], "ana")

    def test_estudiante_desconocido_o_sin_identificar_es_422(self):
        self.habilitar("kahoot")
        token = self.token()["token"]
        for datos in ({"usuario": "nadie"}, {"cedula": "1713175071"}, {"usuario": "jefe"}):  # jefe = admin, no estudiante
            with self.subTest(datos=datos):
                r = self.enviar("kahoot", token, expected=422, **datos)
                self.assertIn("estudiante", r["detail"])
        r = self.enviar("kahoot", token, expected=422)  # sin usuario ni cédula
        self.assertIn("usuario o la cédula", str(r["detail"]))
        self.enviar("kahoot", token, expected=422, usuario="ana", score=150)
        self.assertEqual(self.intentos(), [])

    def test_event_id_hace_idempotente_el_envio(self):
        self.habilitar("kahoot")
        token = self.token()["token"]
        primero = self.enviar("kahoot", token, usuario="ana", event_id="ev-1")
        segundo = self.enviar("kahoot", token, usuario="ana", event_id="ev-1")
        self.assertEqual(primero["puntos_obtenidos"], segundo["puntos_obtenidos"])
        self.assertEqual(len(self.intentos()), 1)
        self.assertEqual(self.intentos()[0].external_event_id, "kahoot:ev-1")
        self.enviar("kahoot", token, expected=409, usuario="ana", event_id="ev-1", score=10)  # mismo id, otros datos
        self.enviar("kahoot", token, usuario="ana", event_id="ev-2")
        self.assertEqual(len(self.intentos()), 2)

    def test_deshabilitar_corta_el_envio(self):
        self.habilitar("classcraft")
        token = self.token()["token"]
        self.enviar("classcraft", token, usuario="ana")
        self.habilitar("classcraft", False)
        self.enviar("classcraft", token, expected=403, usuario="ana")


class MigracionTests(unittest.TestCase):
    """Una BD vieja (sin cursos ni columnas nuevas) se migra al arrancar, y repetirlo no rompe nada."""

    def _bd_vieja(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        with engine.begin() as c:
            c.execute(text(
                "CREATE TABLE account_users (id INTEGER PRIMARY KEY, username VARCHAR UNIQUE, password_hash VARCHAR, "
                "password_salt VARCHAR, role VARCHAR, activo BOOLEAN, creado_en TIMESTAMP)"
            ))
            c.execute(text(
                "CREATE TABLE game_sessions (id VARCHAR PRIMARY KEY, creado_por VARCHAR NOT NULL, estado VARCHAR, "
                "pregunta_actual_index INTEGER, creado_en TIMESTAMP)"
            ))
            c.execute(text("INSERT INTO account_users (username, password_hash, password_salt, role, activo) VALUES ('viejo','h','s','estudiante',1)"))
            c.execute(text("INSERT INTO game_sessions (id, creado_por, estado) VALUES ('123456','profe','lobby')"))
        return engine

    def test_migra_columnas_tablas_e_indice_unico(self):
        engine = self._bd_vieja()
        for _ in range(2):  # idempotente
            Base.metadata.create_all(engine)
        insp = inspect(engine)
        self.assertTrue({"cedula", "correo", "debe_cambiar_password"} <= {c["name"] for c in insp.get_columns("account_users")})
        self.assertIn("curso_id", {c["name"] for c in insp.get_columns("game_sessions")})
        self.assertTrue({"cursos", "matriculas", "integration_tokens"} <= set(insp.get_table_names()))
        with engine.begin() as c:
            self.assertEqual(c.execute(text("SELECT username, cedula, debe_cambiar_password FROM account_users")).all(), [("viejo", None, None)])
            c.execute(text("INSERT INTO account_users (username, role, cedula) VALUES ('a','estudiante','111')"))
            c.execute(text("INSERT INTO account_users (username, role) VALUES ('b','estudiante')"))  # varios NULL conviven
            c.execute(text("INSERT INTO account_users (username, role) VALUES ('c','estudiante')"))
        with self.assertRaises(IntegrityError):
            with engine.begin() as c:
                c.execute(text("INSERT INTO account_users (username, role, cedula) VALUES ('d','estudiante','111')"))
        engine.dispose()
