"""
Envoi du rapport PDF au comptable – FactureIA Desktop
Fonctionnalités :
  - Envoi SMTP (Gmail / Outlook / custom) avec pièce jointe PDF
  - Corps HTML professionnel avec résumé du rapport
  - Boîte de dialogue complète : destinataire, objet, message, config SMTP
  - Sauvegarde de l'email comptable dans les paramètres DB
  - Worker thread pour ne pas bloquer l'UI
"""
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from email.mime.base      import MIMEBase
from email                import encoders
from datetime             import datetime

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTextEdit, QMessageBox,
    QFrame, QProgressBar, QCheckBox, QWidget
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui  import QColor


# ── Palette ───────────────────────────────────────────────────────────
BG     = "#F7F6F8"
CARD   = "#FFFFFF"
BORDER = "#E9E7EC"
ACCENT = "#ED0B72"
GREEN  = "#0E8A5F"
RED    = "#D92D20"
TEXT   = "#16151B"
MUTED  = "#8B8994"


# ══════════════════════════════════════════════════════════════════════
#  Corps HTML du rapport
# ══════════════════════════════════════════════════════════════════════
def _build_html_body(summary: str, sender_name: str = "FactureIA Desktop") -> str:
    """Génère un corps d'email HTML professionnel avec le résumé multi-devises."""
    now   = datetime.now().strftime("%d/%m/%Y à %H:%M")
    # Convertit le texte brut en HTML avec coloration des devises
    lines_html = []
    for line in (summary or "Voir le rapport PDF en pièce jointe.").split("\n"):
        line_esc = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Met en valeur les montants avec devise
        import re
        line_esc = re.sub(
            r"(\d[\d\s]*\s*(EUR|USD|GBP|XOF|FCFA))",
            r"<strong style='color:#16a34a'>\1</strong>",
            line_esc
        )
        # Met en valeur les étiquettes de devises entre crochets
        line_esc = re.sub(
            r"\[(EUR|USD|GBP|XOF|FCFA)\]",
            r"<span style='background:#FDEAF3;color:#C7086A;border-radius:4px;"
            r"padding:1px 6px;font-size:11px;font-weight:700'>[\1]</span>",
            line_esc
        )
        lines_html.append(line_esc)
    body_html = "<br>".join(lines_html)

    return f"""
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8">
  <style>
    body {{ font-family: 'Segoe UI', Arial, sans-serif; background:#f0f4f8;
            margin:0; padding:20px; color:#0f172a; }}
    .card {{ background:#ffffff; border-radius:12px; padding:32px 36px;
             max-width:640px; margin:0 auto;
             box-shadow:0 4px 20px rgba(0,0,0,0.08); }}
    .header {{ border-bottom:3px solid #EC089E; padding-bottom:16px; margin-bottom:24px; }}
    .logo {{ font-size:22px; font-weight:800; color:#ED0B72; }}
    h2 {{ color:#0f172a; font-size:18px; margin:0 0 8px 0; }}
    .meta {{ color:#64748b; font-size:12px; margin-bottom:20px; }}
    .summary {{ background:#FBFAFC; border-left:4px solid #EC089E;
                border-radius:0 8px 8px 0; padding:16px 20px;
                font-size:13px; line-height:1.8; color:#334155;
                font-family: 'Courier New', monospace; }}
    .footer {{ margin-top:28px; padding-top:16px; border-top:1px solid #e2e8f0;
               font-size:11px; color:#94a3b8; text-align:center; }}
    .note {{ background:#fef9c3; border-left:3px solid #ca8a04;
             padding:8px 14px; border-radius:0 6px 6px 0;
             font-size:12px; color:#92400e; margin-top:16px; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="header">
      <div class="logo">FactureIA</div>
    </div>
    <h2>Rapport des dépenses mensuelles</h2>
    <div class="meta">Généré le {now} · Multi-devises (EUR, USD, GBP, XOF)</div>
    <div class="summary">{body_html}</div>
    <div class="note">
      Les montants sont affichés dans la devise réelle de chaque facture.
      Aucune conversion de devise n'est effectuée.
    </div>
    <p style="color:#64748b;font-size:13px;margin-top:20px;">
      Le rapport PDF complet est joint à cet email.
    </p>
    <div class="footer">
      Envoyé par <strong>{sender_name}</strong> via FactureIA Desktop<br>
      Ce message est généré automatiquement – ne pas répondre directement.
    </div>
  </div>
</body>
</html>
"""


