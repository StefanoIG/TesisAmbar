"""Run with python tests/test_juego_en_vivo.py; never uses the application database."""
import json
import os
import sys
from pathlib import Path
import time
import unittest
from contextlib import contextmanager
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"
os.environ["CORS_ORIGINS"] = "http://localhost:5500"

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
import cuestionarios
import main
from database import Base, get_db
from models import (
    AccountUser, AttemptHistory, BannedNickname, Cuestionario, GameSession, ParticipacionJuego,
    PreguntaCuestionario, RespuestaJuego, StudentProfile, UserSession,
)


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
        # `with TestClient` = UN solo event loop compartido por todas las conexiones (como en
        # producción) y que sigue vivo cuando una conexión se cierra: necesario para probar
        # timers (vencimiento de pregunta, gracia del host). El startup real (init_db sobre la
        # BD de la app) se neutraliza para no tocar students.db.
        cls._patches = [
            mock.patch.object(main, "init_db"),
            mock.patch.object(main, "SessionLocal", cls.factory),
            mock.patch.object(main.auth, "seed_admin_if_needed"),
        ]
        for patcher in cls._patches:
            patcher.start()
        cls.client = TestClient(main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        for patcher in cls._patches:
            patcher.stop()
        main.app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self):
        main.reset_rate_limiter()
        rl = mock.patch.dict(os.environ, {"RATE_LIMIT_ENABLED": "0"})
        rl.start()
        self.addCleanup(rl.stop)
        self.addCleanup(main.reset_rate_limiter)

    def tearDown(self):
        main._juegos_en_memoria.clear()
        with self.factory() as session:
            session.query(RespuestaJuego).delete()
            session.query(ParticipacionJuego).delete()
            session.query(PreguntaCuestionario).delete()
            session.query(Cuestionario).delete()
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

    def _cuestionario_ejemplo_id(self):
        with self.factory() as session:
            cuestionarios.seed_cuestionario_ejemplo(session)
            return session.query(Cuestionario).filter(Cuestionario.es_ejemplo.is_(True)).first().id

    def _registrar_estudiante(self, usuario, nombre="Estudiante Prueba"):
        """Registra un estudiante y devuelve su token de sesión (el que se manda como `token` al WS)."""
        response = self.client.post(
            "/auth/registro", json={"nombre": nombre, "usuario": usuario, "password": "secreto1"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["token"]

    def _crear_sala(self, token, **body):
        body.setdefault("cuestionario_id", self._cuestionario_ejemplo_id())
        body.setdefault("permitir_invitados", True)
        response = self.client.post("/juegos", headers=self._auth_headers(token), json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _docente_y_sala(self, username, **body):
        self._create_user(username, "claveclave", role="docente")
        token = self._login(username, "claveclave")
        return token, self._crear_sala(token, **body)["pin"]

    @contextmanager
    def _host(self, pin, token):
        """Host conectado; ya consumido su `estado` inicial (queda en `ws.estado_inicial`)."""
        with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={token}") as ws:
            ws.estado_inicial = ws.receive_json()
            yield ws

    @contextmanager
    def _jugador(self, pin, apodo, host=None, **extra):
        """Jugador unido; consumidos `bienvenida` y `estado` (en `ws.bienvenida`/`ws.estado`).
        Si se pasa `host`, también consume `jugador_unido` + `jugadores` (o solo `jugadores`
        si es una reconexión) del lado del host."""
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({"apodo": apodo, **extra})
            ws.bienvenida = ws.receive_json()
            ws.estado = ws.receive_json()
            if host is not None:
                if "jugador_token" not in extra:
                    self.assertEqual(host.receive_json()["tipo"], "jugador_unido")
                self.assertEqual(host.receive_json()["tipo"], "jugadores")
            yield ws

    def _sala_db_estado(self, pin):
        with self.factory() as session:
            return session.query(GameSession).filter(GameSession.id == pin).first().estado

    def _siguiente(self, host):
        """Advance to the next question; the host must receive the same `pregunta` payload."""
        host.send_json({"tipo": "siguiente_pregunta"})
        pregunta = host.receive_json()
        self.assertEqual(pregunta["tipo"], "pregunta")
        self.assertNotIn("correcta", pregunta)
        return pregunta

    def _responder(self, ws, host, opcion):
        ws.send_json({"tipo": "responder", "opcion_index": opcion})
        self.assertEqual(host.receive_json()["tipo"], "jugador_respondio")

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
        self.assertEqual(response.json(), {
            "existe": False, "estado": None, "jugadores_conectados": 0,
            "titulo": None, "permitir_invitados": False, "curso_nombre": None,
        })

    def test_estado_de_sala_recien_creada_es_lobby(self):
        self._create_user("docente3", "claveclave", role="docente")
        token = self._login("docente3", "claveclave")
        pin = self._crear_sala(token)["pin"]

        response = self.client.get(f"/juegos/{pin}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "existe": True, "estado": "lobby", "jugadores_conectados": 0,
            "titulo": "Cuestionario de ejemplo", "permitir_invitados": True, "curso_nombre": None,
        })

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

        token_j01 = self._registrar_estudiante("j01")

        with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={token}") as host_ws, \
                self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as invitado_ws, \
                self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as identificado_ws:

            host_ws.receive_json()  # estado inicial del host

            invitado_ws.send_json({"apodo": "Invitado1"})
            self.assertEqual(invitado_ws.receive_json()["tipo"], "bienvenida")
            self.assertEqual(invitado_ws.receive_json()["tipo"], "estado")
            host_ws.receive_json()  # jugador_unido Invitado1
            host_ws.receive_json()  # jugadores

            identificado_ws.send_json({"apodo": "Identificado1", "token": token_j01})
            self.assertEqual(identificado_ws.receive_json()["tipo"], "bienvenida")
            self.assertEqual(identificado_ws.receive_json()["tipo"], "estado")
            host_ws.receive_json()  # jugador_unido Identificado1
            host_ws.receive_json()  # jugadores

            # Pregunta 1 (lobby -> jugando, index 0)
            p1_host = self._siguiente(host_ws)
            p1_invitado = invitado_ws.receive_json()
            p1_identificado = identificado_ws.receive_json()
            self.assertEqual(p1_host, p1_invitado)
            self.assertEqual(p1_invitado["tipo"], "pregunta")
            self.assertEqual(p1_invitado["index"], 0)
            self.assertNotIn("correcta", p1_invitado)
            self.assertEqual(p1_identificado, p1_invitado)

            correcta_1 = cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"]
            invitado_ws.send_json({"tipo": "responder", "opcion_index": correcta_1})
            host_ws.receive_json()  # jugador_respondio Invitado1
            incorrecta_1 = 0 if correcta_1 != 0 else 1
            identificado_ws.send_json({"tipo": "responder", "opcion_index": incorrecta_1})
            host_ws.receive_json()  # jugador_respondio Identificado1

            ranking_tras_p1 = host_ws.receive_json()  # todos respondieron -> ranking automático
            self.assertEqual(ranking_tras_p1["tipo"], "ranking")
            self.assertFalse(ranking_tras_p1["terminada"])
            self.assertEqual(ranking_tras_p1["pregunta_index"], 0)
            self.assertEqual(ranking_tras_p1["correcta_index"], correcta_1)
            # El mismo ranking de cierre se manda TAMBIÉN a los jugadores (no solo al host)
            # en el momento en que todos responden — hay que drenarlo de sus colas acá.
            self.assertEqual(invitado_ws.receive_json(), ranking_tras_p1)
            self.assertEqual(identificado_ws.receive_json(), ranking_tras_p1)

            # Pregunta 2: la pregunta anterior ya se cerró sola (todos respondieron, arriba),
            # el ranking de cierre ya se mandó en ese momento — avanzar NO lo repite, va
            # directo a la próxima pregunta (el host recibe solo la nueva pregunta).
            self._siguiente(host_ws)
            p2 = invitado_ws.receive_json()
            p2_identificado = identificado_ws.receive_json()
            self.assertEqual(p2["tipo"], "pregunta")
            self.assertEqual(p2["index"], 1)
            self.assertEqual(p2_identificado, p2)

            correcta_2 = cuestionarios.PREGUNTAS_EJEMPLO[1]["correcta_index"]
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
            self.assertEqual(ranking_final_host["resultados_guardados"], 1)  # solo el identificado

        # La sala quedó marcada como terminada en la base.
        with self.factory() as session:
            sesion_db = session.query(GameSession).filter(GameSession.id == pin).first()
            self.assertEqual(sesion_db.estado, "terminado")

            identificado_perfil = session.query(StudentProfile).filter(
                StudentProfile.student_id == "est-j01"
            ).first()
            self.assertIsNotNone(identificado_perfil)
            intento = session.query(AttemptHistory).filter(
                AttemptHistory.student_id == "est-j01"
            ).first()
            self.assertIsNotNone(intento)
            self.assertEqual(intento.tema, "General")  # materia del cuestionario
            self.assertEqual(intento.origen, "juego_en_vivo")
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

    def test_jugador_con_token_de_sesion_invalido_no_entra_como_invitado(self):
        token, pin = self._docente_y_sala("docente_tk")
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({"apodo": "Impostor", "token": "inventado-no-real"})
            mensaje = ws.receive_json()
            self.assertEqual(mensaje["tipo"], "error")
            self.assertIn("sesión", mensaje["mensaje"])
            with self.assertRaises(Exception):
                ws.receive_json()

    def _assert_host_rechazado(self, url, mensaje):
        with self.client.websocket_connect(url) as ws:
            self.assertEqual(ws.receive_json(), {"tipo": "error", "mensaje": mensaje})
            with self.assertRaises(Exception):
                ws.receive_json()  # cierre 1008

    def test_host_de_otro_docente_no_puede_controlar_la_sala(self):
        _, pin = self._docente_y_sala("dueno_sala")
        self._create_user("otro_docente", "claveclave", role="docente")
        token_otro = self._login("otro_docente", "claveclave")
        self._assert_host_rechazado(f"/ws/juegos/{pin}/host?token={token_otro}", "La partida no existe")

    def test_host_sin_token_valido_no_conecta(self):
        _, pin = self._docente_y_sala("dueno_sala2")
        self._assert_host_rechazado(f"/ws/juegos/{pin}/host?token=invalido", "No autorizado")


    # ---------- sincronización de estado, errores previos al cierre ----------

    def test_host_recibe_estado_inicial_al_conectar(self):
        token, pin = self._docente_y_sala("doc_estado")
        with self._host(pin, token) as host:
            self.assertEqual(
                host.estado_inicial,
                {"tipo": "estado", "estado": "esperando", "pregunta": None, "ranking": [], "jugadores": []},
            )

    def test_jugador_recibe_bienvenida_con_token_y_estado(self):
        token, pin = self._docente_y_sala("doc_bienvenida")
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ws:
            self.assertEqual(ws.bienvenida["tipo"], "bienvenida")
            self.assertEqual(ws.bienvenida["apodo"], "Ana")
            self.assertTrue(ws.bienvenida["jugador_token"])
            self.assertEqual(
                ws.estado, {"tipo": "estado", "estado": "esperando", "pregunta": None,
                 "ranking": [{"apodo": "Ana", "puntaje": 0}]},
            )

    def test_host_recibe_lista_de_jugadores_al_unirse(self):
        token, pin = self._docente_y_sala("doc_lista")
        with self._host(pin, token) as host:
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
                ws.send_json({"apodo": "Ana"})
                self.assertEqual(host.receive_json(), {"tipo": "jugador_unido", "apodo": "Ana"})
                self.assertEqual(
                    host.receive_json(),
                    {"tipo": "jugadores", "jugadores": [{"apodo": "Ana", "conectado": True}]},
                )

    def test_apodo_duplicado_se_rechaza_sin_distinguir_mayusculas_ni_espacios(self):
        token, pin = self._docente_y_sala("doc_dup")
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host):
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws2:
                ws2.send_json({"apodo": "  aNA "})
                self.assertEqual(
                    ws2.receive_json(),
                    {"tipo": "error", "mensaje": "Ese apodo ya está en uso en esta partida"},
                )
                with self.assertRaises(Exception):
                    ws2.receive_json()

    def test_sala_inexistente_manda_error_antes_de_cerrar(self):
        with self.client.websocket_connect("/ws/juegos/999999/jugador") as ws:
            self.assertEqual(ws.receive_json(), {"tipo": "error", "mensaje": "La partida no existe"})
            with self.assertRaises(Exception):
                ws.receive_json()

    def test_sala_terminada_manda_error_antes_de_cerrar(self):
        token, pin = self._docente_y_sala("doc_fin")
        with self._host(pin, token) as host:
            host.send_json({"tipo": "terminar"})
            self.assertTrue(host.receive_json()["terminada"])
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            self.assertEqual(ws.receive_json(), {"tipo": "error", "mensaje": "La partida ya terminó"})
            with self.assertRaises(Exception):
                ws.receive_json()

    def test_host_sala_inexistente_manda_error(self):
        self._create_user("doc_ghost", "claveclave", role="docente")
        token = self._login("doc_ghost", "claveclave")
        self._assert_host_rechazado(f"/ws/juegos/999999/host?token={token}", "La partida no existe")

    # ---------- reconexión y desconexión ----------

    def test_reconexion_mismo_slot_sin_revalidar_apodo(self):
        token, pin = self._docente_y_sala("doc_reco2")
        with self._host(pin, token) as host:
            with self._jugador(pin, "Ana", host=host) as ana:
                jugador_token = ana.bienvenida["jugador_token"]
                with self._jugador(pin, "Beto", host=host):
                    self._siguiente(host)
                    ana.receive_json()  # pregunta
                    correcta = cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"]
                    self._responder(ana, host, correcta)
                    # Beto sigue sin responder: no cierra.
            # Ana se desconectó (Beto ya se había ido antes que ella al salir del `with` interno).
            # Drena el ruido de desconexiones del host hasta ver a Ana como no conectada.
            vistos = []
            while True:
                m = host.receive_json()
                vistos.append(m["tipo"])
                if m["tipo"] == "jugadores" and not any(j["conectado"] for j in m["jugadores"]):
                    break
            self.assertIn("jugador_salio", vistos)

            # Reconecta con token (apodo "Ana" ya existe en la sala: no debe contar como duplicado).
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ana2:
                ana2.send_json({"apodo": "Ana", "jugador_token": jugador_token})
                bienvenida = ana2.receive_json()
                self.assertEqual(bienvenida["tipo"], "bienvenida")
                self.assertEqual(bienvenida["jugador_token"], jugador_token)
                estado = ana2.receive_json()
                self.assertEqual(estado["estado"], "en_curso")
                # La pregunta se cerró al irse Beto (Ana, única conectada, ya había respondido);
                # Ana conserva su puntaje tras reconectar.
                self.assertIsNone(estado["pregunta"])
                ranking_ana = [r for r in estado["ranking"] if r["apodo"] == "Ana"][0]
                self.assertEqual(ranking_ana["puntaje"], 100)

    def test_estado_de_reconexion_incluye_pregunta_abierta_y_ya_respondio(self):
        token, pin = self._docente_y_sala("doc_reco3")
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ana, \
                self._jugador(pin, "Beto", host=host) as beto:
            jugador_token = ana.bienvenida["jugador_token"]
            self._siguiente(host)
            ana.receive_json()
            beto.receive_json()
            self._responder(ana, host, 0)

            # Segunda conexión con el token de Ana desplaza a la primera (misma identidad).
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ana2:
                ana2.send_json({"apodo": "Ana", "jugador_token": jugador_token})
                self.assertEqual(ana2.receive_json()["tipo"], "bienvenida")
                estado = ana2.receive_json()
                self.assertEqual(estado["estado"], "en_curso")
                self.assertEqual(estado["pregunta"]["index"], 0)
                self.assertTrue(estado["pregunta"]["ya_respondio"])
                self.assertNotIn("correcta", estado["pregunta"])
                self.assertEqual(estado["pregunta"]["tiempo_limite"], 20)
                self.assertLessEqual(estado["pregunta"]["tiempo_restante"], 20)
                # El host ve la reconexión como cambio de lista (no como jugador nuevo).
                m = host.receive_json()
                self.assertEqual(m["tipo"], "jugadores")

    def test_token_invalido_se_trata_como_union_nueva(self):
        token, pin = self._docente_y_sala("doc_tokbad")
        with self._host(pin, token) as host:
            with self._jugador(pin, "Ana", jugador_token="no-existe") as ws:
                self.assertNotEqual(ws.bienvenida["jugador_token"], "no-existe")
                self.assertEqual(host.receive_json(), {"tipo": "jugador_unido", "apodo": "Ana"})

    def test_desconexion_no_borra_jugador_y_persiste_resultado_identificado(self):
        token, pin = self._docente_y_sala("doc_persist")
        with self._host(pin, token) as host:
            with self._jugador(pin, "Ana", host=host, token=self._registrar_estudiante("p01")) as ana:
                with self._jugador(pin, "Beto", host=host) as beto:
                    self._siguiente(host)
                    ana.receive_json()
                    beto.receive_json()
                    self._responder(ana, host, cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"])
                    # Beto no respondió: no se cierra aún.
                # Beto se fue: queda marcado, y como Ana (única conectada) ya respondió, cierra.
                self.assertEqual(host.receive_json(), {"tipo": "jugador_salio", "apodo": "Beto"})
                lista = host.receive_json()
                self.assertEqual(
                    lista["jugadores"],
                    [{"apodo": "Ana", "conectado": True}, {"apodo": "Beto", "conectado": False}],
                )
                ranking = host.receive_json()
                self.assertEqual(ranking["tipo"], "ranking")
                self.assertFalse(ranking["terminada"])
                self.assertEqual(ana.receive_json(), ranking)
            # Ana también se desconecta: sigue en la sala (no se borra) y su resultado se persiste.
            while True:
                m = host.receive_json()
                if m["tipo"] == "jugadores" and not any(j["conectado"] for j in m["jugadores"]):
                    self.assertEqual(len(m["jugadores"]), 2)
                    break
            host.send_json({"tipo": "terminar"})
            final = host.receive_json()
            self.assertTrue(final["terminada"])
            self.assertEqual({j["apodo"] for j in final["jugadores"]}, {"Ana", "Beto"})

        with self.factory() as session:
            intento = session.query(AttemptHistory).filter(AttemptHistory.student_id == "est-p01").first()
            self.assertIsNotNone(intento)
            self.assertEqual(intento.puntaje, 100.0)

    # ---------- cierre de pregunta: una sola vez, respuestas tardías/duplicadas ----------

    def test_respuestas_duplicadas_y_tardias_se_ignoran(self):
        token, pin = self._docente_y_sala("doc_ign")
        correcta = cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"]
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ana, \
                self._jugador(pin, "Beto", host=host) as beto:
            self._siguiente(host)
            ana.receive_json()
            beto.receive_json()
            self._responder(ana, host, correcta)
            ana.send_json({"tipo": "responder", "opcion_index": correcta})  # duplicada: ignorada
            self._responder(beto, host, correcta)
            ranking = host.receive_json()
            self.assertEqual(ranking["tipo"], "ranking")
            self.assertEqual({j["apodo"]: j["puntaje"] for j in ranking["jugadores"]}, {"Ana": 100, "Beto": 100})
            self.assertEqual(ana.receive_json(), ranking)
            beto.receive_json()
            # Tardía (pregunta ya cerrada): ignorada, no suma ni notifica.
            ana.send_json({"tipo": "responder", "opcion_index": correcta})
            host.send_json({"tipo": "terminar"})
            final = host.receive_json()
            self.assertTrue(final["terminada"])
            self.assertEqual({j["apodo"]: j["puntaje"] for j in final["jugadores"]}, {"Ana": 100, "Beto": 100})

    # ---------- timer por pregunta ----------

    def test_crear_sala_valida_tiempo_por_pregunta(self):
        self._create_user("doc_t", "claveclave", role="docente")
        token = self._login("doc_t", "claveclave")
        for invalido in (4, 121):
            r = self.client.post(
                "/juegos", headers=self._auth_headers(token),
                json={"cuestionario_id": self._cuestionario_ejemplo_id(), "tiempo_por_pregunta": invalido},
            )
            self.assertEqual(r.status_code, 422)
        pin = self._crear_sala(token, tiempo_por_pregunta=45)["pin"]
        self.assertEqual(main._juegos_en_memoria[pin].tiempo_por_pregunta, 45)
        pin_default = self._crear_sala(token)["pin"]
        self.assertEqual(main._juegos_en_memoria[pin_default].tiempo_por_pregunta, 20)

    def test_pregunta_incluye_tiempo_limite(self):
        token, pin = self._docente_y_sala("doc_tl", tiempo_por_pregunta=30)
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ana:
            self._siguiente(host)
            self.assertEqual(ana.receive_json()["tiempo_limite"], 30)
            host.send_json({"tipo": "terminar"})

    def test_pregunta_se_cierra_sola_al_vencer_el_tiempo_una_sola_vez(self):
        token, pin = self._docente_y_sala("doc_venc", tiempo_por_pregunta=5)
        main._juegos_en_memoria[pin].tiempo_por_pregunta = 1  # el mínimo de la API es 5s; acá se acorta
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ana, \
                self._jugador(pin, "Beto", host=host) as beto:
            self._siguiente(host)
            p = ana.receive_json()
            self.assertEqual(p["tiempo_limite"], 1)
            beto.receive_json()
            self._responder(ana, host, cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"])  # Beto no responde

            inicio = time.monotonic()
            ranking = host.receive_json()  # lo emite el timer
            self.assertGreaterEqual(time.monotonic() - inicio, 0.3)
            self.assertEqual(ranking["tipo"], "ranking")
            self.assertEqual(ranking["pregunta_index"], 0)
            self.assertEqual(ranking["correcta_index"], cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"])
            self.assertEqual(ana.receive_json(), ranking)
            self.assertEqual(beto.receive_json(), ranking)

            # Respuesta tardía de Beto: ignorada. Y avanzar NO repite el ranking.
            beto.send_json({"tipo": "responder", "opcion_index": cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"]})
            self._siguiente(host)
            self.assertEqual(ana.receive_json()["index"], 1)
            self.assertEqual(beto.receive_json()["index"], 1)
            host.send_json({"tipo": "terminar"})
            final = host.receive_json()  # si hubiese un ranking duplicado, saldría acá primero
            self.assertTrue(final["terminada"])
            self.assertEqual({j["apodo"]: j["puntaje"] for j in final["jugadores"]}, {"Ana": 100, "Beto": 0})

    def test_timer_cancelado_si_la_pregunta_se_cierra_antes(self):
        token, pin = self._docente_y_sala("doc_cancel", tiempo_por_pregunta=5)
        sala = main._juegos_en_memoria[pin]
        sala.tiempo_por_pregunta = 1
        with self._host(pin, token) as host, self._jugador(pin, "Ana", host=host) as ana:
            self._siguiente(host)
            ana.receive_json()
            timer = sala.timer_task
            self.assertIsNotNone(timer)
            self._responder(ana, host, 0)
            self.assertEqual(host.receive_json()["tipo"], "ranking")  # todos respondieron
            self.assertIsNone(sala.timer_task)
            time.sleep(1.5)
            self.assertTrue(timer.cancelled() or timer.done())
            # Pasó el tiempo original y no hubo un segundo ranking: lo próximo es el final.
            host.send_json({"tipo": "terminar"})
            self.assertTrue(host.receive_json()["terminada"])

    # ---------- host desconectado: gracia ----------

    def test_host_que_no_vuelve_termina_la_partida_y_persiste(self):
        token, pin = self._docente_y_sala("doc_gracia")
        with mock.patch.object(main, "HOST_GRACIA_SEGUNDOS", 0.5):
            with self._jugador_sin_host(pin, "Ana", token=self._registrar_estudiante("g01")) as ana:
                with self._host(pin, token) as host:
                    self._siguiente(host)
                    ana.receive_json()  # pregunta
                    ana.send_json({"tipo": "responder", "opcion_index": cuestionarios.PREGUNTAS_EJEMPLO[0]["correcta_index"]})
                    while host.receive_json()["tipo"] != "ranking":
                        pass  # jugador_unido/jugadores/jugador_respondio hasta el cierre
                    ana.receive_json()  # ranking de cierre
                # El host se fue: tras la gracia, la partida termina y Ana recibe el ranking final.
                final = ana.receive_json()
                self.assertEqual(final["tipo"], "ranking")
                self.assertTrue(final["terminada"])
        self.assertEqual(self._sala_db_estado(pin), "terminado")
        with self.factory() as session:
            intento = session.query(AttemptHistory).filter(AttemptHistory.student_id == "est-g01").first()
            self.assertIsNotNone(intento)
            self.assertEqual(intento.puntaje, 100.0)

    @contextmanager
    def _jugador_sin_host(self, pin, apodo, **extra):
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
            ws.send_json({"apodo": apodo, **extra})
            ws.bienvenida = ws.receive_json()
            ws.estado = ws.receive_json()
            yield ws

    def test_host_que_vuelve_dentro_de_la_gracia_no_termina_la_partida(self):
        token, pin = self._docente_y_sala("doc_vuelve")
        with mock.patch.object(main, "HOST_GRACIA_SEGUNDOS", 1.0):
            with self._host(pin, token) as host:
                self._siguiente(host)
            # reconecta dentro de la gracia
            with self._host(pin, token) as host2:
                self.assertEqual(host2.estado_inicial["estado"], "en_curso")
                self.assertEqual(host2.estado_inicial["pregunta"]["index"], 0)
                time.sleep(1.6)  # más que la gracia: no debe haber terminado
                self.assertEqual(self._sala_db_estado(pin), "jugando")
                host2.send_json({"tipo": "terminar"})
                self.assertTrue(host2.receive_json()["terminada"])

    # ---------- partidas desde cuestionarios, cuentas de estudiante, historial ----------

    def _crear_cuestionario(self, token, titulo="Cuestionario propio", n=2):
        payload = {
            "titulo": titulo, "materia": "Matemáticas",
            "preguntas": [
                {"enunciado": f"Pregunta {i + 1}", "opciones": ["a", "b", "c"], "correcta_index": i % 3,
                 "tema": f"Tema {i + 1}"}
                for i in range(n)
            ],
        }
        r = self.client.post("/docente/cuestionarios", headers=self._auth_headers(token), json=payload)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def _assert_error_y_cierre(self, ws, mensaje_contiene):
        mensaje = ws.receive_json()
        self.assertEqual(mensaje["tipo"], "error")
        self.assertIn(mensaje_contiene, mensaje["mensaje"])
        with self.assertRaises(Exception):
            ws.receive_json()

    def test_crear_sala_exige_cuestionario_visible(self):
        self._create_user("dueno_q", "claveclave", role="docente")
        self._create_user("ajeno_q", "claveclave", role="docente")
        self._create_user("admin_q", "claveclave", role="admin")
        dueno, ajeno, admin = (self._login(u, "claveclave") for u in ("dueno_q", "ajeno_q", "admin_q"))
        privado = self._crear_cuestionario(dueno)["id"]
        post = lambda token, **b: self.client.post("/juegos", headers=self._auth_headers(token), json=b)
        self.assertEqual(post(dueno).status_code, 422)  # cuestionario_id es obligatorio
        self.assertEqual(post(dueno, cuestionario_id=99999).status_code, 404)
        self.assertEqual(post(ajeno, cuestionario_id=privado).status_code, 403)
        self.assertEqual(post(dueno, cuestionario_id=privado).status_code, 200)
        self.assertEqual(post(admin, cuestionario_id=privado).status_code, 200)
        self.assertEqual(post(ajeno, cuestionario_id=self._cuestionario_ejemplo_id()).status_code, 200)

    def test_snapshot_las_ediciones_posteriores_no_cambian_la_partida(self):
        self._create_user("doc_snap", "claveclave", role="docente")
        token = self._login("doc_snap", "claveclave")
        c = self._crear_cuestionario(token, n=2)
        pin = self._crear_sala(token, cuestionario_id=c["id"])["pin"]
        nuevo = {"titulo": "Cambiado", "preguntas": [
            {"enunciado": "OTRA", "opciones": ["x", "y"], "correcta_index": 1}]}
        self.assertEqual(self.client.put(
            f"/docente/cuestionarios/{c['id']}", headers=self._auth_headers(token), json=nuevo).status_code, 200)
        self.assertEqual(self.client.delete(
            f"/docente/cuestionarios/{c['id']}", headers=self._auth_headers(token)).status_code, 200)
        main._juegos_en_memoria.clear()  # fuerza a reconstruir la sala desde el snapshot guardado en BD
        with self._host(pin, token) as host:
            pregunta = self._siguiente(host)
            self.assertEqual(pregunta["pregunta"], "Pregunta 1")
            self.assertEqual(pregunta["total"], 2)
            self.assertEqual(pregunta["opciones"], ["a", "b", "c"])
            host.send_json({"tipo": "terminar"})
        with self.factory() as session:
            sesion = session.query(GameSession).filter(GameSession.id == pin).first()
            self.assertEqual(sesion.titulo, "Cuestionario propio")
            self.assertEqual(sesion.docente_id, session.query(AccountUser).filter(
                AccountUser.username == "doc_snap").first().id)
            self.assertIsNotNone(sesion.iniciado_en)
            self.assertIsNotNone(sesion.terminado_en)

    def test_estado_publico_incluye_titulo_y_permitir_invitados(self):
        token, pin = self._docente_y_sala("doc_pub", permitir_invitados=False)
        r = self.client.get(f"/juegos/{pin}").json()
        self.assertEqual((r["titulo"], r["permitir_invitados"]), ("Cuestionario de ejemplo", False))

    def test_invitados_bloqueados_por_defecto_y_permitidos_si_se_pide(self):
        self._create_user("doc_inv", "claveclave", role="docente")
        token = self._login("doc_inv", "claveclave")
        ejemplo = self._cuestionario_ejemplo_id()
        r = self.client.post("/juegos", headers=self._auth_headers(token), json={"cuestionario_id": ejemplo})
        pin_cerrada = r.json()["pin"]
        self.assertFalse(self.client.get(f"/juegos/{pin_cerrada}").json()["permitir_invitados"])
        with self.client.websocket_connect(f"/ws/juegos/{pin_cerrada}/jugador") as ws:
            ws.send_json({"apodo": "Invitado"})
            self._assert_error_y_cierre(ws, "Esta partida requiere iniciar sesión")
        pin_abierta = self._crear_sala(token, permitir_invitados=True)["pin"]
        with self._jugador(pin_abierta, "Invitado") as ws:
            self.assertEqual(ws.bienvenida["tipo"], "bienvenida")

    def test_union_identificada_con_token_de_estudiante(self):
        token, pin = self._docente_y_sala("doc_id", permitir_invitados=False)
        tok_ana = self._registrar_estudiante("ana.id", nombre="Ana Identificada")
        with self._host(pin, token) as host:
            with self._jugador(pin, "Anita", host=host, token=tok_ana) as ws:
                self.assertEqual(ws.bienvenida["apodo"], "Anita")
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws2:
                # sin apodo: usa el nombre de la cuenta (recortado a 20); es la misma cuenta que se fue
                ws2.send_json({"token": tok_ana})
                self.assertEqual(ws2.receive_json()["apodo"], "Anita")  # recupera su lugar, no duplica
            sala = main._juegos_en_memoria[pin]
            self.assertEqual(len(sala.jugadores), 1)
            self.assertEqual(sala.jugadores[0].student_id, "est-ana.id")
        # token de docente o inventado: nunca entra
        for malo in (token, "inventado"):
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws:
                ws.send_json({"apodo": "Colado", "token": malo})
                self._assert_error_y_cierre(ws, "sesión")

    def test_misma_cuenta_no_puede_unirse_dos_veces_a_la_vez(self):
        token, pin = self._docente_y_sala("doc_dup2", permitir_invitados=False)
        tok = self._registrar_estudiante("repetida")
        with self._host(pin, token) as host, self._jugador(pin, "Uno", host=host, token=tok) as uno:
            jugador_token = uno.bienvenida["jugador_token"]
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as dos:
                dos.send_json({"apodo": "Dos", "token": tok})
                self._assert_error_y_cierre(dos, "Ya estás conectado")
            self.assertEqual(len(main._juegos_en_memoria[pin].jugadores), 1)
            # reconexión explícita con jugador_token: permitida (desplaza la conexión previa)
            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as tres:
                tres.send_json({"apodo": "Uno", "token": tok, "jugador_token": jugador_token})
                self.assertEqual(tres.receive_json()["jugador_token"], jugador_token)

    def _jugar_partida_demo(self):
        """Docente + cuestionario de 2 preguntas (correctas: 0 y 1). A (cuenta) acierta ambas, B (cuenta)
        falla ambas, G (invitado '=SUM(1)') acierta solo la primera. Termina el host y devuelve (token, pin, final)."""
        self._create_user("doc_demo", "claveclave", role="docente")
        token = self._login("doc_demo", "claveclave")
        q = self._crear_cuestionario(token, titulo="Álgebra básica", n=2)
        pin = self._crear_sala(token, cuestionario_id=q["id"], permitir_invitados=True)["pin"]
        tok_a = self._registrar_estudiante("alumna.a", nombre="Alumna A")
        tok_b = self._registrar_estudiante("alumno.b", nombre="Alumno B")
        with self._host(pin, token) as host, \
                self._jugador(pin, "A", host=host, token=tok_a) as a, \
                self._jugador(pin, "B", host=host, token=tok_b) as b, \
                self._jugador(pin, "=SUM(1)", host=host) as g:
            jugadores = [a, b, g]
            for respuestas in ([0, 1, 0], [1, 0, 0]):
                self._siguiente(host)
                for ws in jugadores:
                    ws.receive_json()  # pregunta
                for ws, opcion in zip(jugadores, respuestas):
                    self._responder(ws, host, opcion)
                ranking = host.receive_json()
                for ws in jugadores:
                    self.assertEqual(ws.receive_json(), ranking)
            host.send_json({"tipo": "terminar"})
            final = host.receive_json()
        return token, pin, final

    def test_participacion_respuestas_y_carga_automatica_de_intentos(self):
        _, pin, final = self._jugar_partida_demo()
        self.assertTrue(final["terminada"])
        self.assertEqual(final["resultados_guardados"], 2)  # los 2 identificados; el invitado no
        with self.factory() as s:
            parts = {p.apodo: p for p in s.query(ParticipacionJuego).filter(ParticipacionJuego.pin == pin).all()}
            self.assertEqual(set(parts), {"A", "B", "=SUM(1)"})
            self.assertEqual((parts["A"].puntaje, parts["A"].aciertos, parts["A"].total_preguntas, parts["A"].posicion), (200, 2, 2, 1))
            self.assertEqual((parts["=SUM(1)"].aciertos, parts["=SUM(1)"].posicion, parts["=SUM(1)"].es_invitado), (1, 2, True))
            self.assertIsNone(parts["=SUM(1)"].student_id)
            self.assertEqual((parts["B"].aciertos, parts["B"].posicion, parts["B"].student_id), (0, 3, "est-alumno.b"))
            self.assertEqual(s.query(RespuestaJuego).count(), 6)
            r = s.query(RespuestaJuego).filter(
                RespuestaJuego.participacion_id == parts["B"].id, RespuestaJuego.pregunta_index == 0).one()
            self.assertEqual((r.opcion_index, r.correcta), (1, False))
            self.assertGreaterEqual(r.tiempo_respuesta_ms, 0)

            intentos = {i.student_id: i for i in s.query(AttemptHistory).all()}
            self.assertEqual(set(intentos), {"est-alumna.a", "est-alumno.b"})  # invitado: sin intento
            a, b = intentos["est-alumna.a"], intentos["est-alumno.b"]
            self.assertEqual((a.puntaje, a.tema, a.materia, a.origen), (100.0, "Matemáticas", "Matemáticas", "juego_en_vivo"))
            self.assertIsNone(a.errores)
            self.assertEqual(b.puntaje, 0.0)
            self.assertEqual(json.loads(b.errores), ["Tema 1", "Tema 2"])
            self.assertIsNotNone(a.tiempo_respuesta)
            self.assertGreater(s.query(StudentProfile).filter(StudentProfile.student_id == "est-alumna.a").one().puntos_totales, 0)

    def test_terminar_en_lobby_no_crea_intentos(self):
        token, pin = self._docente_y_sala("doc_lobby", permitir_invitados=False)
        tok = self._registrar_estudiante("sin.jugar")
        with self._host(pin, token) as host, self._jugador(pin, "X", host=host, token=tok):
            host.send_json({"tipo": "terminar"})
            self.assertEqual(host.receive_json()["resultados_guardados"], 0)
        with self.factory() as s:
            self.assertEqual(s.query(AttemptHistory).count(), 0)
            self.assertEqual(s.query(ParticipacionJuego).one().total_preguntas, 0)

    def test_historial_lista_y_detalle_con_aislamiento_por_docente(self):
        token, pin, _ = self._jugar_partida_demo()
        lista = self.client.get("/docente/juegos", headers=self._auth_headers(token))
        self.assertEqual(lista.status_code, 200)
        self.assertEqual(len(lista.json()), 1)
        fila = lista.json()[0]
        self.assertEqual((fila["pin"], fila["titulo"], fila["estado"]), (pin, "Álgebra básica", "terminado"))
        self.assertEqual((fila["participantes"], fila["invitados"], fila["promedio_aciertos_pct"]), (3, 1, 50.0))
        self.assertIsNotNone(fila["terminado_en"])

        detalle = self.client.get(f"/docente/juegos/{pin}", headers=self._auth_headers(token)).json()
        self.assertEqual(detalle["juego"]["titulo"], "Álgebra básica")
        self.assertEqual(detalle["juego"]["total_preguntas"], 2)
        ranking = detalle["ranking"]
        self.assertEqual([r["apodo"] for r in ranking], ["A", "=SUM(1)", "B"])
        self.assertEqual(ranking[0], {
            "posicion": 1, "apodo": "A", "nombre": "Alumna A", "usuario": "alumna.a",
            "es_invitado": False, "puntaje": 200, "aciertos": 2, "total": 2,
        })
        self.assertTrue(ranking[1]["es_invitado"])
        self.assertIsNone(ranking[1]["usuario"])
        p1, p2 = detalle["preguntas"]
        self.assertEqual((p1["distribucion"], p1["correcta_index"], p1["pct_aciertos"]), ([2, 1, 0], 0, 66.7))
        self.assertEqual((p2["distribucion"], p2["correcta_index"], p2["pct_aciertos"]), ([2, 1, 0], 1, 33.3))

        # otro docente: no ve la partida (ni en la lista ni en el detalle/exportación); admin sí
        self._create_user("otro_hist", "claveclave", role="docente")
        otro = self._login("otro_hist", "claveclave")
        self.assertEqual(self.client.get("/docente/juegos", headers=self._auth_headers(otro)).json(), [])
        self.assertEqual(self.client.get(f"/docente/juegos/{pin}", headers=self._auth_headers(otro)).status_code, 404)
        self.assertEqual(self.client.get(f"/docente/juegos/{pin}/exportar", headers=self._auth_headers(otro)).status_code, 404)
        self._create_user("admin_hist", "claveclave", role="admin")
        admin = self._login("admin_hist", "claveclave")
        self.assertEqual(len(self.client.get("/docente/juegos", headers=self._auth_headers(admin)).json()), 1)
        self.assertEqual(self.client.get(f"/docente/juegos/{pin}", headers=self._auth_headers(admin)).status_code, 200)
        # estudiante y sin sesión
        est = self._registrar_estudiante("curioso")
        self.assertEqual(self.client.get("/docente/juegos", headers=self._auth_headers(est)).status_code, 403)
        self.assertEqual(self.client.get(f"/docente/juegos/{pin}").status_code, 401)

    def test_exportar_xlsx_con_hojas_ranking_y_preguntas(self):
        import io
        import openpyxl
        token, pin, _ = self._jugar_partida_demo()
        r = self.client.get(f"/docente/juegos/{pin}/exportar", headers=self._auth_headers(token))
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r.headers["content-type"])
        self.assertIn(f'filename="partida-{pin}.xlsx"', r.headers["content-disposition"])
        libro = openpyxl.load_workbook(io.BytesIO(r.content))
        self.assertEqual(libro.sheetnames, ["Ranking", "Preguntas"])
        filas = list(libro["Ranking"].iter_rows(values_only=True))
        self.assertEqual(filas[0][:3], ("Posición", "Apodo", "Nombre"))
        self.assertEqual(filas[1][1], "A")
        self.assertEqual(filas[2][1], "=SUM(1)")  # texto, no fórmula
        self.assertEqual(libro["Ranking"]["B3"].data_type, "s")
        self.assertEqual(len(list(libro["Preguntas"].iter_rows())), 3)
        self.assertEqual(libro["Preguntas"]["B2"].value, "Pregunta 1")

    # ---------- CORS ----------

    def test_cors_preflight_permite_delete(self):
        r = self.client.options(
            "/admin/palabras-prohibidas/1",
            headers={"Origin": "http://localhost:5500", "Access-Control-Request-Method": "DELETE"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("DELETE", r.headers["access-control-allow-methods"])

    # ---------- SPA ----------

    def test_spa_fallback_no_tapa_la_api_y_sirve_index(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            (dist / "assets").mkdir()
            (dist / "assets" / "app.js").write_text("console.log(1)")
            (dist / "index.html").write_text("<html>SPA</html>")
            (dist / "favicon.svg").write_text("<svg/>")
            app2 = FastAPI()

            @app2.get("/juegos/{pin}")
            def api_juego(pin: str):
                return {"api": pin}

            @app2.post("/auth/login")
            def api_login():
                return {"ok": True}

            self.assertTrue(main._montar_spa(app2, dist))
            with TestClient(app2) as c:
                self.assertEqual(c.get("/juegos/123456").json(), {"api": "123456"})  # API intacta
                self.assertEqual(c.get("/auth/login").status_code, 404)  # no es el index.html
                self.assertEqual(c.post("/auth/login").json(), {"ok": True})
                self.assertIn("SPA", c.get("/").text)
                self.assertIn("SPA", c.get("/juego/123456").text)  # link público
                self.assertIn("SPA", c.get("/ruta/cualquiera").text)
                self.assertEqual(c.get("/assets/app.js").text, "console.log(1)")
                self.assertEqual(c.get("/favicon.svg").text, "<svg/>")
                self.assertIn("SPA", c.get("/../main.py").text)  # sin escapar del dist

    def test_spa_no_se_monta_sin_build(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(main._montar_spa(FastAPI(), Path(tmp)))

    def test_api_info_devuelve_json(self):
        r = self.client.get("/api/info")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["nombre"], "Agente Educativo Inteligente")


if __name__ == "__main__":
    unittest.main(verbosity=2)
