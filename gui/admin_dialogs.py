"""
Fenêtres d'administration :
- ChangePasswordDialog : changement de mot de passe (obligatoire si le compte
  utilise encore un mot de passe livré par défaut, comme admin123).
- UsersDialog : liste des comptes et création d'un compte (administrateur).
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from gui import theme
from gui.widgets import PasswordField, button


class ChangePasswordDialog(QDialog):
    def __init__(self, username: str, forced: bool = False, parent=None):
        super().__init__(parent)
        self.username = username
        self.forced = forced
        self.setWindowTitle("Changer le mot de passe")
        self.setMinimumWidth(440)
        if forced:
            # Pas de bouton de fermeture : le changement est obligatoire
            self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint
                                | Qt.WindowType.WindowTitleHint)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(6)
        lay.addWidget(theme.set_role(QLabel("Changer le mot de passe"), "h2"))
        if forced:
            msg = theme.set_role(QLabel(
                "Ce compte utilise un mot de passe connu ou trop court. "
                "Choisissez-en un nouveau pour continuer."), "sub")
            msg.setWordWrap(True)
            lay.addWidget(msg)
        lay.addSpacing(12)

        self.in_old = PasswordField("Mot de passe actuel")
        self.in_new = PasswordField("8 caractères, lettres et chiffres")
        self.in_conf = PasswordField("Saisissez-le à nouveau")
        for label, w in (("Mot de passe actuel", self.in_old),
                         ("Nouveau mot de passe", self.in_new),
                         ("Confirmation", self.in_conf)):
            lay.addWidget(theme.set_role(QLabel(label), "field"))
            lay.addWidget(w)
            lay.addSpacing(8)

        self.lbl_err = theme.set_role(QLabel(""), "error")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.hide()
        lay.addWidget(self.lbl_err)
        lay.addSpacing(8)

        row = QHBoxLayout()
        row.addStretch()
        if not forced:
            b = button("Annuler", "")
            b.clicked.connect(self.reject)
            row.addWidget(b)
        ok = button("Enregistrer", "primary")
        ok.clicked.connect(self._save)
        row.addWidget(ok)
        lay.addLayout(row)
        self.in_conf.returnPressed.connect(self._save)

    def _save(self):
        new = self.in_new.text()
        if new != self.in_conf.text():
            return self._err("Les deux mots de passe ne correspondent pas.")
        from utils.auth_manager import change_password
        ok, msg = change_password(self.username, self.in_old.text(), new)
        if not ok:
            return self._err(msg)
        QMessageBox.information(self, "Mot de passe", "Le mot de passe a été changé.")
        self.accept()

    def _err(self, msg: str):
        self.lbl_err.setText(msg)
        self.lbl_err.show()

    def reject(self):
        if not self.forced:
            super().reject()

    def keyPressEvent(self, e):
        if self.forced and e.key() == Qt.Key.Key_Escape:
            return
        super().keyPressEvent(e)


class UsersDialog(QDialog):
    """Comptes de l'application. Réservé aux administrateurs."""

    def __init__(self, admin_username: str, parent=None):
        super().__init__(parent)
        self.admin = admin_username
        self.setWindowTitle("Comptes utilisateurs")
        self.setMinimumSize(760, 640)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(28)

        # ── Liste ──
        left = QVBoxLayout()
        left.addWidget(theme.set_role(QLabel("Comptes"), "h2"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Identifiant", "Rôle", "État"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        left.addWidget(self.table, 1)
        self.btn_toggle = button("Activer / désactiver", "")
        self.btn_toggle.clicked.connect(self._toggle)
        left.addWidget(self.btn_toggle)
        lay.addLayout(left, 1)

        # ── Création ──
        from gui.register_window import RegisterForm
        self.form = RegisterForm(created_by=admin_username, show_back=False)
        self.form._over.setText("NOUVEAU COMPTE")
        self.form._title.setText("Créer un compte")
        self.form._title.setStyleSheet("font-size:20px;")
        self.form._sub.setText("Le compte sera de type « utilisateur ».")
        self.form.button_text = "Créer le compte"
        self.form.btn_register.setText(self.form.button_text)
        self.form.register_success.connect(self._created)
        lay.addWidget(self.form, 1)

        self._reload()

    def _reload(self):
        from core.db_manager import list_users
        users = list_users()
        self.table.setRowCount(len(users))
        for r, u in enumerate(users):
            self.table.setItem(r, 0, QTableWidgetItem(str(u["username"])))
            self.table.setItem(r, 1, QTableWidgetItem(
                "Administrateur" if u["role"] == "admin" else "Utilisateur"))
            self.table.setItem(r, 2, QTableWidgetItem("Actif" if u["actif"] else "Désactivé"))

    def _created(self, username: str):
        QMessageBox.information(self, "Compte créé",
                                f"Le compte « {username} » a été créé.")
        self._reload()

    def _toggle(self):
        row = self.table.currentRow()
        if row < 0:
            return
        username = self.table.item(row, 0).text()
        actif = self.table.item(row, 2).text() != "Actif"
        from core.db_manager import set_user_active
        ok, msg = set_user_active(username, actif, by=self.admin)
        if not ok:
            QMessageBox.warning(self, "Comptes", msg)
        self._reload()