# ══════════════════════════════════════════════════════════════════════
#  Fonction d'envoi principale
# ══════════════════════════════════════════════════════════════════════
SMTP_SECRET = "SMTP_PASSWORD"


def clean_password(raw: str) -> str:
    """Retire espaces, espaces insécables et caractères invisibles qu'un
    copier-coller ajoute souvent au mot de passe d'application."""
    import unicodedata
    return "".join(ch for ch in (raw or "")
                   if not ch.isspace() and unicodedata.category(ch)[0] != "C")


def gmail_password_problem(host: str, pwd: str) -> str:
    """Un mot de passe d'application Gmail fait exactement 16 lettres."""
    if "gmail" not in (host or "").lower() and "googlemail" not in (host or "").lower():
        return ""
    if len(pwd) != 16 or not pwd.isascii() or not pwd.isalpha():
        return (f"Un mot de passe d'application Gmail fait exactement 16 lettres "
                f"(celui-ci : {len(pwd)} caractères). Recopiez-le depuis "
                "myaccount.google.com/apppasswords, ou créez-en un nouveau.")
    return ""

# Réglages proposés dans la fenêtre « Envoi des e-mails »
PROVIDERS = {
    "Gmail":            ("smtp.gmail.com", 587),
    "Outlook / Hotmail": ("smtp-mail.outlook.com", 587),
    "Orange CI":        ("smtp.orange.ci", 587),
    "Autre":            ("", 587),
}


def smtp_config() -> dict:
    """Réglages d'envoi : fenêtre de l'application d'abord, sinon .env.

    Le mot de passe est lu dans le coffre-fort Windows (core.secrets_store),
    jamais dans la base de données.
    """
    from core.secrets_store import get_secret
    try:
        from core.db_manager import get_param
    except Exception:
        get_param = lambda k, d="": d          # noqa: E731
    host = get_param("smtp_host", "") or os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = get_param("smtp_port", "") or os.getenv("SMTP_PORT", "587")
    user = get_param("smtp_user", "") or os.getenv("SMTP_USER", "")
    try:
        port = int(port)
    except (TypeError, ValueError):
        port = 587
    password = clean_password(get_secret(SMTP_SECRET))
    # Valeurs d'exemple recopiées de l'ancien .env.example : ignorées
    if set(password) <= {"x"}:
        password = ""
    if user.strip().lower() == "votre.adresse@gmail.com":
        user = ""
    return {
        "host": host.strip(),
        "port": port,
        "user": user.strip(),
        "password": password,
        "sender_name": get_param("smtp_sender_name", "") or "FactureIA Desktop",
    }


def smtp_configured() -> bool:
    c = smtp_config()
    return bool(c["host"] and c["user"] and c["password"])


def save_smtp_config(host: str, port: int, user: str, password: str | None,
                     sender_name: str = "") -> None:
    """Enregistre les réglages. password=None : on garde le mot de passe actuel."""
    from core.db_manager import set_param
    from core.secrets_store import set_secret
    if password:
        set_secret(SMTP_SECRET, clean_password(password))
    set_param("smtp_host", host.strip())
    set_param("smtp_port", str(int(port)))
    set_param("smtp_user", user.strip())
    set_param("smtp_sender_name", sender_name.strip())


EHLO_NAME = "factureia.localdomain"


class SmtpError(Exception):
    """Erreur d'envoi avec un message lisible (et l'étape qui a échoué)."""


_CONNECTION_ERRORS = (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError,
                      ssl.SSLError, ConnectionError, TimeoutError, OSError)


def _connect(host: str, port: int, user: str, password: str):
    """Une tentative : connexion chiffrée puis identification.
    Renvoie le serveur prêt à envoyer. Lève (étape, exception)."""
    context = ssl.create_default_context()
    stage = "connexion"
    server = None
    try:
        # Nom annoncé au serveur (EHLO) : par défaut Python envoie le nom de
        # l'ordinateur, qui peut contenir des accents ou des espaces sous
        # Windows ; Gmail coupe alors la connexion (« Connection
        # unexpectedly closed »). On annonce un nom neutre.
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=30, context=context,
                                      local_hostname=EHLO_NAME)
        else:
            server = smtplib.SMTP(host, port, timeout=30, local_hostname=EHLO_NAME)
            server.ehlo()
            stage = "chiffrement"
            server.starttls(context=context)     # refuse d'envoyer en clair
            server.ehlo()
        stage = "identification"
        login_once(server, user, password)
        return server
    except Exception as e:
        if server is not None:
            try:
                server.close()
            except Exception:
                pass
        e.smtp_stage = stage
        raise


