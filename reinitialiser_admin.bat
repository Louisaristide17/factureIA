@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title FactureIA - Reinitialiser un mot de passe
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m core.reset_admin
) else (
  py -3 -m core.reset_admin
)
pause
