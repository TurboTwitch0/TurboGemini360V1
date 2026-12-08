@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "run.py" goto :missing_project
if not exist "requirements.txt" goto :missing_project

set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_URL=http://127.0.0.1:11434"
set "OLLAMA_MODEL=qwen2.5vl:3b"
set "OLLAMA_NO_CLOUD=1"
set "TURBO_PYTHON=.venv\Scripts\python.exe"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"

call :find_ollama
if defined TURBO_OLLAMA_EXE goto :check_server
echo Installing Ollama with Windows Package Manager...
where.exe winget.exe >nul 2>&1
if errorlevel 1 goto :install_failed
winget.exe install --exact --id Ollama.Ollama --source winget
if errorlevel 1 goto :install_failed
call :find_ollama
if not defined TURBO_OLLAMA_EXE goto :install_failed

:check_server
powershell.exe -NoProfile -Command "try { if ((Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2).version) { exit 0 } } catch {}; exit 1"
if not errorlevel 1 goto :check_model
echo Starting the local Ollama server...
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; Start-Process -FilePath $env:TURBO_OLLAMA_EXE -ArgumentList 'serve' -WindowStyle Hidden; $end=(Get-Date).AddSeconds(60); do { try { if ((Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2).version) { exit 0 } } catch {}; Start-Sleep -Seconds 1 } while ((Get-Date) -lt $end); exit 1"
if errorlevel 1 goto :server_failed

:check_model
"%TURBO_OLLAMA_EXE%" show "%OLLAMA_MODEL%" >nul 2>&1
if not errorlevel 1 goto :check_dashboard
echo Downloading %OLLAMA_MODEL%...
"%TURBO_OLLAMA_EXE%" pull "%OLLAMA_MODEL%"
if errorlevel 1 goto :model_failed

:check_dashboard
powershell.exe -NoProfile -Command "try { if ((Invoke-RestMethod 'http://127.0.0.1:3600/openapi.json' -TimeoutSec 2).info.title -eq 'TurboGemini360 Local Agent') { exit 0 } } catch {}; exit 1"
if errorlevel 1 goto :check_python
echo TurboGemini360 is already running at http://127.0.0.1:3600/
goto :success

:check_python
if exist "%TURBO_PYTHON%" goto :install_requirements
echo Creating the project Python environment...
py -3 -c "import sys; sys.exit(sys.version_info[:2] < (3, 10))" >nul 2>&1
if errorlevel 1 goto :use_python
py -3 -m venv .venv
if errorlevel 1 goto :venv_failed
goto :install_requirements

:use_python
python -c "import sys; sys.exit(sys.version_info[:2] < (3, 10))" >nul 2>&1
if errorlevel 1 goto :use_bundled_python
python -m venv .venv
if errorlevel 1 goto :venv_failed
goto :install_requirements

:use_bundled_python
set "TURBO_BUNDLED_PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%TURBO_BUNDLED_PYTHON%" goto :python_missing
"%TURBO_BUNDLED_PYTHON%" -c "import sys, venv; sys.exit(sys.version_info[:2] < (3, 10))" >nul 2>&1
if errorlevel 1 goto :python_missing
"%TURBO_BUNDLED_PYTHON%" -m venv .venv
if errorlevel 1 goto :venv_failed

:install_requirements
"%TURBO_PYTHON%" -c "import sys; sys.exit(sys.version_info[:2] < (3, 10))"
if errorlevel 1 goto :venv_failed
echo Checking project dependencies...
rem pip leaves requirements already satisfied by the project environment in place.
"%TURBO_PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :requirements_failed

echo Dashboard: http://127.0.0.1:3600/
echo Press Ctrl+C in this window to stop the dashboard.
"%TURBO_PYTHON%" run.py
if errorlevel 1 goto :dashboard_failed

:success
popd
exit /b 0

:find_ollama
set "TURBO_OLLAMA_EXE="
for %%P in ("%LOCALAPPDATA%\Programs\Ollama\ollama.exe" "%USERPROFILE%\AppData\Local\Programs\Ollama\ollama.exe" "%ProgramFiles%\Ollama\ollama.exe") do if not defined TURBO_OLLAMA_EXE if exist "%%~fP" set "TURBO_OLLAMA_EXE=%%~fP"
if defined TURBO_OLLAMA_EXE exit /b 0
for /f "delims=" %%P in ('where.exe ollama.exe 2^>nul') do if not defined TURBO_OLLAMA_EXE set "TURBO_OLLAMA_EXE=%%P"
exit /b 0

:missing_project
echo Place this launcher beside run.py and requirements.txt.
goto :failed
:install_failed
echo Install Ollama from https://ollama.com/download/windows and run this launcher again.
goto :failed
:server_failed
echo The Ollama API did not become ready at http://127.0.0.1:11434/.
goto :failed
:model_failed
echo The Ollama model could not be downloaded. Check the connection and free disk space.
goto :failed
:python_missing
echo Install Python 3.10 or newer for Windows, then run this launcher again.
goto :failed
:venv_failed
echo The project .venv could not be created or used with Python 3.10 or newer.
goto :failed
:requirements_failed
echo The project dependencies could not be installed. See pip output above.
goto :failed
:dashboard_failed
echo The dashboard stopped. Check the server output above.
:failed
popd
pause
exit /b 1