def login_once(server, user: str, password: str) -> None:
    """Identification en un seul essai (AUTH PLAIN).

    smtplib.login() essaie plusieurs méthodes à la suite : après un refus
    (535), Gmail coupe la connexion au 2e essai et l'erreur réelle devient
    « Connection unexpectedly closed ». Ici, le refus remonte tel quel."""
    server.ehlo_or_helo_if_needed()
    if not server.has_extn("auth"):
        raise smtplib.SMTPNotSupportedError("Le serveur ne propose pas d'identification.")
    server.user, server.password = user, password
    server.auth("PLAIN", server.auth_plain, initial_response_ok=True)


def _alternate_port(port: int) -> int | None:
    return {587: 465, 465: 587}.get(port)


def _open_smtp(host: str, port: int, user: str, password: str):
    """Connexion avec repli automatique 587 <-> 465 si le premier port est
    coupé (antivirus, réseau qui bloque ce port). Renvoie (serveur, port)."""
    tried = []
    for p in [port] + ([_alternate_port(port)] if _alternate_port(port) else []):
        try:
            return _connect(host, p, user, password), p
        except smtplib.SMTPAuthenticationError:
            raise
        except _CONNECTION_ERRORS as e:
            tried.append((p, e))
            _log("envoi e-mail", e, f"{host}:{p} étape {getattr(e, 'smtp_stage', '?')}")
            continue
    # L'erreur la plus parlante : une coupure (antivirus) plutôt qu'un refus
    cut = [e for _, e in tried if isinstance(e, (smtplib.SMTPServerDisconnected, ssl.SSLError))]
    err = cut[0] if cut else tried[-1][1]
    raise SmtpError(_friendly_error(err, host, [p for p, _ in tried])) from err


def _log(where: str, e: Exception, detail: str = "") -> None:
    try:
        from core.llm_assistant import log_error
        log_error(f"{where} {detail}".strip(), e)
    except Exception:
        pass


def _friendly_error(e: Exception, host: str = "", ports=None) -> str:
    ports_txt = " et ".join(str(p) for p in (ports or []))
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("Mot de passe refusé par le serveur (erreur 535). Pour Gmail : "
                "utilisez un « mot de passe d'application » de 16 lettres, pas le "
                "mot de passe du compte, créé avec la même adresse que l'adresse "
                "d'envoi. Le plus simple : supprimez l'ancien sur "
                "myaccount.google.com/apppasswords, créez-en un nouveau et "
                "collez-le dans « Envoi des e-mails ».")
    if isinstance(e, smtplib.SMTPNotSupportedError):
        return "Le serveur ne propose pas de connexion chiffrée : envoi refusé."
    if isinstance(e, (smtplib.SMTPServerDisconnected, ssl.SSLError)):
        return (f"Le serveur {host} a coupé la connexion (port {ports_txt}). "
                "Cause la plus fréquente : un antivirus (Avast, AVG, Kaspersky, "
                "ESET…) qui contrôle les e-mails sortants, ou un réseau qui "
                "bloque l'envoi. Désactivez quelques minutes la protection "
                "« e-mail » de l'antivirus, ou essayez avec le partage de "
                "connexion de votre téléphone, puis cliquez sur Tester.")
    if isinstance(e, (TimeoutError, ConnectionError, OSError, smtplib.SMTPConnectError)):
        return (f"Impossible de joindre {host} (port {ports_txt}). Vérifiez "
                "Internet et l'adresse du serveur. Un pare-feu ou un antivirus "
                "peut aussi bloquer l'envoi.")
    return str(e)


def test_smtp(host: str, port: int, user: str, password: str) -> int:
    """Vérifie les réglages (connexion + identifiants). Renvoie le port qui
    fonctionne. Lève ValueError lisible."""
    try:
        server, used = _open_smtp(host, int(port), user, password)
        server.quit()
        return used
    except SmtpError as e:
        raise ValueError(str(e)) from e
    except Exception as e:
        _log("test e-mail", e)
        raise ValueError(_friendly_error(e, host, [port])) from e


