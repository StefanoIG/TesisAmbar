"""
Lógica de análisis inteligente del desempeño estudiantil
(Sin IA, análisis puro de datos)
"""
from sqlalchemy.orm import Session
from models import StudentProfile, AttemptHistory, Achievement, DailyStreak
from datetime import datetime, timedelta
from typing import Optional, List, Dict
import json

class StudentAnalytics:
    """Análisis inteligente del desempeño"""
    
    @staticmethod
    def analizar_tendencia(db: Session, student_id: str, materia: Optional[str] = None) -> Dict:
        """
        Analiza tendencia comparando últimos 3 intentos
        Retorna: {"tendencia": "mejorando"|"estable"|"bajando", "cambio": -5, "comparacion": "..."}
        """
        ultimos_intentos = db.query(AttemptHistory)\
            .filter(AttemptHistory.student_id == student_id)\
            .filter(True if materia is None else AttemptHistory.materia == materia)\
            .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())\
            .limit(3).all()
        
        if len(ultimos_intentos) < 2:
            return {"tendencia": "inicial", "cambio": 0, "comparacion": "Primer intento"}
        
        ultimos_intentos.reverse()
        puntajes = [i.puntaje for i in ultimos_intentos]
        
        cambio_reciente = puntajes[-1] - puntajes[-2]
        
        if len(puntajes) == 3:
            promedio_anterior = (puntajes[0] + puntajes[1]) / 2
            cambio_vs_promedio = puntajes[-1] - promedio_anterior
        else:
            cambio_vs_promedio = cambio_reciente
        
        if cambio_vs_promedio > 5:
            tendencia = "mejorando"
            comparacion = f"¡Mejoraste {int(abs(cambio_vs_promedio))} puntos!"
        elif cambio_vs_promedio < -5:
            tendencia = "bajando"
            comparacion = f"Bajaste {int(abs(cambio_vs_promedio))} puntos. Necesitas refuerzo."
        else:
            tendencia = "estable"
            comparacion = "Tu desempeño se mantiene estable."
        
        return {
            "tendencia": tendencia,
            "cambio": cambio_reciente,
            "comparacion": comparacion,
            "puntajes_ultimos": puntajes
        }
    
    @staticmethod
    def detectar_patrones_error(db: Session, student_id: str, materia: Optional[str] = None) -> Dict:
        """
        Detecta qué tipos de errores comete más frecuentemente
        Retorna: {"errores_frecuentes": ["SQL JOIN", "Indexación"], "top_error": "SQL JOIN"}
        """
        ultimos_intentos = db.query(AttemptHistory)\
            .filter(AttemptHistory.student_id == student_id)\
            .filter(True if materia is None else AttemptHistory.materia == materia)\
            .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())\
            .limit(5).all()
        
        contador_errores = {}
        for intento in ultimos_intentos:
            if intento.errores:
                try:
                    errores = json.loads(intento.errores) if isinstance(intento.errores, str) else intento.errores
                    for error in errores:
                        contador_errores[error] = contador_errores.get(error, 0) + 1
                except:
                    pass
        
        errores_ordenados = sorted(contador_errores.items(), key=lambda x: x[1], reverse=True)
        errores_frecuentes = [err[0] for err in errores_ordenados[:3]]
        top_error = errores_frecuentes[0] if errores_frecuentes else None
        
        return {
            "errores_frecuentes": errores_frecuentes,
            "top_error": top_error,
            "recuento": contador_errores
        }
    
    @staticmethod
    def calcular_puntos_adaptativos(
        puntaje: float,
        tiempo_respuesta: Optional[float],
        tendencia: str,
        estudiante: StudentProfile
    ) -> int:
        """
        Calcula puntos de forma adaptativa
        Base: puntaje
        Bonificación: mejoría, rapidez, consistencia
        """
        puntos_base = int(puntaje)
        bonus = 0
        
        # Bonus por mejora de tendencia
        if tendencia == "mejorando":
            bonus += 20
        elif tendencia == "bajando":
            bonus -= 10
        
        # Bonus por rapidez (si tiempo_respuesta < 3 min)
        if tiempo_respuesta is not None and 0 <= tiempo_respuesta < 180:
            bonus += 10
        
        # Bonus por racha
        racha = estudiante.racha_dias if estudiante else 0
        if racha >= 3:
            bonus += 15
        if racha >= 7:
            bonus += 25
        
        puntos_totales = max(10, puntos_base + bonus)  # Mínimo 10 puntos
        return int(puntos_totales)
    
    @staticmethod
    def evaluar_desbloqueos(
        db: Session,
        student_id: str,
        puntaje: float,
        tendencia: str,
        puntos_totales: int,
        mejora_puntaje: float = 0,
        materia: Optional[str] = None
    ) -> List[str]:
        """
        Verifica qué insignias se pueden desbloquear
        Retorna: ["racha_3", "mejora_30pts"]
        """
        insignias_nuevas = []
        
        # Obtener estudiante
        estudiante = db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first()
        if not estudiante:
            return []
        
        # Verificar si ya tiene la insignia
        insignias_existentes = db.query(Achievement)\
            .filter(Achievement.student_id == student_id)\
            .all()
        tipos_existentes = {a.tipo_insignia for a in insignias_existentes}
        
        # Insignia: Perfecta puntuación
        if puntaje == 100 and "puntuacion_perfecta" not in tipos_existentes:
            insignias_nuevas.append("puntuacion_perfecta")
        
        # Insignia: Racha de 3 días
        if estudiante.racha_dias >= 3 and "racha_3_dias" not in tipos_existentes:
            insignias_nuevas.append("racha_3_dias")
        
        # Insignia: Racha de 7 días
        if estudiante.racha_dias >= 7 and "racha_7_dias" not in tipos_existentes:
            insignias_nuevas.append("racha_7_dias")
        
        # Insignia: Mejora de 30 puntos
        if mejora_puntaje >= 30 and "mejora_30pts" not in tipos_existentes:
            insignias_nuevas.append("mejora_30pts")
        
        # Insignia: Consistencia (5 intentos sin bajar)
        ultimos_intentos = db.query(AttemptHistory)\
            .filter(AttemptHistory.student_id == student_id)\
            .filter(True if materia is None else AttemptHistory.materia == materia)\
            .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())\
            .limit(5).all()
        
        if len(ultimos_intentos) == 5:
            puntajes = [i.puntaje for i in reversed(ultimos_intentos)]
            es_consistente = all(puntajes[i] <= puntajes[i+1] for i in range(len(puntajes)-1))
            if es_consistente and "consistencia" not in tipos_existentes:
                insignias_nuevas.append("consistencia")
        
        return insignias_nuevas
    
    @staticmethod
    def obtener_recomendacion_nivel(puntaje: float, tendencia: str) -> str:
        """
        Determina si debe subir, mantener o bajar de nivel
        """
        if puntaje >= 85 and tendencia in ["mejorando"]:
            return "subir"
        elif puntaje < 60:
            return "bajar"
        else:
            return "mantener"
    
    @staticmethod
    def calcular_promedio_desempen(db: Session, student_id: str, materia: Optional[str] = None) -> float:
        """Calcula promedio histórico de puntajes"""
        intentos = db.query(AttemptHistory)\
            .filter(AttemptHistory.student_id == student_id)\
            .filter(True if materia is None else AttemptHistory.materia == materia)\
            .all()
        
        if not intentos:
            return 0.0
        
        promedio = sum(i.puntaje for i in intentos) / len(intentos)
        return round(promedio, 2)
    
    @staticmethod
    def generar_feedback_basico(
        puntaje: float,
        tendencia: str,
        errores_frecuentes: Optional[List[str]],
        nivel: str
    ) -> Dict[str, str]:
        """
        Genera feedback educativo básico (sin IA)
        """
        feedback = {}
        
        # Mensaje principal
        if puntaje >= 90:
            feedback["mensaje"] = "¡Excelente desempeño! Estás dominando el tema."
        elif puntaje >= 80:
            feedback["mensaje"] = "Muy bien. Vas por buen camino."
        elif puntaje >= 70:
            feedback["mensaje"] = "Vas bien, pero hay aspectos a mejorar."
        elif puntaje >= 60:
            feedback["mensaje"] = "Necesitas reforzar algunos conceptos."
        else:
            feedback["mensaje"] = "Requieres más práctica. No te desanimes."
        
        # Añadir info de tendencia
        if tendencia == "mejorando":
            feedback["mensaje"] += " ¡Vas mejorando!"
        elif tendencia == "bajando":
            feedback["mensaje"] += " Intenta nuevamente con más calma."
        
        # Recomendación
        if errores_frecuentes:
            feedback["recomendacion"] = f"Enfócate en: {', '.join(errores_frecuentes[:2])}"
        else:
            feedback["recomendacion"] = "Practica más ejercicios similares."
        
        feedback["nivel"] = nivel
        
        return feedback
