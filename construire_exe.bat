@echo off
chcp 65001 >nul
title FactureIA - Fabrication de FactureIA.exe
cd /d "%~dp0"
echo.
echo  Fabrication de FactureIA.exe
echo  ----------------------------
echo.
if not exist ".venv\Scripts\python.exe" (
  echo  Lancez d'abord installer.bat, puis relancez ce fichier.
  pause
  exit /b 1
)

echo  1/4  Verification des bibliotheques...
".venv\Scripts\python.exe" -m pip install --only-binary=numpy,pandas,scikit-learn,scipy,matplotlib,contourpy,kiwisolver,pillow,PyQt6,cryptography -r requirements.txt >nul
if errorlevel 1 (
  echo  Echec : relancez installer.bat, puis ce fichier.
  pause
  exit /b 1
)

echo  2/4  Nettoyage des anciennes fabrications...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo  3/4  Fabrication de l'exe (5 a 10 minutes, ne fermez pas cette fenetre)...
".venv\Scripts\python.exe" -m PyInstaller main.spec --noconfirm --clean --log-level WARN
if errorlevel 1 (
  echo.
  echo  La fabrication a echoue. Envoyez une capture de cette fenetre.
  pause
  exit /b 1
)
if not exist "dist\FactureIA\FactureIA.exe" (
  echo  FactureIA.exe est introuvable apres la fabrication.
  pause
  exit /b 1
)

echo  4/4  Preparation du zip a distribuer...
copy /y ".env.example" "dist\FactureIA\.env.example" >nul
copy /y "LISEZMOI_EXE.txt" "dist\FactureIA\LISEZMOI.txt" >nul
if not exist livraison mkdir livraison
if exist "livraison\FactureIA_exe.zip" del "livraison\FactureIA_exe.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\FactureIA' -DestinationPath 'livraison\FactureIA_exe.zip' -CompressionLevel Optimal"
if errorlevel 1 (
  echo  Le zip n'a pas pu etre cree, mais l'exe est pret dans dist\FactureIA.
)

rem Votre .env (cle Groq) est copie APRES le zip : il sert a VOTRE exe
rem mais n'est jamais distribue.
if exist ".env" copy /y ".env" "dist\FactureIA\.env" >nul

echo.
echo  Termine.
echo   - Pour vous : dist\FactureIA\FactureIA.exe
echo   - A distribuer : livraison\FactureIA_exe.zip (sans votre cle ni vos donnees)
echo.
explorer "dist\FactureIA"
pause
