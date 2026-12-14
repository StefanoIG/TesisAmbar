"""Run with python tests/test_llm_config.py; never uses the application database."""
import os
import sys
import types
from datetime import datetime
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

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
from ai_engine import AIFeedbackEngine
from database import Base, get_db
from models import AccountUser, AppConfig, UserSession


class AIFeedbackEngineConfigTests(unittest.TestCase):
    """Sin fila en AppConfig usa env vars; con fila, la BD gana."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine)

    def tearDown(self):
        self.engine.dispose()

    def test_sin_config_en_bd_usa_env_vars(self):
        with patch.dict(os.environ, {"AI_PROVIDER": "anthropic", "AI_MODEL": "claude-x"}):
            with self.factory() as session:
                engine = AIFeedbackEngine(db=session)
            self.assertEqual(engine.provider, "anthropic")
            self.assertEqual(engine.model, "claude-x")

    def test_fila_en_appconfig_tiene_prioridad_sobre_env_var(self):
        with self.factory() as session:
            session.add(AppConfig(clave="ai_provider", valor="gemini", actualizado_en=datetime.utcnow()))
            session.commit()

        with patch.dict(os.environ, {"AI_PROVIDER": "anthropic"}):
            with self.factory() as session:
                engine = AIFeedbackEngine(db=session)
            self.assertEqual(engine.provider, "gemini")

    def test_sin_sesion_db_cae_a_comportamiento_actual(self):
        with patch.dict(os.environ, {"AI_PROVIDER": "openai"}):
            engine = AIFeedbackEngine()
        self.assertEqual(engine.provider, "openai")


class OpenAICompatibleProviderTests(unittest.TestCase):
    """El proveedor generico debe armar el cliente OpenAI con el base_url configurado."""

    def test_usa_base_url_configurado(self):
        with patch.dict(os.environ, {
            "AI_PROVIDER": "openai_compatible",
            "AI_MODEL": "llama-3.1-70b",
            "AI_API_KEY": "sk-generic-123",
            "AI_BASE_URL": "https://api.groq.com/openai/v1",
        }):
            engine = AIFeedbackEngine()
            self.assertEqual(engine.base_url, "https://api.groq.com/openai/v1")
            self.assertEqual(engine.ai_api_key, "sk-generic-123")

            mock_response = MagicMock()
            mock_response.choices = [MagicMock(message=MagicMock(content='{"mensaje":"ok","recomendacion":"ok2"}'))]
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_response

            mock_openai_cls = MagicMock(return_value=mock_client)
            fake_openai_module = types.ModuleType("openai")
            fake_openai_module.OpenAI = mock_openai_cls

            # El SDK openai no esta instalado en este entorno de test: se simula el modulo
            # para no pegarle a la red real (no hace falta instalar el paquete para probar esto).
            with patch.dict(sys.modules, {"openai": fake_openai_module}):
                result = engine._generate_openai_compatible("prompt de prueba")

            mock_openai_cls.assert_called_once_with(
                api_key="sk-generic-123", base_url="https://api.groq.com/openai/v1", timeout=20.0
            )
            self.assertEqual(result, {"mensaje": "ok", "recomendacion": "ok2"})

    def test_sin_api_key_no_llama_al_sdk(self):
        with patch.dict(os.environ, {"AI_API_KEY": "", "OPENAI_API_KEY": ""}):
            engine = AIFeedbackEngine()
            # Sin api_key, _call_openai_sdk devuelve None antes de intentar importar el SDK.
            result = engine._generate_openai_compatible("prompt")
            self.assertIsNone(result)

    def test_no_leakea_openai_api_key_hacia_proveedor_compatible(self):
        """Con provider=openai_compatible y sin AI_API_KEY propia, NO debe reusar OPENAI_API_KEY
        (ese fallback reenviaria la key de OpenAI a un base_url de terceros)."""
        with patch.dict(os.environ, {
            "AI_PROVIDER": "openai_compatible",
            "AI_API_KEY": "",
            "OPENAI_API_KEY": "sk-openai-key-real",
            "AI_BASE_URL": "https://api.groq.com/openai/v1",
        }):
            engine = AIFeedbackEngine()
            self.assertEqual(engine.ai_api_key, "")
            self.assertEqual(engine.openai_api_key, "sk-openai-key-real")
            # La llamada falla como "missing_api_key" y no llega a usar la key de OpenAI.
            result = engine._generate_openai_compatible("prompt")
            self.assertIsNone(result)


class AdminLlmConfigEndpointTests(unittest.TestCase):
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

    def tearDown(self):
        with self.factory() as session:
            session.query(UserSession).delete()
            session.query(AccountUser).delete()
            session.query(AppConfig).delete()
            session.commit()

    def _token_para(self, username, role):
        password_hash, password_salt = auth.create_password("clave-test")
        with self.factory() as session:
            session.add(AccountUser(
                username=username, password_hash=password_hash,
                password_salt=password_salt, role=role, activo=True,
            ))
            session.commit()
        login = self.client.post("/auth/login", json={"username": username, "password": "clave-test"})
        return login.json()["token"]

    def test_get_sin_ser_admin_da_403(self):
        token = self._token_para("docente-x", "docente")
        response = self.client.get("/admin/config/llm", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 403)

    def test_get_sin_sesion_da_401(self):
        response = self.client.get("/admin/config/llm")
        self.assertEqual(response.status_code, 401)

    def test_put_guarda_config_y_api_key_no_vuelve_en_texto_plano(self):
        token = self._token_para("admin-x", "admin")
        headers = {"Authorization": f"Bearer {token}"}

        put_response = self.client.put(
            "/admin/config/llm",
            headers=headers,
            json={
                "ai_enabled": True,
                "ai_provider": "openai_compatible",
                "ai_model": "llama-3.1-70b",
                "ai_base_url": "https://api.groq.com/openai/v1",
                "api_key": "sk-super-secreta-999",
            },
        )
        self.assertEqual(put_response.status_code, 200)
        body = put_response.json()
        self.assertEqual(body["ai_provider"], "openai_compatible")
        self.assertEqual(body["ai_base_url"], "https://api.groq.com/openai/v1")
        self.assertNotIn("sk-super-secreta-999", put_response.text)

        with self.factory() as session:
            fila = session.query(AppConfig).filter(AppConfig.clave == "ai_api_key").first()
            self.assertEqual(fila.valor, "sk-super-secreta-999")

        get_response = self.client.get("/admin/config/llm", headers=headers)
        self.assertEqual(get_response.status_code, 200)
        get_body = get_response.json()
        self.assertEqual(get_body["ai_provider"], "openai_compatible")
        self.assertNotIn("sk-super-secreta-999", get_response.text)
        self.assertIsNotNone(get_body["ai_api_key"])


if __name__ == "__main__":
    unittest.main()
