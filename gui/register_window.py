"""
Inscription - FactureIA Desktop

RegisterForm  : formulaire intégré à la fenêtre de connexion.
RegisterWindow: même formulaire dans une fenêtre séparée (compatibilité).
"""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gui import theme
from gui.auth_layout import AuthShell
from gui.widgets import LogoMark, PasswordField, button, text_field


class RegisterForm(QWidget):
    register_success = pyqtSignal(str)
    back = pyqtSignal()

    def __init__(self, created_by: str | None = None, show_back: bool = True):
        super().__init__()
        # created_by : administrateur connecté qui crée le compte (None pour
        # le tout premier compte, qui devient administrateur)
        self.created_by = created_by
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        over = self._over = QLabel("INSCRIPTION")
        over.setStyleSheet(f"color:{theme.BRAND}; font-size:11px; font-weight:700;")
        lay.addWidget(over)
        lay.addSpacing(10)
        title = self._title = theme.set_role(QLabel("Créer votre compte"), "h1")
        title.setStyleSheet("font-size:28px;")
        lay.addWidget(title)
        lay.addSpacing(8)
        self._sub = theme.set_role(QLabel("Quelques informations suffisent pour commencer."), "sub")
        self._sub.setWordWrap(True)
        lay.addWidget(self._sub)
        lay.addSpacing(24)

        def field(label, widget, gap=14):
            lay.addWidget(theme.set_role(QLabel(label), "field"))
            lay.addSpacing(6)
            lay.addWidget(widget)
            lay.addSpacing(gap)

        self.input_username = text_field("Choisissez un identifiant", "user")
        self.input_email = text_field("nom@entreprise.com", "mail")
        self.input_pass = PasswordField("8 caractères, lettres et chiffres")
        self.input_confirm = PasswordField("Saisissez-le à nouveau")
        field("Nom d'utilisateur", self.input_username, 12)
        field("Adresse e-mail", self.input_email, 12)
        field("Mot de passe", self.input_pass, 12)
        field("Confirmation du mot de passe", self.input_confirm, 20)

        self.button_text = "Créer mon compte"
        self.btn_register = button(self.button_text, "primary", height=46)
        self.btn_register.clicked.connect(self._handle_register)
        lay.addWidget(self.btn_register)

        lay.addSpacing(10)
        self.lbl_error = theme.set_role(QLabel(""), "error")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        lay.addWidget(self.lbl_error)
        lay.addSpacing(22)

        self._back_row = QWidget()
        row = QHBoxLayout(self._back_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(theme.set_role(QLabel("Déjà inscrit ?"), "sub"))
        btn_back = button("Se connecter", "link")
        btn_back.clicked.connect(self.back)
        row.addWidget(btn_back)
        row.addStretch()
        lay.addWidget(self._back_row)
        self._back_row.setVisible(show_back)

        # Navigation au clavier (connectée une seule fois ; l'ancienne version
        # la reconnectait à chaque redimensionnement de la fenêtre)
        self.input_username.returnPressed.connect(self.input_email.setFocus)
        self.input_email.returnPressed.connect(self.input_pass.setFocus)
        self.input_pass.returnPressed.connect(self.input_confirm.setFocus)
        self.input_confirm.returnPressed.connect(self._handle_register)

    def _handle_register(self):
        username = self.input_username.text().strip()
        email = self.input_email.text().strip()
        password = self.input_pass.text()
        confirm = self.input_confirm.text()

        if not username or not email or not password:
            return self._show_err("Tous les champs sont obligatoires.")
        if "@" not in email or "." not in email.split("@")[-1]:
            return self._show_err("L'adresse e-mail n'est pas valide.")
        from core.passwords import password_problem
        problem = password_problem(password)
        if problem:
            return self._show_err(problem)
        if password != confirm:
            self.input_confirm.clear()
            self.input_confirm.setFocus()
            return self._show_err("Les deux mots de passe ne correspondent pas.")

        self.btn_register.setEnabled(False)
        self.btn_register.setText("Création du compte…")
        try:
            from utils.auth_manager import register
            ok, error = register(username, email, password, created_by=self.created_by)
        except Exception as e:
            ok, error = False, str(e)
        self.btn_register.setEnabled(True)
        self.btn_register.setText(self.button_text)

        if not ok:
            return self._show_err(str(error))

        self.lbl_error.hide()
        for w in (self.input_username, self.input_email, self.input_pass, self.input_confirm):
            w.clear()
        self.register_success.emit(username)

    def _show_err(self, msg: str):
        self.lbl_error.setText(msg)
        self.lbl_error.show()

    def set_first_admin_mode(self):
        """Premier lancement : création du compte administrateur."""
        self._over.setText("PREMIER LANCEMENT")
        self._title.setText("Compte administrateur")
        self._sub.setText("Ce compte pourra ensuite créer les comptes des autres "
                          "utilisateurs et configurer l'envoi des e-mails.")
        self._back_row.hide()


class RegisterWindow(QWidget):
    """Fenêtre d'inscription autonome (conservée pour compatibilité)."""

    register_success = pyqtSignal(str)
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FactureIA - Créer un compte")
        self.setWindowFlags(Qt.WindowType.Window)
        self.setMinimumSize(900, 600)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        shell = AuthShell()
        root.addWidget(shell)
        host = QVBoxLayout(shell.form_host)
        host.setContentsMargins(0, 0, 0, 0)
        self.form = RegisterForm()
        host.addWidget(self.form)
        self.form.back.connect(self.close)
        self.form.register_success.connect(self._ok)
        self.showMaximized()

    def _ok(self, username: str):
        self.register_success.emit(username)
        self.close()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)
