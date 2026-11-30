@echo off
setlocal
pushd "%~dp0"
if not "%~1"=="" goto backend
popd
"%~dp0INICIAR.bat"

:backend
if not exist "runtime\pythonw.exe" (
    echo O pacote esta incompleto. Extraia TODOS os arquivos do ZIP antes de abrir.
    popd
    exit /b 1
)
start "" "runtime\pythonw.exe" "server.py" %*
set "setup_coach_exit=%errorlevel%"
popd
exit /b %setup_coach_exit%
