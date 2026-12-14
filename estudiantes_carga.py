"""
Carga masiva de estudiantes por curso (sin HTTP): validación de cédula ecuatoriana, lectura de
.xlsx/.csv, generación de usuarios y contraseñas temporales, plantilla y archivo de credenciales.
"""
import csv
import io
import re
import secrets
import threading
import unicodedata
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import auth
import cursos
from models import AccountUser, Curso, StudentProfile

MAX_FILAS = 500
MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS_ESCANEADAS = 5000  # tope de filas leídas del Excel (incluye vacías)
TTL_CREDENCIALES = timedelta(minutes=30)
ENCABEZADOS = ["cedula", "nombres", "apellidos", "correo", "usuario"]
OBLIGATORIAS = ["cedula", "nombres", "apellidos"]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

CORREO_PATRON = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Sin 0/O/1/I/l: la contraseña temporal se dicta o se lee de una hoja impresa.
ALFABETO_PASSWORD = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
_PARTICULAS = {"de", "del", "la", "las", "los", "y", "san", "santa"}


# ---------- cédula ----------

def validar_cedula(cedula: str) -> bool:
    """Cédula ecuatoriana de persona natural: 10 dígitos, provincia 01-24 o 30, tercer dígito < 6
    y dígito verificador módulo 10."""
    if not isinstance(cedula, str) or len(cedula) != 10 or not cedula.isascii() or not cedula.isdigit():
        return False
    provincia = int(cedula[:2])
    if not (1 <= provincia <= 24 or provincia == 30):
        return False
    if int(cedula[2]) >= 6:
        return False
    suma = 0
    for i in range(9):
        valor = int(cedula[i]) * (2 if i % 2 == 0 else 1)
        suma += valor - 9 if valor > 9 else valor
    return (10 - suma % 10) % 10 == int(cedula[9])


def normalizar_cedula(valor) -> str:
    """Texto de la cédula tal como viene de Excel/CSV: sin espacios ni guiones; si llegó como número
    (Excel se come el cero inicial) y tiene 9 dígitos, se restaura el cero."""
    if valor is None or isinstance(valor, bool):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).strip()
    texto = re.sub(r"[\s\-]", "", texto)
    if re.fullmatch(r"\d+\.0+", texto):
        texto = texto.split(".", 1)[0]
    if texto.isdigit() and len(texto) == 9:
        texto = "0" + texto
    return texto


# ---------- usuario y contraseña ----------

def _ascii_minuscula(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", sin_tildes.lower())


def usuario_base(nombres: str, apellidos: str) -> str:
    """Inicial del primer nombre + primer apellido, sin tildes ni espacios (mínimo 3 caracteres)."""
    nombre = _ascii_minuscula((nombres.split() or [""])[0])
    tokens = apellidos.split()
    apellido = _ascii_minuscula(next((t for t in tokens if t.lower() not in _PARTICULAS), tokens[0] if tokens else ""))
    base = nombre[:1] + apellido
    if len(base) < 3:
        base = nombre + apellido
    if len(base) < 3:
        base = (base + "est")[:3] if base else "est"
    return base[:26]


def usuario_unico(base: str, ocupados: set) -> str:
    """`base` o `base2`, `base3`... el primero que no esté en `ocupados` (minúsculas)."""
    candidato, n = base, 2
    while candidato in ocupados:
        candidato = f"{base}{n}"
        n += 1
    return candidato


def generar_password(largo: int = 8) -> str:
    return "".join(secrets.choice(ALFABETO_PASSWORD) for _ in range(largo))


# ---------- lectura del archivo ----------

def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _encabezado(valor) -> str:
    return _sin_tildes(str(valor).strip().lower()) if valor is not None else ""


def leer_filas(nombre_archivo: str, contenido: bytes) -> list[tuple[int, dict]]:
    """Devuelve [(número de fila en el archivo, {encabezado: valor})]. La fila 1 es el encabezado, así que
    los datos empiezan en la 2. Lanza ValueError (mensaje en español) si el archivo no sirve."""
    if len(contenido) > MAX_BYTES:
        raise ValueError("El archivo es demasiado grande (máximo 2 MB)")
    extension = nombre_archivo.rsplit(".", 1)[-1].lower() if "." in nombre_archivo else ""
    if extension == "xlsx":
        crudas = _leer_xlsx(contenido)
    elif extension == "csv":
        crudas = _leer_csv(contenido)
    else:
        raise ValueError(f"Extensión de archivo no soportada: .{extension or '(sin extensión)'}. Usa .xlsx o .csv")

    if not crudas:
        raise ValueError("El archivo está vacío")
    encabezados = [_encabezado(h) for h in crudas[0][1]]
    faltan = [c for c in OBLIGATORIAS if c not in encabezados]
    if faltan:
        raise ValueError(
            "Faltan columnas obligatorias en la primera fila: " + ", ".join(faltan)
            + ". Descarga la plantilla para ver el formato"
        )
    filas = []
    for numero, valores in crudas[1:]:
        if all(v is None or str(v).strip() == "" for v in valores):
            continue
        filas.append((numero, {encabezados[i]: valores[i] for i in range(min(len(encabezados), len(valores))) if encabezados[i]}))
    if len(filas) > MAX_FILAS:
        raise ValueError(f"El archivo tiene {len(filas)} filas con datos; el máximo es {MAX_FILAS}")
    return filas


def _leer_xlsx(contenido: bytes) -> list[tuple[int, list]]:
    import openpyxl

    try:
        libro = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True)
    except Exception:
        raise ValueError("No se pudo leer el archivo: no parece un .xlsx válido")
    hoja = libro["Estudiantes"] if "Estudiantes" in libro.sheetnames else libro.worksheets[0]
    filas = []
    for numero, valores in enumerate(hoja.iter_rows(values_only=True), start=1):
        if numero > MAX_FILAS_ESCANEADAS:
            raise ValueError("El archivo tiene demasiadas filas")
        filas.append((numero, list(valores)))
    return filas


