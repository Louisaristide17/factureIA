"""
Fenêtre principale – FactureIA Desktop
Design : sidebar gauche + dashboard avec KPI cards, graphiques, tableau.
"""
import os

# ── Chemin DATA résolu une seule fois depuis ce fichier ───────────────
_GUI_DIR  = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.environ.get("FACTUREIA_ROOT") or os.path.normpath(os.path.join(_GUI_DIR, ".."))
from core.paths import data_dir as _data_dir
DATA_DIR  = _data_dir()
CSV_PATH  = os.path.join(DATA_DIR, "invoices_db.csv")

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QListWidget, QListWidgetItem,
    QFileDialog, QMessageBox, QComboBox, QSpinBox,
    QFrame, QStackedWidget, QScrollArea, QSizePolicy,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QFont, QColor, QIcon

from gui.chat_panel import ChatPanel
from gui.report_viewer import ReportViewer

# ── Thème ──────────────────────────────────────────────────────────────
from gui import theme
import functools


def _batched(attr: str):
    """Remplit le tableau self.<attr> d'un bloc (voir widgets.table_batch)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(self, *a, **k):
            table = getattr(self, attr, None)
            if table is None:
                return fn(self, *a, **k)
            with table_batch(table):
                return fn(self, *a, **k)
        return wrapper
    return deco
from gui.icons import icon, pixmap
from gui.widgets import (
    Avatar, Badge, Card, ChartView, LogoMark, Notice, button, icon_button,
    page_header, search_field, setup_date_field, table_batch,
)

BG_MAIN   = theme.PAPER
BG_SIDE   = theme.SIDEBAR
BG_CARD   = theme.SURFACE
BG_TABLE  = theme.SURFACE
BORDER    = theme.LINE
ACCENT    = theme.BRAND
GREEN     = theme.SUCCESS
ORANGE    = theme.WARNING
RED       = theme.DANGER
TEXT      = theme.INK
TEXT_SUB  = theme.INK_2
TEXT_MUTED= theme.MUTED
SIDE_W    = 248

DROP_HINT = "Déposez vos factures ici"


def _safe_dirname(nom: str) -> str:
    """Nom de dossier sûr pour un fournisseur (pas de « .. » ni de séparateur)."""
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in str(nom))
    safe = safe.strip(" ._")[:80]
    return safe or "Inconnu"


_CSV_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(v):
    """Empêche Excel d'interpréter une valeur texte comme une formule."""
    if isinstance(v, str) and v.startswith(_CSV_FORMULA):
        return "'" + v
    return v


def _style_table(t: QTableWidget):
    """Apparence commune des tableaux : lignes aérées, pas de quadrillage."""
    t.setShowGrid(False)
    t.setFrameShape(QFrame.Shape.NoFrame)
    t.verticalHeader().setDefaultSectionSize(46)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    t.setWordWrap(False)


# ══════════════════════════════════════════════════════════════════════
#  Composants réutilisables
# ══════════════════════════════════════════════════════════════════════

class KpiCard(QFrame):
    """Indicateur : libellé, pictogramme et valeur. `hero=True` : fond dégradé."""

    def __init__(self, icon_name: str, value: str, label: str, hero: bool = False):
        super().__init__()
        self.setObjectName("kpi_hero" if hero else "kpi_card")
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(0)

        top = QHBoxLayout()
        self.sub_lbl = QLabel(label)
        self.sub_lbl.setObjectName("kpi_label")
        top.addWidget(self.sub_lbl)
        top.addStretch()
        chip = QLabel()
        chip.setObjectName("kpi_chip")
        chip.setFixedSize(32, 32)
        chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip.setPixmap(pixmap(icon_name, "#FFFFFF" if hero else theme.BRAND, 17, 1.8))
        top.addWidget(chip)
        lay.addLayout(top)
        lay.addStretch()

        self.val_lbl = QLabel(value)
        self.val_lbl.setObjectName("kpi_value")
        lay.addWidget(self.val_lbl)

    def update_value(self, value: str):
        self.val_lbl.setText(value)


class SideButton(QPushButton):
    """Bouton de navigation de la barre latérale."""

    def __init__(self, icon_name: str, label: str):
        super().__init__(label)
        self.setCheckable(True)
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("side_btn")
        self.setIcon(icon(icon_name, theme.SIDEBAR_TEXT, 18, active_color="#FFFFFF"))
        self.setIconSize(QSize(18, 18))


class SectionCard(Card):
    """Carte blanche avec titre (compatibilité avec l'ancien nom)."""

    def __init__(self, title: str = "", subtitle: str = ""):
        super().__init__(title, subtitle)


class DropZone(QListWidget):
    files_dropped = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("drop_zone")
        self.setIconSize(QSize(18, 18))
        self.setSpacing(2)
        self._hover = False

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            self._hover = True
            self.viewport().update()
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._hover = False
        self.viewport().update()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e: QDropEvent):
        self._hover = False
        self.viewport().update()
        paths = [u.toLocalFile() for u in e.mimeData().urls()
                 if u.toLocalFile().lower().endswith(('.pdf', '.jpg', '.jpeg', '.png'))]
        if paths:
            self.files_dropped.emit(paths)
        e.acceptProposedAction()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count():
            return
        from PyQt6.QtGui import QPainter
        from PyQt6.QtCore import QRect
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.viewport().rect()
        cx = r.center().x()
        top = r.center().y() - 40
        chip = QRect(cx - 22, top, 44, 44)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BRAND_SOFT))
        p.drawRoundedRect(chip, 12, 12)
        p.drawPixmap(cx - 11, top + 11, pixmap("upload", theme.BRAND, 22, 1.8))
        f = p.font()
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.INK))
        p.drawText(QRect(r.left(), top + 56, r.width(), 22),
                   Qt.AlignmentFlag.AlignCenter,
                   "Relâchez pour importer" if self._hover else DROP_HINT)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRect(r.left(), top + 80, r.width(), 20),
                   Qt.AlignmentFlag.AlignCenter,
                   "PDF, JPG ou PNG  ·  plusieurs fichiers à la fois")
        p.end()


