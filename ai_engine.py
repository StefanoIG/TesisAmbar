"""
Motor pedagógico híbrido para el agente educativo.
Funciona de manera inteligente y multi-turno SIN IA (motor determinista de reglas y
base de conocimiento pedagógica), y cuando la IA está habilitada enriquece los prompts
con el diagnóstico estructurado del estudiante.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional
import unicodedata

from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)

DEFAULT_HTTP_TIMEOUT = 20.0


def _norm(texto: str) -> str:
    """Normaliza texto removiendo tildes y pasando a minúsculas para enrutamiento robusto."""
    limpio = re.sub(r"\s+", " ", str(texto or "").strip())
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFKD", limpio)
        if not unicodedata.combining(ch)
    )
    return sin_tildes.lower()


TEMAS_PEDAGOGICOS: List[Dict[str, Any]] = [
    {
        "id": "sql_join",
        "nombre": "SQL JOIN",
        "keywords": [r"\binner\s+join\b", r"\bleft\s+join\b", r"\bright\s+join\b", r"\bfull\s+join\b", r"\bjoins?\b"],
        "explicacion": (
            "JOIN combina filas de dos o más tablas usando una columna relacionada (por ejemplo, una llave primaria y una foránea). "
            "INNER JOIN devuelve solo las coincidencias en ambas tablas, mientras que LEFT JOIN conserva todas las filas de la tabla izquierda aunque no tengan pareja en la derecha (rellenando con NULL)."
        ),
        "analogia": (
            "Imagina dos listas: 'Estudiantes' y 'Entregas'. INNER JOIN te muestra solo a quienes sí entregaron la tarea; "
            "LEFT JOIN te muestra a TODOS los estudiantes, y a quienes no entregaron les deja el espacio de la entrega en blanco (NULL)."
        ),
        "ejemplo": (
            "Ejemplo de LEFT JOIN entre `estudiantes` y `matriculas`:\n"
            "SELECT e.nombre, m.curso_id\n"
            "FROM estudiantes e\n"
            "LEFT JOIN matriculas m ON e.id = m.estudiante_id;\n"
            "Así ves a todos los estudiantes; si alguno no está matriculado, `curso_id` sale como NULL."
        ),
        "ejercicio": {
            "consigna": (
                "Tienes `clientes(id, nombre)` y `pedidos(id, cliente_id, total)`. "
                "¿Qué tipo de JOIN usarías para listar TODOS los clientes, incluyendo los que aún no han hecho ningún pedido, y qué condición pondrías en el ON?"
            ),
            "pista": (
                "Piensa cuál tabla quieres conservar completa (la de la izquierda: `clientes`) y qué columnas enlazan a un pedido con su cliente (`id` y `cliente_id`)."
            ),
            "solucion": (
                "Usarías LEFT JOIN:\n"
                "SELECT c.nombre, p.total\n"
                "FROM clientes c\n"
                "LEFT JOIN pedidos p ON c.id = p.cliente_id;\n"
                "Con LEFT JOIN los clientes sin pedidos aparecen con `total = NULL`."
            ),
        },
        "errores_comunes": (
            "Error común: olvidar la cláusula ON (genera producto cartesiano) o filtrar una columna de la tabla derecha en WHERE en vez de ON, lo que convierte un LEFT JOIN en INNER JOIN."
        ),
    },
    {
        "id": "normalizacion",
        "nombre": "Normalización y Bases de Datos",
        "keywords": [
            r"\bnormaliz", r"\b1fn\b", r"\b2fn\b", r"\b3fn\b", r"\bforma normal\b",
            r"\bllave foranea\b", r"\bclave foranea\b", r"\bforeign key\b", r"\bprimary key\b",
            r"\bindexaci", r"\bindices?\b.*\b(sql|bd|tabla|base)", r"\bbase de datos\b", r"\bbases de datos\b", r"\bbd\b",
        ],
        "explicacion": (
            "La normalización organiza las tablas para eliminar redundancia y anomalías al insertar, actualizar o borrar datos. "
            "1FN exige valores atómicos (sin listas en una celda), 2FN elimina dependencias parciales de llaves compuestas y 3FN elimina dependencias transitivas entre columnas no clave."
        ),
        "analogia": (
            "Es como guardar el teléfono de un proveedor en una sola ficha de 'Proveedores' en lugar de repetirlo en cada factura: si cambia el número, lo actualizas en un solo lugar."
        ),
        "ejemplo": (
            "Si `pedidos(id, cliente_nombre, cliente_ciudad, producto)` repite ciudad en cada pedido, viola 3FN (`cliente_ciudad` depende de `cliente`, no del pedido). "
            "Solución: separar en `clientes(id, nombre, ciudad)` y `pedidos(id, cliente_id, producto)`."
        ),
        "ejercicio": {
            "consigna": (
                "Una tabla `alumnos(id, nombre, materias)` guarda en `materias` el texto `'BD, Redes, Python'`. "
                "¿Qué forma normal está violando y cómo lo corregirías?"
            ),
            "pista": (
                "Revisa si cada celda contiene un único valor atómico o una lista de valores repetidos."
            ),
            "solucion": (
                "Viola la Primera Forma Normal (1FN) porque `materias` no es atómica. "
                "Se corrige creando una tabla intermedia `alumno_materia(alumno_id, materia_id)` con una fila por relación."
            ),
        },
        "errores_comunes": (
            "Error común: confundir 2FN con 3FN. Recuerda: 2FN solo aplica cuando hay llave primaria compuesta; 3FN evita que una columna no clave dependa de otra columna no clave."
        ),
    },
    {
        "id": "sql_consultas",
        "nombre": "Consultas SQL",
        "keywords": [
            r"\bsql\b", r"\bselect\b", r"\bgroup by\b", r"\bhaving\b", r"\bsubconsulta",
            r"\bwhere\b", r"\border by\b", r"\bconsulta[s]?\b",
        ],
        "explicacion": (
            "SQL permite consultar y resumir datos declarativamente. El orden lógico de ejecución es: FROM -> WHERE (filtra filas) -> GROUP BY (agrupa) -> HAVING (filtra grupos) -> SELECT -> ORDER BY."
        ),
        "analogia": (
            "WHERE es el filtro que aplicas antes de armar equipos; HAVING es el filtro que aplicas después, según el promedio o tamaño de cada equipo."
        ),
        "ejemplo": (
            "Cursos con más de 20 estudiantes:\n"
            "SELECT curso_id, COUNT(*) AS total\n"
            "FROM matriculas\n"
            "GROUP BY curso_id\n"
            "HAVING COUNT(*) > 20\n"
            "ORDER BY total DESC;"
        ),
        "ejercicio": {
            "consigna": (
                "En la tabla `notas(estudiante_id, materia, puntaje)`, quieres listar las materias cuyo puntaje promedio sea menor a 70. "
                "¿Usarías WHERE o HAVING para filtrar `AVG(puntaje) < 70`?"
            ),
            "pista": (
                "`AVG(puntaje)` es una función de agregación que solo existe después de agrupar con GROUP BY."
            ),
            "solucion": (
                "Debes usar HAVING:\n"
                "SELECT materia, AVG(puntaje) AS prom\n"
                "FROM notas\n"
                "GROUP BY materia\n"
                "HAVING AVG(puntaje) < 70;"
            ),
        },
        "errores_comunes": (
            "Error común: poner `COUNT()` o `AVG()` dentro del WHERE, o seleccionar columnas que no están ni en GROUP BY ni dentro de una agregación."
        ),
    },
    {
        "id": "python",
        "nombre": "Python (bucles, funciones y colecciones)",
        "keywords": [
            r"\bpython\b", r"\bbucle[s]?\b", r"\bfor\b", r"\bwhile\b", r"\bfuncion(es)?\b.*\b(python|codigo|def|return)",
            r"\blista[s]?\b.*\b(python|codigo|append|len)", r"\bdiccionario[s]?\b", r"\bindentacion\b", r"\bsintaxis\b",
        ],
        "explicacion": (
            "En Python, los bloques se definen por indentación (4 espacios), las funciones encapsulan lógica reutilizable con `def` y `return`, "
            "y los bucles `for` recorren directamente listas, diccionarios o rangos sin manejar índices manuales."
        ),
        "analogia": (
            "Una función es como una receta etiquetada: recibe ingredientes (parámetros), sigue pasos y devuelve un plato listo (`return`) que puedes reutilizar sin volver a escribir todo."
        ),
        "ejemplo": (
            "Función que devuelve el promedio de notas aprobadas (>= 70):\n"
            "def promedio_aprobadas(notas):\n"
            "    aprobadas = [n for n in notas if n >= 70]\n"
            "    return sum(aprobadas) / len(aprobadas) if aprobadas else 0"
        ),
        "ejercicio": {
            "consigna": (
                "Escribe en Python la lógica de una función `contar_pares(numeros)` que reciba una lista de enteros y devuelva cuántos son pares."
            ),
            "pista": (
                "Un número `x` es par cuando el resto de dividirlo por 2 es cero (`x % 2 == 0`). Recorre la lista con `for` e incrementa un contador."
            ),
            "solucion": (
                "def contar_pares(numeros):\n"
                "    total = 0\n"
                "    for x in numeros:\n"
                "        if x % 2 == 0:\n"
                "            total += 1\n"
                "    return total"
            ),
        },
        "errores_comunes": (
            "Error común: usar `print()` en lugar de `return` dentro de una función (hace que devuelva `None`) o modificar una lista mientras la recorres en un `for`."
        ),
    },
    {
        "id": "estructuras_datos",
        "nombre": "Estructuras de Datos",
        "keywords": [
            r"\bestructura[s]? de datos\b", r"\bpila[s]?\b", r"\bstack\b", r"\bcola[s]?\b", r"\bqueue\b",
            r"\barbol(es)?\b", r"\bgrafo[s]?\b", r"\btabla[s]? hash\b", r"\blista[s]? enlazada[s]?\b",
        ],
        "explicacion": (
            "Elegir la estructura de datos correcta define la eficiencia del programa: una Pila (LIFO) saca el último elemento en entrar, "
            "una Cola (FIFO) atiende en orden de llegada, y una Tabla Hash ofrece búsquedas en O(1) promedio mediante clave."
        ),
        "analogia": (
            "Una pila es como apilar platos (tomas primero el de arriba); una cola es como la fila del banco (sale primero quien llegó primero); una tabla hash es como un casillero con número exacto."
        ),
        "ejemplo": (
            "En Python: usa `list` como pila (`append` / `pop`), `collections.deque` como cola (`append` / `popleft` en O(1)), y `dict`/`set` para búsquedas instantáneas por clave."
        ),
        "ejercicio": {
            "consigna": (
                "Quieres implementar el botón 'Deshacer' (Ctrl+Z) de un editor de texto y una fila de impresión de documentos. "
                "¿Qué estructura (pila o cola) usarías para cada caso?"
            ),
            "pista": (
                "En 'Deshacer' necesitas revertir la ÚLTIMA acción; en impresión, el PRIMER documento enviado debe salir primero."
            ),
            "solucion": (
                "Pila (LIFO) para 'Deshacer' (la última acción entra y sale primero) y Cola (FIFO) para la fila de impresión (orden de llegada)."
            ),
        },
        "errores_comunes": (
            "Error común: usar `list.pop(0)` en Python para simular una cola grande (cuesta O(n) porque desplaza todos los elementos); usa `deque.popleft()`."
        ),
    },
    {
        "id": "poo",
        "nombre": "Programación Orientada a Objetos (POO)",
        "keywords": [
            r"\bpoo\b", r"\borientada a objetos\b", r"\bclase[s]?\b", r"\bobjeto[s]?\b",
            r"\bherencia\b", r"\bpolimorfismo\b", r"\bencapsulamiento\b", r"\babstraccion\b",
        ],
        "explicacion": (
            "La POO modela un problema en clases (planos con atributos y métodos) y objetos (instancias concretas). "
            "Sus 4 pilares son encapsulamiento (proteger estado interno), abstracción (exponer solo lo esencial), herencia (reutilizar comportamiento) y polimorfismo (misma interfaz, distintas implementaciones)."
        ),
        "analogia": (
            "Una clase es el plano de una casa; cada casa construida con ese plano es un objeto con su propio color y dirección, pero todas comparten la misma estructura."
        ),
        "ejemplo": (
            "class Vehiculo:\n"
            "    def mover(self): raise NotImplementedError\n"
            "class Bicicleta(Vehiculo):\n"
            "    def mover(self): return 'Pedaleando'\n"
            "Polimorfismo: cualquier subclase responde a `.mover()` a su manera."
        ),
        "ejercicio": {
            "consigna": (
                "Si `CuentaBancaria` oculta `_saldo` y solo permite modificarlo mediante `depositar(monto)` y `retirar(monto)` validando que no quede negativo, "
                "¿qué pilar de POO estás aplicando principalmente?"
            ),
            "pista": (
                "Piensa en el pilar que protege los datos internos de una clase para evitar estados inválidos desde fuera."
            ),
            "solucion": (
                "Encapsulamiento: protege el atributo interno `_saldo` y controla cómo se modifica mediante métodos con reglas de validación."
            ),
        },
        "errores_comunes": (
            "Error común: abusar de la herencia cuando en realidad corresponde composición (si B 'tiene un' A, usa composición; solo usa herencia cuando B 'es un' A)."
        ),
    },
    {
        "id": "algoritmos",
        "nombre": "Algoritmos y Complejidad (Big-O)",
        "keywords": [
            r"\balgoritmo[s]?\b", r"\bbig[\s-]*o\b", r"\bcomplejidad\b", r"\brecursiv",
            r"\bbusqueda binaria\b", r"\bordenamiento\b", r"\bquicksort\b", r"\bmergesort\b", r"\bo\(n",
        ],
        "explicacion": (
            "La notación Big-O mide cómo crece el tiempo o la memoria de un algoritmo al aumentar el tamaño de entrada `n`: "
            "O(1) es constante, O(log n) divide el problema a la mitad cada paso (como búsqueda binaria), O(n) recorre linealmente y O(n²) suele aparecer en bucles anidados."
        ),
        "analogia": (
            "Buscar un nombre en un diccionario página por página es O(n); abrirlo siempre por la mitad y descartar la mitad que no sirve es búsqueda binaria O(log n)."
        ),
        "ejemplo": (
            "Un bucle `for` dentro de otro `for` sobre la misma lista de tamaño `n` ejecuta ~n×n pasos -> complejidad O(n²). "
            "Si reemplazas el bucle interno por una búsqueda en un `set`, baja a O(n)."
        ),
        "ejercicio": {
            "consigna": (
                "Tienes una lista ORDENADA de 1,024 elementos y aplicas búsqueda binaria. "
                "¿Cuál es su complejidad Big-O y aproximadamente cuántas comparaciones máximas necesita?"
            ),
            "pista": (
                "Cada comparación reduce los elementos restantes a la mitad: ¿cuántas veces puedes dividir 1,024 entre 2 hasta llegar a 1?"
            ),
            "solucion": (
                "Su complejidad es O(log n). Como log₂(1024) = 10, necesita como máximo ~10 comparaciones (frente a 1,024 en búsqueda lineal)."
            ),
        },
        "errores_comunes": (
            "Error común: intentar usar búsqueda binaria sobre una lista que NO está ordenada, o escribir recursión sin un caso base claro (desborda la pila)."
        ),
    },
    {
        "id": "redes",
        "nombre": "Redes, IP y Protocolo HTTP",
        "keywords": [
            r"\bred(es)?\b", r"\btcp\b", r"\budp\b", r"\bhttp[s]?\b", r"\bdns\b",
            r"\bsubred", r"\bmodelo osi\b", r"\bdireccion(es)? ip\b", r"\bip\b", r"\bmac\b",
        ],
        "explicacion": (
            "En redes, IP direcciona paquetes entre equipos, DNS traduce nombres de dominio a direcciones IP, "
            "TCP garantiza entrega ordenada y confiable (con acuse de recibo) mientras UDP prioriza baja latencia, y HTTP/HTTPS transporta solicitudes web (GET, POST, códigos 200/401/404/500)."
        ),
        "analogia": (
            "DNS es la agenda de contactos del teléfono; TCP es correo certificado con firma de recibido; UDP es enviar postales rápidas sin esperar confirmación."
        ),
        "ejemplo": (
            "Flujo al abrir `https://ejemplo.edu`: 1) DNS resuelve la IP, 2) TCP + TLS abren canal cifrado (puerto 443), "
            "3) el navegador envía `GET / HTTP/1.1` y el servidor responde `200 OK`."
        ),
        "ejercicio": {
            "consigna": (
                "Para una videollamada en vivo y para descargar un archivo bancario PDF, ¿en cuál usarías UDP y en cuál TCP? ¿Por qué?"
            ),
            "pista": (
                "Piensa en cuál tolera perder un paquete diminuto a cambio de velocidad y en cuál exige que no falte ni un solo byte."
            ),
            "solucion": (
                "UDP para la videollamada (prioriza fluidez y baja latencia) y TCP para el PDF bancario (garantiza integridad y orden exacto de cada paquete)."
            ),
        },
        "errores_comunes": (
            "Error común: confundir HTTP 401 (no autenticado: falta iniciar sesión) con HTTP 403 (autenticado, pero sin permiso para ese recurso)."
        ),
    },
    {
        "id": "seguridad",
        "nombre": "Seguridad Informática",
        "keywords": [
            r"\bseguridad\b", r"\bcifrado\b", r"\bencript", r"\bhash\b", r"\bsql injection\b",
            r"\binyeccion sql\b", r"\bxss\b", r"\bautenticacion\b", r"\bautorizacion\b", r"\bciberseguridad\b",
        ],
        "explicacion": (
            "La seguridad web protege confidencialidad, integridad y disponibilidad. "
            "Las contraseñas se guardan con hash lento + salt (irreversible, como PBKDF2/bcrypt), nunca cifradas en texto reversible; "
            "las consultas SQL siempre deben ir parametrizadas para bloquear SQL Injection."
        ),
        "analogia": (
            "Cifrar es guardar un documento en una caja fuerte con llave (se puede abrir); hacer hash es licuar una fruta (puedes verificar si otra mezcla sabe igual, pero no reconstruir la fruta original)."
        ),
        "ejemplo": (
            "Inseguro: `\"SELECT * FROM users WHERE name = '\" + user + \"'\"` (vulnerable a SQL Injection).\n"
            "Seguro: `cursor.execute(\"SELECT * FROM users WHERE name = %s\", (user,))` (consulta parametrizada)."
        ),
        "ejercicio": {
            "consigna": (
                "¿Por qué se agrega un `salt` único por usuario antes de calcular el hash de su contraseña?"
            ),
            "pista": (
                "Piensa qué ocurriría si dos usuarios eligen la misma contraseña `'123456'` sin salt y un atacante usa tablas precalculadas (rainbow tables)."
            ),
            "solucion": (
                "El salt único hace que dos contraseñas iguales produzcan hashes totalmente distintos e inutiliza ataques con tablas arcoíris precalculadas."
            ),
        },
        "errores_comunes": (
            "Error común: confundir autenticación (quién eres) con autorización (qué tienes permiso de hacer), o usar SHA-256 rápido sin salt para contraseñas."
        ),
    },
    {
        "id": "sistemas_operativos",
        "nombre": "Sistemas Operativos",
        "keywords": [
            r"\bsistema[s]? operativo[s]?\b", r"\bproceso[s]?\b", r"\bhilo[s]?\b", r"\bthread[s]?\b",
            r"\bdeadlock\b", r"\binterbloqueo\b", r"\bmemoria virtual\b", r"\bpaginacion\b", r"\bkernel\b",
        ],
        "explicacion": (
            "El sistema operativo administra CPU, memoria y E/S. Un proceso tiene su propio espacio de memoria aislado, mientras que varios hilos (threads) dentro de un proceso comparten memoria; "
            "un deadlock ocurre cuando dos o más procesos se bloquean mutuamente esperando recursos que tiene el otro."
        ),
        "analogia": (
            "Dos procesos son dos cocinas separadas; dos hilos son dos cocineros compartiendo la misma cocina y utensilios (más rápidos para coordinarse, pero necesitan turnos para no chocar)."
        ),
        "ejemplo": (
            "Ejemplo de deadlock: Proceso A bloquea Recurso 1 y pide Recurso 2, mientras Proceso B bloquea Recurso 2 y pide Recurso 1 -> ninguno avanza jamás."
        ),
        "ejercicio": {
            "consigna": (
                "¿Cuál es la diferencia principal en el uso de memoria entre crear dos procesos independientes vs dos hilos dentro del mismo proceso?"
            ),
            "pista": (
                "Piensa si comparten variables globales y heap o si cada uno tiene su espacio aislado."
            ),
            "solucion": (
                "Cada proceso tiene su propio espacio de memoria aislado (más seguro pero más costoso de crear/comunicar), mientras los hilos comparten el mismo espacio de memoria del proceso."
            ),
        },
        "errores_comunes": (
            "Error común: compartir datos mutables entre hilos sin sincronización (locks/semáforos), provocando condiciones de carrera difíciles de reproducir."
        ),
    },
    {
        "id": "matematicas_ecuaciones",
        "nombre": "Ecuaciones y Álgebra",
        "keywords": [
            r"\becuacion(es)?\b", r"\balgebra\b", r"\bdespej", r"\bfraccion(es)?\b",
            r"\bpolinomio[s]?\b", r"\bcuadratica\b", r"\blineal(es)?\b", r"\bmatematic",
        ],
        "explicacion": (
            "Resolver una ecuación significa aislar la incógnita aplicando la misma operación en ambos lados para mantener la igualdad. "
            "Primero agrupa términos con `x` de un lado y constantes del otro, luego divide por el coeficiente de `x` y verifica sustituyendo."
        ),
        "analogia": (
            "Una ecuación es una balanza en equilibrio: si quitas 5 kilos del plato izquierdo, debes quitar 5 kilos del derecho para que siga nivelada."
        ),
        "ejemplo": (
            "Resolver `3x - 7 = 11`:\n"
            "1) Suma 7 en ambos lados -> `3x = 18`\n"
            "2) Divide para 3 -> `x = 6`\n"
            "3) Verifica: `3(6) - 7 = 18 - 7 = 11` ✓"
        ),
        "ejercicio": {
            "consigna": "Resuelve paso a paso la ecuación lineal: `4x + 5 = 2x + 17`. ¿Cuánto vale `x`?",
            "pista": "Resta `2x` en ambos lados y luego resta `5` en ambos lados.",
            "solucion": "4x - 2x = 17 - 5 -> 2x = 12 -> x = 6. Verificación: 4(6)+5 = 29 y 2(6)+17 = 29.",
        },
        "errores_comunes": (
            "Error común: olvidar cambiar el signo al pasar un término al otro lado, o no distribuir el signo negativo a todo un paréntesis."
        ),
    },
    {
        "id": "matematicas_funciones",
        "nombre": "Funciones y Cálculo",
        "keywords": [
            r"\bcalculo\b", r"\bderivada[s]?\b", r"\bintegral(es)?\b", r"\blimite[s]?\b",
            r"\bdominio\b", r"\brango\b", r"\bfuncion(es)?\b",
        ],
        "explicacion": (
            "Una función asigna a cada entrada `x` del dominio exactamente una salida `f(x)`. "
            "En cálculo, la derivada mide la tasa instantánea de cambio (pendiente de la tangente) y la integral mide la acumulación o área bajo la curva."
        ),
        "analogia": (
            "Si `f(t)` es la distancia recorrida en un viaje, la derivada `f'(t)` es lo que marca el velocímetro en ese instante exacto."
        ),
        "ejemplo": (
            "Regla de la potencia: si `f(x) = 3x² + 4x - 5`, su derivada es `f'(x) = 6x + 4` (bajas el exponente multiplicando y le restas 1; la derivada de una constante es 0)."
        ),
        "ejercicio": {
            "consigna": "Calcula la derivada de `f(x) = 5x³ - 2x + 9` usando la regla de la potencia.",
            "pista": "Aplica `d/dx (a·xⁿ) = a·n·xⁿ⁻¹` término por término y recuerda que la derivada de 9 es 0.",
            "solucion": "`f'(x) = 15x² - 2` (porque 5·3x² = 15x², -2·1x⁰ = -2, y la derivada de 9 es 0).",
        },
        "errores_comunes": (
            "Error común: olvidar evaluar restricciones del dominio (como dividir para cero o raíces cuadradas de negativos en reales)."
        ),
    },
    {
        "id": "probabilidad",
        "nombre": "Probabilidad y Estadística",
        "keywords": [
            r"\bprobabilidad", r"\bestadistica\b", r"\bmedia\b", r"\bmediana\b",
            r"\bdesviacion\b", r"\bvarianza\b", r"\bbayes\b", r"\bcombinatoria\b",
        ],
        "explicacion": (
            "La probabilidad cuantifica qué tan factible es un evento (`casos favorables / casos posibles` si son equiprobables). "
            "En estadística, la media resume el promedio, la mediana es el valor central resistente a extremos y la desviación estándar mide qué tan dispersos están los datos."
        ),
        "analogia": (
            "Si 4 amigos tienen $10 y un millonario entra a la sala, la media se dispara, pero la mediana sigue siendo $10 porque refleja mejor al grupo típico."
        ),
        "ejemplo": (
            "Para los datos `[4, 6, 6, 8, 26]`: media = 10, mediana = 6 (valor central), moda = 6. La mediana evita la distorsión del 26."
        ),
        "ejercicio": {
            "consigna": (
                "Al lanzar un dado justo de 6 caras, ¿cuál es la probabilidad de sacar un número mayor que 4?"
            ),
            "pista": "Cuenta cuántos resultados cumplen ser mayores que 4 (solo 5 y 6) y divide entre los 6 resultados posibles.",
            "solucion": "Hay 2 casos favorables ({5, 6}) de 6 posibles -> P = 2/6 = 1/3 ≈ 33.3%.",
        },
        "errores_comunes": (
            "Error común: multiplicar probabilidades de eventos que NO son independientes sin considerar la probabilidad condicional."
        ),
    },
    {
        "id": "lectura",
        "nombre": "Comprensión Lectora",
        "keywords": [r"\blectura\b", r"\bcomprension\b", r"\bidea principal\b", r"\binferencia\b", r"\btexto\b"],
        "explicacion": (
            "Para comprender bien un texto, identifica primero el tema general, luego la idea principal de cada párrafo y distingue hechos de opiniones o ejemplos secundarios."
        ),
        "analogia": (
            "Es como ver el mapa de un edificio: primero ubicas los pisos principales (ideas centrales) y después los detalles de cada habitación (ejemplos)."
        ),
        "ejemplo": (
            "Técnica en 3 pasos: 1) Lee la pregunta primero, 2) Subraya verbos y conectores ('sin embargo', 'por lo tanto'), 3) Resume cada párrafo en una frase propia."
        ),
        "ejercicio": {
            "consigna": (
                "En la frase: 'Aunque la energía solar requiere inversión inicial, reduce costos a largo plazo y evita emisiones', ¿cuál es la idea principal que defiende el autor?"
            ),
            "pista": "Observa qué parte viene después del conector concesivo 'Aunque...': ahí suele estar la tesis principal.",
            "solucion": "La idea principal es que la energía solar es beneficiosa a largo plazo por ahorro económico y menor contaminación, pese a su costo inicial.",
        },
        "errores_comunes": (
            "Error común: elegir una opción verdadera pero secundaria (un detalle o ejemplo) en vez de la idea central del párrafo."
        ),
    },
    {
        "id": "ortografia",
        "nombre": "Ortografía y Acentuación",
        "keywords": [r"\bortografia\b", r"\bacento\b", r"\btilde[s]?\b", r"\baguda[s]?\b", r"\besdrujula[s]?\b"],
        "explicacion": (
            "Las reglas de acentuación dependen de la sílaba tónica: agudas llevan tilde si terminan en n, s o vocal; graves si NO terminan en n, s o vocal; esdrújulas siempre llevan tilde."
        ),
        "analogia": (
            "Es una regla espejo entre agudas y graves: lo que hace llevar tilde a una aguda (terminar en n, s o vocal) es justo lo que se la quita a una grave."
        ),
        "ejemplo": (
            "`canción` (aguda en n -> tilde), `árbol` (grave en l -> tilde), `rápido` (esdrújula -> siempre tilde), `examen` (grave en n -> sin tilde)."
        ),
        "ejercicio": {
            "consigna": "¿Cuál de estas palabras lleva tilde y por qué: `volumen`, `dificil`, `reloj`?",
            "pista": "Ubica la sílaba fuerte de cada palabra y mira en qué letra termina.",
            "solucion": "`difícil` lleva tilde porque es grave (sílaba fuerte `fi`) y termina en `l` (no es n, s ni vocal). `volumen` es grave terminada en `n` y `reloj` es aguda terminada en `j`."
        },
        "errores_comunes": (
            "Error común: tildar graves terminadas en n o s (`exámen` es incorrecto; es `examen`, mientras `exámenes` sí lleva tilde por ser esdrújula)."
        ),
    },
    {
        "id": "biologia",
        "nombre": "Biología y la Célula",
        "keywords": [r"\bcelula[s]?\b", r"\bbiologia\b", r"\bciencias naturales\b", r"\bmitocondria\b", r"\badn\b", r"\beucariota\b"],
        "explicacion": (
            "La célula es la unidad estructural y funcional de los seres vivos. Las células eucariotas tienen núcleo definido y organelos especializados (como mitocondrias para energía y ribosomas para proteínas), mientras las procariotas no tienen núcleo rodeado por membrana."
        ),
        "analogia": (
            "La célula es como una ciudad: el núcleo es la alcaldía con los planos (ADN), la mitocondria es la central eléctrica y la membrana es la frontera que controla qué entra y sale."
        ),
        "ejemplo": (
            "Diferencia rápida: Célula vegetal tiene pared celular y cloroplastos (fotosíntesis); la célula animal no los tiene, pero ambas poseen núcleo y mitocondrias."
        ),
        "ejercicio": {
            "consigna": "¿Qué organelo celular produce la mayor parte de la energía (ATP) mediante la respiración celular?",
            "pista": "Recuerda la analogía de la 'central eléctrica' de la célula.",
            "solucion": "La mitocondria, encargada de la respiración celular para producir ATP.",
        },
        "errores_comunes": (
            "Error común: pensar que solo las células animales tienen mitocondrias; las células vegetales también tienen mitocondrias además de cloroplastos."
        ),
    },
    {
        "id": "historia",
        "nombre": "Historia y Estudios Sociales",
        "keywords": [r"\bhistoria\b", r"\bgeografia\b", r"\bestudios sociales\b", r"\brevolucion\b", r"\bindependencia\b"],
        "explicacion": (
            "Estudiar historia no es memorizar fechas aisladas, sino conectar causas, actores y consecuencias en una línea de tiempo clara."
        ),
        "analogia": (
            "Cada proceso histórico funciona como fichas de dominó: una crisis económica o política (causa) empuja cambios sociales (evento) que transforman instituciones (consecuencias)."
        ),
        "ejemplo": (
            "Para cualquier tema histórico usa la ficha C-E-C: Causas (qué lo detonó), Evento central (quiénes y cuándo), Consecuencias (qué cambió después)."
        ),
        "ejercicio": {
            "consigna": "Elige un proceso histórico que estés viendo y nombra 1 causa económica/política y 1 consecuencia duradera.",
            "pista": "Pregúntate qué problema existía ANTES del hecho y qué institución o derecho cambió DESPUÉS.",
            "solucion": "Por ejemplo, en la Revolución Industrial: causa = mecanización y acumulación de capital; consecuencia = urbanización acelerada y surgimiento de derechos laborales.",
        },
        "errores_comunes": (
            "Error común: describir solo la fecha sin explicar por qué ocurrió ni qué consecuencias dejó."
        ),
    },
]

_TEMAS_POR_ID: Dict[str, Dict[str, Any]] = {t["id"]: t for t in TEMAS_PEDAGOGICOS}


class AIFeedbackEngine:
    def __init__(self, db: Optional[Session] = None) -> None:
        self.ai_enabled = self._config_value(db, "ai_enabled", "AI_ENABLED", "false").lower() == "true"
        self.provider = self._config_value(db, "ai_provider", "AI_PROVIDER", "openai").lower()
        self.model = self._config_value(db, "ai_model", "AI_MODEL", "") or (
            "llama3.2" if self.provider == "local_ollama" else "gpt-4o-mini"
        )
        # Proveedor generico (Groq, Together, OpenRouter, vLLM local, etc.): misma API que OpenAI, otra base_url.
        self.base_url = self._config_value(db, "ai_base_url", "AI_BASE_URL", "") or None
        ollama_default = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.ollama_base_url = (
            (self.base_url or ollama_default).rstrip("/")
            if self.provider == "local_ollama"
            else ollama_default
        )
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

    def _formatear_diagnostico_para_prompt(
        self,
        perfil: Optional[Dict] = None,
        diagnostico: Optional[Dict] = None,
    ) -> str:
        """Resume el diagnóstico estructurado en texto compacto para enriquecer prompts de LLM."""
        diag = diagnostico or (perfil.get("diagnostico") if isinstance(perfil, dict) else None) or {}
        lineas: List[str] = []

        if isinstance(perfil, dict):
            if perfil.get("total_intentos") is not None:
                lineas.append(f"- Total de intentos registrados: {perfil['total_intentos']}")
            if perfil.get("racha_dias") is not None:
                lineas.append(f"- Racha actual: {perfil['racha_dias']} día(s)")

        err_det = diag.get("errores_detallados") or {}
        if err_det.get("cronicos"):
            lineas.append("- Errores crónicos recurrentes: " + ", ".join(err_det["cronicos"][:3]))
        if err_det.get("superados"):
            lineas.append("- Errores superados recientemente: " + ", ".join(err_det["superados"][:3]))

        vel = diag.get("perfil_velocidad") or {}
        if vel.get("perfil") and vel.get("perfil") != "sin_datos":
            lineas.append(
                f"- Perfil velocidad x precisión: {vel['perfil']} ({vel.get('etiqueta', '')}, "
                f"tiempo promedio {vel.get('tiempo_promedio_s')}s)"
            )

        tend_det = diag.get("tendencia_detalle") or {}
        if tend_det.get("consistencia") and tend_det.get("consistencia") != "sin_datos":
            lineas.append(
                f"- Pendiente tendencia: {tend_det.get('pendiente', 0)} pts/intento, "
                f"consistencia {tend_det.get('consistencia')}"
            )

        dominio = diag.get("dominio_temas") or []
        if dominio:
            debiles = [f"{t['tema']} ({t['promedio']}/100, {t['estado']})" for t in dominio[:3]]
            lineas.append("- Temas prioritarios (más débiles primero): " + "; ".join(debiles))

        plan = diag.get("plan_estudio") or []
        if plan:
            pasos = [f"[{p['prioridad']}] {p['titulo']}" for p in plan[:3]]
            lineas.append("- Plan de estudio recomendado: " + " | ".join(pasos))

        return "\n".join(lineas)

    def _build_prompt(
        self,
        puntaje: float,
        tendencia: str,
        nivel: str,
        errores_frecuentes: Optional[List[str]],
        tema: Optional[str],
        mensaje_base: str,
        recomendacion_base: str,
        materia: Optional[str] = None,
        tiempo_respuesta: Optional[float] = None,
        promedio_historico: Optional[float] = None,
        diagnostico: Optional[Dict] = None,
    ) -> str:
        errores_txt = ", ".join(errores_frecuentes) if errores_frecuentes else "sin errores frecuentes detectados"
        tema_txt = tema or materia or "tema general"
        extras: List[str] = []
        if materia and materia != tema:
            extras.append(f"- Materia: {materia}")
        if tiempo_respuesta is not None:
            extras.append(f"- Tiempo de respuesta del intento: {tiempo_respuesta:g} segundos")
        if promedio_historico is not None:
            extras.append(f"- Promedio histórico previo: {promedio_historico:g}/100")

        diag_txt = self._formatear_diagnostico_para_prompt(diagnostico=diagnostico)
        extras_bloque = ("\n" + "\n".join(extras)) if extras else ""
        diag_bloque = f"\n\nDiagnóstico pedagógico estructurado:\n{diag_txt}" if diag_txt else ""

        return (
            "Eres un tutor académico experto en una plataforma educativa gamificada. "
            "Genera feedback breve, específico, motivador y accionable en español. "
            "Evita elogios genéricos vacíos: nombra el tema exacto, conecta con los datos del diagnóstico "
            "(velocidad, errores crónicos o superados, comparación con promedio) y da un paso concreto. "
            "No inventes datos.\n\n"
            f"Datos del intento:\n"
            f"- Puntaje: {puntaje}/100\n"
            f"- Tendencia: {tendencia}\n"
            f"- Nivel recomendado: {nivel}\n"
            f"- Tema: {tema_txt}\n"
            f"- Errores frecuentes: {errores_txt}"
            f"{extras_bloque}\n"
            f"- Mensaje base por reglas: {mensaje_base}\n"
            f"- Recomendación base por reglas: {recomendacion_base}"
            f"{diag_bloque}\n\n"
            "Responde SOLO en formato JSON válido con estas llaves exactas:\n"
            '{"mensaje":"...","recomendacion":"..."}'
        )

    def _build_chat_prompt(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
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
        diag_txt = self._formatear_diagnostico_para_prompt(perfil=perfil_estudiante)
        diag_bloque = f"\n\nDiagnóstico estructurado del estudiante:\n{diag_txt}" if diag_txt else ""

        return (
            "Eres un tutor académico socrático en una plataforma educativa gamificada. "
            "Responde en español, de forma clara, cercana, concreta y pedagógica. "
            "Adapta tu explicación al nivel del estudiante, prioriza sus errores crónicos o temas débiles cuando sea pertinente, "
            "y ofrece ejemplos concretos o un ejercicio breve para fomentar práctica activa. "
            "Usa el historial para mantener continuidad multi-turno. No inventes datos.\n\n"
            f"Contexto del estudiante: {contexto_txt}"
            f"{diag_bloque}\n\n"
            f"Historial reciente:\n{historial_txt or 'sin historial'}\n\n"
            f"Mensaje actual del estudiante: {mensaje_usuario}\n\n"
            "Responde SOLO en formato JSON válido con esta llave exacta:\n"
            '{"respuesta":"..."}'
        )

    def _extraer_perfil_contexto(
        self,
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict:
        """Combina perfil estructurado (incluyendo diagnóstico) con datos extraídos de contexto_estudiante."""
        datos: Dict[str, Any] = {
            "nombre": None,
            "nivel_actual": None,
            "promedio": None,
            "tendencia": None,
            "errores_frecuentes": [],
            "total_intentos": None,
            "racha_dias": None,
            "puntos_totales": None,
            "diagnostico": {},
        }
        if contexto_estudiante:
            for parte in contexto_estudiante.split("|"):
                segmento = parte.strip()
                lower = segmento.lower()
                if lower.startswith("nombre:"):
                    datos["nombre"] = segmento.split(":", 1)[1].strip() or None
                elif lower.startswith("nivel:"):
                    datos["nivel_actual"] = segmento.split(":", 1)[1].strip().lower() or None
                elif lower.startswith("promedio:"):
                    try:
                        datos["promedio"] = float(segmento.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif lower.startswith("tendencia:"):
                    datos["tendencia"] = segmento.split(":", 1)[1].strip().lower() or None
                elif lower.startswith("racha:"):
                    try:
                        datos["racha_dias"] = int(segmento.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif lower.startswith("errores frecuentes:"):
                    crudo = segmento.split(":", 1)[1].strip()
                    if crudo:
                        datos["errores_frecuentes"] = [e.strip() for e in crudo.split(",") if e.strip()]

        if isinstance(perfil_estudiante, dict):
            for clave in (
                "nombre", "nivel_actual", "promedio", "tendencia",
                "total_intentos", "racha_dias", "puntos_totales",
            ):
                if perfil_estudiante.get(clave) is not None:
                    datos[clave] = perfil_estudiante[clave]
            if perfil_estudiante.get("errores_frecuentes"):
                datos["errores_frecuentes"] = [
                    str(e).strip() for e in perfil_estudiante["errores_frecuentes"] if str(e).strip()
                ]
            diag = dict(perfil_estudiante.get("diagnostico") or {})
            for subclave in ("dominio_temas", "errores_detallados", "perfil_velocidad", "plan_estudio"):
                if perfil_estudiante.get(subclave) is not None and subclave not in diag:
                    diag[subclave] = perfil_estudiante[subclave]
            datos["diagnostico"] = diag
            if datos["total_intentos"] is None and diag.get("total_intentos") is not None:
                datos["total_intentos"] = diag["total_intentos"]

        return datos

    def _detectar_tema_en_texto(self, texto: str) -> Optional[Dict[str, Any]]:
        """Encuentra el tema más específico de la base pedagógica mencionado en un texto."""
        norm = _norm(texto)
        if not norm:
            return None
        for tema in TEMAS_PEDAGOGICOS:
            for patron in tema["keywords"]:
                if re.search(patron, norm):
                    return tema
        for tema in TEMAS_PEDAGOGICOS:
            if _norm(tema["nombre"]) in norm:
                return tema
        return None

    def _tema_mas_debil_en_kb(self, perfil: Dict) -> Optional[Dict[str, Any]]:
        """Busca si alguno de los temas débiles o errores del estudiante corresponde a la KB."""
        diag = perfil.get("diagnostico") or {}
        for item in diag.get("dominio_temas") or []:
            tema = self._detectar_tema_en_texto(f"{item.get('tema', '')} {item.get('materia', '')}")
            if tema:
                return tema
        for err in perfil.get("errores_frecuentes") or []:
            tema = self._detectar_tema_en_texto(err)
            if tema:
                return tema
        return None

    def _detectar_contexto_conversacion(
        self,
        historial: Optional[List[Dict[str, str]]],
        mensaje_actual: str,
    ) -> Dict[str, Any]:
        """Analiza los últimos 6 turnos previos para detectar tema activo y estado de ejercicio."""
        turnos = list(historial or [])
        # main.py persiste el mensaje actual antes de leer historial: lo omitimos si aparece al final.
        if turnos and turnos[-1].get("rol") == "user" and _norm(turnos[-1].get("mensaje", "")) == _norm(mensaje_actual):
            turnos = turnos[:-1]
        turnos = turnos[-6:]

        tema_activo: Optional[Dict[str, Any]] = None
        for item in reversed(turnos):
            encontrado = self._detectar_tema_en_texto(item.get("mensaje", ""))
            if encontrado:
                tema_activo = encontrado
                break

        ultimo_asistente = next(
            (item.get("mensaje", "") for item in reversed(turnos) if item.get("rol") == "assistant"),
            "",
        )
        ultimo_norm = _norm(ultimo_asistente)
        esperando_ejercicio = any(
            marca in ultimo_norm
            for marca in ("ejercicio rapido", "pide una 'pista'", "escribeme 'pista'", "intenta resolverlo")
        )
        ofrecio_ejemplo = "ejemplo" in ultimo_norm

        return {
            "tema_activo": tema_activo,
            "esperando_ejercicio": esperando_ejercicio,
            "ofrecio_ejemplo": ofrecio_ejemplo,
            "turnos_previos": len(turnos),
        }

    def _consejo_por_nivel(self, nivel_actual: Optional[str]) -> str:
        if nivel_actual == "avanzado":
            return "Como estás en nivel avanzado, te propongo practicar con casos complejos o ejercicios cronometrados."
        if nivel_actual == "intermedio":
            return "En tu nivel intermedio conviene combinar teoría con ejercicios de aplicación paso a paso."
        if nivel_actual == "principiante":
            return "Como estás en nivel principiante, empecemos con conceptos base y ejemplos guiados cortos."
        return "Si me indicas el tema o el ejercicio, lo resolvemos paso a paso."

    def _nota_personalizada_tema(self, texto_norm: str, tema: Dict[str, Any], perfil: Dict) -> str:
        """Agrega contexto personalizado si el tema coincide con errores frecuentes o temas débiles."""
        notas: List[str] = []
        errores = perfil.get("errores_frecuentes") or []
        tema_norm = _norm(tema["nombre"])

        coincidencia_error = None
        for err in errores:
            err_norm = _norm(err)
            if (
                err_norm in texto_norm
                or err_norm in tema_norm
                or tema_norm in err_norm
                or self._detectar_tema_en_texto(err) is tema
                or any(len(tok) >= 4 and tok in err_norm for tok in texto_norm.split())
            ):
                coincidencia_error = err
                break

        if coincidencia_error:
            notas.append(
                f"Además, veo que '{coincidencia_error}' aparece entre tus errores frecuentes, así que vale mucho la pena reforzarlo ahora."
            )

        dominio = (perfil.get("diagnostico") or {}).get("dominio_temas") or []
        for d in dominio:
            if self._detectar_tema_en_texto(f"{d.get('tema', '')} {d.get('materia', '')}") is tema:
                if d.get("estado") == "reforzar":
                    notas.append(
                        f"En tus registros llevas {d['promedio']:g}/100 en '{d['tema']}'; dominarlo subirá rápido tu promedio."
                    )
                break

        return (" " + " ".join(notas)) if notas else ""

    def _responder_plan_estudio(self, perfil: Dict) -> str:
        partes: List[str] = []
        nivel = perfil.get("nivel_actual")
        promedio = perfil.get("promedio")
        tendencia = perfil.get("tendencia")
        errores = perfil.get("errores_frecuentes") or []
        total_intentos = perfil.get("total_intentos")
        diag = perfil.get("diagnostico") or {}
        plan = diag.get("plan_estudio") or []

        if promedio is not None and (total_intentos is None or total_intentos > 0):
            linea = f"Tu promedio actual es {promedio:g}/100"
            if nivel:
                linea += f" (nivel {nivel})"
            if tendencia == "mejorando":
                linea += " y tu tendencia va mejorando."
            elif tendencia == "bajando":
                linea += " y en los últimos intentos bajó un poco, pero podemos remontarlo."
            elif tendencia == "estable":
                linea += " y te mantienes estable."
            else:
                linea += "."
            partes.append(linea)
        elif nivel:
            partes.append(f"Actualmente estás en nivel {nivel}.")

        if plan:
            pasos = [
                f"{idx + 1}. [{p['prioridad'].upper()}] {p['titulo']}: {p['accion']}"
                for idx, p in enumerate(plan[:3])
            ]
            partes.append("Tu plan de estudio priorizado:\n" + "\n".join(pasos))
            if errores and not any(errores[0].lower() in p.lower() for p in pasos):
                partes.append(f"Error más frecuente a vigilar: {', '.join(errores[:2])}.")
        elif errores:
            partes.append(
                f"Tus errores más frecuentes son: {', '.join(errores[:3])}. "
                f"Empieza repasando '{errores[0]}' con un ejemplo y un ejercicio guiado."
            )
        elif promedio is not None and promedio >= 85 and (total_intentos is None or total_intentos > 0):
            partes.append("No tienes errores recurrentes recientes; puedes avanzar a retos más exigentes.")
        else:
            partes.append("Aún no hay suficientes intentos para priorizar temas; completa una práctica o dime qué materia estás viendo.")

        partes.append(self._consejo_por_nivel(nivel))
        partes.append("Si quieres empezar ahora, pídeme un 'ejemplo' o un 'ejercicio'.")
        return " ".join(partes)

    def _responder_errores(self, perfil: Dict) -> str:
        diag = perfil.get("diagnostico") or {}
        err_det = diag.get("errores_detallados") or {}
        cronicos = err_det.get("cronicos") or []
        recientes = err_det.get("recientes") or []
        superados = err_det.get("superados") or []
        frecuentes = perfil.get("errores_frecuentes") or err_det.get("errores_frecuentes") or []
        vel = diag.get("perfil_velocidad") or {}

        partes: List[str] = []
        if cronicos:
            partes.append(
                f"Errores crónicos (repetidos en varios intentos): {', '.join(cronicos[:3])}. "
                f"Te conviene atacar primero '{cronicos[0]}'."
            )
        elif frecuentes:
            partes.append(
                f"Tus errores más frecuentes son: {', '.join(frecuentes[:3])}. "
                f"Empecemos corrigiendo '{frecuentes[0]}'."
            )
        elif recientes:
            partes.append(f"Errores recientes puntuales: {', '.join(recientes[:3])}.")
        else:
            partes.append("No registras errores frecuentes en tus intentos recientes.")

        if superados:
            partes.append(
                f"¡Buen avance! Ya superaste errores anteriores en: {', '.join(superados[:3])}."
            )

        if vel.get("perfil") in ("impulsivo", "bloqueado"):
            partes.append(f"Ritmo detectado ({vel.get('etiqueta', vel['perfil'])}): {vel.get('recomendacion', '')}")
        elif vel.get("perfil") and vel.get("perfil") != "sin_datos":
            partes.append(f"Tu ritmo de respuesta es '{vel.get('etiqueta', vel['perfil'])}' ({vel.get('tiempo_promedio_s')}s promedio).")

        tema_foco = (cronicos or frecuentes or recientes or [None])[0]
        if tema_foco:
            partes.append(f"Dime 'explícame {tema_foco}' o pídeme un 'ejercicio' para practicarlo ahora.")
        return " ".join(partes)

    def _responder_resumen_progreso(self, perfil: Dict, con_saludo: bool = False) -> str:
        partes: List[str] = []
        nombre = perfil.get("nombre")
        if con_saludo:
            partes.append(f"¡Hola, {nombre}!" if nombre else "¡Hola!")

        nivel = perfil.get("nivel_actual")
        promedio = perfil.get("promedio")
        tendencia = perfil.get("tendencia")
        racha = perfil.get("racha_dias")
        total_intentos = perfil.get("total_intentos")
        errores = perfil.get("errores_frecuentes") or []
        diag = perfil.get("diagnostico") or {}
        dominio = diag.get("dominio_temas") or []
        plan = diag.get("plan_estudio") or []

        if promedio is not None and (total_intentos is None or total_intentos > 0):
            resumen = f"Tu promedio es {promedio:g}/100"
            if nivel:
                resumen += f" (nivel {nivel})"
            if tendencia and tendencia != "inicial":
                resumen += f", tendencia {tendencia}"
            if racha:
                resumen += f" y racha de {racha} día(s)"
            partes.append(resumen + ".")
        elif nivel:
            partes.append(f"Estás en nivel {nivel} y listo para comenzar tus prácticas.")
        else:
            partes.append("Soy tu tutor académico para SQL, Python, POO, Redes, Algoritmos, Matemática y más.")

        if dominio:
            fuerte = dominio[-1]
            debil = dominio[0]
            if fuerte["promedio"] >= 75:
                partes.append(f"Tu punto más fuerte es '{fuerte['tema']}' ({fuerte['promedio']:g}/100).")
            if debil["promedio"] < 75:
                partes.append(f"Tu prioridad #1 para mejorar es '{debil['tema']}' ({debil['promedio']:g}/100).")
        elif plan:
            partes.append(f"Prioridad #1 ahora: {plan[0]['titulo']}.")
        elif errores:
            partes.append(f"Conviene reforzar '{errores[0]}', que aparece entre tus errores frecuentes.")

        partes.append(
            "Puedes preguntarme por cualquier tema (ej. 'explícame JOIN', 'Python', 'POO'), "
            "o escribir 'mi plan', 'mis errores', 'ejemplo' o 'ejercicio'."
        )
        return " ".join(partes)

    def _rule_based_chat_response(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict[str, str]:
        texto = (mensaje_usuario or "").strip()
        if not texto:
            return {
                "respuesta": "Escribe una duda corta, por ejemplo: 'Explícame JOIN', 'Dame un ejemplo de Python' o '¿Qué debo estudiar?'.",
                "fuente": "reglas",
            }

        texto_norm = _norm(texto)
        perfil = self._extraer_perfil_contexto(contexto_estudiante, perfil_estudiante)
        conv = self._detectar_contexto_conversacion(historial, texto)
        tema_en_mensaje = self._detectar_tema_en_texto(texto)
        tema_activo = tema_en_mensaje or conv["tema_activo"] or self._tema_mas_debil_en_kb(perfil)

        # 1. Pista para ejercicio activo
        if any(p in texto_norm for p in ("pista", "ayuda con el ejercicio", "dame una pista", "una pista")):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Pista ({tema_activo['nombre']}): {tema_activo['ejercicio']['pista']} "
                        "Intenta responder con eso, o escríbeme 'solución' si quieres ver el desarrollo completo."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Dime primero de qué tema quieres el ejercicio (por ejemplo SQL JOIN, Python o Ecuaciones) y luego te doy pistas paso a paso.",
                "fuente": "reglas",
            }

        # 2. Solución para ejercicio activo
        if any(
            p in texto_norm
            for p in ("solucion", "dime la respuesta", "cual es la respuesta", "como se resuelve", "me rindo", "ver respuesta")
        ) or texto_norm in ("respuesta", "la respuesta"):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Solución ({tema_activo['nombre']}):\n{tema_activo['ejercicio']['solucion']}\n"
                        f"{tema_activo['errores_comunes']} "
                        "¿Quieres practicar otro tema o revisar 'mi plan'?"
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Todavía no tenemos un ejercicio activo. Escríbeme un tema o 'ponme un ejercicio' y luego te muestro la solución paso a paso.",
                "fuente": "reglas",
            }

        # 3. Pedir ejemplo concreto (soporta follow-up "sí" si se ofreció un ejemplo)
        pide_ejemplo = (
            any(p in texto_norm for p in ("ejemplo", "como se aplica", "muestrame uno", "muestrame un", "caso practico"))
            or (conv["ofrecio_ejemplo"] and texto_norm in ("si", "dale", "claro", "ok", "va", "por favor", "si por favor"))
        )
        if pide_ejemplo:
            if tema_activo:
                return {
                    "respuesta": (
                        f"Ejemplo aplicado de {tema_activo['nombre']}:\n{tema_activo['ejemplo']}\n"
                        "¿Te animas a probar un 'ejercicio' corto sobre este tema?"
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Con gusto te doy un ejemplo. Dime sobre qué tema: SQL JOIN, Normalización, Python, POO, Algoritmos, Redes o Ecuaciones.",
                "fuente": "reglas",
            }

        # 4. Pedir ejercicio de práctica
        if any(
            p in texto_norm
            for p in ("ejercicio", "preguntame", "ponme uno", "ponme un", "quiz", "reto", "practiquemos", "quiero practicar")
        ):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Ejercicio rápido ({tema_activo['nombre']}): {tema_activo['ejercicio']['consigna']}\n"
                        "Intenta resolverlo aquí, o escríbeme 'pista' o 'solución'."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Elige un tema para el ejercicio (por ejemplo: 'ejercicio de SQL JOIN', 'ejercicio de Python' o 'ejercicio de Ecuaciones').",
                "fuente": "reglas",
            }

        # 5. Simplificar / explicar de otra forma (cuando NO nombra un tema nuevo)
        if tema_en_mensaje is None and any(
            p in texto_norm
            for p in ("no entendi", "no comprendi", "mas facil", "explica mejor", "otra forma", "con otras palabras", "mas simple", "sencillo")
        ):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Te lo explico más simple ({tema_activo['nombre']}): {tema_activo['analogia']} "
                        f"{tema_activo['errores_comunes']} "
                        "Si quieres, ahora pídeme un 'ejemplo' concreto o un 'ejercicio'."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Dime qué tema o paso exacto te confundió (por ejemplo JOIN, Python, POO o Ecuaciones) y te lo explico con una analogía sencilla.",
                "fuente": "reglas",
            }

        # 6. Plan de estudio / qué repasar
        if any(
            p in texto_norm
            for p in (
                "que estudio", "que debo", "que practico", "que repaso", "mi plan", "plan de estudio",
                "por donde empiezo", "recomienda", "recomendacion", "ruta de estudio",
            )
        ):
            return {
                "respuesta": self._responder_plan_estudio(perfil),
                "fuente": "reglas",
            }

        # 7. Errores y debilidades
        if any(
            p in texto_norm
            for p in ("mis errores", "en que fallo", "debilidades", "por que saco baja", "donde me equivoco", "errores frecuentes")
        ):
            return {
                "respuesta": self._responder_errores(perfil),
                "fuente": "reglas",
            }

        # 8. Progreso / resumen / saludo
        if any(
            p in texto_norm
            for p in ("como voy", "mi progreso", "mi promedio", "mi nivel", "resumen", "estadisticas")
        ):
            return {
                "respuesta": self._responder_resumen_progreso(perfil, con_saludo=False),
                "fuente": "reglas",
            }

        es_saludo = bool(
            re.match(r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos)\b", texto_norm)
        ) and len(texto_norm.split()) <= 5 and tema_en_mensaje is None
        if es_saludo:
            return {
                "respuesta": self._responder_resumen_progreso(perfil, con_saludo=True),
                "fuente": "reglas",
            }

        # 9. Consulta de tema específico en KB pedagógica
        if tema_en_mensaje is not None:
            nota = self._nota_personalizada_tema(texto_norm, tema_en_mensaje, perfil)
            return {
                "respuesta": (
                    f"{tema_en_mensaje['nombre']}: {tema_en_mensaje['explicacion']} "
                    f"{tema_en_mensaje['errores_comunes']}"
                    f"{nota} "
                    "¿Quieres que te dé un 'ejemplo' concreto o prefieres un 'ejercicio' rápido?"
                ),
                "fuente": "reglas",
            }

        # 10. Coincidencia con un tema propio del estudiante (dominio_temas o errores_frecuentes fuera de la KB)
        diag = perfil.get("diagnostico") or {}
        for d in diag.get("dominio_temas") or []:
            t_norm = _norm(d.get("tema", ""))
            if t_norm and len(t_norm) >= 3 and t_norm in texto_norm:
                return {
                    "respuesta": (
                        f"En '{d['tema']}' ({d['materia']}) llevas un promedio de {d['promedio']:g}/100 "
                        f"en {d['intentos']} intento(s) (estado: {d['estado']}). "
                        "Cuéntame qué concepto o paso específico te está costando en ese tema y lo desglosamos juntos paso a paso."
                    ),
                    "fuente": "reglas",
                }

        for err in perfil.get("errores_frecuentes") or []:
            e_norm = _norm(err)
            if e_norm and len(e_norm) >= 3 and e_norm in texto_norm:
                return {
                    "respuesta": (
                        f"'{err}' aparece entre tus errores frecuentes. "
                        "Compárteme el ejercicio o el paso exacto donde aparece ese error y lo corregimos paso a paso."
                    ),
                    "fuente": "reglas",
                }

        if "repasar" in texto_norm or "estudi" in texto_norm or "practic" in texto_norm:
            return {
                "respuesta": self._responder_plan_estudio(perfil),
                "fuente": "reglas",
            }

        # 11. Estudiante respondiendo a un ejercicio recién planteado
        if conv["esperando_ejercicio"] and conv["tema_activo"] is not None:
            t_act = conv["tema_activo"]
            return {
                "respuesta": (
                    f"¡Buen intento en {t_act['nombre']}! Para autoevaluar tu respuesta, revisa esta regla clave: "
                    f"{t_act['errores_comunes']} "
                    "Escríbeme 'solución' para comparar paso a paso o 'pista' si quieres ajustarla primero."
                ),
                "fuente": "reglas",
            }

        # 12. Fallback pedagógico con andamiaje activo (Feynman / active recall)
        plan = diag.get("plan_estudio") or []
        foco_extra = ""
        if plan:
            foco_extra = f" Si quieres enfocarte en tu prioridad #1, podemos trabajar '{plan[0]['tema']}'."
        elif perfil.get("errores_frecuentes"):
            foco_extra = f" Si quieres, podemos empezar por tu error más frecuente: '{perfil['errores_frecuentes'][0]}'."

        return {
            "respuesta": (
                "Para ayudarte mejor sin adivinar, hagámoslo paso a paso: "
                "1) Dime el tema o materia concreta, y 2) cuéntame hasta qué paso llegaste o qué parte te trabó."
                f"{foco_extra} "
                "También puedes escribir 'mi plan', 'mis errores', o preguntar por SQL JOIN, Normalización, Python, POO, Algoritmos, Redes o Ecuaciones."
            ),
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
            client = (
                OpenAI(api_key=api_key, base_url=base_url, timeout=DEFAULT_HTTP_TIMEOUT)
                if base_url
                else OpenAI(api_key=api_key, timeout=DEFAULT_HTTP_TIMEOUT)
            )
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
            client = anthropic.Anthropic(api_key=self.anthropic_api_key, timeout=DEFAULT_HTTP_TIMEOUT)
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
            f"{self.model}:generateContent"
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
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.gemini_api_key,
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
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
            client = anthropic.Anthropic(api_key=self.anthropic_api_key, timeout=DEFAULT_HTTP_TIMEOUT)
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
            f"{self.model}:generateContent"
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
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.gemini_api_key,
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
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
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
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
        materia: Optional[str] = None,
        tiempo_respuesta: Optional[float] = None,
        promedio_historico: Optional[float] = None,
        diagnostico: Optional[Dict] = None,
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
            materia=materia,
            tiempo_respuesta=tiempo_respuesta,
            promedio_historico=promedio_historico,
            diagnostico=diagnostico,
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
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict[str, str]:
        """Genera una respuesta conversacional usando memoria reciente y diagnóstico."""
        if not self.ai_enabled:
            return self._rule_based_chat_response(
                mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
            )

        prompt = self._build_chat_prompt(
            mensaje_usuario,
            historial,
            contexto_estudiante,
            perfil_estudiante=perfil_estudiante,
        )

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
            return self._rule_based_chat_response(
                mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
            )

        if "respuesta" in ai_data:
            return {"respuesta": ai_data["respuesta"], "fuente": "ia"}

        return self._rule_based_chat_response(
            mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
        )


def get_ai_engine(db: Optional[Session] = None) -> AIFeedbackEngine:
    return AIFeedbackEngine(db)