def _leer_csv(contenido: bytes) -> list[tuple[int, list]]:
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("latin-1")
    primera = texto.splitlines()[0] if texto.strip() else ""
    delimitador = ";" if primera.count(";") > primera.count(",") else ","
    return [(n, fila) for n, fila in enumerate(csv.reader(io.StringIO(texto), delimiter=delimitador), start=1)]


# ---------- procesamiento ----------

def _texto(fila: dict, columna: str) -> str:
    valor = fila.get(columna)
    return re.sub(r"\s+", " ", str(valor)).strip() if valor is not None else ""


def procesar(db: Session, curso: Curso, filas: list[tuple[int, dict]]) -> dict:
    """Valida cada fila, crea las cuentas nuevas y matricula. Las filas inválidas se reportan y no
    bloquean al resto. Todo lo creado se confirma en UNA transacción. Devuelve el reporte más
    `_credenciales` (filas con la contraseña temporal; el endpoint la guarda y la quita del reporte)."""
    errores: list[dict] = []
    validas: list[dict] = []
    vistas: dict[str, int] = {}

    for numero, fila in filas:
        cedula = normalizar_cedula(fila.get("cedula"))
        nombres, apellidos = _texto(fila, "nombres"), _texto(fila, "apellidos")
        correo, usuario = _texto(fila, "correo"), _texto(fila, "usuario").lower()
        motivo = None
        if not cedula:
            motivo = "La cédula es obligatoria"
        elif not validar_cedula(cedula):
            motivo = "La cédula no es válida (revisa que tenga 10 dígitos y el dígito verificador correcto)"
        elif cedula in vistas:
            motivo = f"Cédula repetida en el archivo (ya aparece en la fila {vistas[cedula]})"
        elif not nombres:
            motivo = "Los nombres son obligatorios"
        elif not apellidos:
            motivo = "Los apellidos son obligatorios"
        elif len(nombres) > 60 or len(apellidos) > 60:
            motivo = "Los nombres y apellidos no pueden superar 60 caracteres cada uno"
        elif correo and (len(correo) > 120 or not CORREO_PATRON.match(correo)):
            motivo = "El correo no tiene un formato válido"
        elif usuario and not auth.USUARIO_PATRON.match(usuario):
            motivo = "El usuario debe tener entre 3 y 30 caracteres: letras minúsculas, números, punto, guion o guion bajo"
        if motivo:
            errores.append({"fila": numero, "cedula": cedula or None, "motivo": motivo})
            continue
        vistas[cedula] = numero
        validas.append({"fila": numero, "cedula": cedula, "nombres": nombres, "apellidos": apellidos,
                        "correo": correo or None, "usuario": usuario or None})

    existentes = {
        u.cedula: u for u in db.query(AccountUser).filter(AccountUser.cedula.in_([v["cedula"] for v in validas])).all()
    } if validas else {}
    ocupados = {u.lower() for (u,) in db.query(AccountUser.username).all()} if validas else set()

    creados = matriculados_existentes = ya_matriculados = 0
    credenciales: list[dict] = []
    for v in validas:
        cuenta = existentes.get(v["cedula"])
        if cuenta is not None:
            if cuenta.role != "estudiante":
                errores.append({"fila": v["fila"], "cedula": v["cedula"],
                                "motivo": "La cédula pertenece a una cuenta que no es de estudiante"})
                continue
            student_id = auth.student_id_de_usuario(cuenta.username)
            if not db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first():
                db.add(StudentProfile(student_id=student_id, nombre=f"{v['nombres']} {v['apellidos']}"))
            if cursos.matricular(db, curso.id, student_id, commit=False):
                matriculados_existentes += 1
            else:
                ya_matriculados += 1
            continue

        # Cuenta nueva. Un usuario pedido que ya existe (de otra persona) se reemplaza por una variante.
        base = v["usuario"] or usuario_base(v["nombres"], v["apellidos"])
        usuario = base if base not in ocupados else usuario_unico(base[:26], ocupados)
        ocupados.add(usuario)
        password = generar_password()
        password_hash, password_salt = auth.create_password(password)
        student_id = auth.student_id_de_usuario(usuario)
        db.add(AccountUser(
            username=usuario, password_hash=password_hash, password_salt=password_salt, role="estudiante",
            activo=True, cedula=v["cedula"], correo=v["correo"], debe_cambiar_password=True,
        ))
        db.add(StudentProfile(student_id=student_id, nombre=f"{v['nombres']} {v['apellidos']}"))
        cursos.matricular(db, curso.id, student_id, commit=False)
        creados += 1
        credenciales.append({
            "cedula": v["cedula"], "nombres": v["nombres"], "apellidos": v["apellidos"],
            "usuario": usuario, "password": password, "curso": curso.nombre,
        })

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise RuntimeError("Hubo un conflicto al crear las cuentas (¿otra carga al mismo tiempo?). Inténtalo de nuevo")

    errores.sort(key=lambda e: e["fila"])
    return {
        "total_filas": len(filas), "creados": creados, "matriculados_existentes": matriculados_existentes,
        "ya_matriculados": ya_matriculados, "errores": errores, "_credenciales": credenciales,
    }


