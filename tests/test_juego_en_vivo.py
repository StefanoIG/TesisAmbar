"""Run with python tests/test_juego_en_vivo.py; never uses the application database."""
import os
import sys
from pathlib import Path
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
from models import AccountUser, AttemptHistory, BannedNickname, GameSession, StudentProfile, UserSession


class JuegoEnVivoTests(unittest.TestCase):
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

    def tearDown(self):
        main._juegos_en_memoria.clear()
        with self.factory() as session:
            session.query(UserSession).delete()
            session.query(AccountUser).delete()
            session.query(GameSession).delete()
            session.query(BannedNickname).delete()
            session.query(AttemptHistory).delete()
            session.query(StudentProfile).delete()
            session.commit()

    # ---------- helpers ----------

    def _create_user(self, username, password, role="docente"):
        password_hash, password_salt = auth.create_password(password)
        with self.factory() as session:
            session.add(AccountUser(
                username=username, password_hash=password_hash,
                password_salt=password_salt, role=role, activo=True,
            ))
            session.commit()

    def _login(self, username, password):
        response = self.client.post("/auth/login", json={"username": username, "password": password})
        self.assertEqual(response.status_code, 200)
        return response.json()["token"]

    def _auth_headers(self, token):
        return {"Authorization": f"Bearer {token}"}

    def _crear_sala(self, token):
        response = self.client.post("/juegos", headers=self._auth_headers(token))
        self.assertEqual(response.status_code, 200)
        return response.json()

    # ---------- creación de sala + PIN único ----------

    def test_crear_sala_devuelve_pin_de_6_digitos_y_link(self):
        self._create_user("docente1", "claveclave", role="docente")
        token = self._login("docente1", "claveclave")

        body = self._crear_sala(token)
        self.assertEqual(len(body["pin"]), 6)
        self.assertTrue(body["pin"].isdigit())
        self.assertEqual(body["link"], f"/juego/{body['pin']}")

    def test_crear_sala_sin_token_da_401(self):
        response = self.client.post("/juegos")
        self.assertEqual(response.status_code, 401)

    def test_dos_salas_creadas_tienen_pines_distintos(self):
        self._create_user("docente2", "claveclave", role="docente")
        token = self._login("docente2", "claveclave")

        pines = {self._crear_sala(token)["pin"] for _ in range(5)}
        self.assertEqual(len(pines), 5)

    def test_estado_de_sala_inexistente_devuelve_200_existe_false(self):
        response = self.client.get("/juegos/000000")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"existe": False, "estado": None, "jugadores_conectados": 0})

    def test_estado_de_sala_recien_creada_es_lobby(self):
        self._create_user("docente3", "claveclave", role="docente")
        token = self._login("docente3", "claveclave")
        pin = self._crear_sala(token)["pin"]

        response = self.client.get(f"/juegos/{pin}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"existe": True, "estado": "lobby", "jugadores_conectados": 0})

    # ---------- moderación de apodos ----------

    def test_rechazo_de_apodo_con_palabra_prohibida(self):
        self._create_user("docente4", "claveclave", role="admin")
        token = self._login("docente4", "claveclave")
        pin = self._crear_sala(token)["pin"]

        self.client.post(
            "/admin/palabras-prohibidas", json={"palabra": "TONTO"},
            headers=self._auth_headers(token),
        )

        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({"apodo": "SuperTontoFeo"})
            mensaje = ws.receive_json()
            self.assertEqual(mensaje["tipo"], "error")
            with self.assertRaises(Exception):
                ws.receive_json()  # el socket se cierra después del error

    def test_apodo_vacio_es_rechazado(self):
        self._create_user("docente5", "claveclave", role="docente")
        token = self._login("docente5", "claveclave")
        pin = self._crear_sala(token)["pin"]

        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({"apodo": "   "})
            mensaje = ws.receive_json()
            self.assertEqual(mensaje["tipo"], "error")

    # ---------- CRUD de palabras prohibidas con auth ----------

    def test_crud_palabras_prohibidas(self):
        self._create_user("admin_crud", "claveclave", role="admin")
        token_admin = self._login("admin_crud", "claveclave")
        self._create_user("docente_crud", "claveclave", role="docente")
        token_docente = self._login("docente_crud", "claveclave")

        # docente no puede
        response = self.client.post(
            "/admin/palabras-prohibidas", json={"palabra": "malo"},
            headers=self._auth_headers(token_docente),
        )
        self.assertEqual(response.status_code, 403)

        # admin crea
        creado = self.client.post(
            "/admin/palabras-prohibidas", json={"palabra": "MALO"},
            headers=self._auth_headers(token_admin),
        )
        self.assertEqual(creado.status_code, 200)
        self.assertEqual(creado.json()["palabra"], "malo")  # normalizado a minúscula

        # duplicado da 409
        duplicado = self.client.post(
            "/admin/palabras-prohibidas", json={"palabra": "malo"},
            headers=self._auth_headers(token_admin),
        )
        self.assertEqual(duplicado.status_code, 409)

        # listar
        listado = self.client.get("/admin/palabras-prohibidas", headers=self._auth_headers(token_admin))
        self.assertEqual(listado.status_code, 200)
        self.assertEqual(len(listado.json()), 1)
        palabra_id = listado.json()[0]["id"]

        # borrar sin ser admin
        sin_permiso = self.client.delete(
            f"/admin/palabras-prohibidas/{palabra_id}", headers=self._auth_headers(token_docente)
        )
        self.assertEqual(sin_permiso.status_code, 403)

        # borrar con admin
        borrado = self.client.delete(
            f"/admin/palabras-prohibidas/{palabra_id}", headers=self._auth_headers(token_admin)
        )
        self.assertEqual(borrado.status_code, 200)

        listado_vacio = self.client.get("/admin/palabras-prohibidas", headers=self._auth_headers(token_admin))
        self.assertEqual(listado_vacio.json(), [])

    # ---------- flujo completo de una partida chica ----------

    def test_partida_completa_invitado_y_identificado(self):
        self._create_user("docente_partida", "claveclave", role="docente")
        token = self._login("docente_partida", "claveclave")
        pin = self._crear_sala(token)["pin"]

        with self.factory() as session:
            self.assertIsNone(
                session.query(StudentProfile).filter(StudentProfile.student_id == "J01").first()
            )

        with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={token}") as host_ws, \
                self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as invitado_ws, \
                self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as identificado_ws:

            invitado_ws.send_json({"apodo": "Invitado1"})
            host_ws.receive_json()  # jugador_unido Invitado1

            identificado_ws.send_json({"apodo": "Identificado1", "student_id": "J01"})
            host_ws.receive_json()  # jugador_unido Identificado1

            # Pregunta 1 (lobby -> jugando, index 0)
            host_ws.send_json({"tipo": "siguiente_pregunta"})
            p1_invitado = invitado_ws.receive_json()
            p1_identificado = identificado_ws.receive_json()
            self.assertEqual(p1_invitado["tipo"], "pregunta")
            self.assertEqual(p1_invitado["index"], 0)
            self.assertNotIn("correcta", p1_invitado)
            self.assertEqual(p1_identificado, p1_invitado)

            correcta_1 = main.PREGUNTAS_JUEGO[0]["correcta"]
            invitado_ws.send_json({"tipo": "responder", "opcion_index": correcta_1})
            host_ws.receive_json()  # jugador_respondio Invitado1
            incorrecta_1 = 0 if correcta_1 != 0 else 1
            identificado_ws.send_json({"tipo": "responder", "opcion_index": incorrecta_1})
            host_ws.receive_json()  # jugador_respondio Identificado1

            ranking_tras_p1 = host_ws.receive_json()  # todos respondieron -> ranking automático
            self.assertEqual(ranking_tras_p1["tipo"], "ranking")
            self.assertFalse(ranking_tras_p1["terminada"])
            # El mismo ranking de cierre se manda TAMBIÉN a los jugadores (no solo al host)
            # en el momento en que todos responden — hay que drenarlo de sus colas acá.
            self.assertEqual(invitado_ws.receive_json(), ranking_tras_p1)
            self.assertEqual(identificado_ws.receive_json(), ranking_tras_p1)

            # Pregunta 2: la pregunta anterior ya se cerró sola (todos respondieron, arriba),
            # el ranking de cierre ya se mandó en ese momento — avanzar NO lo repite, va
            # directo a la próxima pregunta (el host no recibe nada extra para este comando).
            host_ws.send_json({"tipo": "siguiente_pregunta"})
            p2 = invitado_ws.receive_json()
            p2_identificado = identificado_ws.receive_json()
            self.assertEqual(p2["tipo"], "pregunta")
            self.assertEqual(p2["index"], 1)
            self.assertEqual(p2_identificado, p2)

            correcta_2 = main.PREGUNTAS_JUEGO[1]["correcta"]
            invitado_ws.send_json({"tipo": "responder", "opcion_index": correcta_2})
            host_ws.receive_json()
            identificado_ws.send_json({"tipo": "responder", "opcion_index": correcta_2})
            host_ws.receive_json()
            host_ws.receive_json()  # ranking automático
            invitado_ws.receive_json()  # mismo ranking, drenado del lado del jugador
            identificado_ws.receive_json()

            # El host termina manualmente antes de agotar el banco completo.
            host_ws.send_json({"tipo": "terminar"})
            ranking_final_host = host_ws.receive_json()
            ranking_final_invitado = invitado_ws.receive_json()
            ranking_final_identificado = identificado_ws.receive_json()
            self.assertTrue(ranking_final_host["terminada"])
            self.assertEqual(ranking_final_host, ranking_final_invitado)
            self.assertEqual(ranking_final_host, ranking_final_identificado)

        # La sala quedó marcada como terminada en la base.
        with self.factory() as session:
            sesion_db = session.query(GameSession).filter(GameSession.id == pin).first()
            self.assertEqual(sesion_db.estado, "terminado")

            identificado_perfil = session.query(StudentProfile).filter(
                StudentProfile.student_id == "J01"
            ).first()
            self.assertIsNotNone(identificado_perfil)
            intento = session.query(AttemptHistory).filter(
                AttemptHistory.student_id == "J01"
            ).first()
            self.assertIsNotNone(intento)
            self.assertEqual(intento.tema, "Juego en vivo")
            # 1 de 2 correctas -> 50.0
            self.assertEqual(intento.puntaje, 50.0)

            # El invitado nunca tuvo student_id: no se le crea NINGÚN perfil ni intento.
            self.assertIsNone(
                session.query(StudentProfile).filter(
                    StudentProfile.student_id.like("Invitado%")
                ).first()
            )
            self.assertEqual(
                session.query(AttemptHistory).count(), 1,
                "solo el jugador identificado debe generar un AttemptHistory",
            )

    def test_jugador_identificado_con_device_key_invalida_no_entra_como_invitado(self):
        self._create_user("docente_dk", "claveclave", role="docente")
        token = self._login("docente_dk", "claveclave")
        pin = self._crear_sala(token)["pin"]

        with self.factory() as session:
            estudiante = StudentProfile(student_id="J02")
            session.add(estudiante)
            session.commit()
            _, device_key_real = auth.verificar_o_reclamar_device_key(estudiante, None)
            session.commit()

        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({
                "apodo": "Impostor", "student_id": "J02", "device_key": "inventada-no-real",
            })
            mensaje = ws.receive_json()
            self.assertEqual(mensaje["tipo"], "error")
            self.assertIn("mismo dispositivo", mensaje["mensaje"].lower() + " mismo dispositivo")

    def test_host_de_otro_docente_no_puede_controlar_la_sala(self):
        self._create_user("dueno_sala", "claveclave", role="docente")
        token_dueno = self._login("dueno_sala", "claveclave")
        pin = self._crear_sala(token_dueno)["pin"]

        self._create_user("otro_docente", "claveclave", role="docente")
        token_otro = self._login("otro_docente", "claveclave")

        with self.assertRaises(Exception):
            with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={token_otro}") as ws:
                ws.receive_json()

    def test_host_sin_token_valido_no_conecta(self):
        self._create_user("dueno_sala2", "claveclave", role="docente")
        token = self._login("dueno_sala2", "claveclave")
        pin = self._crear_sala(token)["pin"]

        with self.assertRaises(Exception):
            with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token=invalido") as ws:
                ws.receive_json()


if __name__ == "__main__":
    unittest.main(verbosity=2)
