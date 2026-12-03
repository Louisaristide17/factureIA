"""
Fenêtre de connexion - FactureIA Desktop

Mise en page : panneau de marque à gauche (dégradé), formulaire à droite.
Trois écrans dans la même fenêtre : connexion, inscription, chargement.
"""
import base64
import json
import os

from PyQt6.QtCore import QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QProgressBar, QStackedWidget,
    QVBoxLayout, QWidget,
)

from gui import theme
from gui.auth_layout import AuthShell
from gui.widgets import (
    BrandPanel, LogoMark, PasswordField, Spinner, button, text_field,
)

# Compatibilité avec l'ancien code qui importait ces noms
LeftPanel = BrandPanel


class LogoWidget(LogoMark):
    def __init__(self, size: int = 100, on_dark: bool = False):
        super().__init__(size)


def _data_dir() -> str:
    from core.paths import data_dir
    return data_dir()


# ══════════════════════════════════════════════════════════════════════
#  Formulaire de connexion
# ══════════════════════════════════════════════════════════════════════
class LoginFormPage(QWidget):
    go_register = pyqtSignal()
    login_ok = pyqtSignal(str)
    back = pyqtSignal()   # conservé pour compatibilité

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        over = QLabel("CONNEXION")
        over.setStyleSheet(f"color:{theme.BRAND}; font-size:11px; font-weight:700;")
        lay.addWidget(over)
        lay.addSpacing(10)
        title = theme.set_role(QLabel("Bon retour parmi nous"), "h1")
        title.setStyleSheet("font-size:28px;")
        lay.addWidget(title)
        lay.addSpacing(8)
        sub = theme.set_role(QLabel("Connectez-vous pour retrouver vos factures, "
                                    "vos rapports et votre assistant."), "sub")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(32)

        lay.addWidget(theme.set_role(QLabel("Nom d'utilisateur"), "field"))
        lay.addSpacing(6)
        self.input_user = text_field("Votre identifiant", "user")
        lay.addWidget(self.input_user)
        lay.addSpacing(18)

        lay.addWidget(theme.set_role(QLabel("Mot de passe"), "field"))
        lay.addSpacing(6)
        self.input_pass = PasswordField("Votre mot de passe")
        lay.addWidget(self.input_pass)
        lay.addSpacing(16)

        self.chk_remember = QCheckBox("Se souvenir de mon identifiant")
        self.chk_remember.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(self.chk_remember)
        lay.addSpacing(24)

        self.btn_login = button("Se connecter", "primary", height=46)
        self.btn_login.clicked.connect(self._do_login)
        lay.addWidget(self.btn_login)

        lay.addSpacing(10)
        self.lbl_err = theme.set_role(QLabel(""), "error")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.hide()
        lay.addWidget(self.lbl_err)
        lay.addSpacing(26)

        # Les comptes sont créés par l'administrateur depuis l'application
        # (plus d'inscription libre depuis l'écran de connexion).
        note = theme.set_role(QLabel("Pas encore de compte ? Demandez-le à "
                                     "l'administrateur de FactureIA."), "sub")
        note.setWordWrap(True)
        lay.addWidget(note)

        self.input_user.returnPressed.connect(self.input_pass.setFocus)
        self.input_pass.returnPressed.connect(self._do_login)
        self._load_credentials()

    # ── Connexion ────────────────────────────────────────────────────
    def _do_login(self):
        username = self.input_user.text().strip()
        password = self.input_pass.text()
        if not username or not password:
            self._show_err("Renseignez votre identifiant et votre mot de passe.")
            return
        if self.chk_remember.isChecked():
            self._save_credentials(username)
        else:
            self._clear_credentials()
        self.btn_login.setEnabled(False)
        self.btn_login.setText("Connexion…")
        self.lbl_err.hide()
        self._pending_password = password
        self.login_ok.emit(username)

    def reset_button(self):
        self.btn_login.setEnabled(True)
        self.btn_login.setText("Se connecter")

    # ── « Se souvenir de moi » ───────────────────────────────────────
    # Seul l'identifiant est mémorisé. L'ancienne version enregistrait aussi
    # le mot de passe, simplement encodé en base64 (lisible par n'importe qui).
    def _credentials_path(self) -> str:
        return os.path.join(_data_dir(), ".remember")

    def _save_credentials(self, username: str, password: str = ""):
        try:
            data = json.dumps({"u": username})
            with open(self._credentials_path(), "w", encoding="utf-8") as f:
                f.write(base64.b64encode(data.encode("utf-8")).decode("ascii"))
        except OSError:
            pass

    def _clear_credentials(self):
        try:
            if os.path.exists(self._credentials_path()):
                os.remove(self._credentials_path())
        except OSError:
            pass

    def _load_credentials(self):
        try:
            with open(self._credentials_path(), encoding="utf-8") as f:
                data = json.loads(base64.b64decode(f.read().strip()).decode("utf-8"))
        except (OSError, ValueError):
            return
        username = data.get("u", "")
        if username:
            self.input_user.setText(username)
            self.chk_remember.setChecked(True)
            if data.get("p"):
                # Ancien format : on réécrit le fichier sans le mot de passe
                self._save_credentials(username)

    def _show_err(self, msg: str):
        self.lbl_err.setText(msg)
        self.lbl_err.show()

    def clear(self):
        self.input_user.clear()
        self.input_pass.clear()
        self.lbl_err.hide()


