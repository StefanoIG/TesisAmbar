"""Deterministic regression checks; no real database or LLM is used."""
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

os.environ["DB_TYPE"] = "sqlite"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import ValidationError
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import main
from analytics import StudentAnalytics
from database import Base
from models import Achievement, AttemptHistory, DailyStreak, StudentProfile
from schemas import KahootWebhookRequest, QuizizzWebhookRequest, StudentAttemptRequest


class AnalyticsLogicTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.ai = Mock()
        self.ai.generar_feedback.side_effect = lambda **kw: {
            "mensaje": kw["mensaje_base"],
            "recomendacion": kw["recomendacion_base"],
        }
        self.ai_patch = patch.object(main, "get_ai_engine", return_value=self.ai)
        self.ai_patch.start()

    def tearDown(self):
        self.ai_patch.stop()
        self.db.close()
        self.engine.dispose()

    def attempt(self, score, **kwargs):
        # enforce_device_key=False: estos tests ejercitan la lógica de análisis/puntos/
        # idempotencia (igual que un caller interno tipo webhook), no la protección de
        # device key, que tiene su propia suite en test_device_key.py.
        return main._procesar_intento_con_idempotencia(StudentAttemptRequest(
            student_id="S1", puntaje=score, **kwargs
        ), self.db, enforce_device_key=False)

    def test_current_attempt_is_flushed_before_analysis(self):
        self.attempt(50, materia="Math")
        original = StudentAnalytics.analizar_tendencia
        observed = []

        def observe(db, student_id, *args, **kwargs):
            observed.append(db.query(AttemptHistory).count())
            return original(db, student_id, *args, **kwargs)

        with patch.object(StudentAnalytics, "analizar_tendencia", side_effect=observe):
            self.attempt(90, materia="Math")
        self.assertEqual(observed, [2])
        self.assertEqual(self.ai.generar_feedback.call_args.kwargs["tendencia"], "mejorando")
        self.assertEqual(StudentAnalytics.calcular_promedio_desempen(self.db, "S1", "Math"), 70)

    def test_improvement_badge_uses_score_delta_not_awarded_points(self):
        self.attempt(50, materia="Math")
        small = self.attempt(60, materia="Math", tiempo_respuesta=10)
        self.assertGreater(small.puntos_obtenidos, 30)
        self.assertNotIn("mejora_30pts", small.insignias_desbloqueadas or [])
        falling = self.attempt(55, materia="Math", tiempo_respuesta=10)
        self.assertNotIn("mejora_30pts", falling.insignias_desbloqueadas or [])
        improved = self.attempt(85, materia="Math")
        self.assertIn("mejora_30pts", improved.insignias_desbloqueadas)

    def test_all_metrics_are_scoped_by_subject(self):
        self.attempt(90, materia="Math", errores=["fractions"])
        self.attempt(50, materia="History", errores=["dates"])
        self.assertEqual(self.ai.generar_feedback.call_args.kwargs["tendencia"], "inicial")
        self.attempt(70, materia="History", errores=["dates"])
        trend = StudentAnalytics.analizar_tendencia(self.db, "S1", "History")
        self.assertEqual(trend["puntajes_ultimos"], [50, 70])
        self.assertEqual(trend["cambio"], 20)
        patterns = StudentAnalytics.detectar_patrones_error(self.db, "S1", "History")
        self.assertEqual(patterns["recuento"], {"dates": 2})
        self.assertEqual(StudentAnalytics.calcular_promedio_desempen(self.db, "S1", "History"), 60)

    def test_streak_bonus_uses_current_day_and_resets(self):
        self.attempt(70)
        streak = self.db.query(DailyStreak).one()
        self.assertEqual(streak.mejor_racha, 1)
        streak.dias_consecutivos = 2
        streak.mejor_racha = 2
        streak.ultima_fecha = datetime.utcnow() - timedelta(days=1)
        self.db.query(StudentProfile).one().racha_dias = 2
        self.db.commit()
        third = self.attempt(70)
        self.assertIn("racha_3_dias", third.insignias_desbloqueadas)
        self.assertEqual(third.puntos_obtenidos, 100)
        self.assertEqual(streak.mejor_racha, 3)
        streak.ultima_fecha = datetime.utcnow() - timedelta(days=2)
        self.db.commit()
        reset = self.attempt(70)
        self.assertEqual(reset.puntos_obtenidos, 70)
        self.assertEqual(self.db.query(StudentProfile).one().racha_dias, 1)
        self.assertEqual(streak.mejor_racha, 3)

    def test_actual_level_transitions_and_is_bounded(self):
        self.attempt(50)
        self.attempt(85)
        self.assertEqual(self.db.query(StudentProfile).one().nivel_actual, "intermedio")
        self.attempt(100)
        self.assertEqual(self.db.query(StudentProfile).one().nivel_actual, "avanzado")
        self.attempt(100)
        self.assertEqual(self.db.query(StudentProfile).one().nivel_actual, "avanzado")
        self.attempt(40)
        self.assertEqual(self.db.query(StudentProfile).one().nivel_actual, "intermedio")
        self.attempt(40)
        self.attempt(40)
        self.assertEqual(self.db.query(StudentProfile).one().nivel_actual, "principiante")

    def test_repeated_event_returns_saved_feedback_without_awards_or_ai(self):
        first = self.attempt(100, external_event_id="kahoot:event-1")
        points = self.db.query(StudentProfile).one().puntos_totales
        achievements = self.db.query(Achievement).count()
        repeated = self.attempt(100, external_event_id="kahoot:event-1")
        self.assertEqual(first.model_dump(), repeated.model_dump())
        self.assertEqual(self.db.query(AttemptHistory).count(), 1)
        self.assertEqual(self.db.query(StudentProfile).one().puntos_totales, points)
        self.assertEqual(self.db.query(Achievement).count(), achievements)
        self.assertEqual(self.ai.generar_feedback.call_count, 1)
        self.attempt(100)
        self.attempt(100)
        self.assertEqual(self.db.query(AttemptHistory).count(), 3)

    def test_negative_times_are_rejected(self):
        for schema, score_field, time_field in (
            (StudentAttemptRequest, "puntaje", "tiempo_respuesta"),
            (KahootWebhookRequest, "score", "time_spent"),
            (QuizizzWebhookRequest, "score", "time_spent"),
        ):
            with self.subTest(schema=schema.__name__):
                with self.assertRaises(ValidationError):
                    schema(student_id="S1", **{score_field: 80, time_field: -1})
                schema(student_id="S1", **{score_field: 80, time_field: 0})

    def test_reused_event_with_changed_data_is_rejected(self):
        self.attempt(70, external_event_id="event-1")
        points = self.db.query(StudentProfile).one().puntos_totales
        with self.assertRaises(HTTPException) as caught:
            self.attempt(90, external_event_id="event-1")
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(self.db.query(AttemptHistory).count(), 1)
        self.assertEqual(self.db.query(StudentProfile).one().puntos_totales, points)

    def test_failed_processing_rolls_back_and_allows_event_retry(self):
        original_feedback = self.ai.generar_feedback.side_effect
        self.ai.generar_feedback.side_effect = RuntimeError("Simulated feedback failure")
        with self.assertRaises(RuntimeError):
            self.attempt(100, external_event_id="retry-1")
        for model in (StudentProfile, AttemptHistory, DailyStreak, Achievement):
            self.assertEqual(self.db.query(model).count(), 0)
        self.ai.generar_feedback.side_effect = original_feedback
        self.attempt(100, external_event_id="retry-1")
        self.assertEqual(self.db.query(AttemptHistory).count(), 1)

    def test_demo_route_only_accepts_post(self):
        routes = [r for r in main.app.routes if r.path == "/integraciones/test-kahoot"]
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0].methods, {"POST"})

    def test_existing_database_is_upgraded_without_losing_attempts(self):
        legacy = create_engine("sqlite:///:memory:")
        try:
            with legacy.begin() as connection:
                connection.execute(text("CREATE TABLE attempt_history (id INTEGER PRIMARY KEY, "
                                        "student_id VARCHAR, puntaje FLOAT, tema VARCHAR)"))
                connection.execute(text("INSERT INTO attempt_history VALUES (1, 'S1', 70, 'Math')"))
            Base.metadata.create_all(legacy)
            Base.metadata.create_all(legacy)
            columns = {c["name"] for c in inspect(legacy).get_columns("attempt_history")}
            self.assertTrue({"materia", "external_event_id", "feedback_json"} <= columns)
            with legacy.connect() as connection:
                self.assertEqual(connection.execute(text("SELECT puntaje FROM attempt_history")).scalar(), 70)
            indexes = inspect(legacy).get_indexes("attempt_history")
            self.assertTrue(any(i["unique"] and i["column_names"] == ["external_event_id"] for i in indexes))
        finally:
            legacy.dispose()


if __name__ == "__main__":
    unittest.main(verbosity=2)
