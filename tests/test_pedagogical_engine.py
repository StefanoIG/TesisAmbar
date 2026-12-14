"""Pruebas unitarias y de integración del motor pedagógico y analítico determinista."""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DB_TYPE"] = "sqlite"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
from ai_engine import AIFeedbackEngine
from analytics import StudentAnalytics
from base_api import ApiTestCase
from database import Base
from models import (
    AttemptHistory,
    DailyStreak,
    GameSession,
    ParticipacionJuego,
    RespuestaJuego,
    StudentProfile,
)


class PedagogicalAnalyticsUnitTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.db.add(StudentProfile(student_id="S1", nombre="María López", nivel_actual="intermedio"))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _add_attempt(self, puntaje, materia="Bases de Datos", tema="SQL JOIN", tiempo=60, errores=None, dias_atras=0):
        item = AttemptHistory(
            student_id="S1",
            puntaje=puntaje,
            materia=materia,
            tema=tema,
            tiempo_respuesta=tiempo,
            errores=json.dumps(errores) if errores is not None else None,
            fecha=datetime.utcnow() - timedelta(days=dias_atras),
        )
        self.db.add(item)
        self.db.commit()
        return item

    def test_tendencia_calcula_pendiente_ols_y_consistencia(self):
        for idx, score in enumerate([50, 60, 70, 80, 90]):
            self._add_attempt(score, dias_atras=5 - idx)
        res = StudentAnalytics.analizar_tendencia(self.db, "S1")
        self.assertEqual(res["tendencia"], "mejorando")
        self.assertEqual(res["pendiente"], 10.0)
        self.assertGreater(res["desviacion"], 10.0)
        self.assertEqual(res["consistencia"], "media")
        self.assertEqual(res["promedio_reciente"], 90.0)
        self.assertEqual(res["promedio_anterior"], 75.0)

        # Estudiante altamente consistente
        self.db.add(StudentProfile(student_id="S2", nombre="Estable"))
        for idx, score in enumerate([80, 82, 81, 83]):
            self.db.add(
                AttemptHistory(
                    student_id="S2",
                    puntaje=score,
                    fecha=datetime.utcnow() - timedelta(days=4 - idx),
                )
            )
        self.db.commit()
        res2 = StudentAnalytics.analizar_tendencia(self.db, "S2")
        self.assertEqual(res2["tendencia"], "estable")
        self.assertEqual(res2["consistencia"], "alta")
        self.assertLessEqual(res2["desviacion"], 8.0)

    def test_errores_detallados_normaliza_y_detecta_cronicos_recientes_y_superados(self):
        # Intentos antiguos (hace 4 y 3 días): error "Normalización" que luego se supera, y "SQL JOIN"
        self._add_attempt(50, errores=["normalizacion", "sql join"], dias_atras=4)
        self._add_attempt(55, errores=["Normalización", "SQL  JOIN"], dias_atras=3)
        # Últimos 2 intentos: ya NO aparece Normalización (superado!), sí sigue SQL JOIN (crónico) y aparece Subconsultas (reciente)
        self._add_attempt(70, errores=["SQL JOIN"], dias_atras=2)
        self._add_attempt(78, errores=["Subconsultas"], dias_atras=1)

        det = StudentAnalytics.analizar_errores_detallado(self.db, "S1")
        self.assertIn("SQL JOIN", det["cronicos"])
        self.assertIn("Subconsultas", det["recientes"])
        self.assertIn("SQL JOIN", det["recientes"])
        self.assertIn("Normalización", det["superados"])
        self.assertNotIn("Normalización", det["cronicos"])
        self.assertEqual(det["recuento"]["SQL JOIN"], 3)
        self.assertEqual(det["recuento"]["Normalización"], 2)

    def test_perfil_velocidad_clasifica_los_seis_perfiles(self):
        casos = [
            ([], "sin_datos"),
            ([(85, 45), (90, 60)], "fluido"),
            ([(88, 120), (82, 110)], "reflexivo"),
            ([(45, 20), (55, 30)], "impulsivo"),
            ([(40, 140), (50, 130)], "bloqueado"),
            ([(70, 70), (68, 65)], "equilibrado"),
        ]
        for pares, esperado in casos:
            with self.subTest(perfil=esperado):
                intentos = [
                    AttemptHistory(student_id="S1", puntaje=p, tiempo_respuesta=t)
                    for p, t in pares
                ]
                res = StudentAnalytics.analizar_perfil_velocidad(intentos)
                self.assertEqual(res["perfil"], esperado)
                self.assertTrue(res["etiqueta"])
                self.assertTrue(res["recomendacion"])

    def test_dominio_temas_y_plan_estudio_priorizado(self):
        self._add_attempt(45, materia="BD", tema="SQL JOIN", tiempo=25, errores=["SQL JOIN"], dias_atras=3)
        self._add_attempt(50, materia="BD", tema="SQL JOIN", tiempo=30, errores=["SQL JOIN"], dias_atras=2)
        self._add_attempt(92, materia="Prog", tema="Python", tiempo=55, errores=[], dias_atras=1)
        self._add_attempt(72, materia=None, tema=None, tiempo=60, errores=[], dias_atras=0)
        self.db.add(DailyStreak(student_id="S1", dias_consecutivos=4, mejor_racha=6))
        self.db.commit()

        diag = StudentAnalytics.diagnosticar_estudiante(self.db, "S1")
        dominio = diag["dominio_temas"]
        self.assertEqual(dominio[0]["tema"], "SQL JOIN")
        self.assertEqual(dominio[0]["estado"], "reforzar")
        self.assertEqual(dominio[-1]["tema"], "Python")
        self.assertEqual(dominio[-1]["estado"], "dominado")
        self.assertTrue(any(d["tema"] == "General" and d["estado"] == "en_proceso" for d in dominio))

        plan = diag["plan_estudio"]
        self.assertGreaterEqual(len(plan), 2)
        self.assertLessEqual(len(plan), 3)
        self.assertEqual(plan[0]["prioridad"], "alta")
        self.assertIn("SQL JOIN", plan[0]["titulo"])
        self.assertEqual(diag["mejor_puntaje"], 92.0)
        self.assertEqual(diag["mejor_racha"], 6)
        self.assertEqual(diag["total_intentos"], 4)

    def test_feedback_basico_enriquecido_menciona_tema_record_velocidad_y_superados(self):
        fb_record = StudentAnalytics.generar_feedback_basico(
            puntaje=95,
            tendencia="mejorando",
            errores_frecuentes=[],
            nivel="subir",
            materia="Bases de Datos",
            tema="SQL JOIN",
            tiempo_respuesta=50,
            promedio_historico=72,
            errores_superados=["Normalización"],
            nuevo_record=True,
        )
        self.assertIn("SQL JOIN", fb_record["mensaje"])
        self.assertIn("récord personal", fb_record["mensaje"].lower())
        self.assertIn("Normalización", fb_record["mensaje"])

        fb_rapido = StudentAnalytics.generar_feedback_basico(
            puntaje=45,
            tendencia="bajando",
            errores_frecuentes=["SQL JOIN"],
            nivel="bajar",
            materia="Bases de Datos",
            tema="SQL JOIN",
            tiempo_respuesta=20,
            promedio_historico=70,
        )
        self.assertIn("muy rápido", fb_rapido["recomendacion"].lower())
        self.assertIn("SQL JOIN", fb_rapido["recomendacion"])
        self.assertIn("por debajo de tu promedio", fb_rapido["mensaje"].lower())


