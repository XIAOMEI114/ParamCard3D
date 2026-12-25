@echo off
setlocal
cd /d "%~dp0"
set "PORT=8765"
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( where py >nul 2>nul && set "PY=py -3" )
if not defined PY (
  echo [!] Python 3 not found. Install Python 3 or add python to PATH.
  pause
  exit /b 1
)
%PY% -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',%PORT%))==0 else 1)"
if not errorlevel 1 (
  echo [i] Port %PORT% is already in use - opening browser...
  start "" "http://127.0.0.1:%PORT%/"
  exit /b 0
)
echo [i] Starting paramcard server at http://127.0.0.1:%PORT%/ ...
%PY% server.py %PORT% --open
if errorlevel 1 pause
