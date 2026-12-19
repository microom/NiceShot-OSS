@echo off
setlocal
cd /d "%~dp0.." || goto failed
py -3.12 -m venv .venv || goto failed
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt || goto failed
"%PY%" -m unittest -v || goto failed
"%PY%" scripts\build.py || goto failed
start "" /wait "dist\NiceShot\NiceShot.exe" --smoke-test
if errorlevel 1 goto failed
"%PY%" scripts\build.py --portable || goto failed
start "" /wait "dist\portable\NiceShot.exe" --smoke-test
if errorlevel 1 goto failed
echo Portable: dist\portable\NiceShot.exe
echo Ready: dist\NiceShot\NiceShot.exe
pause
exit /b 0

:failed
echo Build or startup check failed. Close any running NiceShot instance and review the log above.
pause
exit /b 1