class MultiTurnRuleBasedTutorTests(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"AI_ENABLED": "false"})
        env.start()
        self.addCleanup(env.stop)
        self.engine = AIFeedbackEngine()
        self.perfil = {
            "nombre": "Carlos",
            "nivel_actual": "intermedio",
            "promedio": 64.0,
            "tendencia": "bajando",
            "racha_dias": 3,
            "total_intentos": 6,
            "errores_frecuentes": ["SQL JOIN", "Subconsultas"],
            "diagnostico": {
                "dominio_temas": [
                    {"materia": "BD", "tema": "SQL JOIN", "intentos": 3, "promedio": 48.0, "estado": "reforzar"},
                    {"materia": "Prog", "tema": "Python", "intentos": 3, "promedio": 86.0, "estado": "dominado"},
                ],
                "errores_detallados": {
                    "cronicos": ["SQL JOIN"],
                    "recientes": ["SQL JOIN", "Subconsultas"],
                    "superados": ["Normalización"],
                    "errores_frecuentes": ["SQL JOIN", "Subconsultas"],
                },
                "perfil_velocidad": {
                    "perfil": "impulsivo",
                    "etiqueta": "Respuestas apresuradas",
                    "tiempo_promedio_s": 24.0,
                    "recomendacion": "Lee dos veces antes de enviar.",
                },
                "plan_estudio": [
                    {
                        "prioridad": "alta",
                        "titulo": "Reforzar SQL JOIN",
                        "tema": "SQL JOIN",
                        "materia": "BD",
                        "motivo": "Promedio de 48/100.",
                        "accion": "Practica 2 ejercicios guiados de JOIN.",
                    }
                ],
            },
        }

    def test_flujo_multiturno_completo_tema_ejemplo_ejercicio_pista_solucion(self):
        historial = []

        def decir(msg):
            historial.append({"rol": "user", "mensaje": msg})
            r = self.engine.generar_respuesta_chat(
                msg, historial=list(historial), contexto_estudiante=None, perfil_estudiante=self.perfil
            )
            self.assertEqual(r["fuente"], "reglas")
            historial.append({"rol": "assistant", "mensaje": r["respuesta"]})
            return r["respuesta"]

        r1 = decir("Explícame JOIN")
        self.assertIn("INNER JOIN", r1)
        self.assertIn("errores frecuentes", r1.lower())

        r2 = decir("No entendí, explícame más fácil")
        self.assertIn("más simple", r2.lower())
        self.assertIn("JOIN", r2)

        r3 = decir("Dame un ejemplo")
        self.assertIn("SELECT", r3)
        self.assertIn("LEFT JOIN", r3)

        r4 = decir("Ponme un ejercicio")
        self.assertIn("Ejercicio rápido", r4)
        self.assertIn("clientes", r4.lower())

        r5 = decir("Pista")
        self.assertIn("Pista", r5)
        self.assertIn("cliente_id", r5)

        r6 = decir("Solución")
        self.assertIn("Solución", r6)
        self.assertIn("LEFT JOIN", r6)

    def test_intenciones_plan_estudio_y_errores_y_prompt_llm_enriquecido(self):
        r_plan = self.engine.generar_respuesta_chat(
            "¿Qué debo estudiar hoy?", historial=[], contexto_estudiante=None, perfil_estudiante=self.perfil
        )
        self.assertIn("Reforzar SQL JOIN", r_plan["respuesta"])
        self.assertIn("64", r_plan["respuesta"])

        r_err = self.engine.generar_respuesta_chat(
            "¿Cuáles son mis errores?", historial=[], contexto_estudiante=None, perfil_estudiante=self.perfil
        )
        self.assertIn("SQL JOIN", r_err["respuesta"])
        self.assertIn("Normalización", r_err["respuesta"])
        self.assertIn("Respuestas apresuradas", r_err["respuesta"])

        # Verificar que los prompts LLM incluyen el diagnóstico estructurado
        prompt_fb = self.engine._build_prompt(
            puntaje=55,
            tendencia="bajando",
            nivel="bajar",
            errores_frecuentes=["SQL JOIN"],
            tema="SQL JOIN",
            mensaje_base="msg",
            recomendacion_base="rec",
            materia="BD",
            tiempo_respuesta=22,
            promedio_historico=68,
            diagnostico=self.perfil["diagnostico"],
        )
        self.assertIn("Errores crónicos recurrentes: SQL JOIN", prompt_fb)
        self.assertIn("Errores superados recientemente: Normalización", prompt_fb)
        self.assertIn("impulsivo", prompt_fb)

        prompt_chat = self.engine._build_chat_prompt(
            "Ayúdame con JOIN", historial=[], contexto_estudiante="Nivel: intermedio", perfil_estudiante=self.perfil
        )
        self.assertIn("Total de intentos registrados: 6", prompt_chat)
        self.assertIn("Reforzar SQL JOIN", prompt_chat)


class PedagogicalEndpointsIntegrationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        # Usar motor real sin IA para probar integración completa de reglas + diagnóstico
        self.env_patch = mock.patch.dict(os.environ, {"AI_ENABLED": "false"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.ai_real = mock.patch.object(main, "get_ai_engine", side_effect=lambda db=None: AIFeedbackEngine(db))
        self.ai_real.start()
        self.addCleanup(self.ai_real.stop)

    def test_estadisticas_y_chat_multiturno_y_total_intentos_real(self):
        ana = self.registrar("ana", nombre="Ana Torres")
        h = self.h(ana["token"])

        # 5 intentos para verificar total_intentos == 5 (no truncado a 3) y error superado
        intentos_payload = [
            {"puntaje": 45, "materia": "BD", "tema": "SQL JOIN", "tiempo_respuesta": 20, "errores": ["Normalización", "SQL JOIN"]},
            {"puntaje": 50, "materia": "BD", "tema": "SQL JOIN", "tiempo_respuesta": 25, "errores": ["Normalización", "SQL JOIN"]},
            {"puntaje": 75, "materia": "Prog", "tema": "Python", "tiempo_respuesta": 60, "errores": ["SQL JOIN"]},
            {"puntaje": 88, "materia": "Prog", "tema": "Python", "tiempo_respuesta": 55, "errores": []},
            {"puntaje": 95, "materia": "Prog", "tema": "Python", "tiempo_respuesta": 50, "errores": []},
        ]
        ultimo_fb = None
        for payload in intentos_payload:
            r = self.client.post("/estudiante/intento", headers=h, json=payload)
            self.assertEqual(r.status_code, 200)
            ultimo_fb = r.json()

        self.assertIn("Python", ultimo_fb["mensaje"])
        self.assertIn("récord personal", ultimo_fb["mensaje"].lower())

        est = self.client.get("/estudiante/estadisticas", headers=h).json()
        self.assertEqual(est["total_intentos"], 5)
        diag = est["diagnostico"]
        self.assertEqual(diag["total_intentos"], 5)
        self.assertEqual(diag["mejor_puntaje"], 95.0)
        self.assertIn("Normalización", diag["errores_detallados"]["superados"])
        self.assertEqual(diag["dominio_temas"][0]["tema"], "SQL JOIN")
        self.assertTrue(len(diag["plan_estudio"]) >= 1)
        self.assertIn("pendiente", diag["tendencia_detalle"])
        self.assertIn("consistencia", diag["tendencia_detalle"])

        # Chat multi-turno vía API real
        c1 = self.client.post("/chatbot/mensaje", headers=h, json={"mensaje": "Explícame JOIN"}).json()
        self.assertEqual(c1["fuente"], "reglas")
        self.assertIn("Intentos: 5", c1["contexto"])
        self.assertIn("JOIN", c1["respuesta"])

        c2 = self.client.post("/chatbot/mensaje", headers=h, json={"mensaje": "Dame un ejemplo"}).json()
        self.assertIn("SELECT", c2["respuesta"])

        c3 = self.client.post("/chatbot/mensaje", headers=h, json={"mensaje": "Ponme un ejercicio"}).json()
        self.assertIn("Ejercicio rápido", c3["respuesta"])

        c4 = self.client.post("/chatbot/mensaje", headers=h, json={"mensaje": "Pista"}).json()
        self.assertIn("Pista", c4["respuesta"])

        c5 = self.client.post("/chatbot/mensaje", headers=h, json={"mensaje": "Solución"}).json()
        self.assertIn("LEFT JOIN", c5["respuesta"])

    def test_resumen_curso_y_alertas_excluyen_sin_intentos_de_falla_academica(self):
        docente = self.crear_cuenta("profe_ped")
        curso = self.crear_curso(docente, nombre="Bases de Datos I")
        h_doc = self.h(docente)

        ana = self.registrar("ana_c", nombre="Ana")
        luis = self.registrar("luis_c", nombre="Luis")
        sofia = self.registrar("sofia_c", nombre="Sofía")
        for est in (ana, luis, sofia):
            self.client.post(
                "/estudiante/cursos/unirse",
                headers=self.h(est["token"]),
                json={"codigo": curso["codigo_inscripcion"]},
            )

        # Ana: alto desempeño (90)
        self.client.post(
            "/estudiante/intento",
            headers=self.h(ana["token"]),
            json={"puntaje": 90, "materia": "BD", "tema": "SQL JOIN", "tiempo_respuesta": 50},
        )
        # Luis: bajo desempeño + rápido (impulsivo) + error repetido (40, 35)
        self.client.post(
            "/estudiante/intento",
            headers=self.h(luis["token"]),
            json={"puntaje": 45, "materia": "BD", "tema": "SQL JOIN", "tiempo_respuesta": 20, "errores": ["SQL JOIN"]},
        )
        self.client.post(
            "/estudiante/intento",
            headers=self.h(luis["token"]),
            json={"puntaje": 35, "materia": "BD", "tema": "SQL JOIN", "tiempo_respuesta": 18, "errores": ["SQL JOIN"]},
        )
        # Sofía: 0 intentos!

        resumen = self.client.get(f"/docente/resumen-curso?curso_id={curso['id']}", headers=h_doc).json()
        self.assertEqual(resumen["total_estudiantes"], 3)
        # Promedio real sobre evaluados: (90 + 40) / 2 = 65.0 (NO 43.33 por Sofía sin intentos!)
        self.assertEqual(resumen["promedio_curso"], 65.0)
        dc = resumen["diagnostico_curso"]
        self.assertEqual(dc["estudiantes_evaluados"], 2)
        self.assertEqual(dc["estudiantes_sin_intentos"], 1)
        self.assertEqual(dc["participacion"]["evaluados"], 2)
        self.assertEqual(dc["participacion"]["sin_intentos"], 1)
        self.assertTrue(any(g["tema"] == "SQL JOIN" for g in dc["grupos_refuerzo"]))
        self.assertEqual(dc["destacados"][0]["student_id"], ana["student_id"])
        self.assertTrue(len(dc["recomendaciones_docente"]) >= 1)

        # Alertas: Luis en riesgo ALTO, Sofía en sin_actividad (NO en estudiantes_en_riesgo)
        alertas = self.client.get(f"/docente/alertas?curso_id={curso['id']}", headers=h_doc).json()
        self.assertEqual(alertas["total_alertas"], 1)
        self.assertEqual([a["student_id"] for a in alertas["estudiantes_en_riesgo"]], [luis["student_id"]])
        alerta_luis = alertas["estudiantes_en_riesgo"][0]
        self.assertEqual(alerta_luis["severidad"], "alta")
        self.assertGreaterEqual(alerta_luis["puntaje_riesgo"], 55)
        self.assertTrue(alerta_luis["accion_sugerida"])
        self.assertEqual(alerta_luis["motivos"], alerta_luis["razones"])
        self.assertEqual(alerta_luis["perfil_velocidad"]["perfil"], "impulsivo")

        self.assertEqual(
            [s["student_id"] for s in alertas["estudiantes_sin_actividad"]],
            [sofia["student_id"]],
        )
        self.assertEqual(alertas["estudiantes_sin_actividad"][0]["severidad"], "baja")
        self.assertEqual(alertas["resumen_severidad"], {"alta": 1, "media": 0, "baja": 0})

    def test_debrief_pedagogico_partida_detecta_distractor_dominante_y_tiempos(self):
        docente = self.crear_cuenta("profe_juego")
        h_doc = self.h(docente)
        pin = "654321"
        preguntas = [
            {
                "enunciado": "¿Qué devuelve LEFT JOIN sin coincidencia?",
                "opciones": ["Filas con NULL", "Borra la fila", "Error SQL"],
                "correcta_index": 0,
                "tema": "SQL JOIN",
            },
            {
                "enunciado": "¿Cuál cláusula filtra grupos?",
                "opciones": ["WHERE", "HAVING", "ORDER BY"],
                "correcta_index": 1,
                "tema": "Consultas SQL",
            },
        ]
        with self.factory() as db:
            doc_id = db.query(main.AccountUser).filter(main.AccountUser.username == "profe_juego").one().id
            db.add(
                GameSession(
                    id=pin,
                    creado_por="profe_juego",
                    docente_id=doc_id,
                    estado="terminado",
                    titulo="Repaso SQL",
                    materia="Bases de Datos",
                    preguntas_json=json.dumps(preguntas),
                    tiempo_por_pregunta=20,
                )
            )
            parts = []
            for idx, apodo in enumerate(["P1", "P2", "P3", "P4"], start=1):
                p = ParticipacionJuego(
                    pin=pin, apodo=apodo, es_invitado=True, puntaje=100, aciertos=1, total_preguntas=2, posicion=idx
                )
                db.add(p)
                db.flush()
                parts.append(p)

            # Pregunta 0 (SQL JOIN): 1 acierta (opt 0), 3 eligen el MISMO distractor (opt 1 = "Borra la fila") -> distractor dominante 75%!
            db.add(RespuestaJuego(participacion_id=parts[0].id, pregunta_index=0, opcion_index=0, correcta=True, tiempo_respuesta_ms=4000))
            db.add(RespuestaJuego(participacion_id=parts[1].id, pregunta_index=0, opcion_index=1, correcta=False, tiempo_respuesta_ms=6000))
            db.add(RespuestaJuego(participacion_id=parts[2].id, pregunta_index=0, opcion_index=1, correcta=False, tiempo_respuesta_ms=8000))
            db.add(RespuestaJuego(participacion_id=parts[3].id, pregunta_index=0, opcion_index=1, correcta=False, tiempo_respuesta_ms=6000))

            # Pregunta 1 (Consultas SQL): 3 aciertan, 1 sin responder
            db.add(RespuestaJuego(participacion_id=parts[0].id, pregunta_index=1, opcion_index=1, correcta=True, tiempo_respuesta_ms=5000))
            db.add(RespuestaJuego(participacion_id=parts[1].id, pregunta_index=1, opcion_index=1, correcta=True, tiempo_respuesta_ms=7000))
            db.add(RespuestaJuego(participacion_id=parts[2].id, pregunta_index=1, opcion_index=1, correcta=True, tiempo_respuesta_ms=9000))
            db.commit()

        detalle = self.client.get(f"/docente/juegos/{pin}", headers=h_doc).json()
        p0, p1 = detalle["preguntas"]
        self.assertEqual(p0["tema"], "SQL JOIN")
        self.assertEqual(p0["tiempo_promedio_s"], 6.0)
        self.assertEqual(p0["sin_responder"], 0)
        self.assertEqual(
            p0["distractor_dominante"],
            {"opcion_index": 1, "texto": "Borra la fila", "votos": 3, "porcentaje": 75.0},
        )

        self.assertEqual(p1["tema"], "Consultas SQL")
        self.assertEqual(p1["tiempo_promedio_s"], 7.0)
        self.assertEqual(p1["sin_responder"], 1)
        self.assertIsNone(p1["distractor_dominante"])

        ap = detalle["analisis_pedagogico"]
        self.assertEqual(ap["resumen_temas"][0]["tema"], "SQL JOIN")
        self.assertEqual(ap["resumen_temas"][0]["estado"], "reforzar")
        self.assertEqual(len(ap["preguntas_criticas"]), 1)
        self.assertTrue(any("Borra la fila" in rec for rec in ap["recomendaciones_clase"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