def send_report(
    recipient:    str,
    pdf_path:     str,
    summary_text: str = "",
    subject:      str = "",
    sender_name:  str = "",
) -> None:
    """
    Envoie le rapport PDF par email SMTP.
    Réglages : fenêtre « Envoi des e-mails » de l'application (mot de passe
    dans le coffre-fort Windows), ou à défaut le fichier .env.
    Lève une exception en cas d'erreur.
    """
    cfg = smtp_config()
    if not cfg["host"] or not cfg["user"] or not cfg["password"]:
        raise ValueError(
            "L'envoi des e-mails n'est pas encore configuré.\n"
            "L'administrateur doit renseigner l'adresse d'envoi dans "
            "« Envoi des e-mails » (barre de gauche).")
    sender_name = sender_name or cfg["sender_name"]

    # ── Construction du message ──
    msg = MIMEMultipart("alternative")
    msg["From"]    = f"{sender_name} <{cfg['user']}>"
    msg["To"]      = recipient
    msg["Subject"] = subject or f"Rapport FactureIA – Bilan mensuel {datetime.now().strftime('%m/%Y')}"
    msg["X-Mailer"] = "FactureIA Desktop"

    # Corps texte (fallback) + HTML
    import html as _html
    plain = summary_text or "Rapport mensuel FactureIA en pièce jointe."
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(_build_html_body(summary_text, _html.escape(sender_name)), "html", "utf-8"))

    # ── Pièce jointe PDF ──
    if pdf_path and os.path.exists(pdf_path):
        with open(pdf_path, "rb") as f:
            part = MIMEBase("application", "pdf")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        fname = os.path.basename(pdf_path)
        part.add_header("Content-Disposition", "attachment", filename=fname)
        msg.attach(part)

    # ── Envoi SMTP ──
    try:
        server, used = _open_smtp(cfg["host"], cfg["port"], cfg["user"], cfg["password"])
    except SmtpError as e:
        raise ValueError(str(e)) from e
    except Exception as e:
        _log("envoi e-mail", e)
        raise ValueError(_friendly_error(e, cfg["host"], [cfg["port"]])) from e
    if used != cfg["port"]:
        try:                                  # on retient le port qui marche
            from core.db_manager import set_param
            set_param("smtp_port", str(used))
        except Exception:
            pass
    try:
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════════
#  Worker thread (envoi non-bloquant)
# ══════════════════════════════════════════════════════════════════════
class SendWorker(QThread):
    success = pyqtSignal(str)   # email destinataire
    failure = pyqtSignal(str)   # message d'erreur

    def __init__(self, recipient, pdf_path, summary, subject, sender_name):
        super().__init__()
        self.recipient   = recipient
        self.pdf_path    = pdf_path
        self.summary     = summary
        self.subject     = subject
        self.sender_name = sender_name

    def run(self):
        try:
            send_report(self.recipient, self.pdf_path,
                        self.summary, self.subject, self.sender_name)
            self.success.emit(self.recipient)
        except Exception as e:
            self.failure.emit(str(e))