# ---------- credenciales de un solo uso ----------

# ponytail: en memoria de un solo proceso (igual que las salas en vivo); con varios workers habría que
# guardarlas cifradas en la BD o en Redis.
_credenciales: dict[str, dict] = {}
_candado = threading.Lock()


def _purgar_vencidas() -> None:
    ahora = datetime.utcnow()
    for clave in [k for k, v in _credenciales.items() if v["expira"] < ahora]:
        del _credenciales[clave]


def guardar_credenciales(owner_id: int, filas: list[dict]) -> str:
    with _candado:
        _purgar_vencidas()
        clave = secrets.token_urlsafe(16)
        _credenciales[clave] = {"owner_id": owner_id, "filas": filas, "expira": datetime.utcnow() + TTL_CREDENCIALES}
        return clave


def tomar_credenciales(clave: str, owner_id: int) -> Optional[list[dict]]:
    """Entrega las credenciales UNA sola vez y las borra. None si no existe, venció o no es del dueño."""
    with _candado:
        _purgar_vencidas()
        entrada = _credenciales.get(clave)
        if entrada is None or entrada["owner_id"] != owner_id:
            return None
        del _credenciales[clave]
        return entrada["filas"]


# ---------- archivos .xlsx ----------

def _libro_a_bytes(libro) -> bytes:
    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()


