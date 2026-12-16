@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

echo ========================================================================
echo   Agente Educativo Inteligente - Inicio rapido (Windows)
echo ========================================================================
echo.

REM 1. Verificar Python 3
set "PY_CMD="
python -c "import sys" >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
) else (
    py -3 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [ERROR] No se encontro Python 3 en el sistema.
    echo Descargalo desde: https://www.python.org/downloads/
    echo Durante la instalacion marca la opcion "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do echo [OK] Python detectado: %%V

REM 2. Verificar Node.js y npm
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No se encontro Node.js en el sistema.
    echo Descargalo desde: https://nodejs.org/
    echo.
    pause
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No se encontro npm en el sistema.
    echo Reinstala Node.js LTS desde: https://nodejs.org/
    echo.
    pause
    exit /b 1
)

for /f "delims=" %%V in ('node --version 2^>^&1') do echo [OK] Node.js detectado: %%V

REM 3. Crear .env desde .env.example si no existe
if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul
        echo [OK] Archivo .env creado desde .env.example.
    )
)

REM 4. Ubicar o crear entorno virtual Python (venv o .venv)
set "VENV_PY="
if exist "%CD%\venv\Scripts\python.exe" (
    set "VENV_PY=%CD%\venv\Scripts\python.exe"
    echo [OK] Entorno virtual encontrado en venv\
) else if exist "%CD%\.venv\Scripts\python.exe" (
    set "VENV_PY=%CD%\.venv\Scripts\python.exe"
    echo [OK] Entorno virtual encontrado en .venv\
) else (
    echo [..] Creando entorno virtual en venv\ ...
    %PY_CMD% -m venv venv
    if errorlevel 1 (
        echo [ERROR] No se pudo crear el entorno virtual de Python.
        echo.
        pause
        exit /b 1
    )
    set "VENV_PY=%CD%\venv\Scripts\python.exe"
    echo [OK] Entorno virtual creado en venv\
)

REM 5. Instalar o actualizar dependencias Python
echo.
echo [..] Verificando dependencias de Python (requirements.txt)...
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Fallo la instalacion de dependencias de Python.
    echo Revisa tu conexion a internet o el log anterior.
    echo.
    pause
    exit /b 1
)
echo [OK] Dependencias de Python listas.

REM 6. Instalar dependencias del Frontend
echo.
echo [..] Verificando dependencias del Frontend (frontend\package.json)...
pushd "%CD%\frontend"
call npm install --no-audit --no-fund
set "NPM_ERR=%ERRORLEVEL%"
popd
if not "%NPM_ERR%"=="0" (
    echo.
    echo [ERROR] Fallo la instalacion de dependencias de Node.js en frontend\.
    echo.
    pause
    exit /b 1
)
echo [OK] Dependencias del Frontend listas.

REM 7. Lanzar Backend y Frontend en ventanas separadas
echo.
echo [..] Iniciando Backend en http://127.0.0.1:8000 ...
start "Agente Educativo - Backend (8000)" /D "%CD%" cmd /k ""%VENV_PY%" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000"

echo [..] Iniciando Frontend en http://localhost:5173 ...
start "Agente Educativo - Frontend (5173)" /D "%CD%\frontend" cmd /k "npm run dev"

REM 8. Esperar a que Backend y Frontend respondan (hasta 20s) y abrir navegador
echo [..] Esperando a que Backend (8000) y Frontend (5173) respondan...
for /L %%I in (1,1,20) do (
    "%VENV_PY%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/info', timeout=1); urllib.request.urlopen('http://localhost:5173', timeout=1)" >nul 2>&1
    if not errorlevel 1 goto :servers_ready
    "%VENV_PY%" -c "import time; time.sleep(1)" >nul 2>&1
)
:servers_ready

start "" "http://localhost:5173"

echo.
echo ========================================================================
echo   Aplicacion iniciada correctamente
echo ========================================================================
echo   - Frontend (interfaz web):  http://localhost:5173
echo   - Backend API (Swagger):    http://127.0.0.1:8000/docs
echo   - Estado del servidor:      http://127.0.0.1:8000/api/info
echo.
echo   Datos de demostracion:
echo     Si deseas poblar cursos, usuarios y archivos de prueba, cierra
echo     primero la ventana del Backend y ejecuta cargar_datos_prueba.bat
echo.
echo   Como detener la aplicacion:
echo     Cierra las dos ventanas abiertas (Backend y Frontend).
echo ========================================================================
echo.
pause
exit /b 0