# ══════════════════════════════════════════════════════════════════════
#  Boîte de dialogue professionnelle
# ══════════════════════════════════════════════════════════════════════
class EmailDialog(QDialog):
    """
    Dialogue d'envoi du rapport au comptable.
    Affiche : destinataire, objet, message personnalisé, statut d'envoi.
    """

    def __init__(self, parent=None, pdf_path: str = "", summary: str = "",
                 can_configure: bool = False):
        super().__init__(parent)
        self._can_configure = can_configure
        self.setWindowTitle("Envoyer le rapport au comptable")
        self.setFixedSize(520, 600)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.MSWindowsFixedSizeDialogHint
        )
        self._pdf_path = pdf_path or self._find_last_pdf()
        self._summary  = summary
        self._worker   = None
        self._build_ui()
        self._apply_styles()
        self._load_saved_email()
        self._check_config()

    # ── Recherche du dernier PDF ──────────────────────────────────────
    def _find_last_pdf(self) -> str:
        from core.paths import data_dir as _data_dir
        data_dir = _data_dir()
        if not os.path.exists(data_dir):
            return ""
        pdfs = sorted(
            [f for f in os.listdir(data_dir)
             if f.startswith("rapport_") and f.endswith(".pdf")],
            reverse=True
        )
        return os.path.join(data_dir, pdfs[0]) if pdfs else ""

    def _load_saved_email(self):
        """Pré-remplit l'email depuis les paramètres DB si disponible."""
        try:
            from core.db_manager import get_param
            saved = get_param("comptable_email", "")
            if saved:
                self.input_to.setText(saved)
        except Exception:
            pass

    # ── UI ────────────────────────────────────────────────────────────
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── En-tête ──
        hdr = QFrame()
        hdr.setObjectName("dlg_hdr")
        hdr.setFixedHeight(64)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(24, 0, 24, 0)
        from gui.icons import pixmap as _pm
        ico = QLabel()
        ico.setFixedSize(40, 40)
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setPixmap(_pm("mail", "#FFFFFF", 20, 1.8))
        ico.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #EC089E, stop:1 #EF0F49); border-radius:10px;")
        col = QVBoxLayout()
        col.setSpacing(1)
        t1 = QLabel("Envoyer au comptable")
        t1.setStyleSheet(f"font-size:16px; font-weight:700; color:{TEXT}; background:transparent;")
        t2 = QLabel("Rapport PDF + résumé par email")
        t2.setStyleSheet(f"font-size:11px; color:{MUTED}; background:transparent;")
        col.addWidget(t1); col.addWidget(t2)
        hl.addWidget(ico); hl.addLayout(col); hl.addStretch()
        root.addWidget(hdr)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color:{BORDER};")
        root.addWidget(sep)

        # ── Corps ──
        body = QWidget()
        body.setObjectName("dlg_body")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(24, 20, 24, 20)
        bl.setSpacing(14)

        # Destinataire
        bl.addWidget(self._lbl("Adresse email du comptable *"))
        self.input_to = QLineEdit()
        self.input_to.setPlaceholderText("comptable@entreprise.com")
        self.input_to.setObjectName("dlg_input")
        self.input_to.setFixedHeight(40)
        bl.addWidget(self.input_to)

        # Objet
        bl.addWidget(self._lbl("Objet de l'email"))
        self.input_subject = QLineEdit()
        self.input_subject.setObjectName("dlg_input")
        self.input_subject.setFixedHeight(40)
        self.input_subject.setText(
            f"Rapport FactureIA – Bilan mensuel {datetime.now().strftime('%m/%Y')}"
        )
        bl.addWidget(self.input_subject)

        # Message personnalisé
        bl.addWidget(self._lbl("Message personnalisé (optionnel)"))
        self.input_msg = QTextEdit()
        self.input_msg.setObjectName("dlg_textarea")
        self.input_msg.setFixedHeight(90)
        self.input_msg.setPlaceholderText(
            "Bonjour,\n\nVeuillez trouver ci-joint le rapport mensuel FactureIA.\n\nCordialement,"
        )
        bl.addWidget(self.input_msg)

        # Pièce jointe
        pj_row = QHBoxLayout()
        from gui.icons import pixmap as _pm2
        pj_ico = QLabel()
        pj_ico.setPixmap(_pm2("paperclip", MUTED, 16))
        pj_ico.setStyleSheet("background:transparent;")
        fname = os.path.basename(self._pdf_path) if self._pdf_path else "Aucun rapport généré"
        self.lbl_pdf = QLabel(fname)
        self.lbl_pdf.setStyleSheet(
            f"font-size:12px; color:{GREEN if self._pdf_path else RED};"
            "background:transparent;"
        )
        pj_row.addWidget(pj_ico); pj_row.addWidget(self.lbl_pdf); pj_row.addStretch()
        bl.addLayout(pj_row)

        # Sauvegarder l'email
        self.chk_save = QCheckBox("Mémoriser cet email pour les prochains envois")
        self.chk_save.setObjectName("dlg_chk")
        self.chk_save.setChecked(True)
        bl.addWidget(self.chk_save)

        # Barre de progression (cachée par défaut)
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)   # indéterminé
        self._progress.setFixedHeight(4)
        self._progress.setTextVisible(False)
        self._progress.setStyleSheet(f"""
            QProgressBar {{ background:{BORDER}; border-radius:2px; border:none; }}
            QProgressBar::chunk {{
                background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {ACCENT}, stop:1 {GREEN});
                border-radius:2px;
            }}
        """)
        self._progress.hide()
        bl.addWidget(self._progress)

        # Statut
        self._lbl_status = QLabel("")
        self._lbl_status.setObjectName("dlg_status")
        self._lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_status.setWordWrap(True)
        self._lbl_status.hide()
        bl.addWidget(self._lbl_status)

        root.addWidget(body)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color:{BORDER};")
        root.addWidget(sep2)

        # ── Boutons ──
        foot = QWidget()
        foot.setObjectName("dlg_foot")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(24, 14, 24, 14)
        fl.setSpacing(10)

        btn_cancel = QPushButton("Annuler")
        btn_cancel.setObjectName("btn_cancel")
        btn_cancel.clicked.connect(self.reject)

        self.btn_send = QPushButton("Envoyer le rapport")
        self.btn_send.setObjectName("btn_send")
        self.btn_send.setFixedHeight(42)
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.clicked.connect(self._on_send)

        self.btn_config = QPushButton("Réglages d'envoi")
        self.btn_config.setObjectName("btn_cancel")
        self.btn_config.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_config.clicked.connect(self._open_settings)
        self.btn_config.setVisible(self._can_configure)
        fl.addWidget(self.btn_config)

        fl.addStretch()
        fl.addWidget(btn_cancel)
        fl.addWidget(self.btn_send)
        root.addWidget(foot)

    def _check_config(self):
        if smtp_configured():
            c = smtp_config()
            self._show_status(f"Envoi depuis {c['user']} ({c['host']}, port {c['port']})", MUTED)
            return
        if self._can_configure:
            self._show_status("L'envoi n'est pas encore configuré : "
                              "cliquez sur « Réglages d'envoi ».", RED)
        else:
            self._show_status("L'envoi n'est pas encore configuré : "
                              "demandez à l'administrateur de FactureIA.", RED)
        self.btn_send.setEnabled(False)

    def _open_settings(self):
        if SmtpSettingsDialog(self).exec():
            self._lbl_status.hide()
            self.btn_send.setEnabled(True)
            self._check_config()

    def _lbl(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(f"font-size:12px; font-weight:600; color:{MUTED}; background:transparent;")
        return l

    # ── Logique d'envoi ───────────────────────────────────────────────
    def _on_send(self):
        email = self.input_to.text().strip()
        if not email or "@" not in email or "." not in email.split("@")[-1]:
            self._show_status("L'adresse e-mail n'est pas valide.", RED)
            return

        if not self._pdf_path or not os.path.exists(self._pdf_path):
            reply = QMessageBox.question(
                self, "Aucun PDF",
                "Aucun rapport PDF trouvé. Envoyer quand même le résumé par email ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return

        # Sauvegarde email si coché
        if self.chk_save.isChecked():
            try:
                from core.db_manager import set_param
                set_param("comptable_email", email)
            except Exception:
                pass

        # Prépare le résumé
        custom_msg = self.input_msg.toPlainText().strip()
        summary    = custom_msg if custom_msg else self._summary

        self.btn_send.setEnabled(False)
        self.btn_send.setText("Envoi en cours…")
        self._progress.show()
        self._show_status("Connexion au serveur d'envoi…", MUTED)

        self._worker = SendWorker(
            recipient   = email,
            pdf_path    = self._pdf_path,
            summary     = summary,
            subject     = self.input_subject.text().strip(),
            sender_name = "",
        )
        self._worker.success.connect(self._on_success)
        self._worker.failure.connect(self._on_failure)
        self._worker.start()

    def _on_success(self, email: str):
        self._progress.hide()
        self._show_status(f"Rapport envoyé à {email}.", GREEN)
        self.btn_send.setText("Envoyé")
        self.btn_send.setStyleSheet(
            f"background:{GREEN}; color:white; border:none; border-radius:8px;"
            "font-size:13px; font-weight:700;"
        )
        QTimer.singleShot(2000, self.accept)

    def _on_failure(self, error: str):
        self._progress.hide()
        self.btn_send.setEnabled(True)
        self.btn_send.setText("Envoyer le rapport")
        self._show_status(f"Échec de l'envoi : {error}", RED)
        QMessageBox.critical(
            self, "Erreur d'envoi",
            f"L'envoi a échoué :\n\n{error}"
        )

    def _show_status(self, msg: str, color: str):
        self._lbl_status.setText(msg)
        self._lbl_status.setStyleSheet(
            f"font-size:12px; color:{color}; background:transparent;"
        )
        self._lbl_status.show()

    # ── Styles ────────────────────────────────────────────────────────
    def _apply_styles(self):
        self.setStyleSheet(f"""
            QDialog {{ background:{BG}; }}
            QFrame#dlg_hdr {{ background:{CARD}; border-bottom:1px solid {BORDER}; }}
            QWidget#dlg_body {{ background:{BG}; }}
            QWidget#dlg_foot {{ background:{CARD}; border-top:1px solid {BORDER}; }}
            QLineEdit#dlg_input {{
                background:{CARD}; border:1px solid {BORDER};
                border-radius:8px; padding:0 12px;
                font-size:13px; color:{TEXT};
            }}
            QLineEdit#dlg_input:focus {{ border:1px solid {ACCENT}; }}
            QTextEdit#dlg_textarea {{
                background:{CARD}; border:1px solid {BORDER};
                border-radius:8px; padding:8px 12px;
                font-size:13px; color:{TEXT};
            }}
            QCheckBox#dlg_chk {{
                font-size:12px; color:{MUTED}; background:transparent;
            }}
            QPushButton#btn_send {{
                background:{ACCENT}; color:white; border:none;
                border-radius:8px; padding:0 24px;
                font-size:13px; font-weight:700; min-width:180px;
            }}
            QPushButton#btn_send:hover {{ background:#C7086A; }}
            QPushButton#btn_send:disabled {{ background:#FBD3E6; color:white; }}
            QPushButton#btn_cancel {{
                background:{CARD}; color:{TEXT};
                border:1px solid {BORDER}; border-radius:8px;
                padding:8px 20px; font-size:13px;
            }}
            QPushButton#btn_cancel:hover {{ background:#f1f5f9; }}
            QLabel {{ background:transparent; }}
        """)


# ══════════════════════════════════════════════════════════════════════
#  Réglages d'envoi (administrateur)
# ══════════════════════════════════════════════════════════════════════
class _TestWorker(QThread):
    done = pyqtSignal(str)      # '' si OK, sinon message d'erreur

    def __init__(self, host, port, user, password):
        super().__init__()
        self.args = (host, port, user, password)

    port_ok = pyqtSignal(int)

    def run(self):
        try:
            self.port_ok.emit(test_smtp(*self.args))
            self.done.emit("")
        except Exception as e:
            self.done.emit(str(e))


class SmtpSettingsDialog(QDialog):
    """Adresse d'envoi des rapports. Le mot de passe va dans le coffre-fort
    Windows ; le serveur, le port et l'adresse dans la base."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QComboBox
        from PyQt6.QtGui import QIntValidator
        from gui import theme
        from gui.widgets import PasswordField, button
        from core.secrets_store import stored_in_vault, available

        self.setWindowTitle("Envoi des e-mails")
        self.setFixedWidth(560)
        self._worker = None
        cfg = smtp_config()
        has_pwd = stored_in_vault(SMTP_SECRET)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(6)
        lay.addWidget(theme.set_role(QLabel("Envoi des e-mails"), "h2"))
        for line in ("Adresse utilisée pour envoyer les rapports au comptable.",
                     "Gmail : activez la validation en 2 étapes, puis créez un",
                     "« mot de passe d'application » (16 lettres) à l'adresse :"):
            lay.addWidget(theme.set_role(QLabel(line), "sub"))
        url = QLabel("myaccount.google.com/apppasswords")
        url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        url.setStyleSheet(f"color:{ACCENT}; font-size:12px; font-weight:600;")
        lay.addWidget(url)
        lay.addSpacing(12)

        def field(label, w):
            lay.addWidget(theme.set_role(QLabel(label), "field"))
            lay.addWidget(w)
            lay.addSpacing(8)

        self.cmb = QComboBox()
        self.cmb.addItems(list(PROVIDERS))
        field("Messagerie", self.cmb)

        row = QHBoxLayout()
        self.in_host = QLineEdit(cfg["host"])
        self.in_host.setPlaceholderText("smtp.exemple.com")
        self.in_port = QLineEdit(str(cfg["port"] or 587))
        self.in_port.setValidator(QIntValidator(1, 65535))
        self.in_port.setFixedWidth(90)
        row.addWidget(self.in_host, 1)
        row.addWidget(self.in_port)
        lay.addWidget(theme.set_role(QLabel("Serveur et port"), "field"))
        lay.addLayout(row)
        lay.addSpacing(8)

        self.in_user = QLineEdit(cfg["user"])
        self.in_user.setPlaceholderText("votre.adresse@gmail.com")
        field("Adresse e-mail d'envoi", self.in_user)

        self.in_pwd = PasswordField(
            "Laisser vide pour garder le mot de passe enregistré" if has_pwd
            else "Mot de passe d'application")
        field("Mot de passe d'application", self.in_pwd)

        self.in_name = QLineEdit(cfg["sender_name"])
        self.in_name.setPlaceholderText("FactureIA Desktop")
        field("Nom de l'expéditeur", self.in_name)

        note = theme.set_role(QLabel(
            "Le mot de passe est protégé par Windows (Gestionnaire "
            "d'identification) : il n'est écrit ni dans un fichier ni dans la base."
            if available() else
            "Coffre-fort Windows indisponible : relancez installer.bat avant "
            "d'enregistrer un mot de passe."), "caption")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addSpacing(6)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.hide()
        lay.addWidget(self.lbl_status)
        lay.addSpacing(10)

        btns = QHBoxLayout()
        self.btn_test = button("Tester", "")
        self.btn_test.clicked.connect(self._test)
        btn_cancel = button("Annuler", "")
        btn_cancel.clicked.connect(self.reject)
        self.btn_save = button("Enregistrer", "primary")
        self.btn_save.clicked.connect(self._save)
        btns.addWidget(self.btn_test)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(self.btn_save)
        lay.addLayout(btns)

        # Messagerie pré-sélectionnée d'après le serveur enregistré
        for name, (h, _p) in PROVIDERS.items():
            if h and h == cfg["host"]:
                self.cmb.setCurrentText(name)
                break
        else:
            self.cmb.setCurrentText("Autre" if cfg["host"] else "Gmail")
        self.cmb.currentTextChanged.connect(self._on_provider)
        if not cfg["host"]:
            self._on_provider(self.cmb.currentText())

    def _on_provider(self, name: str):
        host, port = PROVIDERS.get(name, ("", 587))
        if host:
            self.in_host.setText(host)
        self.in_port.setText(str(port))

    def _values(self):
        from core.secrets_store import get_secret
        host = self.in_host.text().strip()
        user = self.in_user.text().strip()
        pwd = clean_password(self.in_pwd.text())
        if not host or "." not in host:
            raise ValueError("Indiquez l'adresse du serveur d'envoi.")
        if "@" not in user or "." not in user.split("@")[-1]:
            raise ValueError("L'adresse e-mail d'envoi n'est pas valide.")
        current = clean_password(get_secret(SMTP_SECRET))
        if not pwd and not current:
            raise ValueError("Indiquez le mot de passe d'application.")
        problem = gmail_password_problem(host, pwd or current)
        if problem:
            raise ValueError(problem)
        try:
            port = int(self.in_port.text())
        except ValueError:
            raise ValueError("Le port doit être un nombre (587 en général).")
        return host, port, user, pwd or None, current

    def _status(self, msg: str, color: str):
        self.lbl_status.setText(msg)
        self.lbl_status.setStyleSheet(f"color:{color}; font-size:12px;")
        self.lbl_status.show()

    def _test(self):
        try:
            host, port, user, pwd, current = self._values()
        except ValueError as e:
            return self._status(str(e), RED)
        self.btn_test.setEnabled(False)
        self._status("Connexion au serveur…", MUTED)
        self._worker = _TestWorker(host, port, user, pwd or current)
        self._worker.port_ok.connect(lambda p: self.in_port.setText(str(p)))
        self._worker.done.connect(self._on_test)
        self._worker.start()

    def _on_test(self, err: str):
        self.btn_test.setEnabled(True)
        if err:
            self._status(err, RED)
        else:
            self._status("Connexion réussie (port " + self.in_port.text() + ") : "
                         "cliquez sur Enregistrer.", GREEN)

    def _save(self):
        try:
            host, port, user, pwd, _ = self._values()
            save_smtp_config(host, port, user, pwd, self.in_name.text())
        except (ValueError, RuntimeError) as e:
            return self._status(str(e), RED)
        self.accept()
