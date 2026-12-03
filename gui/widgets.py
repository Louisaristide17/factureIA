"""
Composants d'interface partagés par toutes les fenêtres.
"""
from __future__ import annotations

from contextlib import contextmanager

from PyQt6.QtCore import QDate, QLocale, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QAction, QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QTextCharFormat,
)
from PyQt6.QtWidgets import (
    QCalendarWidget, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from gui import theme
from gui.icons import icon, pixmap


# ----------------------------------------------------------------------------
# Logo
# ----------------------------------------------------------------------------

class LogoMark(QWidget):
    """Logo vectoriel (carré au dégradé de marque)."""

    def __init__(self, size: int = 36, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        theme.paint_logo(p, QRectF(0, 0, self.width(), self.height()))
        p.end()


def brand_row(size: int = 32, dark: bool = False, subtitle: str = "") -> QWidget:
    """Logo + nom « FactureIA » (+ sous-titre facultatif)."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    lay.addWidget(LogoMark(size))
    col = QVBoxLayout()
    col.setSpacing(0)
    name = QLabel("FactureIA")
    color = "#FFFFFF" if dark else theme.INK
    name.setStyleSheet(f"font-size:{int(size * 0.5)}px; font-weight:700; color:{color};")
    col.addWidget(name)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setStyleSheet(f"font-size:11px; color:{theme.SIDEBAR_TEXT if dark else theme.MUTED};")
        col.addWidget(sub)
    lay.addLayout(col)
    lay.addStretch()
    return w


# ----------------------------------------------------------------------------
# Cartes et en-têtes
# ----------------------------------------------------------------------------

class Card(QFrame):
    """Carte blanche à bord fin, avec titre et actions facultatifs."""

    def __init__(self, title: str = "", subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 18, 20, 18)
        self._layout.setSpacing(14)
        self.title_label = None
        self.header = None
        if title:
            self.header = QHBoxLayout()
            self.header.setSpacing(8)
            col = QVBoxLayout()
            col.setSpacing(2)
            self.title_label = theme.set_role(QLabel(title), "h2")
            col.addWidget(self.title_label)
            if subtitle:
                col.addWidget(theme.set_role(QLabel(subtitle), "caption"))
            self.header.addLayout(col)
            self.header.addStretch()
            self._layout.addLayout(self.header)

    def body(self) -> QVBoxLayout:
        return self._layout

    def add_action(self, widget: QWidget):
        if self.header is not None:
            self.header.addWidget(widget)


def page_header(title: str, subtitle: str = "") -> tuple[QHBoxLayout, QLabel]:
    """En-tête de page : titre, sous-titre, et emplacement pour des boutons à droite."""
    row = QHBoxLayout()
    row.setSpacing(10)
    col = QVBoxLayout()
    col.setSpacing(4)
    col.addWidget(theme.set_role(QLabel(title), "h1"))
    sub = theme.set_role(QLabel(subtitle), "sub")
    sub.setVisible(bool(subtitle))
    col.addWidget(sub)
    row.addLayout(col)
    row.addStretch()
    return row, sub


def button(text: str, variant: str = "", icon_name: str = "", icon_color: str = "",
           height: int = 0) -> QPushButton:
    b = QPushButton(text)
    if variant:
        theme.set_variant(b, variant)
    if icon_name:
        if not icon_color:
            icon_color = "#FFFFFF" if variant == "primary" else (
                theme.DANGER if variant == "danger" else theme.INK_2)
        b.setIcon(icon(icon_name, icon_color, 16))
    if height:
        b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def icon_button(icon_name: str, tooltip: str, variant: str = "icon",
                color: str = theme.INK_2) -> QPushButton:
    b = QPushButton()
    theme.set_variant(b, variant)
    b.setIcon(icon(icon_name, color, 16))
    b.setToolTip(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def soft_shadow(widget: QWidget, blur: int = 30, y: int = 8, alpha: int = 28):
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y)
    eff.setColor(QColor(22, 21, 27, alpha))
    widget.setGraphicsEffect(eff)


# ----------------------------------------------------------------------------
# Badges de statut
# ----------------------------------------------------------------------------

_BADGE = {
    "ok": (theme.SUCCESS, theme.SUCCESS_SOFT),
    "warn": (theme.WARNING, theme.WARNING_SOFT),
    "danger": (theme.DANGER, theme.DANGER_SOFT),
    "brand": (theme.BRAND_DARK, theme.BRAND_SOFT),
    "neutral": (theme.INK_2, theme.LINE_2),
}


class Badge(QWidget):
    """Pastille de statut centrée dans une cellule de tableau."""

    def __init__(self, text: str, kind: str = "neutral", parent=None):
        super().__init__(parent)
        fg, bg = _BADGE.get(kind, _BADGE["neutral"])
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color:{fg}; background:{bg}; border-radius:10px; padding:3px 10px;"
            "font-size:11px; font-weight:600;"
        )
        lay.addWidget(lbl, 0, Qt.AlignmentFlag.AlignCenter)


@contextmanager
def table_batch(table):
    """Remplit un QTableWidget en une seule fois.

    Avec des colonnes en ResizeToContents, Qt recalculait toutes les largeurs
    à chaque cellule ajoutée : 300 factures prenaient près de 10 s. On fige
    les colonnes et l'affichage pendant le remplissage, puis on recalcule
    une seule fois à la fin."""
    hh = table.horizontalHeader()
    modes = [hh.sectionResizeMode(c) for c in range(hh.count())]
    sorting = table.isSortingEnabled()
    table.setSortingEnabled(False)
    table.setUpdatesEnabled(False)
    for c in range(hh.count()):
        if modes[c] == QHeaderView.ResizeMode.ResizeToContents:
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
    try:
        yield table
    finally:
        for c, m in enumerate(modes):
            if c < hh.count():
                hh.setSectionResizeMode(c, m)
        table.setSortingEnabled(sorting)
        table.setUpdatesEnabled(True)


class Notice(QLabel):
    """Bandeau d'information discret (info, succès, avertissement)."""

    def __init__(self, text: str = "", kind: str = "warn", parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.set_kind(kind)

    def set_kind(self, kind: str):
        fg, bg = _BADGE.get(kind, _BADGE["neutral"])
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border-radius:8px; padding:9px 12px;"
            "font-size:12px; font-weight:500;"
        )


# ----------------------------------------------------------------------------
# Champs
# ----------------------------------------------------------------------------

def search_field(placeholder: str = "Rechercher") -> QLineEdit:
    w = QLineEdit()
    w.setPlaceholderText(placeholder)
    w.addAction(icon("search", theme.MUTED, 16), QLineEdit.ActionPosition.LeadingPosition)
    w.setClearButtonEnabled(True)
    return w


class PasswordField(QLineEdit):
    """Champ mot de passe avec bouton afficher / masquer intégré."""

    def __init__(self, placeholder: str = "Mot de passe", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setProperty("size", "lg")
        self._act = QAction(icon("eye", theme.MUTED, 18), "Afficher le mot de passe", self)
        self._act.triggered.connect(self._toggle)
        self.addAction(self._act, QLineEdit.ActionPosition.TrailingPosition)

    def _toggle(self):
        visible = self.echoMode() == QLineEdit.EchoMode.Password
        self.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self._act.setIcon(icon("eye-off" if visible else "eye", theme.MUTED, 18))
        self._act.setText("Masquer le mot de passe" if visible else "Afficher le mot de passe")


def text_field(placeholder: str, leading_icon: str = "") -> QLineEdit:
    w = QLineEdit()
    w.setPlaceholderText(placeholder)
    w.setProperty("size", "lg")
    if leading_icon:
        w.addAction(icon(leading_icon, theme.MUTED, 18), QLineEdit.ActionPosition.LeadingPosition)
    return w


# ----------------------------------------------------------------------------
# Panneau de marque (écrans de connexion et d'inscription)
# ----------------------------------------------------------------------------

class BrandPanel(QWidget):
    """Panneau gauche des écrans d'accueil : dégradé de marque et arguments."""

    FEATURES = [
        ("Extraction automatique", "PDF, photos et scans lus en quelques secondes."),
        ("Contrôle de la TVA", "Écarts, doublons et montants inhabituels signalés."),
        ("Rapports prêts à envoyer", "Synthèse mensuelle en PDF pour votre comptable."),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(56, 48, 56, 40)
        lay.setSpacing(0)

        top = QHBoxLayout()
        top.setSpacing(12)
        mark = QLabel()
        mark.setFixedSize(40, 40)
        mark.setStyleSheet("background: rgba(255,255,255,0.16); border-radius: 11px;")
        inner = QLabel(mark)
        inner.setPixmap(pixmap("invoice", "#FFFFFF", 22, 1.8))
        inner.setGeometry(9, 9, 22, 22)
        name = QLabel("FactureIA")
        name.setStyleSheet("color:#FFFFFF; font-size:19px; font-weight:700;")
        top.addWidget(mark)
        top.addWidget(name)
        top.addStretch()
        lay.addLayout(top)

        lay.addStretch(3)

        title = QLabel("La comptabilité de vos\nfactures, sans ressaisie.")
        title.setStyleSheet("color:#FFFFFF; font-size:34px; font-weight:700;")
        lay.addWidget(title)
        lay.addSpacing(16)
        sub = QLabel("Importez vos factures fournisseurs : montants, TVA et\n"
                     "échéances sont extraits et vérifiés pour vous.")
        sub.setStyleSheet("color: rgba(255,255,255,0.82); font-size:15px;")
        lay.addWidget(sub)
        lay.addSpacing(40)

        for t, d in self.FEATURES:
            row = QHBoxLayout()
            row.setSpacing(14)
            chk = QLabel()
            chk.setFixedSize(28, 28)
            chk.setStyleSheet("background: rgba(255,255,255,0.18); border-radius: 14px;")
            ic = QLabel(chk)
            ic.setPixmap(pixmap("check", "#FFFFFF", 16, 2.2))
            ic.setGeometry(6, 6, 16, 16)
            col = QVBoxLayout()
            col.setSpacing(2)
            a = QLabel(t)
            a.setStyleSheet("color:#FFFFFF; font-size:14px; font-weight:600;")
            b = QLabel(d)
            b.setStyleSheet("color: rgba(255,255,255,0.75); font-size:13px;")
            col.addWidget(a)
            col.addWidget(b)
            row.addWidget(chk, 0, Qt.AlignmentFlag.AlignTop)
            row.addLayout(col)
            row.addStretch()
            lay.addLayout(row)
            lay.addSpacing(18)

        lay.addStretch(4)
        foot = QLabel("Côte d'Ivoire  ·  SYSCOHADA  ·  TVA 18 %  ·  FCFA")
        foot.setStyleSheet("color: rgba(255,255,255,0.65); font-size:12px;")
        lay.addWidget(foot)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QBrush(theme.brand_gradient(0, 0, w, h)))
        # Motif discret : grands cercles concentriques en bas à droite
        pen = QPen(QColor(255, 255, 255, 22), 1.2)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = w * 0.92, h * 0.88
        for r in range(90, 900, 70):
            p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
        p.end()


class AuthShell(QWidget):
    """Mise en page des écrans d'accueil : panneau de marque + formulaire centré."""

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.brand = BrandPanel()
        self.brand.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self.brand, 11)

        self.right = QWidget()
        self.right.setObjectName("auth_right")
        self.right.setStyleSheet(f"QWidget#auth_right {{ background: {theme.SURFACE}; }}")
        root.addWidget(self.right, 9)
        rl = QVBoxLayout(self.right)
        rl.setContentsMargins(40, 40, 40, 32)
        rl.addStretch()
        self.form_host = QWidget()
        self.form_host.setMaximumWidth(400)
        self.form_host.setMinimumWidth(320)
        rl.addWidget(self.form_host, 0, Qt.AlignmentFlag.AlignHCenter)
        rl.addStretch()
        foot = theme.set_role(QLabel("Version 1.0  ·  Données traitées sur cet ordinateur"), "caption")
        rl.addWidget(foot, 0, Qt.AlignmentFlag.AlignHCenter)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # Sous 980 px de large, on masque le panneau de marque
        self.brand.setVisible(self.width() >= 980)


class Spinner(QWidget):
    """Indicateur circulaire animé au dégradé de marque."""

    def __init__(self, size: int = 28, parent=None):
        super().__init__(parent)
        from PyQt6.QtCore import QTimer

        self.setFixedSize(size, size)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self._timer.start()
        self.show()

    def stop(self):
        self._timer.stop()

    def _tick(self):
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        r = QRectF(3, 3, s - 6, s - 6)
        p.setPen(QPen(QColor(theme.LINE), 3))
        p.drawEllipse(r)
        pen = QPen(QBrush(theme.brand_gradient(0, 0, s, s)), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, int(-self._angle * 16), int(100 * 16))
        p.end()


class Avatar(QLabel):
    """Pastille ronde avec l'initiale de l'utilisateur."""

    def __init__(self, text: str = "?", size: int = 34, parent=None):
        super().__init__(text, parent)
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            f"background:{theme.gradient_css('d')}; color:#FFFFFF; border-radius:{size // 2}px;"
            f"font-weight:700; font-size:{int(size * 0.4)}px;"
        )


class ClickableLabel(QLabel):
    clicked = pyqtSignal()

    def mousePressEvent(self, e):
        self.clicked.emit()
        super().mousePressEvent(e)


class ChartView(QWidget):
    """Affiche un graphique (image) en s'adaptant à la largeur disponible.

    Remplace le QLabel à taille fixe : le graphique suit la largeur de la
    carte, sans barre de défilement horizontale. API proche de QLabel
    (setText, clear) pour rester compatible avec l'ancien code.
    """

    def __init__(self, empty_text: str = "Aucune donnée pour le moment",
                 max_height: int = 420, parent=None):
        super().__init__(parent)
        self._pix = None
        self._text = empty_text
        self._max_h = max_height
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(120)
        self.setFixedHeight(220)

    def set_image(self, path: str) -> bool:
        from PyQt6.QtGui import QPixmap
        pix = QPixmap(path)
        if pix.isNull():
            return False
        self._pix = pix
        self._fit()
        self.update()
        return True

    def setText(self, text: str):
        self._text = text
        self._pix = None
        self.setFixedHeight(220)
        self.update()

    def clear(self):
        self._pix = None
        self.update()

    def _fit(self):
        if self._pix is None or self.width() <= 0:
            return
        ratio = self._pix.height() / max(1, self._pix.width())
        self.setFixedHeight(max(160, min(self._max_h, int(self.width() * ratio))))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def paintEvent(self, _):
        p = QPainter(self)
        if self._pix is None:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._text)
            p.end()
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        sz = self._pix.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = (self.width() - sz.width()) // 2
        y = (self.height() - sz.height()) // 2
        p.drawPixmap(QRectF(x, y, sz.width(), sz.height()), self._pix,
                     QRectF(self._pix.rect()))
        p.end()