# ══════════════════════════════════════════════════════════════════════
#  Fenêtre principale
# ══════════════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("FactureIA Desktop")
        self.setMinimumSize(1200, 750)
        self._loaded_files: list = []
        self._current_user: str = ""
        self._build_ui()
        self._apply_styles()

    def set_user(self, username: str, email: str = ""):
        self._current_user  = username
        self._current_email = email
        self.setWindowTitle(f"FactureIA Desktop – {username}")
        self.lbl_username.setText(username)

        # Initiale dans l'avatar
        initiale = username[0].upper() if username else "?"
        self.avatar_lbl.setText(initiale)

        # Email : depuis SQLite en priorité
        if not email:
            try:
                from core.db_manager import get_user
                u = get_user(username)
                email = (u.get("email") or "") if u else ""
            except Exception:
                pass

        self.lbl_user_email.setText(email if email else "–")
        self.lbl_greeting.setText(f"Bonjour {username}, voici l'état de vos factures.")

        if hasattr(self, "_chat_panel"):
            self._chat_panel.set_username(username)
        self._apply_role()
        self._refresh_dashboard()
        self._reload_result_table()
        if hasattr(self, "_combo_dossiers"):
            self._reload_dossiers()

    # ── Compte / administration ─────────────────────────────────────
    def _is_admin(self) -> bool:
        try:
            from utils.auth_manager import is_admin
            return is_admin(self._current_user)
        except Exception:
            return False

    def _apply_role(self):
        admin = self._is_admin()
        self._btn_users.setVisible(admin)
        self._btn_smtp.setVisible(admin)

    def _check_forced_password(self):
        from utils.auth_manager import must_change_password
        if must_change_password(self._current_user):
            from gui.admin_dialogs import ChangePasswordDialog
            ChangePasswordDialog(self._current_user, forced=True, parent=self).exec()

    def _change_password(self):
        from gui.admin_dialogs import ChangePasswordDialog
        ChangePasswordDialog(self._current_user, parent=self).exec()

    def _open_users(self):
        if not self._is_admin():
            return
        from gui.admin_dialogs import UsersDialog
        UsersDialog(self._current_user, parent=self).exec()

    def _open_smtp_settings(self):
        if not self._is_admin():
            return
        from utils.email_sender import SmtpSettingsDialog
        SmtpSettingsDialog(self).exec()

    def set_user_preloaded(self, username: str, data: dict):
        """Applique les données pré-chargées par DashboardLoader — aucun appel DB supplémentaire."""
        self._current_user  = username
        self._current_email = data.get("email", "")
        self.setWindowTitle(f"FactureIA Desktop – {username}")
        self.lbl_username.setText(username)
        self.avatar_lbl.setText(username[0].upper() if username else "?")
        self.lbl_user_email.setText(self._current_email or "–")
        self.lbl_greeting.setText(f"Bonjour {username}, voici l'état de vos factures.")

        if hasattr(self, "_chat_panel"):
            self._chat_panel.set_username(username)
        self._apply_role()
        QTimer.singleShot(300, self._check_forced_password)

        # Données de base toujours chargées
        self._all_result_rows = data.get("factures", [])

        # Si un dossier était sélectionné (persisté), on filtre directement
        # sans jamais afficher les stats globales
        if getattr(self, "_dash_dossier_id", None):
            self._refresh_dashboard()
            self._apply_result_filter()
            return

        # ── Pas de dossier sélectionné : affiche les données globales pré-chargées ──
        stats = data.get("stats", {})
        if stats:
            self.kpi_count.update_value(str(stats.get("nb_factures", 0)))
            self.kpi_ttc.update_value(f"{stats.get('total_ttc', 0):,.0f}".replace(",", " "))
            self.kpi_ht.update_value(f"{stats.get('total_ht', 0):,.0f}".replace(",", " "))
            self.kpi_anomaly.update_value(str(stats.get("nb_anomalies", 0)))

        # ── Graphique camembert ──
        pie_path = data.get("pie_path")
        if pie_path and os.path.exists(pie_path):
            self._set_chart(self.lbl_pie, pie_path, 560)
        else:
            self.lbl_pie.clear()
            self.lbl_pie.setText("Aucune donnée pour le moment")

        # ── Histogramme ──
        bar_path = data.get("bar_path")
        if bar_path and os.path.exists(bar_path):
            self._set_chart(self.lbl_bar, bar_path, 560, 0.40)
        else:
            self.lbl_bar.clear()
            self.lbl_bar.setText("Aucune donnée pour le moment")

        # ── Tableaux ──
        self._all_dash_rows = data.get("factures", [])
        if hasattr(self, "_filter_devise"):
            self._update_devise_filters(self._all_dash_rows)
        if hasattr(self, "_kpi_devise_combo"):
            self._update_kpi_devise_combo(self._all_dash_rows)
        self._apply_dash_filter()
        self._apply_result_filter()

    # ──────────────────────────────────────────────────────────────────
    #  Construction UI
    # ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # Initialise les IDs de dossier depuis la persistance AVANT la construction des pages
        try:
            from core.db_manager import get_param
            saved_dash = get_param("dash_dossier_id", "")
            self._dash_dossier_id: int | None = int(saved_dash) if saved_dash.isdigit() else None
        except Exception:
            self._dash_dossier_id = None
        self._active_dossier_id: int | None = None

        h.addWidget(self._build_sidebar())

        # Zone de contenu (pages empilées)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_page_factures())    # 0
        self.stack.addWidget(self._build_page_dashboard())   # 1
        self.stack.addWidget(self._build_page_rapports())    # 2
        self._chat_panel = ChatPanel()
        self.stack.addWidget(self._chat_panel)               # 3
        self.stack.addWidget(self._build_page_fournisseurs()) # 4
        h.addWidget(self.stack)

        # Charge les dossiers une seule fois, après que toutes les pages sont construites
        self._reload_dossiers()

    # ── Sidebar ───────────────────────────────────────────────────────
    def _build_sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(SIDE_W)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(14, 20, 14, 14)
        lay.setSpacing(2)

        # Marque
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        brand.addWidget(LogoMark(32))
        col = QVBoxLayout()
        col.setSpacing(0)
        name = QLabel("FactureIA")
        name.setObjectName("side_brand")
        sub = QLabel("Gestion des factures")
        sub.setObjectName("side_brand_sub")
        col.addWidget(name)
        col.addWidget(sub)
        brand.addLayout(col)
        brand.addStretch()
        lay.addLayout(brand)
        lay.addSpacing(30)

        cap = QLabel("MENU")
        cap.setObjectName("side_caption")
        lay.addWidget(cap)
        lay.addSpacing(6)

        # Navigation
        self._nav_btns: list[SideButton] = []
        nav_items = [
            ("invoice",   "Factures",        0),
            ("dashboard", "Tableau de bord", 1),
            ("report",    "Rapports",        2),
            ("assistant", "Assistant",       3),
        ]
        for icon_name, label, idx in nav_items:
            btn = SideButton(icon_name, label)
            btn.clicked.connect(lambda _, i=idx, b=btn: self._nav_to(i, b))
            lay.addWidget(btn)
            self._nav_btns.append(btn)
        self._nav_btns[0].setChecked(True)

        self._btn_fournisseurs = SideButton("suppliers", "Fournisseurs")
        self._btn_fournisseurs.clicked.connect(
            lambda: self._nav_to(4, self._btn_fournisseurs)
        )
        self._btn_fournisseurs.clicked.connect(self._refresh_fournisseurs)
        lay.addWidget(self._btn_fournisseurs)

        lay.addStretch()

        # Compte et administration
        cap2 = QLabel("COMPTE")
        cap2.setObjectName("side_caption")
        lay.addWidget(cap2)
        lay.addSpacing(6)
        self._btn_password = SideButton("lock", "Mot de passe")
        self._btn_users = SideButton("user", "Comptes utilisateurs")
        self._btn_smtp = SideButton("mail", "Envoi des e-mails")
        for b, slot in ((self._btn_password, self._change_password),
                        (self._btn_users, self._open_users),
                        (self._btn_smtp, self._open_smtp_settings)):
            b.setCheckable(False)
            b.clicked.connect(slot)
            lay.addWidget(b)
        self._btn_users.hide()
        self._btn_smtp.hide()
        lay.addSpacing(10)

        # Profil utilisateur
        user_w = QFrame()
        user_w.setObjectName("user_area")
        ul = QHBoxLayout(user_w)
        ul.setContentsMargins(10, 10, 8, 10)
        ul.setSpacing(10)

        self.avatar_lbl = Avatar("?", 34)
        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        self.lbl_username = QLabel("–")
        self.lbl_username.setObjectName("side_user")
        self.lbl_user_email = QLabel("–")
        self.lbl_user_email.setObjectName("side_email")
        self.lbl_user_email.setMinimumWidth(0)
        self.lbl_user_email.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info_col.addWidget(self.lbl_username)
        info_col.addWidget(self.lbl_user_email)

        btn_logout = QPushButton()
        btn_logout.setObjectName("btn_logout")
        btn_logout.setIcon(icon("logout", theme.SIDEBAR_TEXT, 18))
        btn_logout.setFixedSize(32, 32)
        btn_logout.setToolTip("Se déconnecter")
        btn_logout.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_logout.clicked.connect(self._logout)

        ul.addWidget(self.avatar_lbl)
        ul.addLayout(info_col, 1)
        ul.addWidget(btn_logout)
        lay.addWidget(user_w)
        return side

    # ── Page Dashboard ────────────────────────────────────────────────
    def _build_page_dashboard(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget()
        page.setObjectName("page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 32, 36, 32)
        lay.setSpacing(20)

        # En-tête
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        self.lbl_datetime = theme.set_role(QLabel(""), "overline")
        lbl_title = theme.set_role(QLabel("Tableau de bord"), "h1")
        self.lbl_greeting = theme.set_role(QLabel("Bonjour"), "sub")
        title_col.addWidget(self.lbl_datetime)
        title_col.addWidget(lbl_title)
        title_col.addWidget(self.lbl_greeting)
        hdr.addLayout(title_col)
        hdr.addStretch()
        btn_import = button("Importer des factures", "primary", "upload", height=38)
        btn_import.clicked.connect(lambda: self._nav_to(0, self._nav_btns[0]))
        hdr.addWidget(btn_import, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(hdr)

        from PyQt6.QtCore import QTimer as _QTimer
        self._clock_timer = _QTimer()
        self._clock_timer.setInterval(15000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()
        self._update_clock()

        # ── Barre de contrôle : dossier + devise ─────────────────────
        kpi_header = QHBoxLayout()
        kpi_header.setSpacing(8)
        kpi_header.addWidget(theme.set_role(QLabel("Dossier"), "caption"))
        self._dash_dossier_combo = QComboBox()
        self._dash_dossier_combo.setMinimumWidth(200)
        self._dash_dossier_combo.setToolTip("Filtrer le tableau de bord par dossier")
        self._dash_dossier_combo.currentIndexChanged.connect(self._on_dash_dossier_changed)
        kpi_header.addWidget(self._dash_dossier_combo)
        kpi_header.addSpacing(12)
        kpi_header.addWidget(theme.set_role(QLabel("Devise"), "caption"))
        self._kpi_devise_combo = QComboBox()
        self._kpi_devise_combo.addItem("Toutes devises")
        self._kpi_devise_combo.addItems(["EUR", "USD", "GBP", "XOF"])
        self._kpi_devise_combo.setMinimumWidth(150)
        self._kpi_devise_combo.currentIndexChanged.connect(self._update_kpi_by_devise)
        kpi_header.addWidget(self._kpi_devise_combo)
        kpi_header.addStretch()
        lay.addLayout(kpi_header)

        # Indicateurs
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(16)
        self.kpi_ttc     = KpiCard("wallet",  "0", "Total TTC", hero=True)
        self.kpi_ht      = KpiCard("layers",  "0", "Total HT")
        self.kpi_count   = KpiCard("invoice", "0", "Factures importées")
        self.kpi_anomaly = KpiCard("alert",   "0", "Anomalies détectées")
        for k in [self.kpi_ttc, self.kpi_ht, self.kpi_count, self.kpi_anomaly]:
            kpi_row.addWidget(k)
        lay.addLayout(kpi_row)

        # Graphiques
        charts_row = QHBoxLayout()
        charts_row.setSpacing(16)

        self._card_pie = SectionCard("Dépenses par fournisseur", "Répartition du montant TTC")
        self.lbl_pie = ChartView()
        self._card_pie.body().addWidget(self.lbl_pie)
        charts_row.addWidget(self._card_pie, 1)

        self._card_bar = SectionCard("Évolution mensuelle", "Montant TTC par mois")
        self.lbl_bar = ChartView()
        self._card_bar.body().addWidget(self.lbl_bar)
        self._card_bar.body().addStretch()
        charts_row.addWidget(self._card_bar, 1)
        lay.addLayout(charts_row)

        # Tableau dernières factures
        card_table = SectionCard("Dernières factures importées")
        btn_voir = button("Voir toutes les factures", "link")
        btn_voir.clicked.connect(lambda: self._nav_to(0, self._nav_btns[0]))
        card_table.add_action(btn_voir)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        from PyQt6.QtWidgets import QDateEdit
        from PyQt6.QtCore import QDate

        self._filter_nom = search_field("Rechercher un fournisseur")
        self._filter_nom.textChanged.connect(self._apply_dash_filter)

        self._filter_date = QDateEdit()
        setup_date_field(self._filter_date, allow_clear=True)
        self._filter_date.setSpecialValueText("Toutes les dates")
        self._filter_date.setDate(QDate(1900, 1, 1))
        self._filter_date.setMinimumDate(QDate(1900, 1, 1))
        self._filter_date.setMaximumDate(QDate(9999, 12, 31))
        self._filter_date.setDisplayFormat("dd/MM/yyyy")
        self._filter_date.setMinimumWidth(140)
        self._filter_date.dateChanged.connect(self._apply_dash_filter)
        self._filter_date_active = False
        self._filter_date.dateChanged.connect(
            lambda d: setattr(self, "_filter_date_active", d != QDate(1900, 1, 1))
        )

        self._filter_devise = QComboBox()
        self._filter_devise.addItem("Toutes devises")
        self._filter_devise.addItems(["EUR", "USD", "GBP", "XOF"])
        self._filter_devise.setMinimumWidth(140)
        self._filter_devise.currentIndexChanged.connect(self._apply_dash_filter)

        btn_reset = button("Réinitialiser", "ghost", "close")
        btn_reset.clicked.connect(self._reset_dash_filter)

        filter_row.addWidget(self._filter_nom, 2)
        filter_row.addWidget(self._filter_date)
        filter_row.addWidget(self._filter_devise)
        filter_row.addWidget(btn_reset)
        filter_row.addStretch(1)
        card_table.body().addLayout(filter_row)

        self.dash_table = QTableWidget(0, 6)
        self.dash_table.setHorizontalHeaderLabels(
            ["Fournisseur", "Date", "Fichier", "Montant HT", "Montant TTC", "Statut"]
        )
        self.dash_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.dash_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.dash_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.dash_table.setColumnWidth(5, 150)
        self.dash_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dash_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dash_table.verticalHeader().setVisible(False)
        self.dash_table.setObjectName("dash_table")
        self.dash_table.setMinimumHeight(260)
        _style_table(self.dash_table)
        card_table.body().addWidget(self.dash_table)
        lay.addWidget(card_table)

        scroll.setWidget(page)
        return scroll

    # ── Page Factures ─────────────────────────────────────────────────
    def _build_page_factures(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 32, 36, 32)
        lay.setSpacing(20)

        hdr_row, _ = page_header(
            "Factures", "Importez, classez et contrôlez vos factures fournisseurs.")
        lay.addLayout(hdr_row)

        # ── Dossier + import, côte à côte ─────────────────────────────
        top_row = QHBoxLayout()
        top_row.setSpacing(16)

        card_dossier = SectionCard("Dossier de classement",
                                   "Les factures importées y seront rangées.")
        self._combo_dossiers = QComboBox()
        self._combo_dossiers.setToolTip("Dossier utilisé pour les prochains imports")
        self._combo_dossiers.currentIndexChanged.connect(self._on_dossier_changed)
        card_dossier.body().addWidget(self._combo_dossiers)

        dossier_row = QHBoxLayout()
        dossier_row.setSpacing(8)
        btn_new_dossier = button("Nouveau dossier", "", "folder-plus")
        btn_new_dossier.clicked.connect(self._create_dossier)
        btn_del_dossier = icon_button("trash", "Supprimer le dossier sélectionné",
                                      color=theme.DANGER)
        btn_del_dossier.clicked.connect(self._delete_dossier)
        dossier_row.addWidget(btn_new_dossier, 1)
        dossier_row.addWidget(btn_del_dossier)
        card_dossier.body().addLayout(dossier_row)

        self._lbl_dossier_actif = Notice(
            "Créez ou sélectionnez un dossier pour importer des factures.", "warn")
        card_dossier.body().addWidget(self._lbl_dossier_actif)
        card_dossier.body().addStretch()
        top_row.addWidget(card_dossier, 4)

        # Zone de dépôt (désactivée tant qu'aucun dossier n'est choisi)
        self._card_drop_container = QWidget()
        self._card_drop_container.setEnabled(False)
        drop_container_lay = QVBoxLayout(self._card_drop_container)
        drop_container_lay.setContentsMargins(0, 0, 0, 0)

        card_drop = SectionCard("Importer des factures")
        btn_export = button("Exporter en CSV", "", "download")
        btn_export.clicked.connect(self._export_csv)
        card_drop.add_action(btn_export)
        btn_download = button("Choisir des fichiers", "primary", "upload")
        btn_download.setObjectName("btn_download_red")
        btn_download.clicked.connect(self._browse_files)
        card_drop.add_action(btn_download)

        self.drop_zone = DropZone()
        self.drop_zone.setMinimumHeight(170)
        self.drop_zone.files_dropped.connect(self._add_files)
        card_drop.body().addWidget(self.drop_zone)

        self.btn_extract = QPushButton()
        self.btn_extract.hide()

        from PyQt6.QtWidgets import QProgressBar
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setFixedHeight(4)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.hide()
        card_drop.body().addWidget(self._progress_bar)

        self._lbl_status = theme.set_role(QLabel(""), "caption")
        self._lbl_status.hide()
        card_drop.body().addWidget(self._lbl_status)

        drop_container_lay.addWidget(card_drop)
        top_row.addWidget(self._card_drop_container, 7)
        lay.addLayout(top_row)

        # ── Tableau résultats ─────────────────────────────────────────
        card_res = SectionCard("Factures enregistrées")

        from PyQt6.QtWidgets import QDateEdit
        from PyQt6.QtCore import QDate
        flt_row = QHBoxLayout()
        flt_row.setSpacing(8)

        self._res_filter_nom = search_field("Rechercher un fournisseur")
        self._res_filter_nom.textChanged.connect(self._apply_result_filter)

        self._res_filter_date = QDateEdit()
        setup_date_field(self._res_filter_date, allow_clear=True)
        self._res_filter_date.setSpecialValueText("Toutes les dates")
        self._res_filter_date.setDate(QDate(1900, 1, 1))
        self._res_filter_date.setMinimumDate(QDate(1900, 1, 1))
        self._res_filter_date.setMaximumDate(QDate(9999, 12, 31))
        self._res_filter_date.setDisplayFormat("dd/MM/yyyy")
        self._res_filter_date.setMinimumWidth(140)
        self._res_filter_date.dateChanged.connect(self._apply_result_filter)
        self._res_filter_date_active = False
        self._res_filter_date.dateChanged.connect(
            lambda d: setattr(self, "_res_filter_date_active", d != QDate(1900, 1, 1))
        )

        self._res_filter_devise = QComboBox()
        self._res_filter_devise.addItem("Toutes devises")
        self._res_filter_devise.addItems(["EUR", "USD", "GBP", "XOF"])
        self._res_filter_devise.setMinimumWidth(140)
        self._res_filter_devise.currentIndexChanged.connect(self._apply_result_filter)

        self._res_filter_dossier = QComboBox()
        self._res_filter_dossier.addItem("Tous les dossiers")
        self._res_filter_dossier.setMinimumWidth(170)
        self._res_filter_dossier.currentIndexChanged.connect(self._apply_result_filter)

        btn_res_reset = icon_button("close", "Réinitialiser les filtres")
        btn_res_reset.clicked.connect(self._reset_result_filter)

        flt_row.addWidget(self._res_filter_nom, 2)
        flt_row.addWidget(self._res_filter_date)
        flt_row.addWidget(self._res_filter_devise)
        flt_row.addWidget(self._res_filter_dossier)
        flt_row.addWidget(btn_res_reset)
        flt_row.addStretch(1)
        card_res.body().addLayout(flt_row)

        self.result_table = QTableWidget(0, 9)
        self.result_table.setHorizontalHeaderLabels([
            "Fournisseur", "Désignation", "Montant HT", "TVA",
            "Montant TVA", "Montant TTC", "Date", "Dossier", "Statut"
        ])
        hh = self.result_table.horizontalHeader()
        for c in range(9):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        # La colonne Statut contient un badge : largeur fixe pour ne pas le tronquer
        hh.setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        self.result_table.setColumnWidth(8, 168)
        self.result_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.result_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.result_table.verticalHeader().setVisible(False)
        self.result_table.setObjectName("dash_table")
        self.result_table.setMinimumHeight(340)
        _style_table(self.result_table)
        card_res.body().addWidget(self.result_table)
        lay.addWidget(card_res, 1)

        scroll.setWidget(page)
        return scroll

    # ── Page Rapports ─────────────────────────────────────────────────
    def _build_page_rapports(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 32, 36, 32)
        lay.setSpacing(20)

        hdr, _ = page_header("Rapports", "Synthèse mensuelle des dépenses, prête à transmettre.")
        from PyQt6.QtWidgets import QDateEdit
        from PyQt6.QtCore import QDate
        hdr.addWidget(theme.set_role(QLabel("Période"), "caption"))
        self.date_rapport = QDateEdit()
        setup_date_field(self.date_rapport, allow_clear=False)
        self.date_rapport.setDate(QDate.currentDate())
        self.date_rapport.setMinimumDate(QDate(1900, 1, 1))
        self.date_rapport.setMaximumDate(QDate(9999, 12, 31))
        self.date_rapport.setDisplayFormat("dd/MM/yyyy")
        self.date_rapport.setMinimumWidth(140)
        hdr.addWidget(self.date_rapport)
        btn_email = button("Envoyer au comptable", "", "mail")
        btn_email.clicked.connect(self._send_email)
        hdr.addWidget(btn_email)
        btn_gen = button("Générer le rapport", "primary", "report")
        btn_gen.clicked.connect(self._generate_report)
        hdr.addWidget(btn_gen)
        lay.addLayout(hdr)

        self.report_viewer = ReportViewer()
        lay.addWidget(self.report_viewer)
        scroll.setWidget(page)
        return scroll

    # ── Page Fournisseurs ─────────────────────────────────────────────
    def _build_page_fournisseurs(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("page")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(36, 32, 36, 32)
        lay.setSpacing(20)

        header_row, _ = page_header("Fournisseurs", "Vos fournisseurs et le total facturé par chacun.")
        btn_refresh = button("Actualiser", "", "refresh")
        btn_refresh.clicked.connect(self._refresh_fournisseurs)
        header_row.addWidget(btn_refresh)
        lay.addLayout(header_row)

        card_fourn = SectionCard("Fournisseurs enregistrés")
        self._fourn_search = search_field("Rechercher un fournisseur")
        self._fourn_search.setMaximumWidth(360)
        self._fourn_search.textChanged.connect(self._filter_fournisseurs)
        card_fourn.add_action(self._fourn_search)

        self._fourn_table = QTableWidget(0, 6)
        self._fourn_table.setHorizontalHeaderLabels([
            "Fournisseur", "NCC", "Téléphone", "E-mail", "Factures", "Total TTC"
        ])
        hh = self._fourn_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, 6):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self._fourn_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._fourn_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._fourn_table.verticalHeader().setVisible(False)
        self._fourn_table.setObjectName("dash_table")
        self._fourn_table.setMinimumHeight(440)
        _style_table(self._fourn_table)
        self._fourn_table.itemSelectionChanged.connect(self._on_fourn_selected)
        card_fourn.body().addWidget(self._fourn_table)
        lay.addWidget(card_fourn)

        self._card_fourn_detail = SectionCard("Factures du fournisseur sélectionné")
        self._card_fourn_detail.setVisible(False)

        self._fourn_detail_table = QTableWidget(0, 8)
        self._fourn_detail_table.setHorizontalHeaderLabels([
            "N° facture", "Désignation", "Date", "Montant HT", "TVA",
            "Montant TVA", "Montant TTC", "Statut"
        ])
        dh = self._fourn_detail_table.horizontalHeader()
        for c in range(8):
            dh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        dh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._fourn_detail_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._fourn_detail_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._fourn_detail_table.verticalHeader().setVisible(False)
        self._fourn_detail_table.setObjectName("dash_table")
        self._fourn_detail_table.setMinimumHeight(200)
        _style_table(self._fourn_detail_table)
        self._card_fourn_detail.body().addWidget(self._fourn_detail_table)

        self._lbl_fourn_archive = QLabel("")
        self._lbl_fourn_archive.setStyleSheet(f"font-size:12px;color:{TEXT_MUTED};")
        self._lbl_fourn_archive.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lbl_fourn_archive.mousePressEvent = self._open_archive_dir
        self._card_fourn_detail.body().addWidget(self._lbl_fourn_archive)
        lay.addWidget(self._card_fourn_detail)
        lay.addStretch()

        self._fourn_all_rows: list[dict] = []
        scroll.setWidget(page)
        return scroll

    def _refresh_fournisseurs(self):
        """Recharge les fournisseurs depuis la DB."""
        try:
            from core.db_manager import list_fournisseurs
            self._fourn_all_rows = list_fournisseurs()
        except Exception as e:
            self._fourn_all_rows = []
            print(f"[Fournisseurs] Erreur chargement : {e}")
        self._populate_fourn_table(self._fourn_all_rows)
        self._card_fourn_detail.setVisible(False)

    def _filter_fournisseurs(self, text: str):
        """Filtre le tableau fournisseurs selon la saisie."""
        q = text.strip().lower()
        if not q:
            self._populate_fourn_table(self._fourn_all_rows)
        else:
            filtered = [r for r in self._fourn_all_rows
                        if q in str(r.get("nom", "")).lower()]
            self._populate_fourn_table(filtered)

    @_batched("_fourn_table")
    def _populate_fourn_table(self, rows: list):
        self._fourn_table.setRowCount(0)
        for r in rows:
            row_idx = self._fourn_table.rowCount()
            self._fourn_table.insertRow(row_idx)
            self._fourn_table.setItem(row_idx, 0, QTableWidgetItem(str(r.get("nom") or "—")))
            self._fourn_table.setItem(row_idx, 1, QTableWidgetItem(str(r.get("ncc") or "—")))
            self._fourn_table.setItem(row_idx, 2, QTableWidgetItem(str(r.get("telephone") or "—")))
            self._fourn_table.setItem(row_idx, 3, QTableWidgetItem(str(r.get("email") or "—")))
            nb = QTableWidgetItem(str(r.get("nb_factures", 0)))
            nb.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self._fourn_table.setItem(row_idx, 4, nb)

            # ── Total TTC ventilé par devise ──────────────────────────
            devises = r.get("totaux_devise") or []
            if devises:
                parts = []
                for d in sorted(devises, key=lambda x: -x["total"]):
                    total = d["total"]
                    devise = d["devise"]
                    parts.append(f"{total:,.0f} {devise}".replace(",", " "))
                ttc_text = "  /  ".join(parts)
            else:
                ttc = float(r.get("total_ttc") or 0)
                ttc_text = f"{ttc:,.0f}".replace(",", " ")

            ttc_item = QTableWidgetItem(ttc_text)
            ttc_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._fourn_table.setItem(row_idx, 5, ttc_item)

            # Stocke l'id en UserRole pour le détail
            self._fourn_table.item(row_idx, 0).setData(
                Qt.ItemDataRole.UserRole, r.get("id")
            )

    @_batched("_fourn_detail_table")
    def _on_fourn_selected(self):
        """Charge les factures du fournisseur sélectionné."""
        selected = self._fourn_table.selectedItems()
        if not selected:
            self._card_fourn_detail.setVisible(False)
            return
        row = self._fourn_table.currentRow()
        nom_item = self._fourn_table.item(row, 0)
        if not nom_item:
            return
        nom = nom_item.text()
        fourn_id = nom_item.data(Qt.ItemDataRole.UserRole)

        # Titre dynamique
        lbl = self._card_fourn_detail.findChild(QLabel)
        if lbl:
            lbl.setText(f"Factures de {nom}")

        try:
            from core.db_manager import get_factures_by_fournisseur
            factures = get_factures_by_fournisseur(fourn_id)
        except Exception as e:
            QMessageBox.warning(self, "Détail fournisseur", f"Erreur :\n{e}")
            return

        self._fourn_detail_table.setRowCount(0)
        for f in factures:
            r = self._fourn_detail_table.rowCount()
            self._fourn_detail_table.insertRow(r)
            # Col 0 — N° Facture
            self._fourn_detail_table.setItem(r, 0, QTableWidgetItem(str(f.get("numero_facture") or "—")))
            # Col 1 — Désignation
            desig = str(f.get("designation") or "—")
            self._fourn_detail_table.setItem(r, 1, QTableWidgetItem(desig))
            # Col 2 — Date
            self._fourn_detail_table.setItem(r, 2, QTableWidgetItem(str(f.get("date_facture") or "—")))
            # Cols 3-6 — Montants avec devise
            devise = str(f.get("devise") or "XOF")
            def _fmt(val):
                return f"{float(val or 0):,.0f} {devise}".replace(",", " ")

            ht  = QTableWidgetItem(_fmt(f.get("montant_ht",  0)))
            tva = QTableWidgetItem(f"{float(f.get('tva_taux', 0) or 0):.1f} %")
            mva = QTableWidgetItem(_fmt(f.get("montant_tva", 0)))
            ttc = QTableWidgetItem(_fmt(f.get("montant_ttc", 0)))
            for it in (ht, tva, mva, ttc):
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._fourn_detail_table.setItem(r, 3, ht)
            self._fourn_detail_table.setItem(r, 4, tva)
            self._fourn_detail_table.setItem(r, 5, mva)
            self._fourn_detail_table.setItem(r, 6, ttc)
            # Col 7 — Statut
            self._fourn_detail_table.setItem(r, 7, QTableWidgetItem(str(f.get("statut") or "—")))

        # ── Dossier d'archive du fournisseur ──────────────────────────
        safe_nom = _safe_dirname(nom)
        archive_dir = os.path.join(DATA_DIR, "fournisseurs", safe_nom)
        if hasattr(self, "_lbl_fourn_archive"):
            if os.path.exists(archive_dir):
                nb_files = len([f for f in os.listdir(archive_dir)
                                if os.path.isfile(os.path.join(archive_dir, f))])
                self._lbl_fourn_archive.setText(
                    f"Dossier d'archive : {archive_dir}  ({nb_files} fichier(s)) · cliquer pour ouvrir"
                )
                self._lbl_fourn_archive.setStyleSheet(
                    f"font-size:12px;color:{ACCENT};font-weight:600;"
                )
                self._lbl_fourn_archive.setProperty("archive_dir", archive_dir)
            else:
                self._lbl_fourn_archive.setText(
                    "Dossier d'archive : il sera créé au prochain import"
                )
                self._lbl_fourn_archive.setStyleSheet(
                    f"font-size:12px;color:{TEXT_MUTED};"
                )

        self._card_fourn_detail.setVisible(True)

    # ──────────────────────────────────────────────────────────────────
    #  KPI par devise
    # ──────────────────────────────────────────────────────────────────
    def _update_kpi_by_devise(self):
        """Met à jour tous les KPI et les graphiques selon la devise sélectionnée."""
        devise = self._kpi_devise_combo.currentText()
        rows   = getattr(self, "_all_dash_rows", [])
        dossier_id = getattr(self, "_dash_dossier_id", None)

        if devise == "Toutes devises":
            if dossier_id:
                # Dossier sélectionné → recalcule depuis les lignes filtrées
                nb_f      = len(rows)
                total_ttc = sum(float(r.get("montant_ttc", 0) or 0) for r in rows)
                total_ht  = sum(float(r.get("montant_ht",  0) or 0) for r in rows)
                nb_anom   = sum(
                    1 for r in rows
                    if str(r.get("anomalies") or "").strip() not in ("", "[]", "None")
                )
                self.kpi_count.update_value(str(nb_f))
                self.kpi_ttc.update_value(f"{total_ttc:,.0f}".replace(",", " "))
                self.kpi_ht.update_value(f"{total_ht:,.0f}".replace(",", " "))
                self.kpi_anomaly.update_value(str(nb_anom))
                self.kpi_count.sub_lbl.setText("Factures (dossier)")
                self.kpi_ttc.sub_lbl.setText("Total TTC (dossier)")
                self.kpi_ht.sub_lbl.setText("Total HT (dossier)")
                self.kpi_anomaly.sub_lbl.setText("Anomalies (dossier)")
            else:
                # Pas de dossier → stats globales
                try:
                    from core.db_manager import get_stats_dashboard
                    stats = get_stats_dashboard()
                    self.kpi_count.update_value(str(stats["nb_factures"]))
                    self.kpi_ttc.update_value(f"{stats['total_ttc']:,.0f}".replace(",", " "))
                    self.kpi_ht.update_value(f"{stats['total_ht']:,.0f}".replace(",", " "))
                    self.kpi_anomaly.update_value(str(stats["nb_anomalies"]))
                    self.kpi_count.sub_lbl.setText("Factures importées")
                    self.kpi_ttc.sub_lbl.setText("Total TTC")
                    self.kpi_ht.sub_lbl.setText("Total HT")
                    self.kpi_anomaly.sub_lbl.setText("Anomalies détectées")
                except Exception:
                    pass
            # Graphiques : filtrés par dossier si applicable
            self._regenerate_charts(None)
            return

        if not rows:
            return

        # Filtre les factures par devise
        filtered = [r for r in rows if str(r.get("devise") or "XOF") == devise]
        nb_f      = len(filtered)
        total_ttc = sum(float(r.get("montant_ttc", 0) or 0) for r in filtered)
        total_ht  = sum(float(r.get("montant_ht",  0) or 0) for r in filtered)
        nb_anom   = sum(
            1 for r in filtered
            if str(r.get("anomalies") or "").strip() not in ("", "[]", "None")
        )

        self.kpi_count.update_value(str(nb_f))
        self.kpi_ttc.update_value(f"{total_ttc:,.0f} {devise}".replace(",", " "))
        self.kpi_ht.update_value(f"{total_ht:,.0f} {devise}".replace(",", " "))
        self.kpi_anomaly.update_value(str(nb_anom))
        lbl_suffix = f"({devise})" + (" · dossier" if dossier_id else "")
        self.kpi_count.sub_lbl.setText(f"Factures {lbl_suffix}")
        self.kpi_ttc.sub_lbl.setText(f"Total TTC {lbl_suffix}")
        self.kpi_ht.sub_lbl.setText(f"Total HT {lbl_suffix}")
        self.kpi_anomaly.sub_lbl.setText(f"Anomalies {lbl_suffix}")

        # Graphiques filtrés par devise
        self._regenerate_charts(devise)

    def _regenerate_charts(self, devise: str | None):
        """Régénère le camembert et l'histogramme pour la devise donnée."""
        try:
            import pandas as pd
            from core.aggregator import _generate_pie, generate_histogram

            now = pd.Timestamp.now()
            rows_all   = getattr(self, "_all_dash_rows", [])
            dossier_id = getattr(self, "_dash_dossier_id", None)

            # ── Camembert — toujours calculé depuis _all_dash_rows (déjà filtré par dossier) ──
            if rows_all:
                if devise:
                    filt = {r.get("fournisseur_nom"): float(r.get("montant_ttc", 0) or 0)
                            for r in rows_all
                            if str(r.get("devise") or "XOF") == devise}
                    by_sup = pd.Series(filt).sort_values(ascending=False)
                else:
                    df_tmp = pd.DataFrame(rows_all)
                    df_tmp["montant_ttc"] = pd.to_numeric(df_tmp["montant_ttc"], errors="coerce").fillna(0)
                    by_sup = df_tmp.groupby("fournisseur_nom")["montant_ttc"].sum().sort_values(ascending=False)

                if not by_sup.empty:
                    suffix = f"_d{dossier_id}" if dossier_id else ""
                    path = _generate_pie(by_sup, now.year, now.month, devise=devise, suffix=suffix)
                    if path and os.path.exists(path):
                        self._set_chart(self.lbl_pie, path, 560)
                    else:
                        self.lbl_pie.clear()
                        self.lbl_pie.setText("Aucune donnée pour le moment")
                else:
                    self.lbl_pie.clear()
                    self.lbl_pie.setText(f"Aucune facture{' en ' + devise if devise else ''}")
            else:
                self.lbl_pie.clear()
                self.lbl_pie.setText("Aucune donnée pour le moment")

            # ── Histogramme ──
            if dossier_id and rows_all:
                # Dossier sélectionné → génère depuis les lignes filtrées
                import re as _re
                df2 = pd.DataFrame(rows_all).copy()
                df2["montant_ttc"] = pd.to_numeric(df2["montant_ttc"], errors="coerce").fillna(0)
                if devise:
                    df2 = df2[df2["devise"].astype(str) == devise]

                def _parse(d):
                    if not d or str(d) in ("None", "nan", ""):
                        return pd.NaT
                    d = str(d)
                    m = _re.match(r"(\d{4})-(\d{2})-(\d{2})", d)
                    if m:
                        return pd.Timestamp(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    m = _re.match(r"(\d{2})[-/](\d{2})[-/](\d{4})", d)
                    if m:
                        return pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                    return pd.NaT

                df2["date_parsed"] = df2["date_facture"].apply(_parse)
                path = generate_histogram(df=df2, devise=devise)
            else:
                path = generate_histogram(devise=devise)

            if path and os.path.exists(path):
                self._set_chart(self.lbl_bar, path, 560, 0.40)
            else:
                self.lbl_bar.clear()
                self.lbl_bar.setText(f"Aucune donnée{' en ' + devise if devise else ''}")

        except Exception as e:
            print(f"[Charts] Erreur régénération : {e}")

    def _update_kpi_devise_combo(self, rows: list):
        """Alimente le ComboBox KPI avec les devises réelles présentes en DB."""
        devises = sorted(set(
            str(r.get("devise") or "XOF")
            for r in rows
            if r.get("devise") and str(r.get("devise")).strip()
        ))
        self._kpi_devise_combo.blockSignals(True)
        current = self._kpi_devise_combo.currentText()
        self._kpi_devise_combo.clear()
        self._kpi_devise_combo.addItem("Toutes devises")
        self._kpi_devise_combo.addItems(devises)
        idx = self._kpi_devise_combo.findText(current)
        self._kpi_devise_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._kpi_devise_combo.blockSignals(False)
        # Applique le filtre actuel
        self._update_kpi_by_devise()

    # ──────────────────────────────────────────────────────────────────
    #  Horloge temps réel
    # ──────────────────────────────────────────────────────────────────
    def _update_clock(self):
        from datetime import datetime
        JOURS = ["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"]
        MOIS  = ["","Janvier","Février","Mars","Avril","Mai","Juin",
                 "Juillet","Août","Septembre","Octobre","Novembre","Décembre"]
        now = datetime.now()
        jour = JOURS[now.weekday()]
        txt  = f"{jour} {now.day} {MOIS[now.month].lower()} {now.year}".upper()
        if hasattr(self, "lbl_datetime"):
            self.lbl_datetime.setText(txt)

    # ──────────────────────────────────────────────────────────────────
    #  Navigation
    # ──────────────────────────────────────────────────────────────────
    def _nav_to(self, index: int, active_btn: SideButton):
        # Déselectionne tous les boutons sidebar (principaux + fournisseurs)
        for b in self._nav_btns:
            b.setChecked(False)
        if hasattr(self, "_btn_fournisseurs"):
            self._btn_fournisseurs.setChecked(False)
        active_btn.setChecked(True)
        self.stack.setCurrentIndex(index)

    # ──────────────────────────────────────────────────────────────────
    #  Dashboard – refresh KPI + graphiques
    # ──────────────────────────────────────────────────────────────────
    def _refresh_dashboard(self):
        try:
            from core.db_manager import (get_stats_dashboard,
                                         get_depenses_par_fournisseur,
                                         get_evolution_mensuelle,
                                         get_all_factures,
                                         get_factures_by_dossier)
            import pandas as pd

            # ── Filtre par dossier si sélectionné ──────────────────────
            dossier_id = getattr(self, "_dash_dossier_id", None)
            if dossier_id:
                rows = get_factures_by_dossier(dossier_id)
                nb_f      = len(rows)
                total_ttc = sum(float(r.get("montant_ttc", 0) or 0) for r in rows)
                total_ht  = sum(float(r.get("montant_ht",  0) or 0) for r in rows)
                nb_anom   = sum(
                    1 for r in rows
                    if str(r.get("anomalies") or "").strip() not in ("", "[]", "None")
                )
                self.kpi_count.update_value(str(nb_f))
                self.kpi_ttc.update_value(f"{total_ttc:,.0f}".replace(",", " "))
                self.kpi_ht.update_value(f"{total_ht:,.0f}".replace(",", " "))
                self.kpi_anomaly.update_value(str(nb_anom))
                self.kpi_count.sub_lbl.setText("Factures (dossier)")
                self.kpi_ttc.sub_lbl.setText("Total TTC (dossier)")
                self.kpi_ht.sub_lbl.setText("Total HT (dossier)")
                self.kpi_anomaly.sub_lbl.setText("Anomalies (dossier)")
                # DataFrame filtré pour les graphiques
                df_graph = pd.DataFrame(rows) if rows else pd.DataFrame()
            else:
                stats = get_stats_dashboard()
                self.kpi_count.update_value(str(stats["nb_factures"]))
                self.kpi_ttc.update_value(f"{stats['total_ttc']:,.0f}".replace(",", " "))
                self.kpi_ht.update_value(f"{stats['total_ht']:,.0f}".replace(",", " "))
                self.kpi_anomaly.update_value(str(stats["nb_anomalies"]))
                self.kpi_count.sub_lbl.setText("Factures importées")
                self.kpi_ttc.sub_lbl.setText("Total TTC")
                self.kpi_ht.sub_lbl.setText("Total HT")
                self.kpi_anomaly.sub_lbl.setText("Anomalies détectées")
                rows = get_all_factures()
                df_graph = None  # None = aggregator lit toute la DB

            # ── Graphique camembert — filtré par dossier ──────────────
            self._refresh_pie_from_rows(rows)

            # ── Histogramme évolution mensuelle — filtré par dossier ──
            self._refresh_bar_from_df(df_graph)

            # ── Tableau dernières factures ──
            self._all_dash_rows = rows
            if hasattr(self, "_filter_devise"):
                self._update_devise_filters(rows)
            if hasattr(self, "_kpi_devise_combo"):
                self._update_kpi_devise_combo(rows)
            self._apply_dash_filter()

        except Exception as e:
            print(f"[Dashboard] Erreur : {e}")

    def _refresh_pie_from_rows(self, rows: list):
        """Génère le camembert à partir d'une liste de factures (filtrée ou globale)."""
        try:
            import pandas as pd
            from core.aggregator import _generate_pie

            now = pd.Timestamp.now()

            if rows:
                df = pd.DataFrame(rows)
                df["montant_ttc"] = pd.to_numeric(df["montant_ttc"], errors="coerce").fillna(0)
                by_sup = df.groupby("fournisseur_nom")["montant_ttc"].sum().sort_values(ascending=False)
            else:
                by_sup = pd.Series(dtype=float)

            if not by_sup.empty:
                # Utilise un suffix distinct si un dossier est sélectionné pour ne pas
                # écraser le fichier global du camembert
                dossier_id = getattr(self, "_dash_dossier_id", None)
                suffix = f"_d{dossier_id}" if dossier_id else ""
                path = _generate_pie(by_sup, now.year, now.month, suffix=suffix)
                if path and os.path.exists(path):
                    self._set_chart(self.lbl_pie, path, 560)
                    return
            self.lbl_pie.clear()
            self.lbl_pie.setText("Aucune donnée pour le moment")
        except Exception as e:
            print(f"[Pie] Erreur : {e}")

    def _refresh_bar_from_df(self, df=None):
        """Génère l'histogramme à partir d'un DataFrame filtré (ou None = global)."""
        try:
            import pandas as pd
            from core.aggregator import generate_histogram, _get_df_from_db

            if df is None:
                # Pas de filtre dossier → aggregator lit toute la DB
                path = generate_histogram()
            else:
                if df.empty:
                    self.lbl_bar.clear()
                    self.lbl_bar.setText("Aucune donnée pour le moment")
                    return

                # Prépare le df pour generate_histogram (besoin de date_parsed)
                df2 = df.copy()
                df2["montant_ttc"] = pd.to_numeric(df2["montant_ttc"], errors="coerce").fillna(0)

                # Parse les dates
                def _parse(d):
                    import re
                    if not d or str(d) in ("None", "nan", ""):
                        return pd.NaT
                    d = str(d)
                    # YYYY-MM-DD
                    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d)
                    if m:
                        return pd.Timestamp(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    # DD-MM-YYYY ou DD/MM/YYYY
                    m = re.match(r"(\d{2})[-/](\d{2})[-/](\d{4})", d)
                    if m:
                        return pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                    return pd.NaT

                df2["date_parsed"] = df2["date_facture"].apply(_parse)
                path = generate_histogram(df=df2)

            if path and os.path.exists(path):
                self._set_chart(self.lbl_bar, path, 560, 0.40)
            else:
                self.lbl_bar.clear()
                self.lbl_bar.setText("Aucune donnée pour le moment")
        except Exception as e:
            print(f"[Bar] Erreur : {e}")

    # _refresh_dash_table supprimé — remplacé par _refresh_dashboard qui lit SQLite

    # ──────────────────────────────────────────────────────────────────
    #  Tableau résultats d'extraction — chargement + filtre
    # ──────────────────────────────────────────────────────────────────
    def _reload_result_table(self):
        """Charge toutes les factures depuis la DB dans result_table."""
        try:
            from core.db_manager import get_all_factures
            self._all_result_rows = get_all_factures()
        except Exception as e:
            print(f"[ResultTable] Erreur chargement : {e}")
            self._all_result_rows = []
        # Met à jour les devises disponibles dans les filtres
        if hasattr(self, "_filter_devise"):
            self._update_devise_filters(self._all_result_rows)
        self._apply_result_filter()

    def _apply_result_filter(self):
        rows = getattr(self, "_all_result_rows", [])
        if not rows:
            self.result_table.setRowCount(0)
            return

        from PyQt6.QtCore import QDate as _QDate
        nom_q       = self._res_filter_nom.text().strip().lower()
        sel_date    = self._res_filter_date.date()
        date_on     = sel_date != _QDate(1900, 1, 1)
        devise_sel  = self._res_filter_devise.currentText()
        dossier_sel = self._res_filter_dossier.itemData(
            self._res_filter_dossier.currentIndex()
        ) if hasattr(self, "_res_filter_dossier") else None

        filtered = []
        for row in rows:
            if nom_q and nom_q not in str(row.get("fournisseur_nom", "")).lower():
                continue
            if date_on:
                _, _, qdate = self._parse_date_full(str(row.get("date_facture", "")))
                if qdate != sel_date:
                    continue
            if devise_sel != "Toutes devises":
                if str(row.get("devise") or "XOF") != devise_sel:
                    continue
            if dossier_sel is not None:
                if row.get("dossier_id") != dossier_sel:
                    continue
            filtered.append(row)

        self._populate_result_table(filtered)

    def _reset_result_filter(self):
        from PyQt6.QtCore import QDate
        widgets = [self._res_filter_nom, self._res_filter_date, self._res_filter_devise]
        if hasattr(self, "_res_filter_dossier"):
            widgets.append(self._res_filter_dossier)
        for w in widgets:
            w.blockSignals(True)
        self._res_filter_nom.clear()
        self._res_filter_date.setDate(QDate(1900, 1, 1))
        self._res_filter_devise.setCurrentIndex(0)
        if hasattr(self, "_res_filter_dossier"):
            self._res_filter_dossier.setCurrentIndex(0)
        for w in widgets:
            w.blockSignals(False)
        self._apply_result_filter()

    @_batched("result_table")
    def _populate_result_table(self, rows: list):
        """Remplit result_table depuis une liste de dicts DB."""
        self.result_table.setRowCount(0)
        for row in rows:
            r = self.result_table.rowCount()
            self.result_table.insertRow(r)

            fournisseur = str(row.get("fournisseur_nom", "–"))
            designation = str(
                row.get("designation") or
                row.get("categorie") or
                os.path.basename(str(row.get("filepath", "–")))
            )
            montant_ht  = float(row.get("montant_ht",  0) or 0)
            montant_tva = float(row.get("montant_tva", 0) or 0)
            montant_ttc = float(row.get("montant_ttc", 0) or 0)
            taux_tva    = float(row.get("tva_taux",    0) or 0)
            date        = self._date_to_display(str(row.get("date_facture", "–")))
            devise      = str(row.get("devise") or "XOF")
            dossier_nom = str(row.get("dossier_nom") or "—")
            anom_str    = str(row.get("anomalies") or "")
            nb_anom     = len([x for x in anom_str.split(",") if x.strip()])

            tva_label = f"{taux_tva:.0f} %" if taux_tva > 0 else "Exonérée"

            def _fmt(v, d=devise):
                return f"{v:,.0f} {d}".replace(",", " ") if v else "–"

            # Cols 0-7 : données, col 8 : statut
            vals = [
                fournisseur,
                designation,
                _fmt(montant_ht),
                tva_label,
                _fmt(montant_tva) if taux_tva > 0 else "–",
                _fmt(montant_ttc),
                date,
                dossier_nom,
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setForeground(QColor(TEXT))
                if c in (2, 4, 5):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.result_table.setItem(r, c, item)

            # Col 8 — Statut
            if nb_anom > 0:
                labels_anom = {"DOUBLON": "Doublon", "TVA_INCOHERENTE": "TVA à vérifier", "MONTANT_ABERRANT": "Montant inhabituel"}
                txt = " · ".join(labels_anom.get(a.strip(), a.strip()) for a in anom_str.split(",") if a.strip())
                self.result_table.setCellWidget(r, 8, Badge(txt, "warn"))
            else:
                self.result_table.setCellWidget(r, 8, Badge("Conforme", "ok"))

    # ──────────────────────────────────────────────────────────────────
    #  Filtre du tableau dashboard
    # ──────────────────────────────────────────────────────────────────
    @staticmethod
    def _set_chart(label, path: str, max_w: int = 0, aspect: float = 1.0):
        """Charge un graphique ; la vue s'adapte à la largeur de la carte."""
        if hasattr(label, "set_image"):
            label.set_image(path)
            return
        from PyQt6.QtGui import QPixmap
        pix = QPixmap(path)
        if not pix.isNull():
            label.setPixmap(pix.scaledToWidth(max_w or 560, Qt.TransformationMode.SmoothTransformation))

    def _update_devise_filters(self, rows: list):
        """Met à jour les ComboBox de devises avec les valeurs réelles de la DB."""
        devises = sorted(set(
            str(r.get("devise") or "XOF")
            for r in rows
            if r.get("devise") and str(r.get("devise")).strip()
        ))
        for combo in (self._filter_devise, self._res_filter_devise):
            combo.blockSignals(True)
            current = combo.currentText()
            combo.clear()
            combo.addItem("Toutes devises")
            combo.addItems(devises)
            # Restaure la sélection si toujours disponible
            idx = combo.findText(current)
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            combo.blockSignals(False)

    def _apply_dash_filter(self):
        rows = getattr(self, "_all_dash_rows", [])
        if not rows:
            self.dash_table.setRowCount(0)
            return

        from PyQt6.QtCore import QDate as _QDate
        nom_q      = self._filter_nom.text().strip().lower()
        sel_date   = self._filter_date.date()
        date_on    = sel_date != _QDate(1900, 1, 1)   # True = filtre actif
        devise_sel = self._filter_devise.currentText()

        filtered = []
        for row in rows:
            if nom_q and nom_q not in str(row.get("fournisseur_nom", "")).lower():
                continue
            if date_on:
                _, _, qdate = self._parse_date_full(str(row.get("date_facture", "")))
                if qdate != sel_date:
                    continue
            if devise_sel != "Toutes devises":
                if str(row.get("devise") or "XOF") != devise_sel:
                    continue
            filtered.append(row)

        self._populate_dash_table(filtered)

    def _parse_date_full(self, date_str: str):
        """
        Retourne (mois:int, annee:str, QDate|None).
        Supporte YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY.
        """
        import re
        from PyQt6.QtCore import QDate
        # ISO YYYY-MM-DD
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date_str)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return mo, str(y), QDate(y, mo, d)
        # FR DD-MM-YYYY ou DD/MM/YYYY
        m = re.match(r"(\d{2})[-/](\d{2})[-/](\d{4})", date_str)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return mo, str(y), QDate(y, mo, d)
        return 0, "", None

    @staticmethod
    def _date_to_display(date_str: str) -> str:
        """Convertit YYYY-MM-DD → DD-MM-YYYY pour l'affichage. Laisse DD-MM-YYYY intact."""
        import re
        if not date_str or date_str == "–":
            return date_str
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date_str)
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        return date_str  # déjà DD-MM-YYYY ou format inconnu

    def _parse_date_parts(self, date_str: str):
        mo, yr, _ = self._parse_date_full(date_str)
        return mo, yr

    def _reset_dash_filter(self):
        from PyQt6.QtCore import QDate
        for w in (self._filter_nom, self._filter_date, self._filter_devise):
            w.blockSignals(True)
        self._filter_nom.clear()
        self._filter_date.setDate(QDate(1900, 1, 1))
        self._filter_devise.setCurrentIndex(0)
        for w in (self._filter_nom, self._filter_date, self._filter_devise):
            w.blockSignals(False)
        self._apply_dash_filter()

    @_batched("dash_table")
    def _populate_dash_table(self, rows: list):
        """Remplit dash_table avec la liste de factures fournie."""
        self.dash_table.setRowCount(0)
        for row in rows:
            r = self.dash_table.rowCount()
            self.dash_table.insertRow(r)
            anom    = str(row.get("anomalies") or "")
            nb_anom = len([x for x in anom.split(",") if x.strip()])
            devise = str(row.get("devise") or "XOF")
            vals = [
                str(row.get("fournisseur_nom", "–")),
                self._date_to_display(str(row.get("date_facture", "–"))),
                os.path.basename(str(row.get("filepath", "–"))),
                f"{float(row.get('montant_ht',  0) or 0):,.0f} {devise}".replace(",", " "),
                f"{float(row.get('montant_ttc', 0) or 0):,.0f} {devise}".replace(",", " "),
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                item.setForeground(QColor(TEXT))
                if c in (3, 4):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.dash_table.setItem(r, c, item)
            if nb_anom > 0:
                plural = "s" if nb_anom > 1 else ""
                self.dash_table.setCellWidget(r, 5, Badge(f"{nb_anom} anomalie{plural}", "warn"))
            else:
                self.dash_table.setCellWidget(r, 5, Badge("Conforme", "ok"))

    # ──────────────────────────────────────────────────────────────────
    #  Gestion des dossiers
    # ──────────────────────────────────────────────────────────────────
    def _reload_dossiers(self):
        """Recharge la liste des dossiers dans les 3 combobox."""
        try:
            from core.db_manager import list_dossiers
            dossiers = list_dossiers()
        except Exception:
            dossiers = []

        # Combobox principal (sélection dossier actif pour import)
        if hasattr(self, "_combo_dossiers"):
            self._combo_dossiers.blockSignals(True)
            current_id = getattr(self, "_active_dossier_id", None)
            self._combo_dossiers.clear()
            self._combo_dossiers.addItem("Aucun dossier sélectionné", None)
            for d in dossiers:
                self._combo_dossiers.addItem(
                    f"{d['nom']}  ({d['nb_factures']})",
                    d['id']
                )
            if current_id:
                idx = self._combo_dossiers.findData(current_id)
                if idx >= 0:
                    self._combo_dossiers.setCurrentIndex(idx)
            self._combo_dossiers.blockSignals(False)

        # Combobox filtre résultats (page Factures)
        if hasattr(self, "_res_filter_dossier"):
            self._res_filter_dossier.blockSignals(True)
            self._res_filter_dossier.clear()
            self._res_filter_dossier.addItem("Tous les dossiers", None)
            for d in dossiers:
                self._res_filter_dossier.addItem(
                    f"{d['nom']} ({d['nb_factures']})",
                    d['id']
                )
            self._res_filter_dossier.blockSignals(False)

        # Combobox dashboard (filtre KPI + tableau)
        if hasattr(self, "_dash_dossier_combo"):
            self._dash_dossier_combo.blockSignals(True)
            dash_current = getattr(self, "_dash_dossier_id", None)
            self._dash_dossier_combo.clear()
            self._dash_dossier_combo.addItem("Tous les dossiers", None)
            for d in dossiers:
                self._dash_dossier_combo.addItem(
                    f"{d['nom']}  ({d['nb_factures']})",
                    d['id']
                )
            if dash_current:
                idx = self._dash_dossier_combo.findData(dash_current)
                if idx >= 0:
                    self._dash_dossier_combo.setCurrentIndex(idx)
            self._dash_dossier_combo.blockSignals(False)

    def _on_dossier_changed(self, index: int):
        """Appelé quand l'utilisateur change le dossier actif."""
        self._active_dossier_id = self._combo_dossiers.itemData(index)
        nom = self._combo_dossiers.currentText()
        has_dossier = bool(self._active_dossier_id)

        # Active ou grise la zone d'import
        if hasattr(self, "_card_drop_container"):
            self._card_drop_container.setEnabled(has_dossier)

        if has_dossier:
            nom_clean = nom.split("  (")[0]
            self._lbl_dossier_actif.setText(
                f"Les factures importées seront rangées dans « {nom_clean} »."
            )
            self._lbl_dossier_actif.set_kind("ok")
        else:
            self._lbl_dossier_actif.setText(
                "Créez ou sélectionnez un dossier pour importer des factures."
            )
            self._lbl_dossier_actif.set_kind("warn")

    def _on_dash_dossier_changed(self, index: int):
        """Filtre le dashboard (KPI + tableau) selon le dossier sélectionné."""
        self._dash_dossier_id = self._dash_dossier_combo.itemData(index)
        # Persiste la sélection pour la prochaine session
        try:
            from core.db_manager import set_param
            set_param("dash_dossier_id", str(self._dash_dossier_id) if self._dash_dossier_id else "")
        except Exception:
            pass
        self._refresh_dashboard()

    def _create_dossier(self):
        """Dialogue de création d'un nouveau dossier."""
        from PyQt6.QtWidgets import QInputDialog
        nom, ok = QInputDialog.getText(
            self, "Nouveau dossier",
            "Nom du dossier :",
            text="Dossier " + __import__('datetime').datetime.now().strftime("%Y-%m")
        )
        if ok and nom.strip():
            try:
                from core.db_manager import create_dossier
                create_dossier(nom.strip())
                self._reload_dossiers()
                # Sélectionne automatiquement le nouveau dossier
                idx = self._combo_dossiers.findText(nom.strip(), Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    self._combo_dossiers.setCurrentIndex(idx)
                # Active la zone d'import
                if hasattr(self, "_card_drop_container"):
                    self._card_drop_container.setEnabled(True)
                return True
            except Exception as e:
                QMessageBox.warning(self, "Erreur", f"Impossible de créer le dossier :\n{e}")
        return False

    def _delete_dossier(self):
        """Supprime le dossier sélectionné après confirmation."""
        if not self._active_dossier_id:
            QMessageBox.information(self, "Supprimer", "Aucun dossier sélectionné.")
            return
        nom = self._combo_dossiers.currentText().split("  (")[0]
        rep = QMessageBox.question(
            self, "Supprimer le dossier",
            f"Supprimer le dossier « {nom} » ?\n\n"
            "Les factures de ce dossier seront aussi supprimées de la base de données.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if rep == QMessageBox.StandardButton.Yes:
            try:
                from core.db_manager import delete_dossier
                dossier_id = self._active_dossier_id
                delete_dossier(dossier_id)
                self._active_dossier_id = None

                # Si le dashboard filtrait ce dossier, on réinitialise le filtre
                if getattr(self, "_dash_dossier_id", None) == dossier_id:
                    self._dash_dossier_id = None
                    try:
                        from core.db_manager import set_param
                        set_param("dash_dossier_id", "")
                    except Exception:
                        pass

                # ── Rafraîchit toutes les vues ──────────────────────
                self._reload_dossiers()          # combos dossiers
                self._reload_result_table()      # historique extractions
                self._refresh_dashboard()        # KPI + graphiques + tableau dashboard
                self._refresh_fournisseurs()     # liste fournisseurs
                if hasattr(self, "report_viewer"):
                    self.report_viewer.reset()   # rapport

            except Exception as e:
                QMessageBox.warning(self, "Erreur", f"Impossible de supprimer :\n{e}")

    # ──────────────────────────────────────────────────────────────────
    #  Actions
    # ──────────────────────────────────────────────────────────────────
    def _add_files(self, paths: list):
        """
        Ajoute des fichiers à la drop zone.
        - Si aucun dossier actif → bloqué (la zone est grisée, ne devrait pas arriver)
        - Si un dossier est actif → demande : même dossier ou nouveau dossier ?
        """
        # Sécurité : ne devrait pas arriver car la zone est grisée sans dossier
        if not getattr(self, "_active_dossier_id", None):
            QMessageBox.warning(
                self, "Dossier requis",
                "Veuillez créer ou sélectionner un dossier avant d'importer des factures."
            )
            return

        # Un dossier est actif — proposer de continuer dans le même ou d'en créer un nouveau
        nom_actuel = self._combo_dossiers.currentText().split("  (")[0]
        rep = QMessageBox.question(
            self,
            "Dossier d'import",
            f"Importer ces factures dans le dossier « {nom_actuel} » ?\n\n"
            "Oui : les ranger dans ce dossier.\n"
            "Non : créer un nouveau dossier.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )
        if rep == QMessageBox.StandardButton.No:
            created = self._create_dossier()
            if not created:
                return  # L'utilisateur a annulé la création

        new_paths = []
        for p in paths:
            if p not in self._loaded_files:
                self._loaded_files.append(p)
                item = QListWidgetItem(icon("invoice", theme.INK_2, 18), os.path.basename(p))
                item.setToolTip(p)
                self.drop_zone.addItem(item)
                new_paths.append(p)

        if new_paths:
            try:
                from core.db_manager import get_stats_dashboard
                self._nb_factures_before = get_stats_dashboard()["nb_factures"]
            except Exception:
                self._nb_factures_before = None
            self._extract_files(new_paths)

    def _browse_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Sélectionner des factures", "",
            "Factures (*.pdf *.jpg *.jpeg *.png)"
        )
        if files:
            if self.drop_zone.count() == 1 and not (
                self.drop_zone.item(0).flags() & Qt.ItemFlag.ItemIsEnabled
            ):
                self.drop_zone.clear()
            self._add_files(files)

    def _clear_files(self):
        """Vide uniquement la zone de dépôt — le tableau résultats et la DB ne sont pas touchés."""
        self._loaded_files.clear()
        self.drop_zone.clear()

    def _extract_files(self, paths: list):
        """Extraction automatique — vérifie d'abord si c'est une facture."""
        if not paths:
            return
        self.btn_extract.setEnabled(False)
        if hasattr(self, "_progress_bar"):
            self._progress_bar.show()
        if hasattr(self, "_lbl_status"):
            dossier_nom = ""
            if hasattr(self, "_active_dossier_id") and self._active_dossier_id:
                dossier_nom = f"  ·  dossier « {self._combo_dossiers.currentText().split('  (')[0]} »"
            self._lbl_status.setText(f"Analyse de {len(paths)} fichier(s) en cours{dossier_nom}")
            self._lbl_status.show()
        dossier_id = getattr(self, "_active_dossier_id", None)
        self._worker = ExtractionWorker(paths, dossier_id=dossier_id)
        self._worker.result_ready.connect(self._on_extraction_result)
        self._worker.finished.connect(self._on_extraction_finished)
        self._worker.start()

    def _extract_all(self):
        if not self._loaded_files:
            QMessageBox.warning(self, "Aucun fichier", "Ajoutez d'abord des factures.")
            return
        self._extract_files(self._loaded_files)

    def _on_extraction_finished(self):
        self.btn_extract.setEnabled(True)
        # Cache la barre de chargement
        if hasattr(self, "_progress_bar"):
            self._progress_bar.hide()
        if hasattr(self, "_lbl_status"):
            self._lbl_status.hide()
        # Vide automatiquement la drop zone après extraction
        self._loaded_files.clear()
        self.drop_zone.clear()
        self._reload_result_table()
        self._refresh_dashboard()
        # Rafraîchit la page fournisseurs avec les nouvelles données
        if hasattr(self, "_fourn_all_rows"):
            self._refresh_fournisseurs()
        # Recharge les dossiers (nb_factures mis à jour)
        if hasattr(self, "_combo_dossiers"):
            self._reload_dossiers()
        # ── KPI delta : affiche uniquement les nouvelles factures importées ──
        before = getattr(self, "_nb_factures_before", None)
        if before is not None:
            try:
                from core.db_manager import get_stats_dashboard
                after = get_stats_dashboard()["nb_factures"]
                delta = after - before
                if delta > 0:
                    self.kpi_count.update_value(f"+{delta}")
                    self.kpi_count.sub_lbl.setText("Nouvelles factures importées")
                    # Revient au total global après 5 secondes
                    from PyQt6.QtCore import QTimer as _QT
                    _QT.singleShot(5000, self._refresh_dashboard)
            except Exception:
                pass
            self._nb_factures_before = None
        # ── Copie les PDFs dans les dossiers fournisseurs ──
        self._archive_factures_par_fournisseur()

    def _on_extraction_result(self, filename: str, data: dict, anomalies: list):
        """Appelé en temps réel — met à jour le statut et signale les non-factures."""
        if hasattr(self, "_lbl_status"):
            duree = data.get("duree_s")
            if duree is not None:
                self._lbl_status.setText(
                    f"{filename} traitée en {str(max(duree, 0.1)).replace('.', ',')} s")
            else:
                self._lbl_status.setText(f"Analyse en cours : {filename}")
        if data.get("not_invoice"):
            for i in range(self.drop_zone.count()):
                item = self.drop_zone.item(i)
                if item and os.path.basename(item.toolTip()) == filename:
                    item.setText(f"{filename}  ·  ce document n'est pas une facture")
                    item.setIcon(icon("alert", RED, 18))
                    item.setForeground(QColor(RED))
                    break

    def _archive_factures_par_fournisseur(self):
        """
        Copie chaque facture enregistrée en DB dans :
          data/fournisseurs/<nom_fournisseur>/<fichier>
        Seules les factures dont le fichier source existe sont copiées.
        """
        import shutil
        try:
            from core.db_manager import get_all_factures
            rows = get_all_factures()
        except Exception:
            return

        archive_root = os.path.join(DATA_DIR, "fournisseurs")
        os.makedirs(archive_root, exist_ok=True)

        for row in rows:
            src = str(row.get("filepath") or "")
            nom = str(row.get("fournisseur_nom") or "Inconnu").strip()
            if not src or not os.path.exists(src):
                continue
            safe_nom = _safe_dirname(nom)
            dest_dir = os.path.join(archive_root, safe_nom)
            os.makedirs(dest_dir, exist_ok=True)
            dest_file = os.path.join(dest_dir, os.path.basename(src))
            if not os.path.exists(dest_file):
                try:
                    shutil.copy2(src, dest_file)
                except Exception:
                    pass

    def _open_archive_dir(self, event=None):
        """Ouvre le dossier d'archive du fournisseur dans l'explorateur de fichiers."""
        if not hasattr(self, "_lbl_fourn_archive"):
            return
        archive_dir = self._lbl_fourn_archive.property("archive_dir")
        if archive_dir and os.path.exists(archive_dir):
            import subprocess
            try:
                subprocess.Popen(f'explorer "{archive_dir}"')
            except Exception:
                pass

    def _export_csv(self):
        import pandas as pd
        try:
            from core.db_manager import get_all_factures
            rows = get_all_factures()
        except Exception as e:
            QMessageBox.warning(self, "Export", f"Erreur lecture base de données :\n{e}")
            return

        if not rows:
            QMessageBox.information(self, "Export", "Aucune facture à exporter.")
            return

        dest, _ = QFileDialog.getSaveFileName(
            self, "Exporter CSV", "export_factures.csv", "CSV (*.csv)"
        )
        if not dest:
            return

        try:
            df = pd.DataFrame(rows)
            # Colonnes lisibles dans l'ordre logique
            cols_order = [
                "id", "fournisseur_nom", "date_facture", "numero_facture",
                "montant_ht", "tva_taux", "montant_tva", "montant_ttc",
                "devise", "statut", "filepath", "date_import",
            ]
            # Ne garde que les colonnes qui existent
            cols = [c for c in cols_order if c in df.columns]
            # Ajoute les colonnes restantes non listées
            cols += [c for c in df.columns if c not in cols and c != "texte_brut"]
            df = df[cols]
            # Une valeur lue sur une facture qui commence par = + - @ serait
            # exécutée comme une formule par Excel : on la neutralise.
            for col in df.columns:
                if not pd.api.types.is_numeric_dtype(df[col]):
                    df[col] = df[col].map(_csv_safe)
            df.to_csv(dest, index=False, sep=";", encoding="utf-8-sig")
            QMessageBox.information(
                self, "Export réussi",
                f"{len(df)} facture(s) exportée(s) :\n{dest}"
            )
        except Exception as e:
            QMessageBox.warning(self, "Export", f"Erreur lors de l'export :\n{e}")

    def _generate_report(self):
        d     = self.date_rapport.date()
        day   = d.day()
        month = d.month()
        year  = d.year()
        # Rapport mensuel (l'ancienne version le générait deux fois de suite)
        self.report_viewer.generate(month, year)

    def _send_email(self):
        from utils.email_sender import EmailDialog
        pdf  = getattr(self.report_viewer, "_last_pdf_path", "")
        summ = getattr(self.report_viewer, "_last_summary",  "")
        EmailDialog(self, pdf_path=pdf, summary=summ,
                    can_configure=self._is_admin()).exec()

    def _logout(self):
        from gui.login_window import LoginWindow
        self.login_win = LoginWindow()

        def _on_relogin_success(username: str):
            data = getattr(self.login_win, "_preloaded_data", {})
            self.set_user_preloaded(username, data)
            self.showMaximized()
            self.raise_()
            self.login_win.close()

        self.login_win.login_success.connect(_on_relogin_success)
        self.login_win.show()
        self.hide()

    # ──────────────────────────────────────────────────────────────────
    #  Styles propres à la fenêtre principale (le reste vient de gui/theme.py)
    # ──────────────────────────────────────────────────────────────────
    def _apply_styles(self):
        t = theme
        self.setStyleSheet(f"""
            QMainWindow, QStackedWidget, QWidget#page {{ background: {t.PAPER}; }}
            QScrollArea > QWidget > QWidget#page {{ background: {t.PAPER}; }}

            /* Barre latérale */
            QFrame#sidebar {{ background: {t.SIDEBAR}; border: none; }}
            QFrame#sidebar QLabel {{ background: transparent; }}
            QLabel#side_brand {{ color: #FFFFFF; font-size: 16px; font-weight: 700; }}
            QLabel#side_brand_sub {{ color: {t.SIDEBAR_TEXT}; font-size: 11px; }}
            QLabel#side_caption {{
                color: #6E6A78; font-size: 10px; font-weight: 600; padding-left: 12px;
            }}
            QPushButton#side_btn {{
                background: transparent; border: none; border-radius: 8px;
                color: {t.SIDEBAR_TEXT}; text-align: left; padding-left: 12px;
                font-size: 13px; font-weight: 500; min-height: 40px;
            }}
            QPushButton#side_btn:hover {{ background: {t.SIDEBAR_2}; color: #FFFFFF; }}
            QPushButton#side_btn:checked {{
                background: {t.gradient_css()}; color: #FFFFFF; font-weight: 600;
            }}
            QFrame#user_area {{
                background: {t.SIDEBAR_2}; border: 1px solid {t.SIDEBAR_LINE};
                border-radius: 10px;
            }}
            QLabel#side_user {{ color: #FFFFFF; font-size: 13px; font-weight: 600; }}
            QLabel#side_email {{ color: {t.SIDEBAR_TEXT}; font-size: 11px; }}
            QPushButton#btn_logout {{
                background: transparent; border: none; border-radius: 8px;
                min-height: 0; padding: 0;
            }}
            QPushButton#btn_logout:hover {{ background: #2E2A35; }}

            /* Indicateurs */
            QFrame#kpi_card {{
                background: {t.SURFACE}; border: 1px solid {t.LINE}; border-radius: 12px;
            }}
            QFrame#kpi_hero {{
                background: {t.gradient_css('d')}; border: none; border-radius: 12px;
            }}
            QFrame#kpi_card QLabel#kpi_label {{ color: {t.MUTED}; font-size: 12px; font-weight: 500; }}
            QFrame#kpi_hero QLabel#kpi_label {{ color: rgba(255,255,255,0.85); font-size: 12px; font-weight: 500; }}
            QFrame#kpi_card QLabel#kpi_value {{ color: {t.INK}; font-size: 24px; font-weight: 700; }}
            QFrame#kpi_hero QLabel#kpi_value {{ color: #FFFFFF; font-size: 24px; font-weight: 700; }}
            QFrame#kpi_card QLabel#kpi_chip {{ background: {t.BRAND_SOFT}; border-radius: 9px; }}
            QFrame#kpi_hero QLabel#kpi_chip {{ background: rgba(255,255,255,0.18); border-radius: 9px; }}

            /* Zone de dépôt */
            QListWidget#drop_zone {{
                background: {t.SURFACE_2}; border: 1.5px dashed #D8D4DE;
                border-radius: 10px; padding: 8px; font-size: 13px; outline: none;
            }}
            QListWidget#drop_zone:hover {{ border-color: {t.BRAND}; }}
            QListWidget#drop_zone::item {{
                color: {t.INK}; background: {t.SURFACE}; border: 1px solid {t.LINE};
                border-radius: 8px; padding: 8px 10px; margin: 2px 0;
            }}
            QListWidget#drop_zone:disabled {{ background: {t.LINE_2}; }}
        """)


# ══════════════════════════════════════════════════════════════════════
#  Worker thread extraction
# ══════════════════════════════════════════════════════════════════════
class ExtractionWorker(QThread):
    result_ready = pyqtSignal(str, dict, list)

    def __init__(self, files: list, dossier_id: int = None):
        super().__init__()
        self.files      = files
        self.dossier_id = dossier_id

    def run(self):
        from core.extractor import InvoiceExtractor
        from core.anomaly_detector import AnomalyDetector
        extractor = InvoiceExtractor()
        detector  = AnomalyDetector(CSV_PATH)
        import time
        for filepath in self.files:
            t0 = time.perf_counter()
            try:
                if not extractor.is_invoice(filepath):
                    self.result_ready.emit(
                        os.path.basename(filepath),
                        {"erreur": "Ce document n'est pas une facture.", "not_invoice": True},
                        []
                    )
                    continue

                data      = extractor.extract_fields(filepath)
                anomalies = detector.detect_all(data)
                data["anomalies"] = str(anomalies)
                detector.save(filepath, data, dossier_id=self.dossier_id)
                data["duree_s"] = round(time.perf_counter() - t0, 1)
                self.result_ready.emit(os.path.basename(filepath), data, anomalies)
            except Exception as e:
                self.result_ready.emit(os.path.basename(filepath), {"erreur": str(e)}, [])
