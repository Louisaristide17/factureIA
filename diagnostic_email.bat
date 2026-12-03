@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title FactureIA - Diagnostic de l envoi des e-mails
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m core.diagnostic_email
) else (
  py -3 -m core.diagnostic_email
)
pause
