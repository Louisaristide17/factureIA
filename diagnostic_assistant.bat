@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title FactureIA - Diagnostic de l'assistant
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m core.diagnostic
) else (
  py -3 -m core.diagnostic
)
pause
