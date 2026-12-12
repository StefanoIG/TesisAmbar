"""
Script puntual para generar plantilla_carga_resultados.xlsx (NO se ejecuta en runtime,
es solo la herramienta que produjo el .xlsx commiteado). Correr: python generar_plantilla.py
"""
import openpyxl

COLUMNAS = ["student_id", "nombre", "materia", "tema", "puntaje", "tiempo_respuesta", "errores", "fecha"]
EJEMPLOS = [
    ["A01", "Juan Pérez", "Matemáticas", "Ecuaciones", 85, 42.5, "", ""],
    ["A02", "Ana Gómez", "Matemáticas", "Ecuaciones", 63, 58.0, "Signos, Despeje", "2024-03-15"],
    ["A03", "Luis Torres", "Historia", "Revolución Francesa", 91, 30.2, "", ""],
]

wb = openpyxl.Workbook()
hoja = wb.active
hoja.title = "carga_resultados"
hoja.append(COLUMNAS)
for fila in EJEMPLOS:
    hoja.append(fila)

wb.save("plantilla_carga_resultados.xlsx")
print("plantilla_carga_resultados.xlsx generada")
