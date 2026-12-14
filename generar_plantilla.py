"""
Script puntual para generar plantilla_carga_resultados.xlsx (NO se ejecuta en runtime,
es solo la herramienta que produjo el .xlsx commiteado). Correr: python generar_plantilla.py
"""
from pathlib import Path

from main import _construir_plantilla_resultados


if __name__ == "__main__":
    Path("plantilla_carga_resultados.xlsx").write_bytes(_construir_plantilla_resultados())
    print("plantilla_carga_resultados.xlsx generada")
