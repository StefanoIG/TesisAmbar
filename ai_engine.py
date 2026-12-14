"""
 Motor de feedback con IA (opcional) para el agente educativo.
Si no hay API key o falla el proveedor, retorna None y se usa feedback por reglas.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Dict, List, Optional

from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)


class AIFeedbackEngine:
    def __init__(self, db: Optional[Session] = None) -> None:
        self.ai_enabled = self._config_value(db, "ai_enabled", "AI_ENABLED", "false").lower() == "true"
        self.provider = self._config_value(db, "ai_provider", "AI_PROVIDER", "openai").lower()
        self.model = self._config_value(db, "ai_model", "AI_MODEL", "") or (
            "llama3.2" if self.provider == "local_ollama" else "gpt-4o-mini"
        )
        # Proveedor generico (Groq, Together, OpenRouter, vLLM local, etc.): misma API que OpenAI, otra base_url.
        self.base_url = self._config_value(db, "ai_base_url", "AI_BASE_URL", "") or None
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self.openai_api_key = self._config_value(db, "openai_api_key", "OPENAI_API_KEY", "")
        self.anthropic_api_key = self._config_value(db, "anthropic_api_key", "ANTHROPIC_API_KEY", "")
        self.gemini_api_key = self._config_value(db, "gemini_api_key", "GEMINI_API_KEY", "") or os.getenv(
            "GOOGLE_API_KEY", ""
        )
        # Key propia de "openai_compatible". NO cae a openai_api_key: ese fallback reenviaria
        # silenciosamente la key de OpenAI a un base_url de terceros (Groq, OpenRouter, etc.).
        self.ai_api_key = self._config_value(db, "ai_api_key", "AI_API_KEY", "")

    def _config_value(self, db: Optional[Session], clave: str, env_var: str, default: str = "") -> str:
        """Lee primero AppConfig (BD); si no hay fila, cae a la env var (comportamiento actual)."""
        if db is not None:
            from models import AppConfig

            row = db.query(AppConfig).filter(AppConfig.clave == clave).first()
            if row is not None and row.valor is not None:
                return row.valor
        return os.getenv(env_var, default)

    def _log_failure(self, stage: str, exc: Optional[Exception] = None) -> None:
        # Do not log exception messages: URLs may contain keys or student data.
        status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        logger.warning(
            "AI provider failure provider=%s stage=%s error=%s status=%s",
            self.provider, stage, type(exc).__name__ if exc else "InvalidResponse",
            status if isinstance(status, int) else "unknown",
        )

    def _build_prompt(
        self,
        puntaje: float,
        tendencia: str,
        nivel: str,
        errores_frecuentes: Optional[List[str]],
        tema: Optional[str],
        mensaje_base: str,
        recomendacion_base: str,
    ) -> str:
        errores_txt = ", ".join(errores_frecuentes) if errores_frecuentes else "sin errores frecuentes detectados"
        tema_txt = tema or "tema general"

        return (
            "Eres un tutor academico para estudiantes de secundaria en plataforma gamificada. "
            "Genera feedback breve, motivador y accionable en espanol. "
            "No inventes datos. Mantente en tono educativo y claro.\n\n"
            f"Datos del intento:\n"
            f"- Puntaje: {puntaje}/100\n"
            f"- Tendencia: {tendencia}\n"
            f"- Nivel recomendado: {nivel}\n"
            f"- Tema: {tema_txt}\n"
            f"- Errores frecuentes: {errores_txt}\n"
            f"- Mensaje base por reglas: {mensaje_base}\n"
            f"- Recomendacion base por reglas: {recomendacion_base}\n\n"
            "Responde SOLO en formato JSON valido con estas llaves exactas:\n"
            '{"mensaje":"...","recomendacion":"..."}'
        )

    def _build_chat_prompt(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
    ) -> str:
        historial_txt = ""
        if historial:
            lineas = []
            for item in historial[-6:]:
                rol = item.get("rol", "user")
                mensaje = item.get("mensaje", "")
                lineas.append(f"- {rol}: {mensaje}")
            historial_txt = "\n".join(lineas)

        contexto_txt = contexto_estudiante or "sin contexto adicional"

        return (
            "Eres un tutor academico para estudiantes de secundaria en una plataforma gamificada. "
            "Responde en espanol, de forma clara, breve y amable. Usa el historial solo si aporta contexto. "
            "No inventes datos. Si faltan datos, pide una aclaracion concreta.\n\n"
            f"Contexto del estudiante: {contexto_txt}\n\n"
            f"Historial reciente:\n{historial_txt or 'sin historial'}\n\n"
            f"Mensaje actual del estudiante: {mensaje_usuario}\n\n"
            "Responde SOLO en formato JSON valido con esta llave exacta:\n"
            '{"respuesta":"..."}'
        )

    def _extract_keywords(self, mensaje_usuario: str) -> List[str]:
        texto = (mensaje_usuario or "").lower()
        palabras = []
        for patron, keyword in [
            (r"\bjoin\b", "JOIN"),
            (r"\bsql\b", "SQL"),
            (r"\bbase de datos\b|\bbd\b|\bdatabase\b", "Base de Datos"),
            (r"\bpython\b", "Python"),
            (r"\bsintaxis\b", "Sintaxis"),
            (r"\bnormaliz", "Normalización"),
            (r"\bindex", "Indexación"),
            (r"\blogic|\blógica\b", "Lógica"),
            (r"\becuaci[oó]n|\balgebra|\bálgebra", "Ecuaciones"),
            (r"\blectura|\bcomprensi[oó]n lectora", "Comprensión lectora"),
            (r"\bortograf[ií]a|\bacento|\btilde", "Ortografía"),
            (r"\bc[eé]lula|\bbiolog[ií]a|\bciencias naturales", "Ciencias Naturales"),
            (r"\bhistoria|\bestudios sociales|\bgeograf[ií]a", "Estudios Sociales"),
            (r"\berror|\berrores\b", "Errores"),
            (r"\brepas|\bestudi|\bpractic", "Repaso"),
            (r"\bejemplo|\bejemplos\b", "Ejemplo"),
            (r"\bdificil|\bno entiendo|\bno comprendo", "Duda"),
        ]:
            if re.search(patron, texto):
                palabras.append(keyword)
        return palabras

    def _rule_based_chat_response(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
    ) -> Dict[str, str]:
        texto = (mensaje_usuario or "").strip()
        texto_lower = texto.lower()
        historial_size = len(historial or [])
        keywords = self._extract_keywords(texto)

        if not texto:
            return {
                "respuesta": "Escribe una duda corta, por ejemplo: 'No entiendo JOIN' o 'Dame un ejemplo de Python'.",
                "fuente": "reglas",
            }

        if "join" in texto_lower:
            return {
                "respuesta": "JOIN sirve para unir tablas. Si quieres, te explico INNER JOIN, LEFT JOIN o te doy un ejemplo con dos tablas.",
                "fuente": "reglas",
            }

        if "sql" in texto_lower:
            return {
                "respuesta": "SQL se usa para consultar bases de datos. Puedo ayudarte con SELECT, WHERE, JOIN o ejercicios paso a paso.",
                "fuente": "reglas",
            }

        if "python" in texto_lower:
            return {
                "respuesta": "En Python puedo ayudarte con variables, bucles, funciones o listas. Si quieres, te doy un ejemplo simple.",
                "fuente": "reglas",
            }

        if "ecuacion" in texto_lower or "ecuación" in texto_lower or "algebra" in texto_lower or "álgebra" in texto_lower:
            return {
                "respuesta": "Para resolver una ecuación lineal despeja la incógnita paso a paso. Si me compartes el ejercicio, te guío para resolverlo.",
                "fuente": "reglas",
            }

        if "lectura" in texto_lower or "comprensión" in texto_lower or "comprension" in texto_lower:
            return {
                "respuesta": "Para mejorar la comprensión lectora, identifica primero la idea principal de cada párrafo. ¿Quieres que practiquemos con un texto corto?",
                "fuente": "reglas",
            }

        if "ortografía" in texto_lower or "ortografia" in texto_lower or "tilde" in texto_lower:
            return {
                "respuesta": "Las tildes en español siguen reglas según si la palabra es aguda, grave o esdrújula. Dime una palabra y te explico si lleva tilde.",
                "fuente": "reglas",
            }

        if "célula" in texto_lower or "celula" in texto_lower or "biología" in texto_lower or "biologia" in texto_lower:
            return {
                "respuesta": "En Ciencias Naturales puedo ayudarte con la estructura de la célula, sistemas del cuerpo humano o ecosistemas. ¿Qué tema específico repasamos?",
                "fuente": "reglas",
            }

        if "historia" in texto_lower or "geografía" in texto_lower or "geografia" in texto_lower:
            return {
                "respuesta": "En Estudios Sociales puedo ayudarte a repasar fechas clave, procesos históricos o conceptos de geografía. Dime el tema puntual.",
                "fuente": "reglas",
            }

        if "normaliz" in texto_lower:
            return {
                "respuesta": "La normalización organiza una base de datos para evitar repeticiones. Puedo explicártela en 1FN, 2FN y 3FN con un ejemplo.",
                "fuente": "reglas",
            }

        if "sintaxis" in texto_lower or "error" in texto_lower:
            return {
                "respuesta": "Si tu problema es de sintaxis, envíame el fragmento o dime el tema y te ayudo a corregirlo paso a paso.",
                "fuente": "reglas",
            }

        if "repasar" in texto_lower or "estudi" in texto_lower:
            return {
                "respuesta": f"Podemos repasar el tema que quieras. Con tu historial actual ({historial_size} mensajes), te sugiero empezar por el contenido que te cuesta más.",
                "fuente": "reglas",
            }

        if any(word in texto_lower for word in ["qué debo", "que debo", "qué practico", "que practico"]):
            contexto = contexto_estudiante or "tu progreso"
            return {
                "respuesta": f"Según {contexto}, te recomiendo practicar un tema concreto y luego hacer un ejercicio corto. Si me dices la materia, te propongo una actividad.",
                "fuente": "reglas",
            }

        if historial_size > 1:
            # Rotación de respuestas: evita repetir la misma frase palabra por palabra
            # ante mensajes sin palabra clave reconocida (se nota de inmediato en una
            # conversación real y delata el motor de reglas más de lo necesario).
            sin_palabra_clave = [
                "No reconocí un tema puntual ahí. Prueba con una palabra clave: ecuaciones, comprensión lectora, célula, SQL, JOIN...",
                "No estoy seguro de qué repasar con ese mensaje. ¿Puedes ser más específico? Por ejemplo: 'explícame la célula' o 'no entiendo JOIN'.",
                "Dime una materia o un error concreto y te ayudo con eso. Por ejemplo: ortografía, historia, Python, normalización.",
                "Todavía no te entendí. Escribe el nombre de un tema (ecuaciones, SQL, célula, ortografía...) y seguimos desde ahí.",
            ]
            indice = (historial_size + len(texto)) % len(sin_palabra_clave)
            return {
                "respuesta": sin_palabra_clave[indice],
                "fuente": "reglas",
            }

        return {
            "respuesta": "Puedo ayudarte con Matemática, Lengua, Ciencias Naturales, Estudios Sociales, Programación y Bases de Datos. Escribe el tema o pulsa una pregunta rápida.",
            "fuente": "reglas",
        }

    def _parse_json_like(self, raw_text: str) -> Optional[Dict[str, str]]:
        parsed = self._parse_json_fields(raw_text, ("mensaje", "recomendacion"))
        if not parsed:
            return None

        return {
            "mensaje": parsed["mensaje"].strip(),
            "recomendacion": parsed["recomendacion"].strip(),
        }

    def _parse_json_fields(self, raw_text: str, required_keys: tuple[str, ...]) -> Optional[Dict[str, str]]:
        import json

        txt = (raw_text or "").strip()
        if not txt:
            self._log_failure("empty_response")
            return None

        start = txt.find("{")
        end = txt.rfind("}")
        if start == -1 or end == -1 or end <= start:
            self._log_failure("invalid_json")
            return None

        try:
            data = json.loads(txt[start : end + 1])
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        if not isinstance(data, dict):
            self._log_failure("invalid_object")
            return None

        parsed: Dict[str, str] = {}
        for key in required_keys:
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                self._log_failure("invalid_field")
                return None
            parsed[key] = value.strip()

        return parsed

    def _call_openai_sdk(self, prompt: str, api_key: str, base_url: Optional[str] = None) -> Optional[str]:
        """Logica comun a OpenAI y a cualquier proveedor compatible (solo cambia base_url)."""
        if not api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            from openai import OpenAI
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
            result = client.chat.completions.create(
                model=self.model,
                temperature=0.3,
                messages=[
                    {
                        "role": "system",
                        "content": "Responde siempre en JSON valido y en espanol.",
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            text = result.choices[0].message.content if result.choices else ""
            return text or ""
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_openai(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(prompt, self.openai_api_key)
        if text is None:
            return None
        return self._parse_json_like(text)

    def _generate_openai_compatible(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(prompt, self.ai_api_key, base_url=self.base_url)
        if text is None:
            return None
        return self._parse_json_like(text)

    def _generate_anthropic(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.anthropic_api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            import anthropic
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            client = anthropic.Anthropic(api_key=self.anthropic_api_key)
            result = client.messages.create(
                model=self.model,
                max_tokens=220,
                temperature=0.3,
                messages=[{"role": "user", "content": prompt}],
            )
            text = ""
            if result.content:
                for part in result.content:
                    if getattr(part, "type", "") == "text":
                        text += getattr(part, "text", "")
            return self._parse_json_like(text)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_gemini(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.gemini_api_key:
            self._log_failure("missing_api_key")
            return None

        import json
        from urllib import error, request

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.gemini_api_key}"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt}
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 256,
            },
        }

        req = request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=20) as response:
                body = response.read().decode("utf-8")
        except error.URLError as exc:
            self._log_failure("network", exc)
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            data = json.loads(body)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            self._log_failure("missing_candidates")
            return None

        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        text = ""
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict):
                    text += str(part.get("text", ""))

        return self._parse_json_like(text)

    def _generate_chat_openai(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(prompt, self.openai_api_key)
        if text is None:
            return None
        return self._parse_json_fields(text, ("respuesta",))

    def _generate_chat_openai_compatible(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(prompt, self.ai_api_key, base_url=self.base_url)
        if text is None:
            return None
        return self._parse_json_fields(text, ("respuesta",))

    def _generate_chat_anthropic(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.anthropic_api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            import anthropic
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            client = anthropic.Anthropic(api_key=self.anthropic_api_key)
            result = client.messages.create(
                model=self.model,
                max_tokens=220,
                temperature=0.3,
                messages=[{"role": "user", "content": prompt}],
            )
            text = ""
            if result.content:
                for part in result.content:
                    if getattr(part, "type", "") == "text":
                        text += getattr(part, "text", "")
            data = self._parse_json_fields(text, ("respuesta",))
            if data:
                return data
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_chat_gemini(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.gemini_api_key:
            self._log_failure("missing_api_key")
            return None

        import json
        from urllib import error, request

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.gemini_api_key}"
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 256,
            },
        }

        req = request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=20) as response:
                body = response.read().decode("utf-8")
        except error.URLError as exc:
            self._log_failure("network", exc)
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            data = json.loads(body)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            self._log_failure("missing_candidates")
            return None

        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        text = ""
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict):
                    text += str(part.get("text", ""))

        data = self._parse_json_fields(text, ("respuesta",))
        if data:
            return data
        return None

    def _generate_ollama(
        self, prompt: str, required_keys: tuple[str, ...] = ("mensaje", "recomendacion"),
    ) -> Optional[Dict[str, str]]:
        import json
        from urllib import request

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.3, "num_predict": 256},
        }
        try:
            req = request.Request(
                f"{self.ollama_base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with request.urlopen(req, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("response"), str):
                self._log_failure("invalid_ollama_response")
                return None
            return self._parse_json_fields(data["response"], required_keys)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def generar_feedback(
        self,
        puntaje: float,
        tendencia: str,
        nivel: str,
        errores_frecuentes: Optional[List[str]],
        tema: Optional[str],
        mensaje_base: str,
        recomendacion_base: str,
    ) -> Dict[str, str]:
        """
        Retorna feedback IA si esta habilitada y disponible; si no, retorna feedback base.
        """
        fallback = {
            "mensaje": mensaje_base,
            "recomendacion": recomendacion_base,
            "fuente": "reglas",
        }

        if not self.ai_enabled:
            return fallback

        prompt = self._build_prompt(
            puntaje=puntaje,
            tendencia=tendencia,
            nivel=nivel,
            errores_frecuentes=errores_frecuentes,
            tema=tema,
            mensaje_base=mensaje_base,
            recomendacion_base=recomendacion_base,
        )

        if self.provider == "openai":
            ai_data = self._generate_openai(prompt)
        elif self.provider == "openai_compatible":
            ai_data = self._generate_openai_compatible(prompt)
        elif self.provider == "anthropic":
            ai_data = self._generate_anthropic(prompt)
        elif self.provider == "gemini":
            ai_data = self._generate_gemini(prompt)
        elif self.provider == "local_ollama":
            ai_data = self._generate_ollama(prompt)
        else:
            self._log_failure("unsupported_provider")
            ai_data = None

        if not ai_data:
            return fallback

        return {
            "mensaje": ai_data["mensaje"],
            "recomendacion": ai_data["recomendacion"],
            "fuente": "ia",
        }

    def generar_respuesta_chat(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
    ) -> Dict[str, str]:
        """Genera una respuesta conversacional usando memoria reciente."""
        if not self.ai_enabled:
            return self._rule_based_chat_response(mensaje_usuario, historial, contexto_estudiante)

        prompt = self._build_chat_prompt(mensaje_usuario, historial, contexto_estudiante)

        if self.provider == "openai":
            ai_data = self._generate_chat_openai(prompt)
        elif self.provider == "openai_compatible":
            ai_data = self._generate_chat_openai_compatible(prompt)
        elif self.provider == "anthropic":
            ai_data = self._generate_chat_anthropic(prompt)
        elif self.provider == "gemini":
            ai_data = self._generate_chat_gemini(prompt)
        elif self.provider == "local_ollama":
            ai_data = self._generate_ollama(prompt, ("respuesta",))
        else:
            self._log_failure("unsupported_provider")
            ai_data = None

        if not ai_data:
            return self._rule_based_chat_response(mensaje_usuario, historial, contexto_estudiante)

        if "respuesta" in ai_data:
            return {"respuesta": ai_data["respuesta"], "fuente": "ia"}

        return self._rule_based_chat_response(mensaje_usuario, historial, contexto_estudiante)


def get_ai_engine(db: Optional[Session] = None) -> AIFeedbackEngine:
    return AIFeedbackEngine(db)
