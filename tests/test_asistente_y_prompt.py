"""Pruebas para system prompt editable por admin y asistente multi-rol (/asistente/*)."""
import io
import json
import os
import sys
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"
os.environ["CORS_ORIGINS"] = "http://localhost:5500"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import auth
import main
from ai_engine import AIFeedbackEngine, DEFAULT_SYSTEM_PROMPT
from database import Base, configure_sqlite_engine, get_db
from models import (
    AccountUser,
    AgentMessage,
    AppConfig,
    AttemptHistory,
    BannedNickname,
    Cuestionario,
    Curso,
    GameSession,
    Matricula,
    ParticipacionJuego,
    PeriodoAcademico,
    PreguntaCuestionario,
    StudentProfile,
)


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class SystemPromptProvidersUnitTests(unittest.TestCase):
    """Verifica que `ai_system_prompt` + guardrail JSON lleguen a los 4 proveedores (feedback y chat)."""

    CUSTOM_PROMPT = "Eres un mentor de la Facultad de Ingeniería. Sé breve y riguroso."

    def _engine_with(self, env_vars: dict) -> AIFeedbackEngine:
        with mock.patch.dict(os.environ, env_vars, clear=False):
            return AIFeedbackEngine()

    def test_openai_y_compatible_inyectan_system_prompt_y_guardrail(self):
        mock_response_fb = mock.MagicMock()
        mock_response_fb.choices = [
            mock.MagicMock(message=mock.MagicMock(content='{"mensaje":"Bien","recomendacion":"Repasa"}'))
        ]
        mock_response_chat = mock.MagicMock()
        mock_response_chat.choices = [
            mock.MagicMock(message=mock.MagicMock(content='{"respuesta":"Hola desde IA"}'))
        ]
        mock_client = mock.MagicMock()
        mock_client.chat.completions.create.side_effect = [
            mock_response_fb,
            mock_response_chat,
            mock_response_fb,
            mock_response_chat,
        ]
        fake_openai = types.ModuleType("openai")
        fake_openai.OpenAI = mock.MagicMock(return_value=mock_client)

        with mock.patch.dict(sys.modules, {"openai": fake_openai}):
            eng_oa = self._engine_with({
                "AI_ENABLED": "true",
                "AI_PROVIDER": "openai",
                "OPENAI_API_KEY": "sk-oa-test",
                "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
            })
            fb = eng_oa._generate_openai("prompt fb")
            ch = eng_oa._generate_chat_openai("prompt chat")

            eng_compat = self._engine_with({
                "AI_ENABLED": "true",
                "AI_PROVIDER": "openai_compatible",
                "AI_API_KEY": "sk-compat-test",
                "AI_BASE_URL": "https://api.groq.com/openai/v1",
                "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
            })
            fb2 = eng_compat._generate_openai_compatible("prompt fb2")
            ch2 = eng_compat._generate_chat_openai_compatible("prompt chat2")

        self.assertEqual(fb, {"mensaje": "Bien", "recomendacion": "Repasa"})
        self.assertEqual(ch, {"respuesta": "Hola desde IA"})
        self.assertEqual(fb2, {"mensaje": "Bien", "recomendacion": "Repasa"})
        self.assertEqual(ch2, {"respuesta": "Hola desde IA"})

        calls = mock_client.chat.completions.create.call_args_list
        self.assertEqual(len(calls), 4)
        for idx, c in enumerate(calls):
            sys_msg = c.kwargs["messages"][0]
            self.assertEqual(sys_msg["role"], "system")
            self.assertIn(self.CUSTOM_PROMPT, sys_msg["content"])
            self.assertIn("JSON", sys_msg["content"])
            if idx in (0, 2):
                self.assertIn("recomendacion", sys_msg["content"])
            else:
                self.assertIn("respuesta", sys_msg["content"])

    def test_anthropic_inyecta_system_prompt_y_guardrail(self):
        part_fb = types.SimpleNamespace(type="text", text='{"mensaje":"Excelente","recomendacion":"Avanza"}')
        part_ch = types.SimpleNamespace(type="text", text='{"respuesta":"Respuesta Claude"}')
        mock_client = mock.MagicMock()
        mock_client.messages.create.side_effect = [
            types.SimpleNamespace(content=[part_fb]),
            types.SimpleNamespace(content=[part_ch]),
        ]
        fake_anthropic = types.ModuleType("anthropic")
        fake_anthropic.Anthropic = mock.MagicMock(return_value=mock_client)

        with mock.patch.dict(sys.modules, {"anthropic": fake_anthropic}):
            eng = self._engine_with({
                "AI_ENABLED": "true",
                "AI_PROVIDER": "anthropic",
                "ANTHROPIC_API_KEY": "sk-ant-test",
                "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
            })
            fb = eng._generate_anthropic("prompt fb")
            ch = eng._generate_chat_anthropic("prompt chat")

        self.assertEqual(fb, {"mensaje": "Excelente", "recomendacion": "Avanza"})
        self.assertEqual(ch, {"respuesta": "Respuesta Claude"})

        fb_call, ch_call = mock_client.messages.create.call_args_list
        self.assertIn(self.CUSTOM_PROMPT, fb_call.kwargs["system"])
        self.assertIn("recomendacion", fb_call.kwargs["system"])
        self.assertIn(self.CUSTOM_PROMPT, ch_call.kwargs["system"])
        self.assertIn("respuesta", ch_call.kwargs["system"])

    def test_gemini_inyecta_system_instruction_y_guardrail(self):
        captured_payloads = []

        def fake_urlopen(req, timeout=20.0):
            body = json.loads(req.data.decode("utf-8"))
            captured_payloads.append(body)
            if len(captured_payloads) == 1:
                text_out = '{"mensaje":"Bien Gemini","recomendacion":"Sigue"}'
            else:
                text_out = '{"respuesta":"Hola desde Gemini"}'
            return _FakeHTTPResponse({
                "candidates": [{"content": {"parts": [{"text": text_out}]}}]
            })

        eng = self._engine_with({
            "AI_ENABLED": "true",
            "AI_PROVIDER": "gemini",
            "GEMINI_API_KEY": "gem-test-key",
            "AI_MODEL": "gemini-2.0-flash",
            "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
        })
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            fb = eng._generate_gemini("prompt fb")
            ch = eng._generate_chat_gemini("prompt chat")

        self.assertEqual(fb, {"mensaje": "Bien Gemini", "recomendacion": "Sigue"})
        self.assertEqual(ch, {"respuesta": "Hola desde Gemini"})
        self.assertEqual(len(captured_payloads), 2)
        fb_sys = captured_payloads[0]["systemInstruction"]["parts"][0]["text"]
        ch_sys = captured_payloads[1]["systemInstruction"]["parts"][0]["text"]
        self.assertIn(self.CUSTOM_PROMPT, fb_sys)
        self.assertIn("recomendacion", fb_sys)
        self.assertIn(self.CUSTOM_PROMPT, ch_sys)
        self.assertIn("respuesta", ch_sys)

    def test_ollama_inyecta_system_y_guardrail(self):
        captured_payloads = []

        def fake_urlopen(req, timeout=20.0):
            body = json.loads(req.data.decode("utf-8"))
            captured_payloads.append(body)
            if len(captured_payloads) == 1:
                resp = '{"mensaje":"Bien Ollama","recomendacion":"Practica"}'
            else:
                resp = '{"respuesta":"Hola desde Ollama"}'
            return _FakeHTTPResponse({"response": resp})

        eng = self._engine_with({
            "AI_ENABLED": "true",
            "AI_PROVIDER": "local_ollama",
            "AI_MODEL": "llama3.2",
            "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
        })
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            fb = eng._generate_ollama("prompt fb")
            ch = eng._generate_chat_ollama("prompt chat")

        self.assertEqual(fb, {"mensaje": "Bien Ollama", "recomendacion": "Practica"})
        self.assertEqual(ch, {"respuesta": "Hola desde Ollama"})
        self.assertIn(self.CUSTOM_PROMPT, captured_payloads[0]["system"])
        self.assertIn("recomendacion", captured_payloads[0]["system"])
        self.assertIn(self.CUSTOM_PROMPT, captured_payloads[1]["system"])
        self.assertIn("respuesta", captured_payloads[1]["system"])

    def test_asistente_docente_y_admin_usan_llm_con_prompt_y_hacen_fallback_silencioso(self):
        captured = []

        def fake_urlopen(req, timeout=20.0):
            captured.append(json.loads(req.data.decode("utf-8")))
            return _FakeHTTPResponse({"response": '{"respuesta":"Respuesta LLM copiloto"}'})

        eng = self._engine_with({
            "AI_ENABLED": "true",
            "AI_PROVIDER": "local_ollama",
            "AI_MODEL": "llama3.2",
            "AI_SYSTEM_PROMPT": self.CUSTOM_PROMPT,
        })
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            r_doc = eng.generate_assistant_response(
                mensaje="¿Cómo va mi curso?",
                rol="docente",
                contexto_rol={"cursos": [{"nombre": "BD 1", "matriculados": 10}], "total_estudiantes": 10},
                historial=[],
                contexto_texto="Rol: docente | Cursos activos: 1",
            )
            r_adm = eng.generate_assistant_response(
                mensaje="Resumen global",
                rol="admin",
                contexto_rol={"cursos_activos": 3, "total_estudiantes": 40, "ia_status": eng.get_status()},
                historial=[],
                contexto_texto="Rol: admin | Cursos activos: 3",
            )

        self.assertEqual(r_doc["fuente"], "ia")
        self.assertEqual(r_doc["respuesta"], "Respuesta LLM copiloto")
        self.assertEqual(r_adm["fuente"], "ia")
        self.assertEqual(len(captured), 2)
        self.assertIn(self.CUSTOM_PROMPT, captured[0]["system"])
        self.assertIn(self.CUSTOM_PROMPT, captured[1]["system"])

        # Si el LLM falla, cae silenciosamente al motor por reglas sin lanzar error
        with mock.patch("urllib.request.urlopen", side_effect=RuntimeError("offline")):
            r_fb = eng.generate_assistant_response(
                mensaje="Genera 3 preguntas de SQL JOIN",
                rol="docente",
                contexto_rol={},
                historial=[],
            )
        self.assertEqual(r_fb["fuente"], "reglas")
        self.assertIn("SQL JOIN", r_fb["respuesta"])

    def test_build_chat_prompt_no_sobreescribe_persona_del_system_prompt(self):
        eng = self._engine_with({"AI_ENABLED": "false"})
        prompt = eng._build_chat_prompt(
            mensaje_usuario="¿Qué es un índice?",
            historial=[],
            contexto_estudiante="Nombre: Ana",
        )
        self.assertNotIn("socrático", prompt.lower())
        self.assertIn("instrucciones del sistema", prompt.lower())

    def test_build_admin_y_docente_prompt_incluyen_seccion_mapa_y_conteos_modulos(self):
        eng = self._engine_with({"AI_ENABLED": "false"})

        doc_prompt = eng._build_docente_prompt(
            mensaje="¿Qué puedo hacer en esta pantalla?",
            contexto_rol={
                "seccion_actual": "cuestionarios",
                "cursos": [{"nombre": "Bases de Datos", "paralelo": "A", "matriculados": 12}],
                "total_estudiantes": 12,
                "estudiantes_evaluados": 10,
                "estudiantes_sin_intentos": 2,
                "promedio_curso": 74.5,
                "cuestionarios_resumen": {
                    "total": 4,
                    "propios": 3,
                    "ejemplos": 1,
                    "recientes": [{"titulo": "Quiz SQL", "materia": "BD", "total_preguntas": 6, "es_ejemplo": False}],
                },
                "juegos_resumen": {
                    "total": 2,
                    "en_curso": 0,
                    "terminados": 2,
                    "recientes": [{"pin": "482910", "titulo": "Quiz SQL", "estado": "terminado", "participantes": 9}],
                },
                "periodos_resumen": {"vigente": "2026-1", "activos": 1, "cerrados": 1},
            },
            historial=[],
            contexto_texto="Rol: docente | Cursos activos: 1",
        )
        self.assertIn("cuestionarios", doc_prompt.lower())
        self.assertIn("Estudio de Cuestionarios", doc_prompt)
        self.assertIn("Mapa real de módulos", doc_prompt)
        self.assertIn("4 total (3 propios, 1 ejemplos)", doc_prompt)
        self.assertIn("2 partidas (2 terminadas, 0 en curso)", doc_prompt)
        self.assertIn("2026-1", doc_prompt)

        adm_prompt = eng._build_admin_prompt(
            mensaje="¿Qué hay en administración?",
            contexto_rol={
                "seccion_actual": "docente",
                "periodo_vigente": {"nombre": "2026-1"},
                "periodos_resumen": {"vigente": "2026-1", "activos": 2, "cerrados": 1},
                "cursos_resumen": {"activos": 5, "archivados": 1, "total": 6},
                "cuestionarios_resumen": {
                    "total": 7,
                    "propios": 6,
                    "ejemplos": 1,
                    "recientes": [{"titulo": "Repaso Redes", "materia": "Redes", "total_preguntas": 8, "es_ejemplo": False}],
                },
                "juegos_resumen": {
                    "total": 5,
                    "en_curso": 1,
                    "terminados": 4,
                    "recientes": [{"pin": "112233", "titulo": "Repaso Redes", "estado": "terminado", "participantes": 15}],
                },
                "integraciones_resumen": {"habilitadas": ["Kahoot"], "tokens_activos": 2, "palabras_prohibidas": 3},
                "docentes_activos": 4,
                "total_docentes": 5,
                "total_estudiantes": 80,
                "total_intentos": 220,
                "promedio_global": 76.0,
                "alertas_globales": {"total_alertas": 3, "alta": 1, "media": 2, "sin_actividad": 4},
                "ia_status": eng.get_status(),
            },
            historial=[],
            contexto_texto="Rol: admin | Período: 2026-1",
        )
        self.assertIn("Panel docente", adm_prompt)
        self.assertIn("Mapa real de módulos", adm_prompt)
        self.assertIn("7 total (6 creados, 1 de ejemplo)", adm_prompt)
        self.assertIn("5 partidas (4 terminadas, 1 en curso)", adm_prompt)
        self.assertIn("Kahoot", adm_prompt)
        self.assertIn("2026-1", adm_prompt)


