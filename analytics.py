"""
Lógica de análisis inteligente del desempeño estudiantil
(Motor determinista pedagógico y analítico sin necesidad de IA)
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Union
import unicodedata

from sqlalchemy.orm import Session

from models import Achievement, AttemptHistory, DailyStreak, StudentProfile


def _normalizar_clave(texto: str) -> str:
    """Normaliza una etiqueta para agrupar duplicados por tildes, mayúsculas o espacios."""
    limpio = re.sub(r"\s+", " ", str(texto or "").strip())
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFKD", limpio)
        if not unicodedata.combining(ch)
    )
    return sin_tildes.casefold()


def _limpiar_etiqueta(texto: str) -> str:
    """Limpia espacios sobrantes manteniendo una etiqueta legible."""
    return re.sub(r"\s+", " ", str(texto or "").strip())


def _deduplicar_etiqueta(texto: str) -> str:
    """Colapsa etiquetas redundantes como 'Matemáticas - Matemáticas' en 'Matemáticas'."""
    limpia = _limpiar_etiqueta(texto)
    if not limpia:
        return ""
    partes = re.split(r"\s*[-–—]\s*", limpia)
    if len(partes) == 2 and partes[0] and _normalizar_clave(partes[0]) == _normalizar_clave(partes[1]):
        return _elegir_mejor_etiqueta(partes[0], partes[1])
    return limpia


def _parsear_errores(errores_raw: Any) -> List[str]:
    """Extrae una lista segura de errores no vacíos desde JSON o lista Python."""
    if not errores_raw:
        return []
    try:
        datos = json.loads(errores_raw) if isinstance(errores_raw, str) else errores_raw
    except (ValueError, TypeError):
        return []
    if not isinstance(datos, list):
        return []
    resultado: List[str] = []
    for item in datos:
        etiqueta = _limpiar_etiqueta(item)
        if etiqueta:
            resultado.append(etiqueta)
    return resultado


def _elegir_mejor_etiqueta(actual: str, candidata: str) -> str:
    """Prefiere la variante con mayor riqueza ortográfica (tildes/mayúsculas) al fusionar duplicados."""
    if not actual:
        return candidata
    actual_score = sum(1 for c in actual if c.isupper() or ord(c) > 127)
    cand_score = sum(1 for c in candidata if c.isupper() or ord(c) > 127)
    return candidata if cand_score > actual_score else actual


def _estado_dominio(promedio: float) -> str:
    if promedio >= 85:
        return "dominado"
    if promedio >= 60:
        return "en_proceso"
    return "reforzar"


def _orden_cronologico(intentos: Sequence[AttemptHistory]) -> List[AttemptHistory]:
    return sorted(
        intentos,
        key=lambda i: (i.fecha or datetime.min, i.id or 0),
    )


def _orden_reciente(intentos: Sequence[AttemptHistory]) -> List[AttemptHistory]:
    return sorted(
        intentos,
        key=lambda i: (i.fecha or datetime.min, i.id or 0),
        reverse=True,
    )


def _parsear_fecha_iso(valor: Any) -> Optional[datetime]:
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, str) and valor.strip():
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            return None
    return None


def _get_attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class StudentAnalytics:
    """Análisis pedagógico y determinista del desempeño estudiantil y del curso."""

    @staticmethod
    def _obtener_intentos(
        db_o_intentos: Union[Session, Sequence[AttemptHistory]],
        student_id: Optional[str] = None,
        materia: Optional[str] = None,
        limite: Optional[int] = None,
    ) -> List[AttemptHistory]:
        """Acepta una sesión SQLAlchemy + student_id, o directamente una lista de intentos."""
        if isinstance(db_o_intentos, Session):
            query = db_o_intentos.query(AttemptHistory).filter(
                AttemptHistory.student_id == student_id
            )
            if materia is not None:
                query = query.filter(AttemptHistory.materia == materia)
            query = query.order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())
            if limite is not None:
                query = query.limit(limite)
            return query.all()

        intentos = list(db_o_intentos or [])
        if materia is not None:
            intentos = [i for i in intentos if i.materia == materia]
        intentos = _orden_reciente(intentos)
        if limite is not None:
            intentos = intentos[:limite]
        return intentos

    @staticmethod
    def analizar_tendencia(db: Session, student_id: str, materia: Optional[str] = None) -> Dict:
        """
        Analiza tendencia comparando últimos 3 intentos y añade pendiente OLS (hasta 8 intentos)
        y consistencia/dispersión de puntajes.
        """
        ultimos_ocho = (
            db.query(AttemptHistory)
            .filter(AttemptHistory.student_id == student_id)
            .filter(True if materia is None else AttemptHistory.materia == materia)
            .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())
            .limit(8)
            .all()
        )

        ultimos_tres = list(reversed(ultimos_ocho[:3]))
        puntajes_ocho = [float(i.puntaje) for i in reversed(ultimos_ocho)]

        if len(ultimos_tres) < 2:
            ultimo = round(puntajes_ocho[-1], 2) if puntajes_ocho else 0.0
            return {
                "tendencia": "inicial",
                "cambio": 0,
                "comparacion": "Primer intento",
                "puntajes_ultimos": [i.puntaje for i in ultimos_tres],
                "promedio_reciente": ultimo,
                "promedio_anterior": None,
                "pendiente": 0.0,
                "desviacion": 0.0,
                "consistencia": "sin_datos",
            }

        puntajes = [i.puntaje for i in ultimos_tres]
        cambio_reciente = puntajes[-1] - puntajes[-2]

        if len(puntajes) == 3:
            promedio_anterior = (puntajes[0] + puntajes[1]) / 2
            cambio_vs_promedio = puntajes[-1] - promedio_anterior
        else:
            promedio_anterior = float(puntajes[0])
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

        # Pendiente OLS sobre hasta los últimos 8 intentos (puntos por intento)
        n = len(puntajes_ocho)
        x_mean = (n - 1) / 2.0
        y_mean = sum(puntajes_ocho) / n
        denom = sum((idx - x_mean) ** 2 for idx in range(n))
        pendiente = (
            round(sum((idx - x_mean) * (val - y_mean) for idx, val in enumerate(puntajes_ocho)) / denom, 2)
            if denom > 0
            else 0.0
        )

        # Dispersión y consistencia
        varianza = sum((val - y_mean) ** 2 for val in puntajes_ocho) / n
        desviacion = round(math.sqrt(varianza), 2)
        if desviacion <= 8.0:
            consistencia = "alta"
        elif desviacion <= 18.0:
            consistencia = "media"
        else:
            consistencia = "baja"

        return {
            "tendencia": tendencia,
            "cambio": cambio_reciente,
            "comparacion": comparacion,
            "puntajes_ultimos": puntajes,
            "promedio_reciente": round(float(puntajes[-1]), 2),
            "promedio_anterior": round(float(promedio_anterior), 2),
            "pendiente": pendiente,
            "desviacion": desviacion,
            "consistencia": consistencia,
        }

    @staticmethod
    def analizar_errores_detallado(
        db_o_intentos: Union[Session, Sequence[AttemptHistory]],
        student_id: Optional[str] = None,
        materia: Optional[str] = None,
        limite: int = 15,
    ) -> Dict:
        """
        Normaliza etiquetas de error (tildes, mayúsculas, espacios) sobre hasta los últimos 15 intentos
        y clasifica su ciclo de vida: crónicos, recientes y superados.
        """
        intentos = StudentAnalytics._obtener_intentos(
            db_o_intentos, student_id=student_id, materia=materia, limite=limite
        )

        grupos: Dict[str, Dict[str, Any]] = {}
        for idx, intento in enumerate(intentos):
            errores = _parsear_errores(intento.errores)
            claves_en_intento = set()
            for etiqueta in errores:
                clave = _normalizar_clave(etiqueta)
                if not clave:
                    continue
                if clave not in grupos:
                    grupos[clave] = {
                        "etiqueta": etiqueta,
                        "total": 0,
                        "recientes": 0,
                        "anteriores": 0,
                        "intentos_distintos": 0,
                        "ultima_pos": idx,
                    }
                else:
                    grupos[clave]["etiqueta"] = _elegir_mejor_etiqueta(
                        grupos[clave]["etiqueta"], etiqueta
                    )
                grupos[clave]["total"] += 1
                if idx < 2:
                    grupos[clave]["recientes"] += 1
                else:
                    grupos[clave]["anteriores"] += 1
                claves_en_intento.add(clave)
            for clave in claves_en_intento:
                grupos[clave]["intentos_distintos"] += 1

        cronicos_items = []
        recientes_items = []
        superados_items = []
        detalle = []
        recuento: Dict[str, int] = {}

        for info in grupos.values():
            etiqueta = info["etiqueta"]
            recuento[etiqueta] = info["total"]
            es_superado = info["anteriores"] >= 1 and info["recientes"] == 0
            es_cronico = (not es_superado) and (
                info["total"] >= 2 or info["intentos_distintos"] >= 2
            )
            es_reciente = info["recientes"] >= 1

            if es_superado:
                estado = "superado"
                superados_items.append(info)
            elif es_cronico:
                estado = "cronico"
                cronicos_items.append(info)
            else:
                estado = "reciente"

            if es_reciente:
                recientes_items.append(info)

            detalle.append(
                {
                    "error": etiqueta,
                    "total": info["total"],
                    "recientes": info["recientes"],
                    "anteriores": info["anteriores"],
                    "intentos_distintos": info["intentos_distintos"],
                    "estado": estado,
                }
            )

        cronicos_items.sort(key=lambda x: (-x["total"], x["ultima_pos"], x["etiqueta"].casefold()))
        recientes_items.sort(key=lambda x: (x["ultima_pos"], -x["total"], x["etiqueta"].casefold()))
        superados_items.sort(key=lambda x: (-x["anteriores"], x["etiqueta"].casefold()))
        detalle.sort(key=lambda x: (-x["total"], x["error"].casefold()))

        ordenados = sorted(grupos.values(), key=lambda x: (-x["total"], x["ultima_pos"], x["etiqueta"].casefold()))
        errores_frecuentes = [item["etiqueta"] for item in ordenados[:3]]

        return {
            "cronicos": [item["etiqueta"] for item in cronicos_items],
            "recientes": [item["etiqueta"] for item in recientes_items],
            "superados": [item["etiqueta"] for item in superados_items],
            "errores_frecuentes": errores_frecuentes,
            "top_error": errores_frecuentes[0] if errores_frecuentes else None,
            "recuento": recuento,
            "detalle": detalle,
        }

    @staticmethod
    def detectar_patrones_error(db: Session, student_id: str, materia: Optional[str] = None) -> Dict:
        """
        Detecta qué tipos de errores comete más frecuentemente en los últimos 5 intentos
        agrupando etiquetas equivalentes sin perder compatibilidad hacia atrás.
        """
        detallado = StudentAnalytics.analizar_errores_detallado(
            db, student_id=student_id, materia=materia, limite=5
        )
        return {
            "errores_frecuentes": detallado["errores_frecuentes"],
            "top_error": detallado["top_error"],
            "recuento": detallado["recuento"],
        }

    @staticmethod
    def analizar_perfil_velocidad(
        db_o_intentos: Union[Session, Sequence[AttemptHistory]],
        student_id: Optional[str] = None,
        materia: Optional[str] = None,
    ) -> Dict:
        """
        Cruza precisión y tiempo de respuesta (> 0s) para detectar perfiles cognitivos:
        fluido, reflexivo, impulsivo, bloqueado, equilibrado o sin_datos.
        """
        intentos = StudentAnalytics._obtener_intentos(
            db_o_intentos, student_id=student_id, materia=materia, limite=15
        )
        con_tiempo = [
            i for i in intentos
            if i.tiempo_respuesta is not None and float(i.tiempo_respuesta) > 0
        ]

        if not con_tiempo:
            return {
                "perfil": "sin_datos",
                "etiqueta": "Sin datos de tiempo",
                "descripcion": "Aún no hay intentos con tiempo registrado para analizar tu equilibrio entre velocidad y precisión.",
                "tiempo_promedio_s": None,
                "promedio_con_tiempo": None,
                "intentos_con_tiempo": 0,
                "recomendacion": "Registra actividades con tiempo para obtener recomendaciones sobre tu ritmo de resolución.",
            }

        tiempo_prom = round(
            sum(float(i.tiempo_respuesta) for i in con_tiempo) / len(con_tiempo), 1
        )
        puntaje_prom = round(
            sum(float(i.puntaje) for i in con_tiempo) / len(con_tiempo), 1
        )

        if puntaje_prom >= 75 and tiempo_prom <= 90:
            perfil = "fluido"
            etiqueta = "Fluido y preciso"
            descripcion = (
                f"Domina los ejercicios con agilidad (promedio {puntaje_prom:g}/100 en {tiempo_prom:g}s)."
            )
            recomendacion = (
                "Tu ritmo y precisión son muy buenos; puedes abordar ejercicios de mayor complejidad."
            )
        elif puntaje_prom >= 75 and tiempo_prom > 90:
            perfil = "reflexivo"
            etiqueta = "Reflexivo y preciso"
            descripcion = (
                f"Alta precisión ({puntaje_prom:g}/100) con ritmo pausado ({tiempo_prom:g}s por actividad)."
            )
            recomendacion = (
                "Mantén tu rigor y practica con rondas cronometradas cortas para ganar agilidad."
            )
        elif puntaje_prom < 65 and tiempo_prom <= 45:
            perfil = "impulsivo"
            etiqueta = "Respuestas apresuradas"
            descripcion = (
                f"Responde muy rápido ({tiempo_prom:g}s) con errores frecuentes ({puntaje_prom:g}/100), señal de lectura apresurada o adivinanza."
            )
            recomendacion = (
                "Tómate al menos 15 segundos extra para leer la consigna completa y verificar tu respuesta antes de enviar."
            )
        elif puntaje_prom < 65 and tiempo_prom > 90:
            perfil = "bloqueado"
            etiqueta = "Dificultad conceptual"
            descripcion = (
                f"Invierte bastante tiempo ({tiempo_prom:g}s) pero con bajo puntaje ({puntaje_prom:g}/100), lo que sugiere dudas conceptuales."
            )
            recomendacion = (
                "Repasa los conceptos base con ejemplos guiados paso a paso antes de volver a evaluarte."
            )
        else:
            perfil = "equilibrado"
            etiqueta = "Ritmo equilibrado"
            descripcion = (
                f"Mantiene un ritmo intermedio ({tiempo_prom:g}s) con precisión en desarrollo ({puntaje_prom:g}/100)."
            )
            recomendacion = (
                "Afianza los conceptos donde aún dudas para dar el salto hacia un dominio fluido."
            )

        return {
            "perfil": perfil,
            "etiqueta": etiqueta,
            "descripcion": descripcion,
            "tiempo_promedio_s": tiempo_prom,
            "promedio_con_tiempo": puntaje_prom,
            "intentos_con_tiempo": len(con_tiempo),
            "recomendacion": recomendacion,
        }

    @staticmethod
    def analizar_dominio_temas(
        db_o_intentos: Union[Session, Sequence[AttemptHistory]],
        student_id: Optional[str] = None,
    ) -> List[Dict]:
        """
        Agrupa el historial del estudiante por (materia, tema) y ordena de menor a mayor dominio
        para priorizar intervención.
        """
        intentos = StudentAnalytics._obtener_intentos(db_o_intentos, student_id=student_id)
        grupos: Dict[tuple[str, str], Dict[str, Any]] = {}

        for intento in _orden_cronologico(intentos):
            materia_lbl = _deduplicar_etiqueta(intento.materia or intento.tema or "General") or "General"
            tema_lbl = _deduplicar_etiqueta(intento.tema or intento.materia or "General") or "General"
            clave = (_normalizar_clave(materia_lbl), _normalizar_clave(tema_lbl))
            if clave not in grupos:
                grupos[clave] = {
                    "materia": materia_lbl,
                    "tema": tema_lbl,
                    "puntajes": [],
                }
            else:
                grupos[clave]["materia"] = _elegir_mejor_etiqueta(grupos[clave]["materia"], materia_lbl)
                grupos[clave]["tema"] = _elegir_mejor_etiqueta(grupos[clave]["tema"], tema_lbl)
            grupos[clave]["puntajes"].append(float(intento.puntaje))

        resultado: List[Dict] = []
        for data in grupos.values():
            puntajes = data["puntajes"]
            promedio = round(sum(puntajes) / len(puntajes), 1)
            ultimo = round(puntajes[-1], 1)
            if len(puntajes) < 2:
                tendencia_tema = "inicial"
            else:
                base = (
                    (puntajes[-3] + puntajes[-2]) / 2.0
                    if len(puntajes) >= 3
                    else puntajes[-2]
                )
                delta = puntajes[-1] - base
                if delta > 5:
                    tendencia_tema = "mejorando"
                elif delta < -5:
                    tendencia_tema = "bajando"
                else:
                    tendencia_tema = "estable"

            resultado.append(
                {
                    "materia": data["materia"],
                    "tema": data["tema"],
                    "intentos": len(puntajes),
                    "promedio": promedio,
                    "ultimo_puntaje": ultimo,
                    "tendencia_tema": tendencia_tema,
                    "estado": _estado_dominio(promedio),
                }
            )

        resultado.sort(key=lambda t: (t["promedio"], -t["intentos"], t["tema"].casefold()))
        return resultado

    @staticmethod
    def generar_plan_estudio(
        dominio_temas: List[Dict],
        errores_detallados: Dict,
        perfil_velocidad: Dict,
        tendencia: str = "inicial",
    ) -> List[Dict]:
        """
        Genera un plan de estudio concreto y priorizado (top 3) combinando temas débiles,
        errores crónicos y perfil cognitivo de velocidad × precisión.
        """
        plan: List[Dict] = []
        claves_agregadas = set()

        def _agregar(prioridad: str, titulo: str, tema: str, materia: str, motivo: str, accion: str) -> None:
            if len(plan) >= 3:
                return
            clave = _normalizar_clave(tema) or _normalizar_clave(titulo)
            if clave in claves_agregadas:
                return
            claves_agregadas.add(clave)
            plan.append(
                {
                    "prioridad": prioridad,
                    "titulo": titulo,
                    "tema": tema,
                    "materia": materia,
                    "motivo": motivo,
                    "accion": accion,
                }
            )

        # 1. Temas en estado "reforzar" (< 60)
        temas_reforzar = [t for t in dominio_temas if t.get("estado") == "reforzar"]
        for tema_info in temas_reforzar[:2]:
            nota_tend = (
                " y viene bajando" if tema_info.get("tendencia_tema") == "bajando" else ""
            )
            _agregar(
                prioridad="alta",
                titulo=f"Reforzar {tema_info['tema']}",
                tema=tema_info["tema"],
                materia=tema_info["materia"],
                motivo=(
                    f"Promedio de {tema_info['promedio']:g}/100 en "
                    f"{tema_info['intentos']} intento(s){nota_tend}."
                ),
                accion=(
                    f"Repasa el concepto central de '{tema_info['tema']}' con un ejemplo resuelto "
                    f"y practica 2 ejercicios guiados antes de la próxima evaluación."
                ),
            )

        # 2. Errores crónicos
        cronicos = (errores_detallados or {}).get("cronicos") or []
        recuento = (errores_detallados or {}).get("recuento") or {}
        materia_ref = dominio_temas[0]["materia"] if dominio_temas else "General"
        for err in cronicos:
            veces = recuento.get(err, 2)
            _agregar(
                prioridad="alta",
                titulo=f"Corregir error recurrente: {err}",
                tema=err,
                materia=materia_ref,
                motivo=f"Este error apareció {veces} veces en tus intentos recientes.",
                accion=(
                    f"Revisa por qué se repite '{err}', pide un ejemplo al tutor y resuelve "
                    f"un ejercicio corto verificando ese punto exacto."
                ),
            )

        # 3. Hábito cognitivo velocidad × precisión
        perfil_cod = (perfil_velocidad or {}).get("perfil")
        if perfil_cod == "impulsivo":
            _agregar(
                prioridad="alta" if not temas_reforzar else "media",
                titulo="Frenar respuestas apresuradas",
                tema="Lectura y verificación",
                materia="Estrategia de estudio",
                motivo=(
                    f"Tiempo promedio muy bajo ({perfil_velocidad.get('tiempo_promedio_s')}s) "
                    f"con precisión de {perfil_velocidad.get('promedio_con_tiempo')}/100."
                ),
                accion=(
                    "Lee cada enunciado dos veces y dedica al menos 15 segundos a comprobar "
                    "tu respuesta antes de enviarla."
                ),
            )
        elif perfil_cod == "bloqueado":
            _agregar(
                prioridad="alta" if not temas_reforzar else "media",
                titulo="Desbloquear conceptos base paso a paso",
                tema="Comprensión conceptual",
                materia="Estrategia de estudio",
                motivo=(
                    f"Tiempo promedio alto ({perfil_velocidad.get('tiempo_promedio_s')}s) "
                    f"con promedio de {perfil_velocidad.get('promedio_con_tiempo')}/100."
                ),
                accion=(
                    "Divide cada ejercicio en pasos cortos y pide una explicación con ejemplo "
                    "al tutor antes de intentar resolverlo solo."
                ),
            )

        # 4. Temas "en_proceso" (60-84) para llevarlos a dominio
        temas_proceso = [t for t in dominio_temas if t.get("estado") == "en_proceso"]
        for tema_info in temas_proceso:
            _agregar(
                prioridad="media",
                titulo=f"Consolidar {tema_info['tema']}",
                tema=tema_info["tema"],
                materia=tema_info["materia"],
                motivo=f"Promedio de {tema_info['promedio']:g}/100: estás cerca de dominarlo (>= 85).",
                accion=(
                    f"Resuelve un ejercicio de aplicación de '{tema_info['tema']}' enfocándote "
                    f"en los casos borde para superar los 85 puntos."
                ),
            )

        # 5. Errores recientes no crónicos
        for err in ((errores_detallados or {}).get("recientes") or []):
            _agregar(
                prioridad="media",
                titulo=f"Aclarar duda reciente en {err}",
                tema=err,
                materia=materia_ref,
                motivo="Apareció en tus últimos 2 intentos y conviene corregirlo a tiempo.",
                accion=f"Dedica 10 minutos a repasar '{err}' con un ejemplo y un ejercicio rápido.",
            )

        # 6. Si domina todo o aún no hay suficientes datos
        if not plan:
            if dominio_temas:
                top_tema = dominio_temas[-1]
                _agregar(
                    prioridad="baja",
                    titulo=f"Reto avanzado en {top_tema['tema']}",
                    tema=top_tema["tema"],
                    materia=top_tema["materia"],
                    motivo="Mantienes un dominio sólido sin errores recurrentes.",
                    accion=(
                        f"Aumenta la dificultad con ejercicios integradores o rondas cronometradas "
                        f"en '{top_tema['tema']}'."
                    ),
                )
            else:
                _agregar(
                    prioridad="baja",
                    titulo="Completar tu primera práctica diagnóstica",
                    tema="Diagnóstico inicial",
                    materia="General",
                    motivo="Aún no registras suficientes intentos para mapear tus temas débiles.",
                    accion="Completa un intento o partida para que generemos tu ruta personalizada.",
                )
        elif tendencia == "bajando" and len(plan) < 3:
            _agregar(
                prioridad="media",
                titulo="Estabilizar tu ritmo reciente",
                tema="Repaso general",
                materia=materia_ref,
                motivo="Tus últimos puntajes muestran una ligera caída.",
                accion="Haz una sesión corta de 15 minutos revisando los fallos de tu último intento.",
            )

        return plan[:3]

    @staticmethod
    def diagnosticar_estudiante(
        db: Session,
        student_id: str,
        materia: Optional[str] = None,
    ) -> Dict:
        """
        Punto único de diagnóstico determinista completo para un estudiante.
        """
        intentos = StudentAnalytics._obtener_intentos(db, student_id=student_id, materia=materia)
        dominio_temas = StudentAnalytics.analizar_dominio_temas(intentos)
        errores_detallados = StudentAnalytics.analizar_errores_detallado(intentos)
        perfil_velocidad = StudentAnalytics.analizar_perfil_velocidad(intentos)
        tendencia_info = StudentAnalytics.analizar_tendencia(db, student_id, materia=materia)
        plan_estudio = StudentAnalytics.generar_plan_estudio(
            dominio_temas, errores_detallados, perfil_velocidad, tendencia_info["tendencia"]
        )

        racha = db.query(DailyStreak).filter(DailyStreak.student_id == student_id).first()
        mejor_racha = int(racha.mejor_racha or 0) if racha else 0
        mejor_puntaje = round(max(float(i.puntaje) for i in intentos), 2) if intentos else None

        return {
            "dominio_temas": dominio_temas,
            "errores_detallados": errores_detallados,
            "perfil_velocidad": perfil_velocidad,
            "plan_estudio": plan_estudio,
            "mejor_puntaje": mejor_puntaje,
            "total_intentos": len(intentos),
            "mejor_racha": mejor_racha,
            "tendencia_detalle": {
                "pendiente": tendencia_info["pendiente"],
                "desviacion": tendencia_info["desviacion"],
                "consistencia": tendencia_info["consistencia"],
            },
        }

    @staticmethod
    def calcular_puntos_adaptativos(
        puntaje: float,
        tiempo_respuesta: Optional[float],
        tendencia: str,
        estudiante: StudentProfile,
    ) -> int:
        """
        Calcula puntos de forma adaptativa.
        Base: puntaje. Bonificación: mejoría, rapidez, consistencia.
        """
        puntos_base = int(puntaje)
        bonus = 0

        if tendencia == "mejorando":
            bonus += 20
        elif tendencia == "bajando":
            bonus -= 10

        if tiempo_respuesta is not None and 0 <= tiempo_respuesta < 180:
            bonus += 10

        racha = estudiante.racha_dias if estudiante else 0
        if racha >= 3:
            bonus += 15
        if racha >= 7:
            bonus += 25

        puntos_totales = max(10, puntos_base + bonus)
        return int(puntos_totales)

    @staticmethod
    def evaluar_desbloqueos(
        db: Session,
        student_id: str,
        puntaje: float,
        tendencia: str,
        puntos_totales: int,
        mejora_puntaje: float = 0,
        materia: Optional[str] = None,
    ) -> List[str]:
        """Verifica qué insignias se pueden desbloquear."""
        insignias_nuevas: List[str] = []

        estudiante = db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first()
        if not estudiante:
            return []

        insignias_existentes = (
            db.query(Achievement).filter(Achievement.student_id == student_id).all()
        )
        tipos_existentes = {a.tipo_insignia for a in insignias_existentes}

        if puntaje == 100 and "puntuacion_perfecta" not in tipos_existentes:
            insignias_nuevas.append("puntuacion_perfecta")

        if estudiante.racha_dias >= 3 and "racha_3_dias" not in tipos_existentes:
            insignias_nuevas.append("racha_3_dias")

        if estudiante.racha_dias >= 7 and "racha_7_dias" not in tipos_existentes:
            insignias_nuevas.append("racha_7_dias")

        if mejora_puntaje >= 30 and "mejora_30pts" not in tipos_existentes:
            insignias_nuevas.append("mejora_30pts")

        ultimos_intentos = (
            db.query(AttemptHistory)
            .filter(AttemptHistory.student_id == student_id)
            .filter(True if materia is None else AttemptHistory.materia == materia)
            .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())
            .limit(5)
            .all()
        )

        if len(ultimos_intentos) == 5:
            puntajes = [i.puntaje for i in reversed(ultimos_intentos)]
            es_consistente = all(puntajes[i] <= puntajes[i + 1] for i in range(len(puntajes) - 1))
            if es_consistente and "consistencia" not in tipos_existentes:
                insignias_nuevas.append("consistencia")

        return insignias_nuevas

    @staticmethod
    def obtener_recomendacion_nivel(puntaje: float, tendencia: str) -> str:
        """
        Determina si debe subir, mantener o bajar de nivel.
        Sube cuando el puntaje es >= 85 y la tendencia es positiva o estable
        (evita que estudiantes con alto desempeño constante queden atrapados, sin subir en el primer intento).
        """
        if puntaje >= 85 and tendencia in ("mejorando", "estable"):
            return "subir"
        if puntaje < 60:
            return "bajar"
        return "mantener"

    @staticmethod
    def calcular_promedio_desempeno(db: Session, student_id: str, materia: Optional[str] = None) -> float:
        """Calcula promedio histórico de puntajes."""
        intentos = (
            db.query(AttemptHistory)
            .filter(AttemptHistory.student_id == student_id)
            .filter(True if materia is None else AttemptHistory.materia == materia)
            .all()
        )
        if not intentos:
            return 0.0
        promedio = sum(i.puntaje for i in intentos) / len(intentos)
        return round(promedio, 2)

    @staticmethod
    def calcular_promedio_desempen(db: Session, student_id: str, materia: Optional[str] = None) -> float:
        """Alias mantenido por compatibilidad hacia atrás."""
        return StudentAnalytics.calcular_promedio_desempeno(db, student_id, materia)

    @staticmethod
    def generar_feedback_basico(
        puntaje: float,
        tendencia: str,
        errores_frecuentes: Optional[List[str]],
        nivel: str,
        materia: Optional[str] = None,
        tema: Optional[str] = None,
        tiempo_respuesta: Optional[float] = None,
        promedio_historico: Optional[float] = None,
        errores_superados: Optional[List[str]] = None,
        perfil_velocidad: Optional[Dict] = None,
        nuevo_record: bool = False,
    ) -> Dict[str, str]:
        """
        Genera feedback pedagógico determinista, específico y accionable (sin IA).
        """
        etiqueta_tema = _deduplicar_etiqueta(tema or materia or "")
        en_tema = f" en {etiqueta_tema}" if etiqueta_tema else ""
        partes_msg: List[str] = []

        if puntaje >= 90:
            partes_msg.append(f"¡Excelente desempeño{en_tema} ({puntaje:g}/100)! Estás dominando el tema.")
        elif puntaje >= 80:
            partes_msg.append(f"Muy buen trabajo{en_tema} ({puntaje:g}/100). Vas por muy buen camino.")
        elif puntaje >= 70:
            partes_msg.append(f"Buen avance{en_tema} ({puntaje:g}/100), pero todavía hay detalles clave por pulir.")
        elif puntaje >= 60:
            partes_msg.append(f"Resultado intermedio{en_tema} ({puntaje:g}/100): necesitas reforzar algunos conceptos.")
        else:
            partes_msg.append(f"Este intento{en_tema} ({puntaje:g}/100) muestra que requieres más práctica. ¡No te desanimes!")

        if nuevo_record:
            partes_msg.append("¡Nuevo récord personal!")
        elif promedio_historico is not None:
            delta = round(puntaje - promedio_historico, 1)
            if delta >= 5:
                partes_msg.append(f"Quedaste +{delta:g} pts sobre tu promedio anterior ({promedio_historico:g}).")
            elif delta <= -5:
                partes_msg.append(f"Quedaste {abs(delta):g} pts por debajo de tu promedio ({promedio_historico:g}).")

        if tendencia == "mejorando":
            partes_msg.append("¡Tu tendencia va claramente en ascenso!")
        elif tendencia == "bajando":
            partes_msg.append("En los últimos intentos hubo una baja; conviene repasar con calma antes del siguiente.")

        if errores_superados:
            superado = errores_superados[0]
            partes_msg.append(f"¡Gran progreso! Superaste el error recurrente en '{superado}'.")

        # Consejos específicos de velocidad × precisión y pasos siguientes
        partes_rec: List[str] = []
        if tiempo_respuesta is not None and 0 < tiempo_respuesta <= 40 and puntaje < 65:
            partes_rec.append(
                f"Respondiste muy rápido ({tiempo_respuesta:g}s); tómate unos segundos extra para leer bien la consigna y revisar antes de enviar."
            )
        elif tiempo_respuesta is not None and tiempo_respuesta > 120 and puntaje < 65:
            partes_rec.append(
                "Te tomó bastante tiempo resolverlo; divide el problema en pasos cortos y revisa un ejemplo base antes de reintentar."
            )
        elif perfil_velocidad and perfil_velocidad.get("perfil") in ("impulsivo", "bloqueado") and puntaje < 70:
            partes_rec.append(perfil_velocidad["recomendacion"])

        if errores_frecuentes:
            foco = ", ".join(errores_frecuentes[:2])
            partes_rec.append(
                f"Enfócate ahora en: {foco}. Pídele al tutor un ejemplo y un ejercicio rápido sobre '{errores_frecuentes[0]}'."
            )
        elif nivel == "subir":
            partes_rec.append(
                f"Estás listo para subir de nivel: intenta un reto más exigente{en_tema}."
            )
        elif puntaje < 70:
            partes_rec.append(
                f"Repasa los fundamentos{en_tema} con un ejemplo guiado y repite una práctica corta."
            )
        else:
            partes_rec.append(
                f"Sigue practicando ejercicios similares{en_tema} para consolidar tu dominio por encima de 85."
            )

        return {
            "mensaje": " ".join(partes_msg),
            "recomendacion": " ".join(partes_rec),
            "nivel": nivel,
        }

    # ============ INTELIGENCIA DOCENTE / CURSO / PARTIDA ============

    @staticmethod
    def evaluar_riesgo_estudiante(
        resumen_est: Dict,
        intentos_est: Sequence[AttemptHistory],
        errores_detallados: Dict,
        perfil_velocidad: Dict,
        umbral_promedio: float = 60.0,
    ) -> Optional[Dict]:
        """
        Evalúa el riesgo pedagógico de un estudiante con puntaje compuesto (0-100),
        severidad priorizada y acción sugerida. Los estudiantes sin intentos NO se
        clasifican como reprobados por bajo promedio, sino como `sin_actividad`.
        """
        total_intentos = int(resumen_est.get("intentos", len(intentos_est or [])))
        if total_intentos == 0 or not intentos_est:
            return {
                "tipo": "sin_actividad",
                "en_riesgo_academico": False,
                "puntaje_riesgo": 10,
                "severidad": "baja",
                "motivos": ["Aún no registra intentos evaluados"],
                "razones": ["Aún no registra intentos evaluados"],
                "accion_sugerida": "Invitar al estudiante a completar su primera actividad o partida.",
            }

        puntaje_riesgo = 0
        motivos: List[str] = []

        promedio = float(resumen_est.get("promedio", 0.0))
        tendencia = resumen_est.get("tendencia", "inicial")
        cronicos = (errores_detallados or {}).get("cronicos") or []
        perfil_cod = (perfil_velocidad or {}).get("perfil")

        if promedio < umbral_promedio:
            puntaje_riesgo += 35
            motivos.append(f"Promedio ({promedio:g}) por debajo del umbral ({umbral_promedio:g})")
            if promedio < 45:
                puntaje_riesgo += 20
                motivos.append("Promedio crítico (< 45): requiere apoyo inmediato")

        if tendencia == "bajando":
            puntaje_riesgo += 25
            motivos.append("Tendencia a la baja en los últimos intentos")

        ordenados = _orden_cronologico(intentos_est)
        caida_brusca = False
        if len(ordenados) >= 2:
            previos = [float(i.puntaje) for i in ordenados[:-1]]
            prom_previo = sum(previos) / len(previos)
            ultimo = float(ordenados[-1].puntaje)
            if (prom_previo - ultimo) >= 20:
                caida_brusca = True
                puntaje_riesgo += 15
                motivos.append(
                    f"Caída brusca en el último intento ({ultimo:g} vs promedio previo {prom_previo:.1f})"
                )

        if len(cronicos) >= 2:
            puntaje_riesgo += 15
            motivos.append(f"Errores crónicos recurrentes: {', '.join(cronicos[:2])}")
        elif len(cronicos) == 1:
            puntaje_riesgo += 8
            motivos.append(f"Error recurrente sin resolver: {cronicos[0]}")

        inactivo_dias = 0
        ultima_dt = _parsear_fecha_iso(resumen_est.get("ultima_interaccion"))
        if ultima_dt is None and ordenados:
            ultima_dt = ordenados[-1].fecha
        if ultima_dt is not None:
            inactivo_dias = (datetime.utcnow() - ultima_dt).days
            if inactivo_dias > 7:
                puntaje_riesgo += 15
                motivos.append(f"Inactivo desde hace {inactivo_dias} días")

        if perfil_cod == "impulsivo":
            puntaje_riesgo += 10
            motivos.append("Responde muy rápido con baja precisión (posible lectura apresurada)")
        elif perfil_cod == "bloqueado":
            puntaje_riesgo += 10
            motivos.append("Tiempo de respuesta alto con bajo puntaje (posible dificultad conceptual)")

        puntaje_riesgo = min(100, puntaje_riesgo)
        if puntaje_riesgo >= 55:
            severidad = "alta"
        elif puntaje_riesgo >= 30:
            severidad = "media"
        elif puntaje_riesgo >= 15:
            severidad = "baja"
        else:
            return None

        # Acción sugerida adaptada al factor dominante
        if promedio < 45:
            accion = "Programar acompañamiento individual urgente y reforzar conceptos base antes de la próxima evaluación."
        elif perfil_cod == "bloqueado":
            accion = "Brindar una guía paso a paso con ejemplos resueltos para destrabar las dudas conceptuales."
        elif perfil_cod == "impulsivo":
            accion = "Trabajar lectura comprensiva de consignas y pausas de verificación antes de contestar."
        elif len(cronicos) >= 1 and (promedio < umbral_promedio or len(cronicos) >= 2):
            accion = f"Asignar práctica guiada enfocada en sus errores recurrentes: {', '.join(cronicos[:2])}."
        elif tendencia == "bajando" or caida_brusca:
            accion = "Revisar el tema que originó la caída reciente y asignar una actividad breve de nivelación."
        elif inactivo_dias > 7:
            accion = "Contactar al estudiante para retomar la práctica y reactivar su hábito de estudio."
        else:
            accion = "Asignar ejercicios de refuerzo en sus temas más débiles y monitorear el siguiente intento."

        return {
            "tipo": "riesgo_academico",
            "en_riesgo_academico": True,
            "puntaje_riesgo": puntaje_riesgo,
            "severidad": severidad,
            "motivos": motivos,
            "razones": list(motivos),
            "accion_sugerida": accion,
        }

    @staticmethod
    def analizar_curso(
        estudiantes_resumen: List[Dict],
        intentos_por_estudiante: Dict[str, List[AttemptHistory]],
        umbral_promedio: float = 60.0,
    ) -> Dict:
        """
        Analítica pedagógica agregada del curso: promedio real sobre estudiantes evaluados,
        mapa de dominio por tema, grupos de refuerzo, participación, destacados y acciones docentes.
        """
        evaluados = [r for r in estudiantes_resumen if int(r.get("intentos", 0)) > 0]
        sin_intentos = [r for r in estudiantes_resumen if int(r.get("intentos", 0)) == 0]

        promedio_curso = (
            round(sum(float(r["promedio"]) for r in evaluados) / len(evaluados), 2)
            if evaluados
            else 0.0
        )

        # Mapa de dominio por tema del curso + agrupación de estudiantes con dificultad por tema/error
        temas_curso: Dict[tuple[str, str], Dict[str, Any]] = {}
        errores_curso: Dict[str, Dict[str, Any]] = {}
        ahora = datetime.utcnow()
        activos_7d = 0
        inactivos_7d = 0
        impulsivos = 0
        bloqueados = 0

        for est in evaluados:
            sid = est["student_id"]
            intentos = intentos_por_estudiante.get(sid) or []
            ultimo_dt = _parsear_fecha_iso(est.get("ultima_interaccion"))
            if ultimo_dt is None and intentos:
                ultimo_dt = max((i.fecha for i in intentos if i.fecha), default=None)
            if ultimo_dt is not None and (ahora - ultimo_dt).days <= 7:
                activos_7d += 1
            else:
                inactivos_7d += 1

            perfil_vel = est.get("perfil_velocidad") or StudentAnalytics.analizar_perfil_velocidad(intentos)
            if isinstance(perfil_vel, dict):
                if perfil_vel.get("perfil") == "impulsivo":
                    impulsivos += 1
                elif perfil_vel.get("perfil") == "bloqueado":
                    bloqueados += 1

            # Dominio por tema de este estudiante para armar grupos de refuerzo precisos
            dominio_est = StudentAnalytics.analizar_dominio_temas(intentos)
            for t in dominio_est:
                clave = (_normalizar_clave(t["materia"]), _normalizar_clave(t["tema"]))
                if clave not in temas_curso:
                    temas_curso[clave] = {
                        "materia": t["materia"],
                        "tema": t["tema"],
                        "puntajes": [],
                        "estudiantes_ids": set(),
                        "estudiantes_debiles": [],
                    }
                else:
                    temas_curso[clave]["materia"] = _elegir_mejor_etiqueta(
                        temas_curso[clave]["materia"], t["materia"]
                    )
                    temas_curso[clave]["tema"] = _elegir_mejor_etiqueta(
                        temas_curso[clave]["tema"], t["tema"]
                    )
                temas_curso[clave]["estudiantes_ids"].add(sid)
                if t["promedio"] < umbral_promedio:
                    temas_curso[clave]["estudiantes_debiles"].append(
                        {
                            "student_id": sid,
                            "nombre": est.get("nombre") or est.get("usuario") or sid,
                            "usuario": est.get("usuario"),
                            "promedio": t["promedio"],
                        }
                    )

            for intento in intentos:
                materia_lbl = _deduplicar_etiqueta(intento.materia or intento.tema or "General") or "General"
                tema_lbl = _deduplicar_etiqueta(intento.tema or intento.materia or "General") or "General"
                clave = (_normalizar_clave(materia_lbl), _normalizar_clave(tema_lbl))
                if clave in temas_curso:
                    temas_curso[clave]["puntajes"].append(float(intento.puntaje))

            # Errores normalizados del estudiante (contamos una vez por estudiante)
            err_est = StudentAnalytics.analizar_errores_detallado(intentos)
            for err_lbl in err_est["recuento"].keys():
                clave_err = _normalizar_clave(err_lbl)
                if not clave_err:
                    continue
                if clave_err not in errores_curso:
                    errores_curso[clave_err] = {
                        "tema": err_lbl,
                        "estudiantes": [],
                    }
                else:
                    errores_curso[clave_err]["tema"] = _elegir_mejor_etiqueta(
                        errores_curso[clave_err]["tema"], err_lbl
                    )
                errores_curso[clave_err]["estudiantes"].append(
                    {
                        "student_id": sid,
                        "nombre": est.get("nombre") or est.get("usuario") or sid,
                        "usuario": est.get("usuario"),
                        "promedio": round(float(est.get("promedio", 0.0)), 1),
                    }
                )

        dominio_temas_lista: List[Dict] = []
        grupos_candidatos: List[Dict] = []

        for info in temas_curso.values():
            puntajes = info["puntajes"]
            if not puntajes:
                continue
            prom = round(sum(puntajes) / len(puntajes), 1)
            dominio_temas_lista.append(
                {
                    "materia": info["materia"],
                    "tema": info["tema"],
                    "intentos": len(puntajes),
                    "estudiantes": len(info["estudiantes_ids"]),
                    "promedio": prom,
                    "estado": _estado_dominio(prom),
                }
            )
            if info["estudiantes_debiles"]:
                debiles = sorted(info["estudiantes_debiles"], key=lambda e: e["promedio"])
                grupos_candidatos.append(
                    {
                        "tema": info["tema"],
                        "tipo": "tema",
                        "promedio": prom,
                        "cantidad_estudiantes": len(debiles),
                        "estudiantes": debiles,
                    }
                )

        dominio_temas_lista.sort(key=lambda t: (t["promedio"], -t["intentos"], t["tema"].casefold()))

        claves_temas_grupo = {_normalizar_clave(g["tema"]) for g in grupos_candidatos}
        for clave_err, info_err in errores_curso.items():
            if len(info_err["estudiantes"]) >= 2 and clave_err not in claves_temas_grupo:
                ests = sorted(info_err["estudiantes"], key=lambda e: e["promedio"])
                prom_grupo = round(sum(e["promedio"] for e in ests) / len(ests), 1)
                grupos_candidatos.append(
                    {
                        "tema": info_err["tema"],
                        "tipo": "error",
                        "promedio": prom_grupo,
                        "cantidad_estudiantes": len(ests),
                        "estudiantes": ests,
                    }
                )

        grupos_candidatos.sort(
            key=lambda g: (-g["cantidad_estudiantes"], g["promedio"], g["tema"].casefold())
        )
        grupos_refuerzo = grupos_candidatos[:5]

        # Destacados: top 3 estudiantes evaluados con mejor promedio / mejora
        destacados_ordenados = sorted(
            evaluados,
            key=lambda r: (
                -float(r.get("promedio", 0.0)),
                0 if r.get("tendencia") == "mejorando" else 1,
                -int(r.get("intentos", 0)),
            ),
        )
        destacados = [
            {
                "student_id": r["student_id"],
                "nombre": r.get("nombre") or r.get("usuario") or r["student_id"],
                "promedio": r["promedio"],
                "tendencia": r.get("tendencia", "inicial"),
                "nivel_actual": r.get("nivel_actual", "principiante"),
                "racha_dias": r.get("racha_dias", 0),
            }
            for r in destacados_ordenados[:3]
        ]

        # Recomendaciones docentes accionables (3-4)
        recomendaciones: List[str] = []
        temas_debiles = [t for t in dominio_temas_lista if t["estado"] == "reforzar"]
        if temas_debiles:
            peor = temas_debiles[0]
            grupo_peor = next(
                (
                    g for g in grupos_refuerzo
                    if g["tipo"] == "tema" and _normalizar_clave(g["tema"]) == _normalizar_clave(peor["tema"])
                ),
                None,
            )
            n_est = grupo_peor["cantidad_estudiantes"] if grupo_peor else peor["estudiantes"]
            recomendaciones.append(
                f"Reforzar en clase '{peor['tema']}' (promedio {peor['promedio']:g}%, {n_est} estudiante(s) con dificultad)."
            )

        grupos_error = [g for g in grupos_refuerzo if g["tipo"] == "error"]
        if grupos_error:
            top_err = grupos_error[0]
            recomendaciones.append(
                f"Abordar el error compartido '{top_err['tema']}', presente en {top_err['cantidad_estudiantes']} estudiantes."
            )

        if sin_intentos:
            recomendaciones.append(
                f"Hay {len(sin_intentos)} estudiante(s) que aún no registran intentos: invítalos a completar su primera actividad."
            )

        if impulsivos > 0:
            recomendaciones.append(
                f"{impulsivos} estudiante(s) muestran respuestas muy rápidas con baja precisión: reforzar lectura comprensiva y verificación."
            )
        elif bloqueados > 0:
            recomendaciones.append(
                f"{bloqueados} estudiante(s) muestran tiempos altos con bajo puntaje: trabajar ejemplos guiados paso a paso."
            )

        if not recomendaciones:
            if evaluados and promedio_curso >= 80:
                recomendaciones.append(
                    f"El curso mantiene un rendimiento sólido ({promedio_curso:g}%): puedes introducir retos de mayor nivel."
                )
            elif evaluados:
                recomendaciones.append(
                    "Consolidar los temas en proceso mediante una práctica breve o partida en vivo de repaso."
                )
            else:
                recomendaciones.append(
                    "Aún no hay intentos registrados en el curso; lanza una partida diagnóstica o carga los primeros resultados."
                )

        return {
            "promedio_curso": promedio_curso,
            "estudiantes_evaluados": len(evaluados),
            "estudiantes_sin_intentos": len(sin_intentos),
            "dominio_temas": dominio_temas_lista,
            "grupos_refuerzo": grupos_refuerzo,
            "participacion": {
                "evaluados": len(evaluados),
                "sin_intentos": len(sin_intentos),
                "activos_7d": activos_7d,
                "inactivos_7d": inactivos_7d,
            },
            "destacados": destacados,
            "recomendaciones_docente": recomendaciones[:4],
        }

    @staticmethod
    def analizar_partida_pedagogica(
        preguntas: Sequence[Dict],
        respuestas: Sequence[Any],
        participaciones: Sequence[Any],
    ) -> Dict:
        """
        Debrief pedagógico post-partida: tiempo promedio por pregunta, respuestas en blanco,
        distractor dominante (posible concepción errónea compartida), resumen por tema
        y recomendaciones concretas para el cierre de clase.
        """
        total_participantes = len(participaciones)
        lanzadas = max((int(_get_attr_or_key(p, "total_preguntas", 0) or 0) for p in participaciones), default=0)

        respuestas_por_pregunta: Dict[int, List[Any]] = {i: [] for i in range(len(preguntas))}
        for r in respuestas:
            idx = _get_attr_or_key(r, "pregunta_index")
            if isinstance(idx, int) and 0 <= idx < len(preguntas):
                respuestas_por_pregunta[idx].append(r)

        detalle_preguntas: List[Dict] = []
        temas_agg: Dict[str, Dict[str, Any]] = {}
        preguntas_criticas: List[Dict] = []
        distractores_detectados: List[Dict] = []
        preguntas_tiempo_justo: List[int] = []

        for i, q in enumerate(preguntas):
            opciones = q.get("opciones") or []
            correcta_idx = q.get("correcta_index")
            tema = _limpiar_etiqueta(q.get("tema") or "General") or "General"
            q_resps = respuestas_por_pregunta[i]

            tiempos_ms = [
                int(_get_attr_or_key(r, "tiempo_respuesta_ms"))
                for r in q_resps
                if _get_attr_or_key(r, "tiempo_respuesta_ms") is not None
                and int(_get_attr_or_key(r, "tiempo_respuesta_ms")) >= 0
            ]
            tiempo_promedio_s = (
                round((sum(tiempos_ms) / len(tiempos_ms)) / 1000.0, 2)
                if tiempos_ms
                else None
            )

            respondieron = 0
            correctas = 0
            incorrectas_por_opcion: Dict[int, int] = {}
            for r in q_resps:
                opt = _get_attr_or_key(r, "opcion_index")
                if opt is not None and 0 <= opt < len(opciones):
                    respondieron += 1
                    if _get_attr_or_key(r, "correcta", False):
                        correctas += 1
                    elif opt != correcta_idx:
                        incorrectas_por_opcion[opt] = incorrectas_por_opcion.get(opt, 0) + 1

            sin_responder = (
                max(0, total_participantes - respondieron)
                if total_participantes > 0 and i < lanzadas
                else 0
            )
            pct_aciertos = (
                round(100.0 * correctas / total_participantes, 1)
                if total_participantes > 0 and i < lanzadas
                else None
            )

            distractor_dominante = None
            total_incorrectas = sum(incorrectas_por_opcion.values())
            if total_incorrectas >= 2 and respondieron > 0:
                opt_top, votos_top = max(
                    incorrectas_por_opcion.items(), key=lambda kv: (kv[1], -kv[0])
                )
                pct_distractor = round(100.0 * votos_top / respondieron, 1)
                if votos_top >= 2 and pct_distractor >= 30.0:
                    distractor_dominante = {
                        "opcion_index": opt_top,
                        "texto": opciones[opt_top],
                        "votos": votos_top,
                        "porcentaje": pct_distractor,
                    }
                    distractores_detectados.append(
                        {
                            "index": i,
                            "tema": tema,
                            "enunciado": q.get("enunciado", ""),
                            **distractor_dominante,
                        }
                    )

            detalle_preguntas.append(
                {
                    "index": i,
                    "tema": tema,
                    "tiempo_promedio_s": tiempo_promedio_s,
                    "sin_responder": sin_responder,
                    "distractor_dominante": distractor_dominante,
                }
            )

            if pct_aciertos is not None:
                clave_tema = _normalizar_clave(tema)
                if clave_tema not in temas_agg:
                    temas_agg[clave_tema] = {
                        "tema": tema,
                        "pcts": [],
                        "tiempos": [],
                    }
                else:
                    temas_agg[clave_tema]["tema"] = _elegir_mejor_etiqueta(
                        temas_agg[clave_tema]["tema"], tema
                    )
                temas_agg[clave_tema]["pcts"].append(pct_aciertos)
                if tiempo_promedio_s is not None:
                    temas_agg[clave_tema]["tiempos"].append(tiempo_promedio_s)

                if pct_aciertos < 60.0:
                    preguntas_criticas.append(
                        {
                            "index": i,
                            "enunciado": q.get("enunciado", ""),
                            "tema": tema,
                            "pct_aciertos": pct_aciertos,
                            "distractor_dominante": distractor_dominante,
                        }
                    )

            if total_participantes >= 2 and i < lanzadas and (sin_responder / total_participantes) >= 0.3:
                preguntas_tiempo_justo.append(i + 1)

        resumen_temas: List[Dict] = []
        for info in temas_agg.values():
            prom_pct = round(sum(info["pcts"]) / len(info["pcts"]), 1)
            prom_t = (
                round(sum(info["tiempos"]) / len(info["tiempos"]), 2)
                if info["tiempos"]
                else None
            )
            resumen_temas.append(
                {
                    "tema": info["tema"],
                    "preguntas": len(info["pcts"]),
                    "pct_aciertos_promedio": prom_pct,
                    "tiempo_promedio_s": prom_t,
                    "estado": _estado_dominio(prom_pct),
                }
            )
        resumen_temas.sort(key=lambda t: (t["pct_aciertos_promedio"], -t["preguntas"], t["tema"].casefold()))

        recomendaciones_clase: List[str] = []
        if distractores_detectados:
            top_d = sorted(distractores_detectados, key=lambda d: (-d["porcentaje"], -d["votos"]))[0]
            recomendaciones_clase.append(
                f"Aclarar la pregunta {top_d['index'] + 1} ({top_d['tema']}): el {top_d['porcentaje']:g}% "
                f"eligió el distractor '{top_d['texto']}', señal de una confusión conceptual compartida."
            )

        if preguntas_criticas:
            peor_p = min(preguntas_criticas, key=lambda p: p["pct_aciertos"])
            recomendaciones_clase.append(
                f"Retomar en clase el tema '{peor_p['tema']}' (pregunta {peor_p['index'] + 1} con solo "
                f"{peor_p['pct_aciertos']:g}% de aciertos)."
            )

        if preguntas_tiempo_justo:
            nums = ", ".join(str(n) for n in preguntas_tiempo_justo[:3])
            recomendaciones_clase.append(
                f"Hubo alta proporción sin responder en la(s) pregunta(s) {nums}: considera aumentar el tiempo por pregunta o simplificar el enunciado."
            )

        if not recomendaciones_clase:
            if resumen_temas and resumen_temas[0]["pct_aciertos_promedio"] >= 80:
                recomendaciones_clase.append(
                    "Excelente desempeño grupal en todos los temas evaluados; la clase está lista para un nivel más desafiante."
                )
            elif resumen_temas:
                recomendaciones_clase.append(
                    f"Hacer un repaso breve de cierre sobre '{resumen_temas[0]['tema']}' ({resumen_temas[0]['pct_aciertos_promedio']:g}% de aciertos)."
                )
            else:
                recomendaciones_clase.append(
                    "No hubo suficientes respuestas registradas para emitir recomendaciones de cierre."
                )

        return {
            "por_pregunta": detalle_preguntas,
            "resumen_temas": resumen_temas,
            "preguntas_criticas": preguntas_criticas,
            "recomendaciones_clase": recomendaciones_clase[:3],
        }
