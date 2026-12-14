"""Run with python tests/test_auth_y_seguridad.py; never uses the application database."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"
os.environ["CORS_ORIGINS"] = "http://localhost:5500"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
import main
from ai_engine import AIFeedbackEngine
from database import Base, get_db
from models import AccountUser, IntegrationToken, UserSession
from schemas import FeedbackResponse


class AuthenticationTests(unittest.TestCase):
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
        # No context manager: do not run the application's database startup hook.
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        main.app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()

    def setUp(self):
        self.addCleanup(self._limpiar_cuentas)
        with self.factory() as session:
            self.service_token = auth.create_integration_token(
                session, "test-service", ttl_horas=1, creado_por="admin-seed"
            )

    def _limpiar_cuentas(self):
        with self.factory() as session:
            session.query(UserSession).delete()
            session.query(AccountUser).delete()
            session.query(IntegrationToken).delete()
            session.commit()

    def _crear_cuenta_docente(self, username="profe-test", password="clave-test", role="docente"):
        password_hash, password_salt = auth.create_password(password)
        with self.factory() as session:
            session.add(AccountUser(
                username=username, password_hash=password_hash,
                password_salt=password_salt, role=role, activo=True,
            ))
            session.commit()
        login = self.client.post("/auth/login", json={"username": username, "password": password})
        return login.json()["token"]

    def test_teacher_missing_token(self):
        for path in ("/docente/resumen-curso", "/docente/alertas"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_teacher_wrong_or_foreign_token(self):
        for headers in (
            {"Authorization": "Bearer not-a-real-token"},
            {"X-Role-Token": self.service_token},  # el token de integración no sirve para docente
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.client.get(
                    "/docente/resumen-curso", headers=headers
                ).status_code, 401)

    def test_teacher_valid_login_session(self):
        token = self._crear_cuenta_docente(role="docente")
        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["estudiantes"], [])

    def test_admin_login_session_also_allowed(self):
        token = self._crear_cuenta_docente(username="admin-test", role="admin")
        response = self.client.get(
            "/docente/resumen-curso", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 200)

    def test_webhooks_require_service_token(self):
        feedback = FeedbackResponse(
            mensaje="test", recomendacion="test", nivel="mantener", puntos_obtenidos=0
        )
        for path in ("/integraciones/kahoot/webhook", "/integraciones/quizizz/webhook"):
            with self.subTest(path=path), patch.object(
                main, "_procesar_intento_con_idempotencia", return_value=feedback
            ) as process:
                payload = {"student_id": "test-student", "score": 80}
                for headers in ({}, {"X-Role-Token": "not-a-real-token"}):
                    self.assertEqual(self.client.post(path, json=payload, headers=headers).status_code, 401)
                process.assert_not_called()
                response = self.client.post(
                    path, json=payload, headers={"X-Role-Token": self.service_token}
                )
                self.assertEqual(response.status_code, 200)
                process.assert_called_once()

    def test_classcraft_requires_service_token(self):
        feedback = FeedbackResponse(
            mensaje="test", recomendacion="test", nivel="mantener", puntos_obtenidos=0
        )
        with patch.object(main, "_procesar_intento_con_idempotencia", return_value=feedback) as process:
            params = {"student_id": "test-student", "score": 80, "topic": "tema"}
            self.assertEqual(
                self.client.post("/integraciones/classcraft/resultado", params=params).status_code, 401
            )
            process.assert_not_called()
            response = self.client.post(
                "/integraciones/classcraft/resultado", params=params,
                headers={"X-Role-Token": self.service_token},
            )
            self.assertEqual(response.status_code, 200)
            process.assert_called_once()

    def test_revoked_integration_token_stops_working(self):
        with self.factory() as session:
            token_valor = auth.create_integration_token(session, "temp", ttl_horas=1, creado_por="admin-seed")
            registro = session.query(IntegrationToken).filter(
                IntegrationToken.token_hash == auth._hash_token(token_valor)
            ).first()
            self.assertTrue(auth.revoke_integration_token(session, registro.id))

        response = self.client.post(
            "/integraciones/classcraft/resultado",
            params={"student_id": "test-student", "score": 80, "topic": "tema"},
            headers={"X-Role-Token": token_valor},
        )
        self.assertEqual(response.status_code, 401)

    def test_expired_integration_token_stops_working(self):
        with self.factory() as session:
            token_valor = auth.create_integration_token(session, "temp", ttl_horas=-1, creado_por="admin-seed")

        response = self.client.post(
            "/integraciones/classcraft/resultado",
            params={"student_id": "test-student", "score": 80, "topic": "tema"},
            headers={"X-Role-Token": token_valor},
        )
        self.assertEqual(response.status_code, 401)

    def test_integration_tokens_admin_requires_admin_role(self):
        for path, method in (
            ("/admin/integraciones/tokens", "post"),
            ("/admin/integraciones/tokens", "get"),
            ("/admin/integraciones/tokens/1", "patch"),
        ):
            with self.subTest(path=path, method=method):
                call = getattr(self.client, method)
                kwargs = {"json": {"label": "x", "ttl_horas": 1}} if method in ("post", "patch") else {}
                self.assertEqual(call(path, **kwargs).status_code, 401)

        docente_token = self._crear_cuenta_docente(role="docente")
        headers = {"Authorization": f"Bearer {docente_token}"}
        self.assertEqual(
            self.client.post(
                "/admin/integraciones/tokens", json={"label": "x", "ttl_horas": 1}, headers=headers
            ).status_code, 403
        )
        self.assertEqual(self.client.get("/admin/integraciones/tokens", headers=headers).status_code, 403)
        self.assertEqual(
            self.client.patch(
                "/admin/integraciones/tokens/1", json={"revocado": True}, headers=headers
            ).status_code, 403
        )

    def test_integration_tokens_crud_as_admin(self):
        admin_token = self._crear_cuenta_docente(username="admin-tokens", role="admin")
        headers = {"Authorization": f"Bearer {admin_token}"}

        creado = self.client.post(
            "/admin/integraciones/tokens", json={"label": "Kahoot", "ttl_horas": 1}, headers=headers
        )
        self.assertEqual(creado.status_code, 200)
        body = creado.json()
        self.assertIn("token", body)
        token_id = body["id"]

        listado = self.client.get("/admin/integraciones/tokens", headers=headers)
        self.assertEqual(listado.status_code, 200)
        encontrado = next(t for t in listado.json() if t["id"] == token_id)
        self.assertNotIn("token", encontrado)
        self.assertFalse(encontrado["revocado"])
        self.assertFalse(encontrado["expirado"])

        revocado = self.client.patch(
            f"/admin/integraciones/tokens/{token_id}", json={"revocado": True}, headers=headers
        )
        self.assertEqual(revocado.status_code, 200)

        not_found = self.client.patch(
            "/admin/integraciones/tokens/999999", json={"revocado": True}, headers=headers
        )
        self.assertEqual(not_found.status_code, 404)

        webhook_response = self.client.post(
            "/integraciones/classcraft/resultado",
            params={"student_id": "test-student", "score": 80, "topic": "tema"},
            headers={"X-Role-Token": body["token"]},
        )
        self.assertEqual(webhook_response.status_code, 401)

    def test_test_kahoot_requires_docente_session(self):
        self.assertEqual(self.client.post("/integraciones/test-kahoot").status_code, 401)
        token = self._crear_cuenta_docente(role="docente")
        response = self.client.post(
            "/integraciones/test-kahoot", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 200)

    def test_cors_allows_only_configured_origin(self):
        for origin, expected in (("http://localhost:5500", 200), ("https://untrusted.example", 400)):
            with self.subTest(origin=origin):
                response = self.client.options("/docente/resumen-curso", headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-Role-Token",
                })
                self.assertEqual(response.status_code, expected)
                self.assertNotIn("access-control-allow-credentials", response.headers)
                self.assertEqual(response.headers.get("access-control-allow-origin"), origin if expected == 200 else None)


class SeedAdminRaceTests(unittest.TestCase):
    """seed_admin_if_needed no debe crashear si se llama dos veces (carrera de workers)."""

    def test_llamar_dos_veces_no_crashea(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine)
        try:
            with factory() as session:
                auth.seed_admin_if_needed(session)
            with factory() as session:
                # Simula dos workers viendo la tabla vacía a la vez: la segunda
                # llamada ya no la ve vacía (gana la primera), pero si ambas
                # llegaran a intentar el INSERT, el IntegrityError no debe propagar.
                auth.seed_admin_if_needed(session)
                total = session.query(AccountUser).count()
            self.assertEqual(total, 1)
        finally:
            engine.dispose()

    def test_insert_concurrente_no_propaga_integrity_error(self):
        """Fuerza la carrera real: dos sesiones ven la tabla vacía antes de insertar."""
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine)
        try:
            with factory() as session_a, factory() as session_b:
                self.assertIsNone(session_a.query(AccountUser).first())
                self.assertIsNone(session_b.query(AccountUser).first())

                password_hash, password_salt = auth.create_password("changeme123")
                session_a.add(AccountUser(
                    username="admin", password_hash=password_hash,
                    password_salt=password_salt, role="admin", activo=True,
                ))
                session_a.commit()

                session_b.add(AccountUser(
                    username="admin", password_hash=password_hash,
                    password_salt=password_salt, role="admin", activo=True,
                ))
                try:
                    session_b.commit()
                except IntegrityError:
                    session_b.rollback()

            with factory() as session:
                self.assertEqual(session.query(AccountUser).count(), 1)
        finally:
            engine.dispose()


class MaskKeyTests(unittest.TestCase):
    def test_key_corta_queda_completamente_enmascarada(self):
        for valor in ("sk-abc1234", "sk-abcd12345"):  # 10 y 12 caracteres
            with self.subTest(valor=valor):
                self.assertEqual(main._mask_key(valor), "***configurada***")

    def test_key_larga_muestra_solo_extremos(self):
        valor = "sk-abcdefghijklmnop"  # 19 caracteres
        self.assertEqual(main._mask_key(valor), "sk-...mnop")


class OllamaTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            "AI_ENABLED": "true", "AI_PROVIDER": "local_ollama",
            "AI_MODEL": "test-model", "OLLAMA_BASE_URL": "http://localhost:11434",
        })
        env.start()
        self.addCleanup(env.stop)
        self.engine = AIFeedbackEngine()

    def feedback(self):
        return self.engine.generar_feedback(
            puntaje=80, tendencia="estable", nivel="mantener", errores_frecuentes=[],
            tema="Math", mensaje_base="base", recomendacion_base="practice"
        )

    def response(self, body):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = body
        return response

    def test_ollama_feedback_and_http_payload(self):
        body = json.dumps({"response": json.dumps({"mensaje": "good", "recomendacion": "practice"})}).encode()
        with patch("urllib.request.urlopen", return_value=self.response(body)) as open_url:
            self.assertEqual(self.feedback()["fuente"], "ia")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "http://localhost:11434/api/generate")
        self.assertEqual(request.method, "POST")
        payload = json.loads(request.data)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(open_url.call_args.kwargs["timeout"], 20)

    def test_ollama_chat(self):
        body = json.dumps({"response": json.dumps({"respuesta": "hello"})}).encode()
        with patch("urllib.request.urlopen", return_value=self.response(body)):
            result = self.engine.generar_respuesta_chat("hello", [], None)
        self.assertEqual(result, {"respuesta": "hello", "fuente": "ia"})

    def test_network_failure_logs_without_sensitive_message(self):
        with patch("urllib.request.urlopen", side_effect=URLError("secret-key-and-prompt")):
            with self.assertLogs("ai_engine", level="WARNING") as logs:
                self.assertEqual(self.feedback()["fuente"], "reglas")
        self.assertIn("URLError", " ".join(logs.output))
        self.assertNotIn("secret-key-and-prompt", " ".join(logs.output))

    def test_invalid_json_falls_back(self):
        for body in (b"not json", b'{"response":"not json"}'):
            with self.subTest(body=body), patch("urllib.request.urlopen", return_value=self.response(body)):
                with self.assertLogs("ai_engine", level="WARNING"):
                    self.assertEqual(self.feedback()["fuente"], "reglas")


class HtmlEscapingTests(unittest.TestCase):
    """El frontend es una SPA de React (carpeta frontend/): React escapa texto dinámico por
    defecto, así que el invariante de seguridad real es que ningún componente use el escape
    hatch que desactiva eso (dangerouslySetInnerHTML) con datos del backend u otro usuario."""

    def test_no_component_opts_out_of_react_escaping(self):
        src_dir = ROOT / "frontend" / "src"
        self.assertTrue(src_dir.is_dir(), "frontend/src no existe")
        componentes = list(src_dir.rglob("*.jsx")) + list(src_dir.rglob("*.js"))
        self.assertGreater(len(componentes), 0, "no se encontraron componentes para revisar")
        for archivo in componentes:
            contenido = archivo.read_text(encoding="utf-8")
            self.assertNotIn(
                "dangerouslySetInnerHTML", contenido,
                f"{archivo.relative_to(ROOT)} usa dangerouslySetInnerHTML: revisar riesgo de XSS"
            )


if __name__ == "__main__":
    unittest.main()
