"""
Écran de chargement post-login – FactureIA Desktop
Le temps affiché correspond au vrai chargement du dashboard (DB + stats + graphiques).
"""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar, QApplication
from PyQt6.QtCore    import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui     import QPainter, QColor, QBrush, QPainterPath

# ── Palette ───────────────────────────────────────────────────────────
from gui import theme

S_CARD   = theme.SURFACE
S_BORDER = theme.LINE
S_ACCENT = theme.BRAND
S_GREEN  = theme.SUCCESS
S_TEXT   = theme.INK
S_MUTED  = theme.MUTED

_STEPS = [
    (15,  "Vérification du profil…"),
    (35,  "Chargement des factures…"),
    (60,  "Calcul des statistiques…"),
    (80,  "Génération des graphiques…"),
    (100, "Prêt"),
]


# ══════════════════════════════════════════════════════════════════════
#  Thread de chargement réel
# ══════════════════════════════════════════════════════════════════════
class DashboardLoader(QThread):
    """Effectue la vérification des identifiants puis le chargement du dashboard."""
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(dict)
    auth_failed = pyqtSignal(str)   # émet si authentification échoue

    def __init__(self, username: str, password: str):
        super().__init__()
        self.username = username
        self.password = password

    def run(self):
        result = {}

        # ── Étape 0 : Vérification des identifiants ───────────────────
        self.progress.emit(5, "Vérification des identifiants…")
        try:
            from utils.auth_manager import authenticate
            ok = authenticate(self.username, self.password)
        except Exception:
            ok = False
        self.password = ""          # ne reste pas en mémoire plus que nécessaire

        if not ok:
            self.auth_failed.emit("Identifiant ou mot de passe incorrect.")
            return

        self.progress.emit(15, "Vérification du profil…")
        try:
            from core.db_manager import get_user
            u = get_user(self.username)
            result["email"] = (u.get("email") or "") if u else ""
        except Exception:
            result["email"] = ""

        self.progress.emit(35, "Chargement des factures…")
        try:
            from core.db_manager import get_all_factures
            result["factures"] = get_all_factures()
        except Exception:
            result["factures"] = []

        self.progress.emit(60, "Calcul des statistiques…")
        try:
            from core.db_manager import (get_stats_dashboard,
                                         get_depenses_par_fournisseur,
                                         get_evolution_mensuelle)
            result["stats"]    = get_stats_dashboard()
            result["dep_sup"]  = get_depenses_par_fournisseur()
            result["evo"]      = get_evolution_mensuelle()
        except Exception:
            result["stats"]   = {}
            result["dep_sup"] = []
            result["evo"]     = []

        self.progress.emit(80, "Génération des graphiques…")
        try:
            import pandas as pd
            from core.aggregator import _generate_pie, generate_histogram
            dep = result.get("dep_sup", [])
            if dep:
                by_sup = pd.Series({r["fournisseur_nom"]: r["total"] for r in dep})
                now    = pd.Timestamp.now()
                result["pie_path"] = _generate_pie(by_sup, now.year, now.month)
            result["bar_path"] = generate_histogram()
        except Exception:
            result["pie_path"] = None
            result["bar_path"] = None

        self.progress.emit(100, "Prêt")
        self.finished.emit(result)


# ══════════════════════════════════════════════════════════════════════
#  Écran de chargement
# ══════════════════════════════════════════════════════════════════════
class LoadingScreen(QWidget):
    """Affiche la progression du vrai chargement. Émet `done` quand terminé."""

    done = pyqtSignal(dict)
    auth_failed = pyqtSignal(str)   # émet si authentification échoue

    def __init__(self, username: str = "", password: str = ""):
        super().__init__()
        self._username = username
        self._password = password
        self._finished = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(440, 270)
        self._build_ui()
        self._center()

    # ── UI ────────────────────────────────────────────────────────────
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        card = QWidget()
        card.setObjectName("lc_card")
        card.setStyleSheet(f"""
            QWidget#lc_card {{
                background-color: {S_CARD};
                border-radius: 14px;
                border: 1px solid {S_BORDER};
            }}
        """)
        outer.addWidget(card)

        cl = QVBoxLayout(card)
        cl.setContentsMargins(40, 34, 40, 30)
        cl.setSpacing(0)
        cl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        from gui.widgets import LogoMark
        ico = LogoMark(40)
        cl.addWidget(ico, 0, Qt.AlignmentFlag.AlignCenter)
        cl.addSpacing(10)

        greeting = f"Bienvenue, {self._username}" if self._username else "Chargement…"
        lbl_title = QLabel(greeting)
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_title.setStyleSheet(
            f"font-size:16px; font-weight:700; color:{S_TEXT}; background:transparent;"
        )
        cl.addWidget(lbl_title)
        cl.addSpacing(4)

        lbl_sub = QLabel("Préparation de votre espace…")
        lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_sub.setStyleSheet(f"font-size:11px; color:{S_MUTED}; background:transparent;")
        cl.addWidget(lbl_sub)
        cl.addSpacing(22)

        self._lbl_step = QLabel(_STEPS[0][1])
        self._lbl_step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_step.setStyleSheet(f"font-size:11px; color:{S_MUTED}; background:transparent;")
        cl.addWidget(self._lbl_step)
        cl.addSpacing(8)

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(4)
        self._bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {S_BORDER};
                border-radius: 2px;
                border: none;
            }}
            QProgressBar::chunk {{
                background: {theme.gradient_css()};
                border-radius: 2px;
            }}
        """)
        cl.addWidget(self._bar)

    # ── Logique ───────────────────────────────────────────────────────
    def start(self):
        self.show()
        self._loader = DashboardLoader(self._username, self._password)
        self._loader.progress.connect(self._on_progress)
        self._loader.finished.connect(self._on_finished)
        self._loader.auth_failed.connect(self._on_auth_failed)
        self._loader.start()

    def _on_auth_failed(self, msg: str):
        """Appelé si l'authentification échoue — ferme le loader et émet l'erreur."""
        if self._finished:
            return
        self._finished = True
        self.hide()
        self.auth_failed.emit(msg)

    def _on_progress(self, pct: int, msg: str):
        self._bar.setValue(pct)
        self._lbl_step.setText(msg)
        if pct == 100:
            self._lbl_step.setStyleSheet(
                f"font-size:12px; color:{S_GREEN}; background:transparent; font-weight:700;"
            )

    def _on_finished(self, data: dict):
        if self._finished:
            return
        self._finished = True
        # Petit délai visuel pour que "Prêt !" soit visible 400ms
        QTimer.singleShot(400, lambda: self._emit(data))

    def _emit(self, data: dict):
        self.hide()
        self.done.emit(data)

    def _center(self):
        screen = QApplication.primaryScreen().geometry()
        self.move(
            (screen.width()  - self.width())  // 2,
            (screen.height() - self.height()) // 2,
        )

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(16, 16, -16, -16)
        for i in range(8, 0, -1):
            shadow = rect.adjusted(-i, -i, i, i + 2)
            path = QPainterPath()
            path.addRoundedRect(
                float(shadow.x()), float(shadow.y()),
                float(shadow.width()), float(shadow.height()),
                14.0, 14.0
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor(0, 0, 0, 4 * i)))
            p.drawPath(path)
        p.end()