class AgentMessagesMigrationTests(unittest.TestCase):
    """Verifica que una BD SQLite existente con FK heredada migre y acepte filas `staff_{id}`."""

    def test_migracion_elimina_fk_y_preserva_mensajes(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        configure_sqlite_engine(engine, "sqlite:///:memory:")
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE student_profiles ("
                "id INTEGER PRIMARY KEY, student_id VARCHAR UNIQUE, nombre VARCHAR)"
            ))
            conn.execute(text(
                "INSERT INTO student_profiles (id, student_id, nombre) VALUES (1, 'est_ana', 'Ana')"
            ))
            conn.execute(text(
                "CREATE TABLE agent_messages ("
                "id INTEGER PRIMARY KEY, "
                "student_id VARCHAR REFERENCES student_profiles(student_id), "
                "rol VARCHAR, mensaje TEXT, fecha DATETIME)"
            ))
            conn.execute(text(
                "INSERT INTO agent_messages (id, student_id, rol, mensaje) "
                "VALUES (1, 'est_ana', 'user', 'Hola')"
            ))

        # Ejecuta create_all (dispara migrate_agent_messages before_create)
        Base.metadata.create_all(engine)

        with engine.connect() as conn:
            fks = inspect(conn).get_foreign_keys("agent_messages")
            self.assertEqual(fks, [])
            # Preserva el mensaje original del estudiante
            rows = conn.execute(text("SELECT student_id, mensaje FROM agent_messages")).fetchall()
            self.assertEqual(rows, [("est_ana", "Hola")])

        # Ahora insertar un mensaje de staff con PRAGMA foreign_keys=ON debe funcionar sin IntegrityError
        factory = sessionmaker(bind=engine)
        with factory() as db:
            db.add(AgentMessage(student_id="staff_99", rol="user", mensaje="Resumen docente"))
            db.commit()
            count = db.query(AgentMessage).filter(AgentMessage.student_id == "staff_99").count()
            self.assertEqual(count, 1)
        engine.dispose()


