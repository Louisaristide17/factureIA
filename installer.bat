@echo off
chcp 65001 >nul
title FactureIA - Installation
cd /d "%~dp0"
echo.
echo  FactureIA - Installation
echo  ------------------------
echo.

rem -- Choix de Python : 3.13, puis 3.12, 3.14, 3.15, puis la version par defaut
set "PYV="
for %%v in (3.13 3.12 3.14 3.15) do (
  if not defined PYV (
    py -%%v -c "import sys" >nul 2>nul && set "PYV=-%%v"
  )
)
if not defined PYV (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul && set "PYV=-3"
)
if not defined PYV (
  echo  Python 3.12 ou plus recent est introuvable.
  echo  Installez Python 3.13 depuis https://www.python.org/downloads/
  echo  en cochant la case "Add python.exe to PATH", puis relancez ce fichier.
  pause
  exit /b 1
)

rem -- Un ancien environnement incomplet (installation echouee) est recree
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo  Ancien environnement Python trop ancien : il est recree.
    rmdir /s /q .venv
  )
)
if exist ".venv\.installation_ok" del ".venv\.installation_ok"

if not exist ".venv\Scripts\python.exe" (
  echo  Creation de l'environnement Python...
  py %PYV% -m venv .venv
)
for /f "tokens=2" %%i in ('.venv\Scripts\python.exe --version') do set "PYVER=%%i"
echo  Python utilise : %PYVER%
echo.
echo  Installation des bibliotheques (quelques minutes la premiere fois)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
rem --only-binary : uniquement des paquets precompiles, jamais de compilation
".venv\Scripts\python.exe" -m pip install --only-binary=numpy,pandas,scikit-learn,scipy,matplotlib,contourpy,kiwisolver,pillow,PyQt6,cryptography -r requirements.txt
if errorlevel 1 (
  echo.
  echo  L'installation a echoue avec Python %PYVER%.
  echo  Installez Python 3.13 depuis https://www.python.org/downloads/
  echo  puis supprimez le dossier .venv et relancez ce fichier.
  echo  Si cela ne suffit pas, envoyez une capture de cette fenetre.
  pause
  exit /b 1
)
echo ok> ".venv\.installation_ok"
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo  Fichier .env cree. Pour l'assistant IA, lancez ensuite configurer_groq.bat.
)
echo.
echo  Installation terminee. Lancez FactureIA avec "lancer.bat".
pause
