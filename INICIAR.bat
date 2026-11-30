@echo off
setlocal
pushd "%~dp0"
if not "%~1"=="" goto backend
if not exist "desktop\SetupCoach.exe" goto missing_host
start "" "%~dp0desktop\SetupCoach.exe"
set "setup_coach_exit=%errorlevel%"
if not "%setup_coach_exit%"=="0" (
    set "setup_coach_error=O host desktop nao pode ser iniciado. Verifique desktop\SetupCoach.exe."
    goto report_host_error
)
popd
exit /b %setup_coach_exit%

:missing_host
set "setup_coach_exit=1"
set "setup_coach_error=Host desktop ausente: desktop\SetupCoach.exe. Restaure o executavel desta pasta."

:report_host_error
echo %setup_coach_error% 1>&2
set "setup_coach_logs=%LOCALAPPDATA%\SetupCoach-Logs"
if not exist "%setup_coach_logs%\." mkdir "%setup_coach_logs%" 2>nul
>>"%setup_coach_logs%\desktop-startup.log" echo %date% %time% %setup_coach_error%
start "" "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -WindowStyle Hidden -Command "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show($env:setup_coach_error,'Setup Coach')"
popd
exit /b %setup_coach_exit%

:backend
if not exist "runtime\python.exe" (
    echo O pacote esta incompleto. Extraia TODOS os arquivos do ZIP antes de abrir.
    popd
    exit /b 1
)
"runtime\python.exe" "server.py" %*
set "setup_coach_exit=%errorlevel%"
if not "%setup_coach_exit%"=="0" echo O aplicativo nao conseguiu iniciar.
popd
exit /b %setup_coach_exit%
