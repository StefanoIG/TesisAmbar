"""Run with python tests/test_auth_y_seguridad.py; never uses the application database."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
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
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from ai_engine import AIFeedbackEngine
from database import Base, get_db
from schemas import FeedbackResponse


class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(cls.engine)
        factory = sessionmaker(bind=cls.engine)

        def test_db():
            with factory() as session:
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
        env = patch.dict(os.environ, {
            "DOCENTE_API_TOKEN": "test-teacher-secret",
            "INTEGRACION_API_TOKEN": "test-service-secret",
        })
        env.start()
        self.addCleanup(env.stop)

    def test_teacher_missing_token(self):
        for path in ("/docente/resumen-curso", "/docente/alertas"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_teacher_wrong_role_or_token(self):
        for token in ("wrong", "test-service-secret"):
            with self.subTest(token=token):
                self.assertEqual(self.client.get(
                    "/docente/resumen-curso", headers={"X-Role-Token": token}
                ).status_code, 401)

    def test_teacher_valid_token(self):
        response = self.client.get(
            "/docente/resumen-curso", headers={"X-Role-Token": "test-teacher-secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["estudiantes"], [])

    def test_missing_or_shared_configuration_fails_closed(self):
        for value in ("", "test-service-secret"):
            with self.subTest(value=value), patch.dict(os.environ, {"DOCENTE_API_TOKEN": value}):
                response = self.client.get(
                    "/docente/resumen-curso", headers={"X-Role-Token": "test-service-secret"}
                )
                self.assertEqual(response.status_code, 503)

    def test_webhooks_require_service_token(self):
        feedback = FeedbackResponse(
            mensaje="test", recomendacion="test", nivel="mantener", puntos_obtenidos=0
        )
        for path in ("/integraciones/kahoot/webhook", "/integraciones/quizizz/webhook"):
            with self.subTest(path=path), patch.object(main, "procesar_intento", return_value=feedback) as process:
                payload = {"student_id": "test-student", "score": 80}
                for headers in ({}, {"X-Role-Token": "test-teacher-secret"}):
                    self.assertEqual(self.client.post(path, json=payload, headers=headers).status_code, 401)
                process.assert_not_called()
                response = self.client.post(
                    path, json=payload, headers={"X-Role-Token": "test-service-secret"}
                )
                self.assertEqual(response.status_code, 200)
                process.assert_called_once()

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
    @unittest.skipUnless(shutil.which("node"), "Node unavailable: actual JavaScript escaping test skipped")
    def test_actual_escape_html_function(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        match = re.search(r"function escapeHtml\(texto\) \{.*?\n\}", html, re.S)
        self.assertIsNotNone(match)
        payload = '<img src="x" onerror=alert(1)> & <script>bad()</script>\''
        script = match.group(0) + "\nconsole.log(JSON.stringify([escapeHtml(" + json.dumps(payload) + "), escapeHtml(null)]));"
        result = subprocess.run([shutil.which("node"), "-e", script], capture_output=True, text=True, check=True)
        escaped, empty = json.loads(result.stdout)
        self.assertNotIn("<", escaped)
        self.assertIn("&lt;img", escaped)
        self.assertIn("&amp;", escaped)
        self.assertIn("&quot;", escaped)
        self.assertIn("&#39;", escaped)
        self.assertEqual(empty, "")


if __name__ == "__main__":
    unittest.main()
