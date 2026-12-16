"""Pruebas integrales de los fixes críticos de seguridad, estabilidad, RBAC, analítica y UX."""
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import openpyxl
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import auth
import database
import main
from ai_engine import AIFeedbackEngine, DEFAULT_HTTP_TIMEOUT
from analytics import StudentAnalytics
from base_api import ApiTestCase
from models import AccountUser, AttemptHistory, StudentProfile


class DatabaseAndApiInfoTests(ApiTestCase):
    def test_mask_database_url_oculta_password_por_defecto_sin_env(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DB_PASSWORD", None)
            masked = database.mask_database_url(
                "postgresql://postgres:password@db.internal:5432/agente_educativo"
            )
            self.assertEqual(masked, "postgresql://postgres:***@db.internal:5432/agente_educativo")
            self.assertNotIn("password", masked)
            self.assertEqual(
                database.mask_database_url("sqlite:///./students.db"),
                "sqlite:///./students.db",
            )

    def test_api_info_no_expone_credenciales_host_ni_detalles_internos(self):
        r = self.client.get("/api/info")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["nombre"], "Agente Educativo Inteligente")
        self.assertEqual(body["estado"], "ok")
        self.assertIn("version", body)
        self.assertEqual(body["bd"], {"tipo": database.DB_TYPE})
        self.assertNotIn("url", body["bd"])
        self.assertNotIn("ia", body)
        self.assertNotIn("password", r.text.lower())

    def test_sqlite_pragmas_foreign_keys_y_wal_solo_en_archivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prueba.db"
            file_url = f"sqlite:///{db_path.as_posix()}"
            file_engine = create_engine(file_url, connect_args={"check_same_thread": False})
            database.configure_sqlite_engine(file_engine, file_url)
            try:
                with file_engine.connect() as conn:
                    fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
                    jm = conn.execute(text("PRAGMA journal_mode")).scalar()
                self.assertEqual(fk, 1)
                self.assertEqual(str(jm).lower(), "wal")
            finally:
                file_engine.dispose()

        mem_engine = create_engine("sqlite:///:memory:")
        database.configure_sqlite_engine(mem_engine, "sqlite:///:memory:")
        try:
            with mem_engine.connect() as conn:
                fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
                jm = conn.execute(text("PRAGMA journal_mode")).scalar()
            self.assertEqual(fk, 1)
            self.assertEqual(str(jm).lower(), "memory")
        finally:
            mem_engine.dispose()

    def test_resolve_sqlite_url_normaliza_rutas_y_crea_directorio(self):
        self.assertEqual(database.resolve_sqlite_url(None), "sqlite:///./students.db")
        self.assertEqual(database.resolve_sqlite_url(""), "sqlite:///./students.db")
        self.assertEqual(database.resolve_sqlite_url("./students.db"), "sqlite:///./students.db")
        self.assertEqual(database.resolve_sqlite_url(":memory:"), "sqlite:///:memory:")
        self.assertEqual(
            database.resolve_sqlite_url("/app/data/students.db", ensure_parent=False),
            "sqlite:////app/data/students.db",
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sub" / "nested" / "students.db"
            self.assertFalse(target.parent.exists())
            url = database.resolve_sqlite_url(str(target))
            self.assertTrue(target.parent.is_dir())
            self.assertEqual(url, f"sqlite:///{target.as_posix()}")


class AiEngineSecurityAndTimeoutTests(unittest.TestCase):
    def test_openai_y_anthropic_reciben_timeout_explicito(self):
        mock_response = mock.MagicMock()
        mock_response.choices = [mock.MagicMock(message=mock.MagicMock(content='{"mensaje":"ok","recomendacion":"sigue"}'))]
        mock_openai_client = mock.MagicMock()
        mock_openai_client.chat.completions.create.return_value = mock_response
        mock_openai_cls = mock.MagicMock(return_value=mock_openai_client)
        fake_openai = types.ModuleType("openai")
        fake_openai.OpenAI = mock_openai_cls

        with mock.patch.dict(os.environ, {"AI_ENABLED": "true", "AI_PROVIDER": "openai", "OPENAI_API_KEY": "sk-test"}):
            engine = AIFeedbackEngine()
            with mock.patch.dict(sys.modules, {"openai": fake_openai}):
                res = engine._generate_openai("hola")
        self.assertEqual(res, {"mensaje": "ok", "recomendacion": "sigue"})
        mock_openai_cls.assert_called_once_with(api_key="sk-test", timeout=DEFAULT_HTTP_TIMEOUT)

        mock_anth_client = mock.MagicMock()
        mock_anth_client.messages.create.return_value = mock.MagicMock(
            content=[mock.MagicMock(type="text", text='{"respuesta":"hola alumno"}')]
        )
        mock_anth_cls = mock.MagicMock(return_value=mock_anth_client)
        fake_anthropic = types.ModuleType("anthropic")
        fake_anthropic.Anthropic = mock_anth_cls

        with mock.patch.dict(os.environ, {"AI_ENABLED": "true", "AI_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "ak-test"}):
            engine = AIFeedbackEngine()
            with mock.patch.dict(sys.modules, {"anthropic": fake_anthropic}):
                res_chat = engine._generate_chat_anthropic("hola")
        self.assertEqual(res_chat, {"respuesta": "hola alumno"})
        mock_anth_cls.assert_called_once_with(api_key="ak-test", timeout=DEFAULT_HTTP_TIMEOUT)

    def test_gemini_usa_header_en_vez_de_query_param_y_timeout(self):
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value.read.return_value = json.dumps({
            "candidates": [{"content": {"parts": [{"text": '{"mensaje":"bien","recomendacion":"repasa"}'}]}}]
        }).encode("utf-8")

        with mock.patch.dict(os.environ, {
            "AI_ENABLED": "true", "AI_PROVIDER": "gemini",
            "AI_MODEL": "gemini-1.5-flash", "GEMINI_API_KEY": "gm-secret-key",
        }):
            engine = AIFeedbackEngine()
            with mock.patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
                res = engine._generate_gemini("prompt")
        self.assertEqual(res, {"mensaje": "bien", "recomendacion": "repasa"})
        req = mock_open.call_args.args[0]
        self.assertNotIn("gm-secret-key", req.full_url)
        self.assertNotIn("?key=", req.full_url)
        self.assertEqual(req.get_header("X-goog-api-key"), "gm-secret-key")
        self.assertEqual(mock_open.call_args.kwargs["timeout"], DEFAULT_HTTP_TIMEOUT)

        fake_chat_resp = mock.MagicMock()
        fake_chat_resp.__enter__.return_value.read.return_value = json.dumps({
            "candidates": [{"content": {"parts": [{"text": '{"respuesta":"listo"}'}]}}]
        }).encode("utf-8")
        with mock.patch.dict(os.environ, {
            "AI_ENABLED": "true", "AI_PROVIDER": "gemini",
            "AI_MODEL": "gemini-1.5-flash", "GEMINI_API_KEY": "gm-secret-key",
        }):
            engine = AIFeedbackEngine()
            with mock.patch("urllib.request.urlopen", return_value=fake_chat_resp) as mock_open:
                res = engine._generate_chat_gemini("prompt chat")
        self.assertEqual(res, {"respuesta": "listo"})
        req_chat = mock_open.call_args.args[0]
        self.assertNotIn("gm-secret-key", req_chat.full_url)
        self.assertEqual(req_chat.get_header("X-goog-api-key"), "gm-secret-key")
        self.assertEqual(mock_open.call_args.kwargs["timeout"], DEFAULT_HTTP_TIMEOUT)

    def test_chat_reglas_personaliza_con_perfil_real_del_estudiante(self):
        with mock.patch.dict(os.environ, {"AI_ENABLED": "false"}):
            engine = AIFeedbackEngine()
        perfil = {
            "nombre": "Ana",
            "nivel_actual": "intermedio",
            "promedio": 72.5,
            "tendencia": "bajando",
            "errores_frecuentes": ["SQL JOIN", "Subconsultas"],
            "total_intentos": 3,
        }
        res = engine.generar_respuesta_chat(
            "¿Qué debo repasar hoy?",
            historial=[{"rol": "user", "mensaje": "¿Qué debo repasar hoy?"}],
            contexto_estudiante="Nivel: intermedio | Promedio: 72.5",
            perfil_estudiante=perfil,
        )
        self.assertEqual(res["fuente"], "reglas")
        self.assertIn("72.5", res["respuesta"])
        self.assertIn("intermedio", res["respuesta"])
        self.assertIn("SQL JOIN", res["respuesta"])

        res_join = engine.generar_respuesta_chat(
            "No entiendo JOIN",
            historial=[],
            contexto_estudiante=None,
            perfil_estudiante=perfil,
        )
        self.assertIn("errores frecuentes", res_join["respuesta"].lower())
        self.assertIn("SQL JOIN", res_join["respuesta"])


class AnalyticsLevelUpTests(ApiTestCase):
    def test_estudiante_consistentemente_alto_sube_de_nivel_sin_quedar_atrapado(self):
        ana = self.registrar("ana")
        h = self.h(ana["token"])

        r1 = self.client.post("/estudiante/intento", headers=h, json={"puntaje": 95, "materia": "Mat"})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["nivel_actual"], "principiante")  # primer intento: tendencia inicial

        r2 = self.client.post("/estudiante/intento", headers=h, json={"puntaje": 95, "materia": "Mat"})
        self.assertEqual(r2.json()["nivel"], "subir")
        self.assertEqual(r2.json()["nivel_actual"], "intermedio")

        r3 = self.client.post("/estudiante/intento", headers=h, json={"puntaje": 96, "materia": "Mat"})
        self.assertEqual(r3.json()["nivel"], "subir")
        self.assertEqual(r3.json()["nivel_actual"], "avanzado")

        # Si cae (tendencia bajando), NO recomienda subir aunque siga >= 85
        self.assertEqual(StudentAnalytics.obtener_recomendacion_nivel(88, "bajando"), "mantener")

    def test_alias_calcular_promedio_desempeno_y_errores_json_corrupto(self):
        ana = self.registrar("ana")
        with self.factory() as db:
            db.add(AttemptHistory(student_id=ana["student_id"], puntaje=80, errores="{json-corrupto"))
            db.add(AttemptHistory(student_id=ana["student_id"], puntaje=100, errores='["Fracciones"]'))
            db.commit()
            self.assertEqual(
                StudentAnalytics.calcular_promedio_desempeno(db, ana["student_id"]),
                StudentAnalytics.calcular_promedio_desempen(db, ana["student_id"]),
            )
            self.assertEqual(StudentAnalytics.calcular_promedio_desempeno(db, ana["student_id"]), 90.0)
            patrones = StudentAnalytics.detectar_patrones_error(db, ana["student_id"])
            self.assertEqual(patrones["errores_frecuentes"], ["Fracciones"])


class SistemaIaAndLlmConfigFixTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        # Quitar el mock global de get_ai_engine en estos tests para probar la configuración real.
        self.real_patcher = mock.patch.object(main, "get_ai_engine", side_effect=lambda db=None: AIFeedbackEngine(db))
        self.real_patcher.start()
        self.addCleanup(self.real_patcher.stop)

    def test_sistema_ia_local_ollama_es_provider_ready_y_modo_ia(self):
        admin = self.crear_cuenta("admin_ollama", role="admin")
        r = self.client.put(
            "/admin/config/llm",
            headers=self.h(admin),
            json={"ai_enabled": True, "ai_provider": "local_ollama", "ai_model": "llama3.2"},
        )
        self.assertEqual(r.status_code, 200)
        estado = self.client.get("/sistema/ia").json()
        self.assertTrue(estado["ai_enabled"])
        self.assertEqual(estado["provider"], "local_ollama")
        self.assertTrue(estado["provider_ready"])
        self.assertEqual(estado["modo_actual"], "ia")

    def test_put_admin_config_llm_limpia_ai_base_url_con_cadena_vacia(self):
        admin = self.crear_cuenta("admin_base", role="admin")
        h = self.h(admin)
        with mock.patch.dict(os.environ, {"AI_BASE_URL": "http://env-fallback.example"}):
            r1 = self.client.put(
                "/admin/config/llm", headers=h,
                json={"ai_provider": "openai_compatible", "ai_base_url": "https://api.groq.com/openai/v1"},
            )
            self.assertEqual(r1.json()["ai_base_url"], "https://api.groq.com/openai/v1")

            # Omitir ai_base_url -> sin cambios
            r2 = self.client.put("/admin/config/llm", headers=h, json={"ai_model": "llama-3.1-70b"})
            self.assertEqual(r2.json()["ai_base_url"], "https://api.groq.com/openai/v1")

            # Enviar "" -> limpia ai_base_url a None incluso con AI_BASE_URL en el entorno
            r3 = self.client.put("/admin/config/llm", headers=h, json={"ai_base_url": ""})
            self.assertEqual(r3.status_code, 200)
            self.assertIsNone(r3.json()["ai_base_url"])

            r_get = self.client.get("/admin/config/llm", headers=h)
            self.assertEqual(r_get.status_code, 200)
            self.assertIsNone(r_get.json()["ai_base_url"])


class AuthValidationResetAndRestoreTests(ApiTestCase):
    def test_chat_rechaza_mensaje_mayor_a_2000_caracteres(self):
        ana = self.registrar("ana")
        r = self.client.post(
            "/chatbot/mensaje", headers=self.h(ana["token"]), json={"mensaje": "a" * 2001}
        )
        self.assertEqual(r.status_code, 422)

    def test_crear_docente_valida_password_minima_y_username_case_insensitive(self):
        admin = self.crear_cuenta("admin_val", role="admin")
        h = self.h(admin)
        # Password < 6 chars -> 422
        r_short = self.client.post(
            "/admin/docentes", headers=h,
            json={"username": "profe_corto", "password": "12345", "role": "docente"},
        )
        self.assertEqual(r_short.status_code, 422)

        # Case-insensitive duplicate -> 409
        r_ok = self.client.post(
            "/admin/docentes", headers=h,
            json={"username": "ProfeUno", "password": "Password1", "role": "docente"},
        )
        self.assertEqual(r_ok.status_code, 200)
        r_dup = self.client.post(
            "/admin/docentes", headers=h,
            json={"username": "profeuno", "password": "Password2", "role": "docente"},
        )
        self.assertEqual(r_dup.status_code, 409)

    def test_patch_admin_docentes_no_modifica_estudiantes(self):
        admin = self.crear_cuenta("admin_pat", role="admin")
        self.registrar("alumno_intocable")
        with self.factory() as db:
            est_id = db.query(AccountUser).filter(AccountUser.username == "alumno_intocable").one().id
        r = self.client.patch(
            f"/admin/docentes/{est_id}", headers=self.h(admin), json={"activo": False}
        )
        self.assertEqual(r.status_code, 404)
        with self.factory() as db:
            self.assertTrue(db.query(AccountUser).filter(AccountUser.id == est_id).one().activo)

    def test_cambiar_password_revoca_otras_sesiones_y_mantiene_actual(self):
        ana = self.registrar("ana", password="password1")
        token_1 = ana["token"]
        token_2 = self.client.post("/auth/login", json={"username": "ana", "password": "password1"}).json()["token"]
        self.assertNotEqual(token_1, token_2)

        r = self.client.post(
            "/auth/cambiar-password", headers=self.h(token_1),
            json={"password_actual": "password1", "password_nueva": "password2"},
        )
        self.assertEqual(r.status_code, 200)
        # Sesión actual sigue viva
        self.assertEqual(self.client.get("/auth/me", headers=self.h(token_1)).status_code, 200)
        # Otra sesión fue revocada
        self.assertEqual(self.client.get("/auth/me", headers=self.h(token_2)).status_code, 401)

    def test_reset_password_estudiante_por_docente_dueno_o_admin(self):
        profe_a = self.crear_cuenta("profe_a", role="docente")
        profe_b = self.crear_cuenta("profe_b", role="docente")
        admin = self.crear_cuenta("admin_r", role="admin")
        ana = self.registrar("ana", password="password1")
        curso_a = self.crear_curso(profe_a, nombre="Física")
        self.client.post(
            "/estudiante/cursos/unirse", headers=self.h(ana["token"]),
            json={"codigo": curso_a["codigo_inscripcion"]},
        )

        # Otro docente no puede -> 403
        self.assertEqual(
            self.client.post("/docente/estudiantes/est-ana/reset-password", headers=self.h(profe_b)).status_code, 403
        )
        # Estudiante no puede -> 403
        self.assertEqual(
            self.client.post("/docente/estudiantes/est-ana/reset-password", headers=self.h(ana["token"])).status_code, 403
        )
        # Inexistente -> 404
        self.assertEqual(
            self.client.post("/docente/estudiantes/est-nadie/reset-password", headers=self.h(profe_a)).status_code, 404
        )

        # Docente dueño resetea -> 200, revoca sesión previa, exige cambio de contraseña
        r = self.client.post("/docente/estudiantes/est-ana/reset-password", headers=self.h(profe_a))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["student_id"], "est-ana")
        self.assertEqual(body["usuario"], "ana")
        self.assertTrue(body["debe_cambiar_password"])
        temp = body["password_temporal"]
        self.assertGreaterEqual(len(temp), 8)

        # Sesión anterior de Ana revocada
        self.assertEqual(self.client.get("/auth/me", headers=self.h(ana["token"])).status_code, 401)
        # Login con clave temporal funciona y marca debe_cambiar_password
        login = self.client.post("/auth/login", json={"username": "ana", "password": temp})
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()["debe_cambiar_password"])
        self.assertEqual(
            self.client.get("/estudiante/historial", headers=self.h(login.json()["token"])).status_code, 403
        )

        # Admin también puede resetear
        r_admin = self.client.post("/docente/estudiantes/est-ana/reset-password", headers=self.h(admin))
        self.assertEqual(r_admin.status_code, 200)

    def test_restaurar_curso_archivado_por_endpoint_y_por_put(self):
        profe_a = self.crear_cuenta("profe_a")
        profe_b = self.crear_cuenta("profe_b")
        curso = self.crear_curso(profe_a, nombre="Química")
        cid = curso["id"]

        self.assertEqual(self.client.delete(f"/docente/cursos/{cid}", headers=self.h(profe_a)).status_code, 200)
        self.assertFalse(self.client.get(f"/docente/cursos/{cid}", headers=self.h(profe_a)).json()["activo"])

        # Otro docente no puede restaurar -> 403
        self.assertEqual(self.client.post(f"/docente/cursos/{cid}/restaurar", headers=self.h(profe_b)).status_code, 403)

        # Restaurar vía POST /restaurar
        r = self.client.post(f"/docente/cursos/{cid}/restaurar", headers=self.h(profe_a))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["activo"])

        # Archivar de nuevo y restaurar vía PUT con activo=True
        self.client.delete(f"/docente/cursos/{cid}", headers=self.h(profe_a))
        r_put = self.client.put(f"/docente/cursos/{cid}", headers=self.h(profe_a), json={"activo": True})
        self.assertEqual(r_put.status_code, 200)
        self.assertTrue(r_put.json()["activo"])


class CargaMasivaHardeningTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.docente = self.crear_cuenta("profe_carga")
        self.headers = self.h(self.docente)

    def _subir(self, filename, content, params=None):
        return self.client.post(
            "/docente/carga-masiva",
            params=params or {},
            files={"archivo": (filename, content, "application/octet-stream")},
            headers=self.headers,
        )

    def test_archivo_corrupto_y_tamano_y_max_filas_dan_400(self):
        # Corrupt xlsx -> 400 (no 500)
        r_corrupt = self._subir("roto.xlsx", b"esto no es un archivo zip ni xlsx")
        self.assertEqual(r_corrupt.status_code, 400)
        self.assertIn("xlsx", r_corrupt.json()["detail"].lower())

        # Demasiado grande (> 5MB) -> 400
        grande = b"a" * (main.CARGA_MASIVA_MAX_BYTES + 10)
        r_big = self._subir("grande.csv", grande)
        self.assertEqual(r_big.status_code, 400)
        self.assertIn("5 MB", r_big.json()["detail"])

        # > 2000 filas -> 400
        lineas = ["student_id,materia,tema,puntaje"] + ["A01,Mat,Sumas,80"] * (main.CARGA_MASIVA_MAX_FILAS + 1)
        r_rows = self._subir("muchas.csv", "\n".join(lineas).encode("utf-8"))
        self.assertEqual(r_rows.status_code, 400)
        self.assertIn(str(main.CARGA_MASIVA_MAX_FILAS), r_rows.json()["detail"])

    def _matricular(self, estudiante_token, codigo):
        r = self.client.post(
            "/estudiante/cursos/unirse",
            headers=self.h(estudiante_token),
            json={"codigo": codigo},
        )
        self.assertEqual(r.status_code, 200, r.text)

    def test_csv_latin1_con_punto_y_coma_y_origen_en_estadisticas(self):
        curso = self.crear_curso(self.docente, nombre="Álgebra")
        ana = self.registrar("ana", nombre="Ana Pérez")
        self._matricular(ana["token"], curso["codigo_inscripcion"])
        csv_latin1 = (
            "usuario;materia;tema;puntaje;errores\n"
            "ANA;Matemáticas;Ecuación lineal;100;Despeje\n"
        ).encode("latin-1")
        r = self._subir("notas.csv", csv_latin1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["exitosas"], r.json()["fallidas"]), (1, 0))

        with self.factory() as db:
            intento = db.query(AttemptHistory).filter(AttemptHistory.student_id == "est-ana").one()
            self.assertEqual(intento.origen, "carga_masiva")
            self.assertEqual(intento.materia, "Matemáticas")

        est = self.client.get("/estudiante/estadisticas", headers=self.h(ana["token"])).json()
        self.assertEqual(est["ultimos_intentos"][0]["origen"], "carga_masiva")
        self.assertIn("insignias", est)
        self.assertIn("puntuacion_perfecta", est["insignias"])
        self.assertEqual(est["logros_desbloqueados"], len(est["insignias"]))

    def test_estadisticas_ordena_empate_fecha_y_resumen_incluye_intentos(self):
        from datetime import datetime

        curso = self.crear_curso(self.docente, nombre="Cálculo")
        ana = self.registrar("ana_ord", nombre="Ana Orden")
        self._matricular(ana["token"], curso["codigo_inscripcion"])

        misma_fecha = datetime(2026, 5, 10, 12, 0, 0)
        with self.factory() as db:
            db.add(AttemptHistory(student_id=ana["student_id"], puntaje=70, tema="Primero", fecha=misma_fecha))
            db.flush()
            db.add(AttemptHistory(student_id=ana["student_id"], puntaje=95, tema="Segundo", fecha=misma_fecha))
            db.commit()

        est = self.client.get("/estudiante/estadisticas", headers=self.h(ana["token"])).json()
        self.assertEqual([i["tema"] for i in est["ultimos_intentos"][:2]], ["Segundo", "Primero"])

        resumen = self.client.get(
            f"/docente/resumen-curso?curso_id={curso['id']}", headers=self.headers
        ).json()
        fila_ana = next(e for e in resumen["estudiantes"] if e["student_id"] == ana["student_id"])
        self.assertEqual(fila_ana["intentos"], 2)

    def test_carga_masiva_resuelve_usuario_cedula_y_student_id_legado(self):
        admin = self.crear_cuenta("admin_carga", role="admin")
        ana = self.registrar("ana", nombre="Ana Pérez")
        luis = self.registrar("luis", nombre="Luis Mora")
        with self.factory() as db:
            db.query(AccountUser).filter(AccountUser.username == "luis").one().cedula = "0102030400"
            db.commit()

        wb = openpyxl.Workbook()
        hoja = wb.active
        hoja.title = "Resultados"
        hoja.append(["usuario", "cedula", "student_id", "materia", "tema", "puntaje"])
        hoja.append(["ANA", "", "", "Matemáticas", "Álgebra", 90])
        hoja.append(["", 102030400, "", "Historia", "Independencia", 82])  # cédula numérica sin 0 inicial
        hoja.append(["", "", "LEGACY01", "Ciencias", "Célula", 75])
        hoja.append(["noexiste", "", "", "Ciencias", "Célula", 70])
        buf = io.BytesIO()
        wb.save(buf)

        r = self.client.post(
            "/docente/carga-masiva",
            files={"archivo": ("mixto.xlsx", buf.getvalue(), "application/octet-stream")},
            headers=self.h(admin),
        )
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual((data["total_filas"], data["exitosas"], data["fallidas"]), (4, 3, 1))
        self.assertIn("usuario o la cédula", data["errores"][0]["motivo"].lower())

        with self.factory() as db:
            ids = sorted(i.student_id for i in db.query(AttemptHistory).all())
            self.assertEqual(ids, ["LEGACY01", ana["student_id"], luis["student_id"]])

    def test_docente_no_puede_cargar_notas_de_estudiante_de_otro_docente_sin_curso_id(self):
        otro_docente = self.crear_cuenta("profe_otro")
        curso_mio = self.crear_curso(self.docente, nombre="Mi Curso")
        curso_ajeno = self.crear_curso(otro_docente, nombre="Curso Ajeno")

        ana = self.registrar("ana_mia", nombre="Ana Mía")
        pedro = self.registrar("pedro_ajeno", nombre="Pedro Ajeno")
        with self.factory() as db:
            db.query(AccountUser).filter(AccountUser.username == "pedro_ajeno").one().cedula = "0102030400"
            db.commit()
        self._matricular(ana["token"], curso_mio["codigo_inscripcion"])
        self._matricular(pedro["token"], curso_ajeno["codigo_inscripcion"])

        wb = openpyxl.Workbook()
        hoja = wb.active
        hoja.title = "Resultados"
        hoja.append(["usuario", "cedula", "student_id", "materia", "tema", "puntaje"])
        hoja.append(["ana_mia", "", "", "Mat", "Tema 1", 90])
        hoja.append(["pedro_ajeno", "", "", "Mat", "Tema 1", 80])
        hoja.append(["", "0102030400", "", "Mat", "Tema 1", 80])
        hoja.append(["fantasma_inexistente", "", "", "Mat", "Tema 1", 80])
        hoja.append(["", "", pedro["student_id"], "Mat", "Tema 1", 80])
        buf = io.BytesIO()
        wb.save(buf)

        r = self._subir("rbac.xlsx", buf.getvalue())
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual((data["total_filas"], data["exitosas"], data["fallidas"]), (5, 1, 4))

        motivos = {e["fila"]: e["motivo"] for e in data["errores"]}
        # Nunca debe distinguir si el estudiante de otro docente existe globalmente o no.
        self.assertEqual(motivos[2], "El estudiante no pertenece a ninguno de tus cursos")
        self.assertEqual(motivos[3], motivos[2])
        self.assertEqual(motivos[4], motivos[2])
        self.assertEqual(motivos[5], motivos[2])

        with self.factory() as db:
            self.assertEqual(
                db.query(AttemptHistory).filter(AttemptHistory.student_id == pedro["student_id"]).count(), 0
            )
            self.assertEqual(
                db.query(AttemptHistory).filter(AttemptHistory.student_id == ana["student_id"]).count(), 1
            )

    def test_carga_masiva_conflicto_usuario_cedula_y_tiempo_con_espacios(self):
        curso = self.crear_curso(self.docente, nombre="Física")
        ana = self.registrar("ana_c", nombre="Ana C")
        luis = self.registrar("luis_c", nombre="Luis C")
        with self.factory() as db:
            db.query(AccountUser).filter(AccountUser.username == "ana_c").one().cedula = "0911111111"
            db.query(AccountUser).filter(AccountUser.username == "luis_c").one().cedula = "0922222222"
            db.commit()
        self._matricular(ana["token"], curso["codigo_inscripcion"])
        self._matricular(luis["token"], curso["codigo_inscripcion"])

        wb = openpyxl.Workbook()
        hoja = wb.active
        hoja.title = "Resultados"
        hoja.append(["usuario", "cedula", "materia", "tema", "puntaje", "tiempo_respuesta"])
        hoja.append(["ana_c", "0911111111", "Física", "Cinemática", 88, "   "])  # coincide + tiempo con espacios
        hoja.append(["ana_c", "0922222222", "Física", "Cinemática", 75, 20])     # conflicto usuario vs cédula
        buf = io.BytesIO()
        wb.save(buf)

        r = self._subir("validacion.xlsx", buf.getvalue())
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual((data["total_filas"], data["exitosas"], data["fallidas"]), (2, 1, 1))
        self.assertEqual(data["errores"][0]["fila"], 2)
        self.assertIn("mismo estudiante", data["errores"][0]["motivo"].lower())

        with self.factory() as db:
            intento = db.query(AttemptHistory).filter(AttemptHistory.student_id == ana["student_id"]).one()
            self.assertIsNone(intento.tiempo_respuesta)

    def test_plantilla_carga_resultados_usa_usuario_y_cedula(self):
        r = self.client.get("/docente/carga-masiva/plantilla", headers=self.headers)
        self.assertEqual(r.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Resultados", "Instrucciones"])
        headers = [c.value for c in wb["Resultados"][1]]
        self.assertEqual(headers[:5], ["usuario", "cedula", "materia", "tema", "puntaje"])
        self.assertNotIn("student_id", headers)


class RateLimitTests(ApiTestCase):
    def tearDown(self):
        main.reset_rate_limiter()
        super().tearDown()

    def test_rate_limit_bloquea_exceso_cuando_habilitado_y_reset_limpia(self):
        main.reset_rate_limiter()
        with mock.patch.dict(os.environ, {"RATE_LIMIT_ENABLED": "1"}):
            # /auth/login permite 15 por 60s -> la #16 debe dar 429 con Retry-After
            for _ in range(15):
                r = self.client.post("/auth/login", json={"username": "no", "password": "no"})
                self.assertEqual(r.status_code, 401)
            r16 = self.client.post("/auth/login", json={"username": "no", "password": "no"})
            self.assertEqual(r16.status_code, 429)
            self.assertIn("retry-after", r16.headers)

            # Reset vuelve a permitir
            main.reset_rate_limiter()
            r_after = self.client.post("/auth/login", json={"username": "no", "password": "no"})
            self.assertEqual(r_after.status_code, 401)


class LiveGameHardeningTests(ApiTestCase):
    def tearDown(self):
        main._juegos_en_memoria.clear()
        super().tearDown()

    def _crear_partida(self, docente_token):
        c = self.client.post(
            "/docente/cuestionarios", headers=self.h(docente_token), json=self.cuestionario_payload()
        ).json()
        r = self.client.post(
            "/juegos", headers=self.h(docente_token),
            json={"cuestionario_id": c["id"], "permitir_invitados": True},
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["pin"]

    def test_admin_puede_controlar_partida_de_docente_y_ws_tolera_json_invalido(self):
        docente = self.crear_cuenta("profe_ws")
        admin = self.crear_cuenta("admin_ws", role="admin")
        pin = self._crear_partida(docente)

        # Jugador manda texto no JSON en el primer mensaje -> error legible y cierre limpio
        with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as ws_bad:
            ws_bad.send_text("esto-no-es-json{{{")
            err = ws_bad.receive_json()
            self.assertEqual(err["tipo"], "error")
            self.assertIn("JSON", err["mensaje"])

        # Admin conecta como host de la partida del docente
        with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={admin}") as host_ws:
            estado = host_ws.receive_json()
            self.assertEqual(estado["tipo"], "estado")

            # Host manda JSON malformado -> recibe error pero sigue vivo y puede terminar
            host_ws.send_text("basura-no-json")
            err_host = host_ws.receive_json()
            self.assertEqual(err_host["tipo"], "error")

            with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as jug_ws:
                jug_ws.send_json({"apodo": "Ana"})
                self.assertEqual(jug_ws.receive_json()["tipo"], "bienvenida")
                self.assertEqual(jug_ws.receive_json()["tipo"], "estado")
                # Jugador manda JSON malformado -> recibe error y sigue conectado
                jug_ws.send_text("{roto")
                err_jug = jug_ws.receive_json()
                self.assertEqual(err_jug["tipo"], "error")

                host_ws.send_json({"tipo": "terminar"})
                # Drena jugador_unido/jugadores hasta el ranking final
                final = None
                for _ in range(5):
                    msg = host_ws.receive_json()
                    if msg.get("tipo") == "ranking" and msg.get("terminada"):
                        final = msg
                        break
                self.assertIsNotNone(final)

    def test_lobby_ttl_purga_salas_abandonadas(self):
        docente = self.crear_cuenta("profe_ttl")
        pin_viejo = self._crear_partida(docente)
        pin_nuevo = self._crear_partida(docente)
        main._juegos_en_memoria[pin_viejo].ultima_actividad = time.monotonic() - main.LOBBY_TTL_SEGUNDOS - 60

        # Listar juegos o crear otro purga las salas abandonadas
        self.client.get("/docente/juegos", headers=self.h(docente))
        self.assertNotIn(pin_viejo, main._juegos_en_memoria)
        self.assertIn(pin_nuevo, main._juegos_en_memoria)

    def test_terminar_partida_descarga_persistencia_en_asyncio_to_thread(self):
        docente = self.crear_cuenta("profe_thr")
        ana = self.registrar("ana_thr", nombre="Ana Thread")
        pin = self._crear_partida(docente)

        import asyncio
        real_to_thread = asyncio.to_thread
        llamadas = []

        async def spy_to_thread(func, *args, **kwargs):
            llamadas.append(func.__name__)
            return await real_to_thread(func, *args, **kwargs)

        with mock.patch("main.asyncio.to_thread", side_effect=spy_to_thread):
            with self.client.websocket_connect(f"/ws/juegos/{pin}/host?token={docente}") as host_ws:
                host_ws.receive_json()  # estado
                with self.client.websocket_connect(f"/ws/juegos/{pin}/jugador") as jug_ws:
                    jug_ws.send_json({"apodo": "Ana", "token": ana["token"]})
                    self.assertEqual(jug_ws.receive_json()["tipo"], "bienvenida")
                    self.assertEqual(jug_ws.receive_json()["tipo"], "estado")
                    host_ws.receive_json()  # jugador_unido
                    host_ws.receive_json()  # jugadores

                    host_ws.send_json({"tipo": "siguiente_pregunta"})
                    host_ws.receive_json()  # pregunta
                    jug_ws.receive_json()   # pregunta
                    jug_ws.send_json({"tipo": "responder", "opcion_index": 0})
                    host_ws.receive_json()  # jugador_respondio
                    host_ws.receive_json()  # ranking cierre pregunta
                    jug_ws.receive_json()   # ranking cierre pregunta

                    host_ws.send_json({"tipo": "terminar"})
                    final = host_ws.receive_json()
                    self.assertTrue(final["terminada"])
                    self.assertEqual(final["resultados_guardados"], 1)

        self.assertEqual(llamadas, ["_guardar_intento_juego_aislado"])
        with self.factory() as db:
            intento = db.query(AttemptHistory).filter(AttemptHistory.student_id == ana["student_id"]).one()
            self.assertEqual(intento.origen, "juego_en_vivo")
            self.assertEqual(intento.puntaje, 100.0)


if __name__ == "__main__":
    unittest.main()
