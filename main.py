"""
Point d'entrée – FactureIA Desktop
Séquence : QApplication → SplashScreen → (Ollama) → LoginWindow → MainWindow
"""
import sys
import os

# ── Résolution du chemin racine (fonctionne en .py et en .exe PyInstaller) ──
if getattr(sys, "frozen", False):
    # Mode .exe : data/ et .env sont à côté de l'exécutable
    ROOT_DIR = os.path.dirname(sys.executable)
else:
    ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, ROOT_DIR)
os.environ.setdefault("FACTUREIA_ROOT", ROOT_DIR)

from dotenv import load_dotenv

# Chemin explicite : sans lui, load_dotenv() cherche à partir du dossier
# courant et ne trouve pas le .env quand l'exe est lancé par double-clic.
# Complète le .env avec les réglages ajoutés dans .env.example lors d'une mise
# à jour (ex. GROQ_API_KEY), sans toucher aux valeurs déjà renseignées.
try:
    from core.env_config import sync_from_example
    sync_from_example()
except Exception:
    pass
load_dotenv(os.path.join(ROOT_DIR, ".env"))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore    import QTimer


def main():
    # ── 1. QApplication en premier (une seule instance) ──
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("FactureIA Desktop")
    app.setStyle("Fusion")

    # Thème (couleurs, police Inter, styles) commun à toutes les fenêtres
    from gui import theme
    theme.apply(app)

    # ── 2. Splash screen ──
    from gui.splash_screen import SplashScreen
    splash = SplashScreen()

    # Références conservées pour éviter que les fenêtres soient détruites
    _state = {"login": None, "main_win": None, "ollama_win": None}

    def _init_db():
        """Init DB pendant l'animation du splash."""
        try:
            from core.database import init_db
            init_db()
        except Exception as e:
            print(f"[DB] Erreur init : {e}")

    # ── Vérification d'Ollama en arrière-plan, pendant l'animation ──
    # « ollama list » peut prendre plusieurs secondes : lancé après l'écran
    # de démarrage, il laissait un moment vide avant la connexion.
    import threading
    _ollama = {"done": False, "installed": True, "model": False}

    def _check_ollama():
        try:
            from utils.ollama_setup import (
                is_ollama_installed, is_model_available, start_ollama_server,
            )
            _ollama["installed"] = is_ollama_installed()
            if _ollama["installed"]:
                _ollama["model"] = is_model_available()
                if _ollama["model"]:
                    start_ollama_server()
        except Exception as e:
            print(f"[Ollama] Vérification impossible : {e}")
        finally:
            _ollama["done"] = True

    threading.Thread(target=_check_ollama, daemon=True).start()

    def _build_login():
        """Construit la page de connexion (cachée) avant la fin de l'animation."""
        if _state["login"] is not None:
            return
        from gui.login_window import LoginWindow

        login = LoginWindow()
        _state["login"] = login

        def _build_main():
            """Construit le tableau de bord (caché) pendant la vérification
            des identifiants, pour qu'il s'affiche sans temps mort."""
            if _state["main_win"] is None:
                from gui.main_window import MainWindow
                _state["main_win"] = MainWindow()

        def on_login_success(username: str):
            data = getattr(login, "_preloaded_data", {})
            _build_main()
            main_win = _state["main_win"]
            main_win.set_user_preloaded(username, data)
            # Le tableau de bord s'ouvre AVANT la fermeture de la connexion :
            # aucun écran vide entre les deux.
            main_win.showMaximized()
            main_win.raise_()
            main_win.activateWindow()
            login.close()

        login.login_started.connect(_build_main)
        login.login_success.connect(on_login_success)

    def _start_login():
        _build_login()
        _state["login"].show()
        _state["login"].raise_()

    def on_splash_done():
        """Début du fondu de l'écran de démarrage : la connexion s'affiche
        dessous, sans temps mort."""
        # Premier lancement sans Ollama : on propose l'installation.
        # (Ollama est facultatif quand la clé Groq est configurée.)
        if (_ollama["done"] and not (_ollama["installed"] and _ollama["model"])
                and not os.getenv("GROQ_API_KEY")):
            from gui.ollama_installer_window import OllamaInstallerWindow
            installer_win = OllamaInstallerWindow()
            _state["ollama_win"] = installer_win

            def on_install_done(success: bool):
                if success:
                    try:
                        from utils.ollama_setup import start_ollama_server
                        start_ollama_server()
                    except Exception as e:
                        print(f"[Ollama] Démarrage impossible : {e}")
                _start_login()

            installer_win.done.connect(on_install_done)
            installer_win.start()
            return
        _start_login()

    splash.prepare_next.connect(_build_login)
    splash.loading_done.connect(on_splash_done)

    # Init DB 100 ms après le démarrage
    QTimer.singleShot(100, _init_db)

    splash.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