# ----------------------------------------------------------------------------
# Calendrier des périodes
# ----------------------------------------------------------------------------

_NO_DATE_YEAR = 1900     # date « Toutes les dates » utilisée par les filtres


class PeriodCalendar(QCalendarWidget):
    """Calendrier lisible : grandes cases, jour sélectionné plein,
    aujourd'hui entouré, jours des autres mois atténués, lundi en premier,
    noms en français, boutons Aujourd'hui et Effacer en bas."""

    cleared = pyqtSignal()

    def __init__(self, parent=None, allow_clear: bool = False):
        super().__init__(parent)
        self.setObjectName("period_calendar")
        self.setLocale(QLocale(QLocale.Language.French, QLocale.Country.IvoryCoast))
        self.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.setGridVisible(False)
        self.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        self.setMinimumSize(372, 368)

        # En-têtes des jours : gris, pas de rouge pour le week-end
        head = QTextCharFormat()
        head.setForeground(QColor(theme.MUTED))
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.DemiBold)
        head.setFont(f)
        self.setHeaderTextFormat(head)
        for d in Qt.DayOfWeek:
            self.setWeekdayTextFormat(d, head)

        # Barre de navigation : chevrons et mois / année lisibles
        prev = self.findChild(QToolButton, "qt_calendar_prevmonth")
        nxt = self.findChild(QToolButton, "qt_calendar_nextmonth")
        if prev is not None:
            prev.setIcon(icon("chevron-left", theme.INK, 18))
            prev.setToolTip("Mois précédent")
        if nxt is not None:
            nxt.setIcon(icon("chevron-right", theme.INK, 18))
            nxt.setToolTip("Mois suivant")
        for name in ("qt_calendar_prevmonth", "qt_calendar_nextmonth"):
            b = self.findChild(QToolButton, name)
            if b is not None:
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setFixedSize(32, 32)

        # Pied : Aujourd'hui / Effacer
        foot = QWidget(self)
        foot.setObjectName("period_calendar_foot")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(12, 6, 12, 10)
        fl.setSpacing(8)
        self.btn_today = QPushButton("Aujourd'hui")
        self.btn_today.setObjectName("cal_link")
        self.btn_today.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_today.clicked.connect(self._go_today)
        fl.addWidget(self.btn_today)
        fl.addStretch()
        self.btn_clear = QPushButton("Toutes les dates")
        self.btn_clear.setObjectName("cal_link_muted")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.clicked.connect(self.cleared.emit)
        self.btn_clear.setVisible(allow_clear)
        fl.addWidget(self.btn_clear)
        lay = self.layout()
        if lay is not None:
            lay.addWidget(foot)

    # -- comportement ------------------------------------------------
    def _go_today(self):
        today = QDate.currentDate()
        self.setSelectedDate(today)
        self.setCurrentPage(today.year(), today.month())
        self.clicked.emit(today)     # ferme la fenêtre du champ date

    def showEvent(self, e):
        # Filtre sur « Toutes les dates » : on ouvre sur le mois en cours
        # au lieu de janvier 1900.
        super().showEvent(e)
        if self.selectedDate().year() <= _NO_DATE_YEAR:
            today = QDate.currentDate()
            self.setCurrentPage(today.year(), today.month())

    # -- dessin des cases ---------------------------------------------
    def paintCell(self, p: QPainter, rect: QRect, date):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(rect, QColor(theme.SURFACE))

        in_month = date.month() == self.monthShown()
        selected = date == self.selectedDate()
        today = date == QDate.currentDate()
        weekend = date.dayOfWeek() >= 6

        side = min(rect.width(), rect.height()) - 6
        cell = QRectF(rect.center().x() - side / 2 + 0.5,
                      rect.center().y() - side / 2 + 0.5, side, side)

        f = QFont(p.font())
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.Medium)

        if selected:
            g = QLinearGradient(cell.topLeft(), cell.bottomRight())
            g.setColorAt(0, QColor(theme.BRAND_1))
            g.setColorAt(1, QColor(theme.BRAND_2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(cell, 10, 10)
            fg = QColor("#FFFFFF")
            f.setWeight(QFont.Weight.Bold)
        elif today:
            p.setBrush(QColor(theme.BRAND_SOFT))
            p.setPen(QPen(QColor(theme.BRAND), 1.6))
            p.drawRoundedRect(cell.adjusted(0.8, 0.8, -0.8, -0.8), 10, 10)
            fg = QColor(theme.BRAND_DARK)
            f.setWeight(QFont.Weight.Bold)
        elif not in_month:
            fg = QColor(theme.PLACEHOLDER)
        elif weekend:
            fg = QColor(theme.INK_2)
        else:
            fg = QColor(theme.INK)

        p.setFont(f)
        p.setPen(fg)
        p.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(date.day()))
        p.restore()


def setup_date_field(edit, allow_clear: bool = False):
    """Branche le calendrier lisible sur un QDateEdit existant.
    allow_clear : affiche « Toutes les dates » (filtres)."""
    cal = PeriodCalendar(allow_clear=allow_clear)
    edit.setCalendarPopup(True)
    edit.setCalendarWidget(cal)
    if allow_clear:
        def _clear():
            edit.setDate(QDate(_NO_DATE_YEAR, 1, 1))
            win = cal.window()
            if win is not None and win is not edit.window():
                win.hide()
        cal.cleared.connect(_clear)
    return cal