# ══════════════════════════════════════════════════════════════════════
#  Écran de chargement après connexion
# ══════════════════════════════════════════════════════════════════════
class LoadingPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.spinner = Spinner(36)
        lay.addWidget(self.spinner, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addSpacing(28)
        self.title = theme.set_role(QLabel("Bienvenue"), "h1")
        lay.addWidget(self.title)
        lay.addSpacing(6)
        self.step = theme.set_role(QLabel("Préparation de votre espace…"), "sub")
        lay.addWidget(self.step)
        lay.addSpacing(24)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        lay.addWidget(self.bar)

    def start(self, username: str):
        self.title.setText(f"Bienvenue, {username}")
        self.step.setText("Préparation de votre espace…")
        self.bar.setValue(0)
        self.spinner.start()

    def set_progress(self, pct: int, msg: str):
        self.bar.setValue(pct)
        self.step.setText(msg)


# ══════════════════════════════════════════════════════════════════════
#  Fenêtre
# ══════════════════════════════════════════════════════════════════════
class LoginWindow(QWidget):
    """Connexion, inscription et chargement du tableau de bord."""

    login_success = pyqtSignal(str)
    login_started = pyqtSignal()   # identifiants envoyés : on peut préparer le tableau de bord

    def __init__(self):
        super().__init__()
        self.setWindowTitle("FactureIA")
        self.setWindowFlags(Qt.WindowType.Window)
        self.setMinimumSize(900, 600)
        self._preloaded_data = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self._shell = AuthShell()
        root.addWidget(self._shell)

        host = QVBoxLayout(self._shell.form_host)
        host.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        host.addWidget(self._stack)

        from gui.register_window import RegisterForm

        self._page_login = LoginFormPage()
        self._page_register = RegisterForm()
        self._page_loading = LoadingPage()
        self._stack.addWidget(self._page_login)      # 0
        self._stack.addWidget(self._page_register)   # 1
        self._stack.addWidget(self._page_loading)    # 2

        self._page_login.go_register.connect(lambda: self._stack.setCurrentIndex(1))
        self._page_login.login_ok.connect(self._on_login_ok)
        self._page_register.back.connect(lambda: self._stack.setCurrentIndex(0))
        self._page_register.register_success.connect(self._on_register_success)

        # La fenêtre est construite pendant l'écran de démarrage et affichée
        # ensuite par main.py : elle s'ouvrira agrandie.
        self.setWindowState(Qt.WindowState.WindowMaximized)

    # ── Connexion ────────────────────────────────────────────────────
    def _on_login_ok(self, username: str):
        self._stack.setCurrentIndex(2)
        self._page_loading.start(username)
        password = getattr(self._page_login, "_pending_password", "")
        from gui.loading_screen import DashboardLoader

        self._loader = DashboardLoader(username, password)
        self._page_login._pending_password = ""
        self._loader.progress.connect(self._page_loading.set_progress)
        self._loader.finished.connect(self._on_loading_finished)
        self._loader.auth_failed.connect(self._on_auth_failed)
        self._loader.start()
        # Laisse l'écran « Chargement » s'afficher, puis prépare la suite
        QTimer.singleShot(60, self.login_started.emit)

    def _on_loading_finished(self, data: dict):
        self._page_loading.spinner.stop()
        self._preloaded_data = data
        self.login_success.emit(self._loader.username)

    def _on_auth_failed(self, msg: str):
        self._page_loading.spinner.stop()
        self._stack.setCurrentIndex(0)
        self._page_login.reset_button()
        self._page_login._show_err(msg)
        self._page_login.input_pass.clear()
        self._page_login.input_pass.setFocus()

    # ── Premier lancement ────────────────────────────────────────────
    def showEvent(self, event):
        super().showEvent(event)
        self._check_first_launch()

    def _check_first_launch(self):
        """Aucun compte en base : on affiche la création du compte admin."""
        try:
            from utils.auth_manager import count_users
            try:
                nb = count_users()
            except Exception:          # table pas encore créée
                from core.database import init_db
                init_db()
                nb = count_users()
            if nb == 0:
                self._page_register.set_first_admin_mode()
                self._stack.setCurrentIndex(1)
        except Exception as e:
            print(f"[Connexion] Vérification des comptes impossible : {e}")

    # ── Inscription ──────────────────────────────────────────────────
    def _on_register_success(self, username: str):
        self._stack.setCurrentIndex(0)
        self._page_login.input_user.setText(username)
        self._page_login.input_pass.clear()
        self._page_login.input_pass.setFocus()
        self._page_login.lbl_err.hide()

    def prefill_username(self, username: str):
        self._stack.setCurrentIndex(0)
        self._page_login.input_user.setText(username)
