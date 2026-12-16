@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

echo ========================================================================
echo   Agente Educativo Inteligente - Cargar datos de prueba
echo ========================================================================
echo.
echo [ADVERTENCIA] Este proceso ELIMINARA la base de datos actual (students.db)
echo               y la creara nuevamente con datos de demostracion realistas
echo               (periodos, cursos, 4 docentes, 30 estudiantes, cuestionarios,
echo               partidas y archivos en datos_prueba\).
echo.
echo [IMPORTANTE]  Si el Backend esta ejecutandose, cierra esa ventana ANTES
echo               de continuar para evitar bloqueos en students.db.
echo.

set "CONFIRMAR="
set /p "CONFIRMAR=Deseas reiniciar students.db y cargar los datos de prueba? (S/N): "
if /I not "%CONFIRMAR%"=="S" (
    echo.
    echo Operacion cancelada. No se modifico la base de datos.
    echo.
    pause
    exit /b 0
)

REM 1. Ubicar entorno virtual existente o crearlo si hace falta
set "VENV_PY="
if exist "%CD%\venv\Scripts\python.exe" (
    set "VENV_PY=%CD%\venv\Scripts\python.exe"
    goto :venv_ready
)
if exist "%CD%\.venv\Scripts\python.exe" (
    set "VENV_PY=%CD%\.venv\Scripts\python.exe"
    goto :venv_ready
)

set "PY_CMD="
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not defined PY_CMD (
    py -3 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo.
    echo [ERROR] No se encontro Python 3 en el sistema.
    echo Descargalo desde: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo.
echo [..] Creando entorno virtual en venv\ ...
%PY_CMD% -m venv venv
if errorlevel 1 (
    echo [ERROR] No se pudo crear el entorno virtual.
    echo.
    pause
    exit /b 1
)
set "VENV_PY=%CD%\venv\Scripts\python.exe"

echo [..] Instalando dependencias de Python (requirements.txt)...
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de dependencias de Python.
    echo.
    pause
    exit /b 1
)

:venv_ready
echo.
echo [..] Generando base de datos de demostracion y archivos en datos_prueba\ ...
"%VENV_PY%" generar_datos_prueba.py
if errorlevel 1 (
    echo.
    echo [ERROR] Ocurrio un error al ejecutar generar_datos_prueba.py.
    echo Verifica que la ventana del Backend este cerrada e intenta nuevamente.
    echo.
    pause
    exit /b 1
)

echo.
echo ========================================================================
echo   Credenciales de demostracion listas
echo ========================================================================
echo   Administrador:
echo     Usuario: admin              ^| Clave: changeme123 (o la de tu .env)
echo.
echo   Docentes (clave comun: Docente2026*):
echo     prof.ramirez  (Matematicas)
echo     prof.salazar  (Ciencias Naturales)
echo     prof.mendoza  (Lengua y Literatura)
echo     prof.ortega   (Programacion)
echo.
echo   Estudiantes de ejemplo (clave comun: Estud2026*):
echo     sofia.vargas, mateo.paredes, camila.torres,
echo     diego.zambrano, valentina.cevallos (30 cuentas en total)
echo.
echo   Archivos listos para pruebas de carga masiva en datos_prueba\:
echo     - importar_estudiantes_nuevos.xlsx
echo     - importar_estudiantes_nuevos.csv
echo     - importar_notas_matematicas_10A.xlsx
echo     - importar_notas_ciencias_9B.csv
echo ========================================================================
echo.
echo Ahora puedes iniciar la aplicacion ejecutando iniciar.bat
echo.
pause
exit /b 0