class AsistenteYSystemPromptApiTests(unittest.TestCase):
    """Pruebas de integración de /admin/config/llm (ai_system_prompt) y /asistente/*."""

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        configure_sqlite_engine(cls.engine, "sqlite:///:memory:")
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
        env = mock.patch.dict(os.environ, {
            "RATE_LIMIT_ENABLED": "0",
            "AI_ENABLED": "false",
            "AI_SYSTEM_PROMPT": "",
        })
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(main.reset_rate_limiter)
        rapido = mock.patch.object(auth, "PBKDF2_ITERATIONS", 1000)
        rapido.start()
        self.addCleanup(rapido.stop)
        self.addCleanup(self._limpiar)

    def _limpiar(self):
        with self.factory() as session:
            for tabla in reversed(Base.metadata.sorted_tables):
                session.execute(tabla.delete())
            session.commit()

    def h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def _crear_cuenta(self, username: str, role: str, password: str = "clave123") -> tuple[str, int]:
        ph, ps = auth.create_password(password)
        with self.factory() as db:
            u = AccountUser(
                username=username, password_hash=ph, password_salt=ps, role=role, activo=True
            )
            db.add(u)
            db.commit()
            uid = u.id
        r = self.client.post("/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["token"], uid

    def _registrar_estudiante(self, usuario: str, nombre: str) -> tuple[str, str]:
        r = self.client.post(
            "/auth/registro",
            json={"nombre": nombre, "usuario": usuario, "password": "secreto1"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        return data["token"], data["student_id"]

    # ---------- Tests de /admin/config/llm ai_system_prompt ----------

    def test_admin_config_llm_system_prompt_crud_y_restauracion_sobre_env_var(self):
        admin_tok, _ = self._crear_cuenta("admin_cfg", "admin")
        doc_tok, _ = self._crear_cuenta("doc_cfg", "docente")

        # Docente no puede editar ni leer config LLM
        self.assertEqual(
            self.client.get("/admin/config/llm", headers=self.h(doc_tok)).status_code, 403
        )

        # Estado inicial: default activo
        r0 = self.client.get("/admin/config/llm", headers=self.h(admin_tok))
        self.assertEqual(r0.status_code, 200)
        b0 = r0.json()
        self.assertIsNone(b0["ai_system_prompt"])
        self.assertEqual(b0["ai_system_prompt_default"], DEFAULT_SYSTEM_PROMPT)
        self.assertEqual(b0["ai_system_prompt_efectivo"], DEFAULT_SYSTEM_PROMPT)

        # Guardar custom prompt
        custom = "Eres el tutor oficial de Ingeniería de Software. Responde en máximo 4 líneas."
        r1 = self.client.put(
            "/admin/config/llm",
            headers=self.h(admin_tok),
            json={"ai_system_prompt": f"  {custom}  "},
        )
        self.assertEqual(r1.status_code, 200)
        b1 = r1.json()
        self.assertEqual(b1["ai_system_prompt"], custom)
        self.assertEqual(b1["ai_system_prompt_efectivo"], custom)
        self.assertEqual(b1["ai_system_prompt_default"], DEFAULT_SYSTEM_PROMPT)

        # /sistema/ia refleja el flag booleano sin filtrar el contenido
        sys_ia = self.client.get("/sistema/ia").json()
        self.assertTrue(sys_ia["ai_system_prompt_custom_activo"])
        self.assertNotIn("ai_system_prompt", sys_ia)

        # Omitir ai_system_prompt en otro PUT lo deja intacto
        r2 = self.client.put(
            "/admin/config/llm",
            headers=self.h(admin_tok),
            json={"ai_model": "gpt-4o-mini"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["ai_system_prompt"], custom)

        # Enviar "" restaura el default incluso si existe AI_SYSTEM_PROMPT en env var
        with mock.patch.dict(os.environ, {"AI_SYSTEM_PROMPT": "Prompt desde entorno"}):
            r3 = self.client.put(
                "/admin/config/llm",
                headers=self.h(admin_tok),
                json={"ai_system_prompt": ""},
            )
            self.assertEqual(r3.status_code, 200)
            b3 = r3.json()
            self.assertIsNone(b3["ai_system_prompt"])
            self.assertEqual(b3["ai_system_prompt_efectivo"], DEFAULT_SYSTEM_PROMPT)

        # Validación max_length=4000
        r4 = self.client.put(
            "/admin/config/llm",
            headers=self.h(admin_tok),
            json={"ai_system_prompt": "x" * 4001},
        )
        self.assertEqual(r4.status_code, 422)

    # ---------- Tests de autenticación y guardas ----------

    def test_asistente_anonimo_da_401_y_password_temporal_da_403(self):
        self.assertEqual(
            self.client.post("/asistente/mensaje", json={"mensaje": "hola"}).status_code, 401
        )
        self.assertEqual(
            self.client.delete("/asistente/historial").status_code, 401
        )

        # Estudiante con debe_cambiar_password=True recibe 403
        est_tok, _ = self._registrar_estudiante("est_temp", "Estudiante Temp")
        with self.factory() as db:
            u = db.query(AccountUser).filter(AccountUser.username == "est_temp").first()
            u.debe_cambiar_password = True
            db.commit()

        r = self.client.post(
            "/asistente/mensaje", headers=self.h(est_tok), json={"mensaje": "Hola"}
        )
        self.assertEqual(r.status_code, 403)

    # ---------- Tests de estudiante ----------

    def test_asistente_estudiante_multiturno_y_diagnostico(self):
        est_tok, sid = self._registrar_estudiante("est_carlos", "Carlos Ruiz")
        with self.factory() as db:
            db.add(AttemptHistory(
                student_id=sid, puntaje=48, tiempo_respuesta=22,
                materia="Bases de Datos", tema="SQL JOIN",
                errores=json.dumps(["SQL JOIN"]),
                fecha=datetime.utcnow() - timedelta(days=1),
            ))
            db.add(AttemptHistory(
                student_id=sid, puntaje=52, tiempo_respuesta=25,
                materia="Bases de Datos", tema="SQL JOIN",
                errores=json.dumps(["SQL JOIN"]),
                fecha=datetime.utcnow(),
            ))
            db.commit()

        r1 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "Explícame JOIN", "seccion_actual": "progreso"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        b1 = r1.json()
        self.assertEqual(b1["rol"], "estudiante")
        self.assertEqual(b1["fuente"], "reglas")
        self.assertEqual(b1["historial_usado"], 1)
        self.assertFalse(b1["prompt_personalizado"])
        self.assertIn("INNER JOIN", b1["respuesta"])
        self.assertIn("Carlos Ruiz", b1["contexto"])

        # Turno 2 aprovecha memoria conversacional (pide ejemplo sin repetir el tema)
        r2 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "Dame un ejemplo"},
        )
        self.assertEqual(r2.status_code, 200)
        b2 = r2.json()
        self.assertEqual(b2["historial_usado"], 3)
        self.assertIn("LEFT JOIN", b2["respuesta"])

    # ---------- Tests de docente + RBAC + intents ----------

    def test_asistente_docente_rbac_e_intents_copiloto(self):
        doc1_tok, doc1_id = self._crear_cuenta("doc_uno", "docente")
        doc2_tok, doc2_id = self._crear_cuenta("doc_dos", "docente")

        est_a_tok, sid_a = self._registrar_estudiante("est_maria", "María Riesgo")
        est_b_tok, sid_b = self._registrar_estudiante("est_pedro", "Pedro Destacado")
        est_c_tok, sid_c = self._registrar_estudiante("est_ajeno", "Ajeno OtroCurso")

        with self.factory() as db:
            c1 = Curso(nombre="Bases de Datos I", paralelo="A", codigo_inscripcion="BD1001", docente_id=doc1_id, activo=True)
            c2 = Curso(nombre="Física I", paralelo="B", codigo_inscripcion="FI2002", docente_id=doc2_id, activo=True)
            db.add_all([c1, c2])
            db.flush()
            c1_id, c2_id = c1.id, c2.id
            db.add_all([
                Matricula(curso_id=c1_id, student_id=sid_a),
                Matricula(curso_id=c1_id, student_id=sid_b),
                Matricula(curso_id=c2_id, student_id=sid_c),
            ])
            # María en riesgo crítico en SQL JOIN (impulsiva)
            db.add_all([
                AttemptHistory(
                    student_id=sid_a, puntaje=40, tiempo_respuesta=18,
                    materia="Bases de Datos", tema="SQL JOIN",
                    errores=json.dumps(["SQL JOIN"]),
                    fecha=datetime.utcnow() - timedelta(days=2),
                ),
                AttemptHistory(
                    student_id=sid_a, puntaje=45, tiempo_respuesta=20,
                    materia="Bases de Datos", tema="SQL JOIN",
                    errores=json.dumps(["SQL JOIN"]),
                    fecha=datetime.utcnow() - timedelta(days=1),
                ),
                # Pedro bien en Python
                AttemptHistory(
                    student_id=sid_b, puntaje=92, tiempo_respuesta=50,
                    materia="Programación", tema="Python",
                    errores=json.dumps([]),
                    fecha=datetime.utcnow(),
                ),
                # Estudiante de otro docente con nota pésima (NO debe filtrarse a doc1)
                AttemptHistory(
                    student_id=sid_c, puntaje=15, tiempo_respuesta=15,
                    materia="Física", tema="Cinemática",
                    errores=json.dumps(["Vectores"]),
                    fecha=datetime.utcnow(),
                ),
            ])
            db.commit()

        # RBAC: doc1 NO puede consultar el curso de doc2 (403) ni uno inexistente (404)
        r_forb = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Resumen del curso", "curso_id": c2_id},
        )
        self.assertEqual(r_forb.status_code, 403)
        r_404 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Resumen del curso", "curso_id": 99999},
        )
        self.assertEqual(r_404.status_code, 404)

        # Verificar que el 403/404 no ensució el historial del docente
        with self.factory() as db:
            self.assertEqual(
                db.query(AgentMessage).filter(AgentMessage.student_id == f"staff_{doc1_id}").count(),
                0,
            )

        # Intent 1: Estudiantes en riesgo (aislado a curso de doc1, nunca menciona a est_ajeno)
        r_riesgo = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "¿Quién está en riesgo y necesita ayuda?", "curso_id": c1_id},
        )
        self.assertEqual(r_riesgo.status_code, 200, r_riesgo.text)
        b_riesgo = r_riesgo.json()
        self.assertEqual(b_riesgo["rol"], "docente")
        self.assertIn("María Riesgo", b_riesgo["respuesta"])
        self.assertIn("Acción sugerida", b_riesgo["respuesta"])
        self.assertNotIn("Ajeno OtroCurso", b_riesgo["respuesta"])

        # Intent 2: Temas débiles y grupos de refuerzo
        r_temas = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "¿Qué temas debo reforzar y qué grupos armar?", "curso_id": c1_id},
        )
        self.assertEqual(r_temas.status_code, 200)
        txt_temas = r_temas.json()["respuesta"]
        self.assertIn("SQL JOIN", txt_temas)
        self.assertIn("María Riesgo", txt_temas)

        # Intent 3: Generador de preguntas de cuestionario (explícito y automático por tema más débil)
        r_quiz = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Genera 3 preguntas para un cuestionario de Python"},
        )
        self.assertEqual(r_quiz.status_code, 200)
        txt_quiz = r_quiz.json()["respuesta"]
        self.assertIn("Python", txt_quiz)
        self.assertIn("A)", txt_quiz)
        self.assertIn("D)", txt_quiz)
        self.assertIn("Respuesta correcta:", txt_quiz)

        r_quiz_auto = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Dame ideas de preguntas para el tema más flojo", "curso_id": c1_id},
        )
        self.assertEqual(r_quiz_auto.status_code, 200)
        self.assertIn("Respuesta correcta:", r_quiz_auto.json()["respuesta"])

        # Intent 4: Estrategias pedagógicas (detecta perfil impulsivo real)
        r_est = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "¿Qué estrategias usar para estudiantes impulsivos?", "curso_id": c1_id},
        )
        self.assertEqual(r_est.status_code, 200)
        self.assertIn("impulsivo", r_est.json()["respuesta"].lower())

        # Regresión: chip "Estrategias de clase" debe devolver estrategias (no temas débiles)
        r_chip_est = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Estrategias de clase", "curso_id": c1_id},
        )
        self.assertEqual(r_chip_est.status_code, 200)
        txt_chip_est = r_chip_est.json()["respuesta"]
        self.assertIn("Estrategias pedagógicas", txt_chip_est)
        self.assertNotIn("Temas prioritarios para reforzar", txt_chip_est)

        # Regresión: "Resumen general de mis cursos" no debe disparar generador de preguntas por substring "genera"
        r_res_gen = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc1_tok),
            json={"mensaje": "Resumen general de mis cursos"},
        )
        self.assertEqual(r_res_gen.status_code, 200)
        txt_res_gen = r_res_gen.json()["respuesta"]
        self.assertIn("Resumen actual", txt_res_gen)
        self.assertNotIn("Respuesta correcta:", txt_res_gen)

    # ---------- Tests de admin ----------

    def test_asistente_admin_resumen_prompt_y_alertas(self):
        admin_tok, _ = self._crear_cuenta("admin_copilot", "admin")
        _, doc_id = self._crear_cuenta("doc_inst", "docente")
        _, sid = self._registrar_estudiante("est_inst", "Lucía Institucional")

        with self.factory() as db:
            p_vig = PeriodoAcademico(nombre="2026-1", es_vigente=True, activo=True)
            p_cer = PeriodoAcademico(nombre="2025-2", es_vigente=False, activo=False)
            db.add_all([p_vig, p_cer])
            db.flush()
            c = Curso(
                nombre="Algoritmos", codigo_inscripcion="ALG101",
                docente_id=doc_id, periodo_id=p_vig.id, periodo="2026-1", activo=True,
            )
            db.add(c)
            db.flush()
            db.add(Matricula(curso_id=c.id, student_id=sid))
            db.add(AttemptHistory(
                student_id=sid, puntaje=42, tiempo_respuesta=20,
                materia="Algoritmos", tema="Big-O", errores=json.dumps(["Big-O"]),
                fecha=datetime.utcnow(),
            ))
            db.commit()

        # Guardar prompt personalizado para confirmar que admin lo ve reflejado
        custom_prompt = "Usa tono ejecutivo y conciso en todas las respuestas."
        self.client.put(
            "/admin/config/llm",
            headers=self.h(admin_tok),
            json={"ai_system_prompt": custom_prompt},
        )

        # Intent 1: Resumen global
        r_res = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "Dame el resumen de la plataforma", "seccion_actual": "panel_admin"},
        )
        self.assertEqual(r_res.status_code, 200, r_res.text)
        b_res = r_res.json()
        self.assertEqual(b_res["rol"], "admin")
        self.assertTrue(b_res["prompt_personalizado"])
        self.assertIn("2026-1", b_res["respuesta"])
        self.assertIn("personalizado", b_res["respuesta"].lower())

        # Intent 2: Estado de IA y prompt
        r_ia = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿Cómo está configurada la IA y el prompt actual?"},
        )
        self.assertEqual(r_ia.status_code, 200)
        txt_ia = r_ia.json()["respuesta"]
        self.assertIn("Personalizado activo", txt_ia)
        self.assertIn("Usa tono ejecutivo", txt_ia)
        self.assertIn("JSON", txt_ia)

        # Intent 3: Alertas globales y períodos
        r_al = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "Muéstrame alertas globales y períodos"},
        )
        self.assertEqual(r_al.status_code, 200)
        txt_al = r_al.json()["respuesta"]
        self.assertIn("2026-1", txt_al)
        self.assertIn("Lucía Institucional", txt_al)

        # Regresión: "Buenos días" y "¿Cuántos estudiantes hay?" no deben secuestrarse al estado de IA por substring "ia"
        r_buenos = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "Buenos días"},
        )
        self.assertEqual(r_buenos.status_code, 200)
        txt_buenos = r_buenos.json()["respuesta"]
        self.assertIn("Resumen global de la plataforma", txt_buenos)
        self.assertNotIn("Estado actual del motor IA", txt_buenos)

        r_est_cnt = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿Cuántos estudiantes hay?"},
        )
        self.assertEqual(r_est_cnt.status_code, 200)
        txt_est_cnt = r_est_cnt.json()["respuesta"]
        self.assertNotIn("Estado actual del motor IA", txt_est_cnt)
        self.assertIn("1 estudiante(s)", txt_est_cnt)

        r_al_est = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "Alertas de estudiantes en riesgo"},
        )
        self.assertEqual(r_al_est.status_code, 200)
        txt_al_est = r_al_est.json()["respuesta"]
        self.assertIn("Salud académica e infraestructura actual", txt_al_est)
        self.assertNotIn("Estado actual del motor IA", txt_al_est)

        r_diag = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "Diagnóstico de la plataforma"},
        )
        self.assertEqual(r_diag.status_code, 200)
        txt_diag = r_diag.json()["respuesta"]
        self.assertIn("Resumen global de la plataforma", txt_diag)
        self.assertNotIn("Estado actual del motor IA", txt_diag)

    # ---------- Tests de DELETE /asistente/historial ----------

    def test_delete_historial_borra_solo_mensajes_del_usuario_actual(self):
        admin_tok, admin_id = self._crear_cuenta("admin_del", "admin")
        doc_tok, doc_id = self._crear_cuenta("doc_del", "docente")
        est_tok, est_sid = self._registrar_estudiante("est_del", "Sofía Borrar")

        # Cada rol envía un mensaje
        self.assertEqual(
            self.client.post("/asistente/mensaje", headers=self.h(admin_tok), json={"mensaje": "Hola"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/asistente/mensaje", headers=self.h(doc_tok), json={"mensaje": "Hola"}).status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/asistente/mensaje", headers=self.h(est_tok), json={"mensaje": "Hola"}).status_code,
            200,
        )

        # Docente limpia SOLO su historial
        r_del = self.client.delete("/asistente/historial", headers=self.h(doc_tok))
        self.assertEqual(r_del.status_code, 200)
        self.assertEqual(r_del.json()["eliminados"], 2)

        with self.factory() as db:
            self.assertEqual(
                db.query(AgentMessage).filter(AgentMessage.student_id == f"staff_{doc_id}").count(), 0
            )
            self.assertEqual(
                db.query(AgentMessage).filter(AgentMessage.student_id == f"staff_{admin_id}").count(), 2
            )
            self.assertEqual(
                db.query(AgentMessage).filter(AgentMessage.student_id == est_sid).count(), 2
            )

        # Siguiente turno del docente arranca desde historial_usado == 1
        r_nuevo = self.client.post(
            "/asistente/mensaje", headers=self.h(doc_tok), json={"mensaje": "Resumen"}
        )
        self.assertEqual(r_nuevo.status_code, 200)
        self.assertEqual(r_nuevo.json()["historial_usado"], 1)

    # ---------- Tests de contexto por pantalla, cross-tab y capacidades cruzadas ----------

    def test_asistente_admin_contexto_pantalla_cross_tab_y_generar_preguntas(self):
        admin_tok, admin_id = self._crear_cuenta("admin_nav", "admin")
        _, doc_id = self._crear_cuenta("doc_nav", "docente")
        _, sid = self._registrar_estudiante("est_nav", "Elena Vega")

        with self.factory() as db:
            p_vig = PeriodoAcademico(nombre="2026-1", es_vigente=True, activo=True)
            db.add(p_vig)
            db.flush()
            curso = Curso(
                nombre="Matemáticas Aplicadas", paralelo="A", codigo_inscripcion="MAT101",
                docente_id=doc_id, periodo_id=p_vig.id, periodo="2026-1", activo=True,
            )
            db.add(curso)
            db.flush()
            db.add(Matricula(curso_id=curso.id, student_id=sid))

            # Cuestionario propio y de ejemplo
            q_ej = Cuestionario(
                titulo="Diagnóstico SQL Base", materia="Bases de Datos",
                docente_id=None, es_ejemplo=True,
            )
            q_prop = Cuestionario(
                titulo="Evaluación Álgebra Lineal", materia="Matemáticas",
                docente_id=admin_id, es_ejemplo=False,
            )
            db.add_all([q_ej, q_prop])
            db.flush()
            db.add_all([
                PreguntaCuestionario(
                    cuestionario_id=q_ej.id, orden=0, enunciado="¿Qué hace INNER JOIN?",
                    opciones=["Une coincidencias", "Borra filas", "Crea tabla", "Ordena"],
                    correcta_index=0, tema="SQL JOIN",
                ),
                PreguntaCuestionario(
                    cuestionario_id=q_prop.id, orden=0, enunciado="Resuelve 2x = 8",
                    opciones=["2", "4", "6", "8"], correcta_index=1, tema="Ecuaciones",
                ),
            ])

            # Partida terminada en historial
            gs = GameSession(
                id="654321", creado_por="admin_nav", docente_id=admin_id,
                estado="terminado", titulo="Evaluación Álgebra Lineal", materia="Matemáticas",
                preguntas_json=json.dumps([{"enunciado": "2x=8", "opciones": ["2", "4"], "correcta_index": 1, "tema": "Ecuaciones"}]),
                curso_id=curso.id, creado_en=datetime.utcnow() - timedelta(hours=2),
                terminado_en=datetime.utcnow() - timedelta(hours=1),
            )
            db.add(gs)
            db.flush()
            db.add(ParticipacionJuego(
                pin="654321", student_id=sid, apodo="Elena", es_invitado=False,
                puntaje=80, aciertos=1, total_preguntas=1, posicion=1,
            ))

            # Palabra prohibida y registro con etiqueta duplicada 'Matemáticas - Matemáticas'
            db.add(BannedNickname(palabra="ofensivo", creado_por="admin_nav"))
            db.add(AttemptHistory(
                student_id=sid, puntaje=45, tiempo_respuesta=22,
                materia="Matemáticas", tema="Matemáticas - Matemáticas",
                errores=json.dumps(["Signos"]), fecha=datetime.utcnow(),
            ))
            db.commit()

        # 1. Admin en pantalla Cuestionarios pregunta coloquialmente "el tema de cuestionarios/"
        r_q1 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "el tema de cuestionarios/", "seccion_actual": "cuestionarios"},
        )
        self.assertEqual(r_q1.status_code, 200, r_q1.text)
        txt_q1 = r_q1.json()["respuesta"]
        self.assertIn("Cuestionarios", txt_q1)
        self.assertIn("2 cuestionario(s)", txt_q1)
        self.assertIn("Evaluación Álgebra Lineal", txt_q1)
        self.assertNotIn("Snapshot actual", txt_q1)

        # 2. Variante coloquial "lo de cuestionarios que es?"
        r_q2 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "lo de cuestionarios que es?", "seccion_actual": "cuestionarios"},
        )
        self.assertEqual(r_q2.status_code, 200)
        txt_q2 = r_q2.json()["respuesta"]
        self.assertIn("Estudio de Cuestionarios", txt_q2)
        self.assertIn("2 cuestionario(s)", txt_q2)

        # 3. Seguimiento multi-turno sobre Cuestionarios ("¿cómo creo uno paso a paso?")
        r_q3 = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿cómo creo uno paso a paso?", "seccion_actual": "cuestionarios"},
        )
        self.assertEqual(r_q3.status_code, 200)
        txt_q3 = r_q3.json()["respuesta"]
        self.assertIn("Paso a paso", txt_q3)
        self.assertIn("Cuestionarios", txt_q3)

        # 4. Admin en Panel docente pregunta cross-tab por Administración
        r_adm = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿qué hay en administración?", "seccion_actual": "docente"},
        )
        self.assertEqual(r_adm.status_code, 200)
        txt_adm = r_adm.json()["respuesta"]
        for sub in ("Docentes", "Períodos", "Inteligencia artificial", "Moderación", "Integraciones"):
            self.assertIn(sub, txt_adm)
        self.assertIn("2026-1", txt_adm)
        self.assertIn("1 palabra(s) prohibida(s)", txt_adm)

        # 5. Admin en Panel docente pregunta cross-tab por Historial
        r_hist = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿para qué sirve historial?", "seccion_actual": "docente"},
        )
        self.assertEqual(r_hist.status_code, 200)
        txt_hist = r_hist.json()["respuesta"]
        self.assertIn("Historial de juegos", txt_hist)
        self.assertIn("654321", txt_hist)
        self.assertIn("distractor dominante", txt_hist.lower())

        # 6. Admin en Panel docente ("panel") pregunta "¿qué puedo hacer aquí?" (screen-aware + sin duplicado 'Matemáticas - Matemáticas')
        r_aqui = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿qué puedo hacer aquí?", "seccion_actual": "panel"},
        )
        self.assertEqual(r_aqui.status_code, 200)
        txt_aqui = r_aqui.json()["respuesta"]
        self.assertIn("Panel docente", txt_aqui)
        self.assertIn("Matemáticas", txt_aqui)
        self.assertNotIn("Matemáticas - Matemáticas", txt_aqui)

        # 7. Admin pregunta cross-tab por integraciones, períodos, juego en vivo y cambio de prompt
        r_int = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿qué son las integraciones?", "seccion_actual": "panel"},
        )
        self.assertEqual(r_int.status_code, 200)
        txt_int = r_int.json()["respuesta"]
        self.assertIn("Kahoot", txt_int)
        self.assertIn("Quizizz", txt_int)
        self.assertIn("Classcraft", txt_int)

        r_per = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿cómo funcionan los períodos?", "seccion_actual": "panel"},
        )
        self.assertEqual(r_per.status_code, 200)
        txt_per = r_per.json()["respuesta"]
        self.assertIn("2026-1", txt_per)
        self.assertIn("Períodos académicos", txt_per)

        r_prompt = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "¿cómo cambio el prompt?", "seccion_actual": "panel"},
        )
        self.assertEqual(r_prompt.status_code, 200)
        self.assertIn("Administración > Inteligencia artificial", r_prompt.json()["respuesta"])

        # 8. Admin puede usar capacidades docentes: generar 3 preguntas sobre SQL
        r_gen = self.client.post(
            "/asistente/mensaje",
            headers=self.h(admin_tok),
            json={"mensaje": "genera 3 preguntas sobre SQL", "seccion_actual": "cuestionarios"},
        )
        self.assertEqual(r_gen.status_code, 200)
        txt_gen = r_gen.json()["respuesta"]
        self.assertIn("SQL", txt_gen)
        self.assertIn("A)", txt_gen)
        self.assertIn("D)", txt_gen)
        self.assertIn("Respuesta correcta:", txt_gen)

    def test_asistente_docente_contexto_pantalla_y_cross_tab(self):
        doc_tok, doc_id = self._crear_cuenta("doc_nav2", "docente")
        with self.factory() as db:
            p = PeriodoAcademico(nombre="2026-1", es_vigente=True, activo=True)
            db.add(p)
            db.flush()
            db.add(Curso(
                nombre="Programación Web", paralelo="B", codigo_inscripcion="WEB202",
                docente_id=doc_id, periodo_id=p.id, periodo="2026-1", activo=True,
            ))
            db.commit()

        # Docente en pantalla Cursos pregunta "¿qué puedo hacer aquí?"
        r_cur = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc_tok),
            json={"mensaje": "¿qué puedo hacer aquí?", "seccion_actual": "cursos"},
        )
        self.assertEqual(r_cur.status_code, 200, r_cur.text)
        txt_cur = r_cur.json()["respuesta"]
        self.assertIn("Cursos", txt_cur)
        self.assertIn("1 curso(s) activo(s)", txt_cur)
        self.assertIn("2026-1", txt_cur)
        self.assertIn("código de inscripción", txt_cur.lower())

        # Docente pregunta cross-tab por Importar notas y Juego en vivo
        r_imp = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc_tok),
            json={"mensaje": "¿cómo funciona importar notas?", "seccion_actual": "cursos"},
        )
        self.assertEqual(r_imp.status_code, 200)
        txt_imp = r_imp.json()["respuesta"]
        self.assertIn("Importar notas", txt_imp)
        self.assertIn("plantilla Excel", txt_imp)
        self.assertIn("cédula", txt_imp.lower())

        r_juego = self.client.post(
            "/asistente/mensaje",
            headers=self.h(doc_tok),
            json={"mensaje": "¿cómo lanzo un juego en vivo?", "seccion_actual": "cursos"},
        )
        self.assertEqual(r_juego.status_code, 200)
        txt_juego = r_juego.json()["respuesta"]
        self.assertIn("Juego en vivo", txt_juego)
        self.assertIn("PIN", txt_juego)
        self.assertIn("Consola de Lanzamiento", txt_juego)

    def test_asistente_estudiante_ayuda_plataforma_sin_romper_tutoria(self):
        est_tok, sid = self._registrar_estudiante("est_guia", "Sofía Morales")
        _, doc_id = self._crear_cuenta("doc_guia", "docente")
        with self.factory() as db:
            c = Curso(
                nombre="Redes I", paralelo="A", codigo_inscripcion="RED101",
                docente_id=doc_id, activo=True,
            )
            db.add(c)
            db.flush()
            db.add(Matricula(curso_id=c.id, student_id=sid))
            db.add(AttemptHistory(
                student_id=sid, puntaje=82, tiempo_respuesta=35,
                materia="Redes", tema="TCP/UDP", errores=json.dumps([]),
                fecha=datetime.utcnow(),
            ))
            db.commit()

        # 1. ¿Qué veo en mi progreso?
        r_prog = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "¿qué veo en mi progreso?", "seccion_actual": "chat"},
        )
        self.assertEqual(r_prog.status_code, 200, r_prog.text)
        txt_prog = r_prog.json()["respuesta"]
        self.assertIn("Mi progreso", txt_prog)
        self.assertIn("82/100", txt_prog)
        self.assertIn("insignias", txt_prog.lower())

        # 2. ¿Cómo me uno a un juego?
        r_join = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "¿cómo me uno a un juego?", "seccion_actual": "chat"},
        )
        self.assertEqual(r_join.status_code, 200)
        txt_join = r_join.json()["respuesta"]
        self.assertIn("Unirme a un juego", txt_join)
        self.assertIn("PIN", txt_join)

        # 3. Estudiante en pantalla Mis cursos ("cursos") pregunta "¿qué puedo hacer aquí?"
        r_mc = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "¿qué puedo hacer aquí?", "seccion_actual": "cursos"},
        )
        self.assertEqual(r_mc.status_code, 200)
        txt_mc = r_mc.json()["respuesta"]
        self.assertIn("Mis cursos", txt_mc)
        self.assertIn("Redes I", txt_mc)

        # 4. La tutoría académica sigue funcionando con normalidad
        r_tut = self.client.post(
            "/asistente/mensaje",
            headers=self.h(est_tok),
            json={"mensaje": "Explícame Python", "seccion_actual": "chat"},
        )
        self.assertEqual(r_tut.status_code, 200)
        self.assertIn("indentación", r_tut.json()["respuesta"].lower())

    def test_regresion_exhaustiva_chips_asistente_todos_los_roles_y_pestanas(self):
        """Verifica que TODOS los chips de AsistenteDrawer enruten a su intención real sin caer al fallback."""
        admin_tok, admin_id = self._crear_cuenta("admin_chips", "admin")
        doc_tok, doc_id = self._crear_cuenta("doc_chips", "docente")
        est_tok, sid = self._registrar_estudiante("est_chips", "Diego Chips")

        with self.factory() as db:
            p_vig = PeriodoAcademico(nombre="2026-1", es_vigente=True, activo=True)
            db.add(p_vig)
            db.flush()
            curso = Curso(
                nombre="Bases de Datos II", paralelo="A", codigo_inscripcion="BD2026",
                docente_id=doc_id, periodo_id=p_vig.id, periodo="2026-1", activo=True,
            )
            db.add(curso)
            db.flush()
            db.add(Matricula(curso_id=curso.id, student_id=sid))

            q = Cuestionario(
                titulo="Quiz SQL Avanzado", materia="Bases de Datos",
                docente_id=doc_id, es_ejemplo=False,
            )
            db.add(q)
            db.flush()
            db.add(PreguntaCuestionario(
                cuestionario_id=q.id, orden=0, enunciado="¿Qué hace LEFT JOIN?",
                opciones=["Conserva filas izquierda", "Borra tabla", "Ordena", "Agrupa"],
                correcta_index=0, tema="SQL JOIN",
            ))

            gs = GameSession(
                id="778899", creado_por="doc_chips", docente_id=doc_id,
                estado="terminado", titulo="Quiz SQL Avanzado", materia="Bases de Datos",
                preguntas_json=json.dumps([{"enunciado": "LEFT JOIN", "opciones": ["A", "B"], "correcta_index": 0, "tema": "SQL JOIN"}]),
                curso_id=curso.id, creado_en=datetime.utcnow() - timedelta(hours=1),
                terminado_en=datetime.utcnow() - timedelta(minutes=30),
            )
            db.add(gs)
            db.flush()
            db.add(ParticipacionJuego(
                pin="778899", student_id=sid, apodo="Diego", es_invitado=False,
                puntaje=45, aciertos=0, total_preguntas=1, posicion=1,
            ))
            db.add(AttemptHistory(
                student_id=sid, puntaje=42, tiempo_respuesta=19,
                materia="Bases de Datos", tema="SQL JOIN",
                errores=json.dumps(["SQL JOIN"]), fecha=datetime.utcnow(),
            ))
            db.commit()

        fallback_markers = (
            "Te ayudo desde la vista",
            "Dime con confianza qué necesitas hacer en",
            "No reconocí",
            "Para ayudarte mejor sin adivinar",
        )

        def consultar(token: str, mensaje: str, seccion: str, limpiar: bool = True) -> str:
            if limpiar:
                self.client.delete("/asistente/historial", headers=self.h(token))
            resp = self.client.post(
                "/asistente/mensaje",
                headers=self.h(token),
                json={"mensaje": mensaje, "seccion_actual": seccion},
            )
            self.assertEqual(resp.status_code, 200, f"Fallo en ({seccion}) {mensaje!r}: {resp.text}")
            texto = resp.json()["respuesta"]
            for marker in fallback_markers:
                self.assertNotIn(
                    marker,
                    texto,
                    f"Chip cayó en fallback ({marker!r}) para seccion={seccion!r}, msg={mensaje!r}:\n{texto}",
                )
            return texto

        # 1. Todos los chips iniciales y de seguimiento para ADMIN
        admin_cases = [
            # panel / docente
            ("panel", "Resumen de la plataforma", ("Resumen global de la plataforma",)),
            ("panel", "Alertas académicas globales", ("Salud académica e infraestructura actual",)),
            ("panel", "¿Qué hay en Administración?", ("Administración", "Docentes", "Integraciones")),
            ("panel", "¿Para qué sirve Cuestionarios?", ("Cuestionarios", "Cómo usarlo:")),
            ("panel", "¿Qué puedo hacer en Panel docente?", ("Panel docente", "Cómo usarlo:")),
            # cursos
            ("cursos", "¿Qué puedo hacer en Cursos?", ("Cursos", "código de inscripción", "Cómo usarlo:")),
            ("cursos", "¿Cómo funcionan los períodos?", ("Períodos académicos", "2026-1")),
            ("cursos", "¿Cómo cargo estudiantes desde Excel?", ("Cursos", "nómina")),
            ("cursos", "Alertas globales", ("Salud académica e infraestructura actual",)),
            # cuestionarios
            ("cuestionarios", "¿Qué puedo hacer en Cuestionarios?", ("Cuestionarios", "Cómo usarlo:")),
            ("cuestionarios", "Genera 3 preguntas sobre SQL", ("SQL", "A)", "Respuesta correcta:")),
            ("cuestionarios", "¿Cómo creo un cuestionario paso a paso?", ("Cuestionarios", "Cómo usarlo:")),
            # juego
            ("juego", "¿Cómo lanzo un juego en vivo?", ("Juego en vivo", "PIN")),
            ("juego", "¿Cómo se unen los estudiantes?", ("Juego en vivo", "PIN")),
            ("juego", "Genera 3 preguntas para un quiz", ("A)", "Respuesta correcta:")),
            ("juego", "¿Para qué sirve el historial?", ("Historial de juegos",)),
            ("juego", "¿Qué puedo hacer en Juego en vivo?", ("Juego en vivo", "Cómo usarlo:")),
            # historial
            ("historial", "¿Qué muestra el historial de juegos?", ("Historial de juegos",)),
            ("historial", "Resumen de partidas recientes", ("Historial de juegos", "778899")),
            ("historial", "¿Qué temas debo reforzar?", ("Temas prioritarios para reforzar", "SQL JOIN")),
            ("historial", "¿Qué puedo hacer en Historial de juegos?", ("Historial de juegos", "Cómo usarlo:")),
            # carga (Importar notas)
            ("carga", "¿Cómo importo notas desde Excel?", ("Importar notas", "plantilla Excel")),
            ("carga", "¿Qué columnas necesita la plantilla?", ("Importar notas", "usuario", "cedula")),
            ("carga", "¿Qué puedo hacer en Importar notas?", ("Importar notas", "Cómo usarlo:")),
            # integraciones
            ("integraciones", "¿Cómo funcionan las integraciones?", ("Integraciones", "Kahoot")),
            ("integraciones", "¿Cómo genero un token de webhook?", ("Integraciones", "X-Role-Token")),
            ("integraciones", "¿Qué puedo hacer en Integraciones?", ("Integraciones", "Cómo usarlo:")),
            # admin
            ("admin", "¿Qué incluye Administración?", ("Administración", "Sub-pestañas disponibles:")),
            ("admin", "Estado del motor IA y el prompt", ("Estado actual del motor IA",)),
            ("admin", "Resumen de cursos y períodos", ("Período vigente", "Cursos:")),
            ("admin", "¿Qué puedo hacer en Administración?", ("Administración", "Cómo usarlo:")),
        ]
        for seccion, chip, esperados in admin_cases:
            txt = consultar(admin_tok, chip, seccion)
            for esperado in esperados:
                self.assertIn(
                    esperado.lower(),
                    txt.lower(),
                    f"[ADMIN seccion={seccion}] Chip {chip!r} no incluyó {esperado!r}. Respuesta:\n{txt}",
                )

        # 2. Todos los chips iniciales y de seguimiento para DOCENTE
        docente_cases = [
            ("panel", "Resumen de mis cursos", ("Resumen actual",)),
            ("panel", "¿Quién está en riesgo y qué hago?", ("alerta", "Diego Chips")),
            ("panel", "Grupos de refuerzo sugeridos", ("Temas prioritarios para reforzar", "SQL JOIN")),
            ("panel", "¿Cómo lanzo un juego en vivo?", ("Juego en vivo", "PIN")),
            ("panel", "¿Qué puedo hacer en Panel docente?", ("Panel docente", "Cómo usarlo:")),
            ("cursos", "¿Qué puedo hacer en Cursos?", ("Cursos", "código de inscripción", "Cómo usarlo:")),
            ("cursos", "¿Cómo funcionan los períodos?", ("Períodos académicos", "2026-1")),
            ("cursos", "¿Cómo cargo estudiantes desde Excel?", ("Cursos", "nómina")),
            ("cursos", "¿Quién está en riesgo?", ("alerta", "Diego Chips")),
            ("cuestionarios", "¿Qué puedo hacer en Cuestionarios?", ("Cuestionarios", "Cómo usarlo:")),
            ("cuestionarios", "Genera 3 preguntas sobre SQL", ("SQL", "A)", "Respuesta correcta:")),
            ("cuestionarios", "¿Cómo creo un cuestionario paso a paso?", ("Cuestionarios", "Cómo usarlo:")),
            ("juego", "¿Cómo se unen los estudiantes?", ("Juego en vivo", "PIN")),
            ("juego", "Genera 3 preguntas para un quiz", ("A)", "Respuesta correcta:")),
            ("juego", "¿Para qué sirve el historial?", ("Historial de juegos",)),
            ("juego", "¿Qué puedo hacer en Juego en vivo?", ("Juego en vivo", "Cómo usarlo:")),
            ("historial", "¿Qué muestra el historial de juegos?", ("Historial de juegos",)),
            ("historial", "Resumen de partidas recientes", ("Historial de juegos", "778899")),
            ("historial", "¿Qué temas debo reforzar?", ("Temas prioritarios para reforzar", "SQL JOIN")),
            ("historial", "Grupos de refuerzo", ("Temas prioritarios para reforzar", "Grupos de refuerzo")),
            ("historial", "¿Qué puedo hacer en Historial de juegos?", ("Historial de juegos", "Cómo usarlo:")),
            ("carga", "¿Cómo importo notas desde Excel?", ("Importar notas", "plantilla Excel")),
            ("carga", "¿Qué columnas necesita la plantilla?", ("Importar notas", "usuario", "cedula")),
            ("carga", "¿Qué puedo hacer en Importar notas?", ("Importar notas", "Cómo usarlo:")),
        ]
        for seccion, chip, esperados in docente_cases:
            txt = consultar(doc_tok, chip, seccion)
            for esperado in esperados:
                self.assertIn(
                    esperado.lower(),
                    txt.lower(),
                    f"[DOCENTE seccion={seccion}] Chip {chip!r} no incluyó {esperado!r}. Respuesta:\n{txt}",
                )
            # Garantía explícita: "plantilla" jamás debe colisionar con "plan" de temas débiles
            if "plantilla" in chip.lower():
                self.assertNotIn("Temas prioritarios para reforzar", txt)

        # 3. Todos los chips iniciales y de seguimiento para ESTUDIANTE
        estudiante_cases = [
            ("chat", "¿Cómo voy y qué debo estudiar?", ("SQL JOIN",)),
            ("chat", "Analiza mis errores", ("SQL JOIN",)),
            ("chat", "Explícame JOIN en SQL", ("INNER JOIN", "LEFT JOIN")),
            ("chat", "Ponme un ejercicio práctico", ("Ejercicio rápido",)),
            ("chat", "¿Qué puedo hacer en Chat?", ("Tutor conversacional (Chat)", "Cómo usarlo:")),
            ("progreso", "¿Qué veo en Mi progreso?", ("Mi progreso", "Cómo usarlo:")),
            ("progreso", "¿Qué puedo hacer en Mi progreso?", ("Mi progreso", "Cómo usarlo:")),
            ("unirse", "¿Cómo me uno a un juego?", ("Unirme a un juego", "PIN")),
            ("unirse", "¿Qué puedo hacer en Unirse a un juego?", ("Unirme a un juego", "Cómo usarlo:")),
            ("cursos", "¿Cómo me inscribo a un curso?", ("Mis cursos", "código")),
            ("cursos", "¿Qué puedo hacer en Mis cursos?", ("Mis cursos", "Cómo usarlo:")),
            ("estudiante", "¿Para qué sirve registrar un intento?", ("Registrar intento", "Cómo usarlo:")),
            ("chat", "Dame un ejemplo", ("Ejemplo aplicado",)),
            ("chat", "Ponme un ejercicio", ("Ejercicio rápido",)),
        ]
        for seccion, chip, esperados in estudiante_cases:
            txt = consultar(est_tok, chip, seccion)
            for esperado in esperados:
                self.assertIn(
                    esperado.lower(),
                    txt.lower(),
                    f"[ESTUDIANTE seccion={seccion}] Chip {chip!r} no incluyó {esperado!r}. Respuesta:\n{txt}",
                )

        # 4. Flujos multi-turno críticos de 'Paso a paso' (sin secuestro por palabras incidentales y con fallback a seccion_actual)
        # 4a. Admin en Panel docente pide Resumen de la plataforma (que menciona Cuestionarios/Partidas) y luego 'Paso a paso'
        consultar(admin_tok, "Resumen de la plataforma", "panel", limpiar=True)
        txt_paso_adm = consultar(admin_tok, "Paso a paso", "panel", limpiar=False)
        self.assertIn("Paso a paso en **Panel docente**", txt_paso_adm)
        self.assertNotIn("Cuestionarios", txt_paso_adm)

        # 4b. Docente en Cursos pide Resumen de mis cursos (que menciona Cuestionarios/Juego/Historial) y luego 'Paso a paso'
        consultar(doc_tok, "Resumen de mis cursos", "cursos", limpiar=True)
        txt_paso_doc = consultar(doc_tok, "Paso a paso", "cursos", limpiar=False)
        self.assertIn("Paso a paso en **Cursos**", txt_paso_doc)
        self.assertNotIn("Estudio de Cuestionarios", txt_paso_doc)

        # 4c. Docente en Importar notas sin historial previo pulsa 'Paso a paso' -> cae limpiamente a seccion_actual
        txt_paso_carga = consultar(doc_tok, "Paso a paso", "carga", limpiar=True)
        self.assertIn("Paso a paso en **Importar notas**", txt_paso_carga)

        # 4d. Estudiante en Mi progreso pulsa 'Paso a paso' -> guía paso a paso de Mi progreso
        txt_paso_prog = consultar(est_tok, "Paso a paso", "progreso", limpiar=True)
        self.assertIn("Paso a paso en **Mi progreso**", txt_paso_prog)

        # 4e. Estudiante en Chat tras pedir un ejercicio (esperando_ejercicio=True) pulsa 'Paso a paso'
        #     NO debe tratarse como intento de respuesta ("¡Buen intento..."), sino desglosar el tema activo
        consultar(est_tok, "Explícame JOIN en SQL", "chat", limpiar=True)
        consultar(est_tok, "Ponme un ejercicio práctico", "chat", limpiar=False)
        txt_paso_est_tema = consultar(est_tok, "Paso a paso", "chat", limpiar=False)
        self.assertIn("Paso a paso sobre **SQL JOIN**", txt_paso_est_tema)
        self.assertNotIn("¡Buen intento", txt_paso_est_tema)


if __name__ == "__main__":
    unittest.main()