def construir_plantilla() -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Estudiantes"
    hoja.append(ENCABEZADOS)
    relleno = PatternFill("solid", start_color="3D6B52", end_color="3D6B52")
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center", vertical="center")
    hoja.freeze_panes = "A2"
    for letra, ancho in zip("ABCDE", (16, 26, 26, 32, 20)):
        hoja.column_dimensions[letra].width = ancho
    for fila in range(2, MAX_FILAS + 2):  # cédula como TEXTO: conserva el cero inicial
        hoja.cell(row=fila, column=1).number_format = "@"

    validaciones = [
        ("A", DataValidation(type="textLength", operator="equal", formula1="10", allow_blank=True,
                             errorTitle="Cédula", error="La cédula debe tener exactamente 10 dígitos.")),
        ("D", DataValidation(type="custom", formula1='OR(D2="",ISNUMBER(FIND("@",D2)))', allow_blank=True,
                             errorTitle="Correo", error="Escribe un correo válido (con @).")),
        ("E", DataValidation(type="textLength", operator="between", formula1="3", formula2="30", allow_blank=True,
                             errorTitle="Usuario", error="El usuario debe tener entre 3 y 30 caracteres.")),
    ]
    for letra, validacion in validaciones:
        validacion.showErrorMessage = True
        hoja.add_data_validation(validacion)
        validacion.add(f"{letra}2:{letra}{MAX_FILAS + 1}")

    ayuda = libro.create_sheet("Instrucciones")
    ayuda.column_dimensions["A"].width = 16
    ayuda.column_dimensions["B"].width = 14
    ayuda.column_dimensions["C"].width = 62
    ayuda.column_dimensions["D"].width = 32
    ayuda.append(["Carga de estudiantes por curso"])
    ayuda["A1"].font = Font(bold=True, size=14)
    ayuda.append([])
    ayuda.append(["Llena la hoja «Estudiantes» (una fila por estudiante), guarda el archivo y súbelo desde el curso."])
    ayuda.append([])
    ayuda.append(["Columna", "Obligatorio", "Formato", "Ejemplo"])
    for celda in ayuda[5]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
    for fila in (
        ["cedula", "Sí", "10 dígitos, cédula ecuatoriana válida. Si Excel quita el cero inicial, se restaura. Es la identidad del estudiante.", "1710034065"],
        ["nombres", "Sí", "Texto, máximo 60 caracteres.", "María Fernanda"],
        ["apellidos", "Sí", "Texto, máximo 60 caracteres.", "Pérez Loor"],
        ["correo", "No", "Correo electrónico válido.", "maria.perez@correo.com"],
        ["usuario", "No", "3 a 30 caracteres: letras minúsculas, números, punto, guion o guion bajo. Si lo dejas vacío (o ya está ocupado) se genera uno a partir del primer nombre y el primer apellido.", "mperez"],
    ):
        ayuda.append(fila)
    for fila in ayuda.iter_rows(min_row=6, max_row=10):
        fila[2].alignment = Alignment(wrap_text=True, vertical="top")
    ayuda.append([])
    ayuda.append(["Reglas"])
    ayuda[ayuda.max_row][0].font = Font(bold=True)
    for texto in (
        f"Máximo {MAX_FILAS} filas por archivo (también se acepta .csv con las mismas columnas).",
        "Si la cédula ya pertenece a un estudiante registrado, solo se matricula en este curso (no se crea otra cuenta).",
        "Para los estudiantes nuevos se crea la cuenta y una contraseña temporal; deberán cambiarla en su primer inicio de sesión.",
        "Las credenciales se descargan una sola vez al terminar la carga y vencen a los 30 minutos: guárdalas en un lugar seguro.",
        "Las filas con errores se informan con su número de fila y no impiden que se procesen las demás.",
        "La fila de ejemplo de esta hoja NO se importa: está aquí para que no se cargue por accidente.",
    ):
        ayuda.append([texto])
    ayuda.append([])
    ayuda.append(["Ejemplo (no se importa)"])
    ayuda[ayuda.max_row][0].font = Font(bold=True)
    ayuda.append(ENCABEZADOS)
    for celda in ayuda[ayuda.max_row]:
        celda.font = Font(bold=True)
    ayuda.append(["1710034065", "María Fernanda", "Pérez Loor", "maria.perez@correo.com", "mperez"])
    for celda in ayuda[ayuda.max_row]:
        celda.font = Font(italic=True, color="808080")
    return _libro_a_bytes(libro)


def construir_credenciales(filas: list[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Credenciales"
    hoja.append(["cedula", "nombres", "apellidos", "usuario", "contraseña temporal", "curso"])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", start_color="3D6B52", end_color="3D6B52")
    for f in filas:
        hoja.append([f["cedula"], f["nombres"], f["apellidos"], f["usuario"], f["password"], f["curso"]])
        for celda in hoja[hoja.max_row]:
            if isinstance(celda.value, str):
                celda.data_type = "s"  # texto del archivo subido: nunca se evalúa como fórmula
        hoja.cell(row=hoja.max_row, column=1).number_format = "@"
    for letra, ancho in zip("ABCDEF", (16, 24, 24, 20, 22, 28)):
        hoja.column_dimensions[letra].width = ancho
    hoja.freeze_panes = "A2"
    return _libro_a_bytes(libro)
