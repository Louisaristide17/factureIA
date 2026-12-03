# -*- mode: python ; coding: utf-8 -*-
# Seul fichier spec à utiliser : pyinstaller main.spec
# (supprimez factureIA.spec, il produit le même FactureIA.exe sans aucune dépendance)
from PyInstaller.utils.hooks import collect_data_files

# ── Données à embarquer ───────────────────────────────────────────────
# - Le .env n'est PAS embarqué : il contient vos mots de passe et serait
#   lisible par toute personne qui reçoit l'exe. Placez-le à côté de
#   FactureIA.exe (main.py le lit depuis ce dossier).
# - gui/, core/, utils/ sont des paquets Python : PyInstaller les compile
#   automatiquement via les imports. Les copier en "datas" ajoutait
#   inutilement le code source en clair dans l'exe.
# - data/ n'est PLUS embarqué : la base est créée au premier lancement dans
#   %LOCALAPPDATA%\FactureIA\data (voir core/paths.py). L'ancienne base
#   embarquée contenait le hash du compte admin, extractible de l'exe.
datas = [
    ('gui/fonts', 'gui/fonts'),   # police Inter de l'interface
]

binaries = []

# ── Imports cachés (modules importés à l'intérieur de fonctions) ──────
hiddenimports = [
    'gui.splash_screen', 'gui.login_window', 'gui.main_window',
    'gui.ollama_installer_window',
    'gui.theme', 'gui.icons', 'gui.widgets', 'gui.register_window',
    'gui.auth_layout', 'core.llm_assistant', 'core.diagnostic',
    'gui.admin_dialogs', 'core.paths', 'core.passwords', 'core.secrets_store',
    # Coffre-fort Windows (mot de passe d'envoi des e-mails)
    'keyring', 'keyring.backends', 'keyring.backends.Windows',
    'win32ctypes.pywin32', 'win32ctypes.pywin32.win32cred',
    'gui.loading_screen', 'gui.chat_panel', 'gui.report_viewer',
    'PyQt6.QtSvg',
    'core.database', 'core.extractor', 'core.anomaly_detector',
    'utils.ollama_setup',
    # Data / ML
    'pandas', 'numpy',
    'sklearn', 'sklearn.utils._cython_blas',
    'matplotlib.backends.backend_agg',
    # PDF / OCR
    'pdfplumber', 'pdfminer', 'pdfminer.high_level',
    'pytesseract', 'PIL', 'PIL.Image',
    'reportlab', 'reportlab.pdfgen', 'reportlab.lib',
    # Divers
    'dotenv',
    'email.mime.multipart', 'email.mime.text', 'email.mime.base', 'email.encoders',
]

# PyQt6 et matplotlib : les « hooks » de PyInstaller embarquent déjà ce
# qu'il faut (modules utilisés, plugins Qt, polices matplotlib).
# L'ancien collect_all('PyQt6') ajoutait tout Qt (WebEngine, 3D, QML…) :
# exe de plus de 200 Mo, lent à démarrer.
datas += collect_data_files('matplotlib', includes=['mpl-data/**'])

# ── Collecte pdfplumber / pdfminer / reportlab ────────────────────────
datas += collect_data_files('pdfplumber')
datas += collect_data_files('pdfminer')
datas += collect_data_files('reportlab')

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # 'unittest' n'est plus exclu : numpy/scikit-learn l'importent au
    # démarrage, l'exclure provoque "No module named unittest" dans l'exe.
    excludes=[
        'torch', 'transformers', 'faiss', 'sentence_transformers',
        'streamlit', 'tkinter', 'IPython', 'jupyter', 'pytest',
        'matplotlib.tests', 'numpy.tests', 'sklearn.tests', 'pandas.tests',
        # Modules Qt non utilisés par FactureIA
        'PyQt6.QtWebEngineCore', 'PyQt6.QtWebEngineWidgets', 'PyQt6.QtWebEngineQuick',
        'PyQt6.QtQml', 'PyQt6.QtQuick', 'PyQt6.QtQuickWidgets', 'PyQt6.Qt3DCore',
        'PyQt6.Qt3DRender', 'PyQt6.QtMultimedia', 'PyQt6.QtMultimediaWidgets',
        'PyQt6.QtBluetooth', 'PyQt6.QtNfc', 'PyQt6.QtPositioning', 'PyQt6.QtSensors',
        'PyQt6.QtSerialPort', 'PyQt6.QtWebSockets', 'PyQt6.QtDesigner', 'PyQt6.QtHelp',
        'PyQt6.QtPdf', 'PyQt6.QtPdfWidgets', 'PyQt6.QtSql', 'PyQt6.QtTest',
        'PyQt6.QtOpenGL', 'PyQt6.QtOpenGLWidgets', 'PyQt6.QtSpatialAudio',
        'PyQt6.QtTextToSpeech', 'PyQt6.QtRemoteObjects', 'PyQt6.QtCharts',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

# Mode « dossier » : FactureIA.exe + un dossier _internal. Démarrage
# rapide (rien à décompresser à chaque lancement) et moins d'alertes
# antivirus que l'exe unique de 200 Mo.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='FactureIA',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX désactivé : il déclenche des alertes antivirus et abîme les DLL Qt.
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='FactureIA',
)
