@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title FactureIA - Cle Groq
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set PY=.venv\Scripts\python.exe) else (set PY=py -3)
%PY% -m core.env_config --groq
echo.
echo  Verification de la cle...
%PY% -m core.diagnostic
pause
