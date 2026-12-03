"""
Thème visuel de FactureIA Desktop.

Toutes les couleurs, polices et styles Qt sont définis ici. Les fenêtres
n'utilisent plus de couleurs codées en dur : modifier ce fichier suffit
pour changer l'apparence de toute l'application.

Couleur de marque : dégradé #EC089E (magenta) vers #EF0F49 (framboise).
"""
from __future__ import annotations

import os

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QFontDatabase, QLinearGradient, QPainter,
    QPainterPath, QPen,
)

# ----------------------------------------------------------------------------
# Couleurs
# ----------------------------------------------------------------------------

BRAND_1 = "#EC089E"        # début du dégradé
BRAND_2 = "#EF0F49"        # fin du dégradé
BRAND = "#ED0B72"          # couleur unie (liens, focus, icônes actives)
BRAND_DARK = "#C7086A"     # survol
BRAND_SOFT = "#FDEAF3"     # fond teinté léger (sélection, badges)
BRAND_SOFT_2 = "#FBD3E6"

INK = "#16151B"            # texte principal
INK_2 = "#4A4853"          # texte secondaire
MUTED = "#8B8994"          # texte atténué
PLACEHOLDER = "#B3B1BA"

PAPER = "#F7F6F8"          # fond de l'application
SURFACE = "#FFFFFF"        # cartes
SURFACE_2 = "#FBFAFC"      # en-têtes de tableau, zones secondaires
LINE = "#E9E7EC"           # bordures
LINE_2 = "#F1EFF3"         # séparateurs internes

SIDEBAR = "#141218"        # barre latérale
SIDEBAR_2 = "#1D1A22"      # survol barre latérale
SIDEBAR_TEXT = "#A7A3B0"
SIDEBAR_LINE = "#25222B"

SUCCESS = "#0E8A5F"
SUCCESS_SOFT = "#E4F4EC"
WARNING = "#B86E00"
WARNING_SOFT = "#FCF1DE"
DANGER = "#D92D20"
DANGER_SOFT = "#FDECEA"

# Palette des graphiques (dégradé de marque puis tons neutres)
CHART_COLORS = [
    "#EC089E", "#EF0F49", "#F2668B", "#7A1C5C", "#F59E0B",
    "#3F3A4A", "#C4B5C8", "#0E8A5F", "#8B8994", "#FBB6CE",
]

RADIUS = 10
FONT_FAMILY = "Inter"
FONT_FALLBACK = "'Inter', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
MONO_FALLBACK = "'Cascadia Mono', 'Consolas', 'JetBrains Mono', monospace"

_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def gradient_css(direction: str = "h") -> str:
    """Dégradé de marque au format feuille de style Qt."""
    x2, y2 = (1, 0) if direction == "h" else (1, 1)
    return (f"qlineargradient(x1:0, y1:0, x2:{x2}, y2:{y2}, "
            f"stop:0 {BRAND_1}, stop:1 {BRAND_2})")


def gradient_hover_css() -> str:
    return ("qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 #D4078E, stop:1 #D60D41)")


def brand_gradient(x1: float, y1: float, x2: float, y2: float) -> QLinearGradient:
    g = QLinearGradient(x1, y1, x2, y2)
    g.setColorAt(0.0, QColor(BRAND_1))
    g.setColorAt(1.0, QColor(BRAND_2))
    return g


# ----------------------------------------------------------------------------
# Polices
# ----------------------------------------------------------------------------

def load_fonts(app=None) -> str:
    """Charge Inter (fournie dans gui/fonts) et l'applique à l'application."""
    family = None
    if os.path.isdir(_FONTS_DIR):
        for name in sorted(os.listdir(_FONTS_DIR)):
            if name.lower().endswith((".otf", ".ttf")):
                fid = QFontDatabase.addApplicationFont(os.path.join(_FONTS_DIR, name))
                fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
                if fams and family is None:
                    family = fams[0]
    family = family or "Segoe UI"
    if app is not None:
        f = QFont(family, 10)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        app.setFont(f)
    return family


# ----------------------------------------------------------------------------
# Logo vectoriel (aucune image ni emoji nécessaire)
# ----------------------------------------------------------------------------

def paint_logo(p: QPainter, rect: QRectF, radius_ratio: float = 0.26) -> None:
    """Dessine le logo FactureIA : carré au dégradé de marque et facture stylisée."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = min(rect.width(), rect.height())
    r = QRectF(rect.x(), rect.y(), s, s)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(brand_gradient(r.left(), r.top(), r.right(), r.bottom())))
    p.drawRoundedRect(r, s * radius_ratio, s * radius_ratio)

    # Feuille blanche avec coin replié
    w, h = s * 0.44, s * 0.56
    x, y = r.center().x() - w / 2, r.center().y() - h / 2
    fold = s * 0.13
    path = QPainterPath()
    path.moveTo(x, y + s * 0.04)
    path.quadTo(x, y, x + s * 0.04, y)
    path.lineTo(x + w - fold, y)
    path.lineTo(x + w, y + fold)
    path.lineTo(x + w, y + h - s * 0.04)
    path.quadTo(x + w, y + h, x + w - s * 0.04, y + h)
    path.lineTo(x + s * 0.04, y + h)
    path.quadTo(x, y + h, x, y + h - s * 0.04)
    path.closeSubpath()
    p.setBrush(QColor(255, 255, 255))
    p.drawPath(path)

    # Lignes de texte et ligne de total
    pen = QPen(QColor(BRAND_2), max(1.0, s * 0.045))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    lx1, lx2 = x + w * 0.22, x + w * 0.78
    for i, k in enumerate((0.30, 0.46)):
        p.drawLine(QPointF(lx1, y + h * k), QPointF(lx2 - (w * 0.18 if i else 0), y + h * k))
    pen.setColor(QColor(BRAND_1))
    p.setPen(pen)
    p.drawLine(QPointF(x + w * 0.48, y + h * 0.74), QPointF(lx2, y + h * 0.74))
    p.restore()


# ----------------------------------------------------------------------------
# Feuille de style globale
# ----------------------------------------------------------------------------

def _asset(name: str, svg: str) -> str:
    """Écrit une petite image SVG utilisée par la feuille de style ; renvoie
    son chemin (barres obliques, comme l'attend Qt)."""
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "factureia-ui")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
    except OSError:
        pass
    return path.replace("\\", "/")


def app_qss() -> str:
    chevron = _asset("chevron-down.svg",
        f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" '
        f'fill="none" stroke="{MUTED}" stroke-width="2.4" stroke-linecap="round" '
        f'stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>')
    tick = _asset("check-white.svg",
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" '
        'fill="none" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>')
    g = gradient_css()
    gh = gradient_hover_css()
    return f"""
* {{ font-family: {FONT_FALLBACK}; }}
QWidget {{ color: {INK}; font-size: 13px; }}
QMainWindow, QDialog {{ background: {PAPER}; }}
QLabel {{ background: transparent; }}
QToolTip {{
    background: {INK}; color: #FFFFFF; border: none;
    padding: 6px 8px; border-radius: 6px; font-size: 12px;
}}

/* ---------- Typographie ---------- */
QLabel[role="h1"]      {{ font-size: 24px; font-weight: 700; color: {INK}; }}
QLabel[role="h2"]      {{ font-size: 15px; font-weight: 600; color: {INK}; }}
QLabel[role="sub"]     {{ font-size: 13px; color: {MUTED}; }}
QLabel[role="caption"] {{ font-size: 12px; color: {MUTED}; }}
QLabel[role="overline"] {{ font-size: 11px; font-weight: 600; color: {MUTED}; }}
QLabel[role="field"]   {{ font-size: 12px; font-weight: 600; color: {INK_2}; }}
QLabel[role="error"]   {{ font-size: 12px; color: {DANGER}; }}

/* ---------- Cartes ---------- */
QFrame[card="true"] {{
    background: {SURFACE}; border: 1px solid {LINE}; border-radius: {RADIUS}px;
}}
QFrame[card="true"] QLabel {{ background: transparent; }}

/* ---------- Boutons ---------- */
QPushButton {{
    background: {SURFACE}; color: {INK}; border: 1px solid {LINE};
    border-radius: 8px; padding: 0 14px; min-height: 34px; font-weight: 500;
}}
QPushButton:hover {{ background: {SURFACE_2}; border-color: #DAD7DF; }}
QPushButton:pressed {{ background: {LINE_2}; }}
QPushButton:disabled {{ color: {PLACEHOLDER}; background: {SURFACE_2}; }}
QPushButton:focus {{ outline: none; }}

QPushButton[variant="primary"] {{
    background: {g}; color: #FFFFFF; border: none; font-weight: 600;
}}
QPushButton[variant="primary"]:hover {{ background: {gh}; }}
QPushButton[variant="primary"]:disabled {{ background: {BRAND_SOFT_2}; color: #FFFFFF; }}

QPushButton[variant="ghost"] {{
    background: transparent; border: none; color: {INK_2}; padding: 0 8px;
}}
QPushButton[variant="ghost"]:hover {{ background: {LINE_2}; color: {INK}; }}

QPushButton[variant="link"] {{
    background: transparent; border: none; color: {BRAND};
    font-weight: 600; padding: 0 2px; min-height: 0;
}}
QPushButton[variant="link"]:hover {{ color: {BRAND_DARK}; }}

QPushButton[variant="danger"] {{
    background: {SURFACE}; color: {DANGER}; border: 1px solid #F3C7C3;
}}
QPushButton[variant="danger"]:hover {{ background: {DANGER_SOFT}; }}

QPushButton[variant="icon"] {{
    background: {SURFACE}; border: 1px solid {LINE}; padding: 0;
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
}}
QPushButton[variant="icon"]:hover {{ background: {SURFACE_2}; }}

QPushButton[variant="segment"] {{
    background: transparent; border: none; color: {INK_2}; padding: 0 14px;
    min-height: 30px; border-radius: 7px;
}}
QPushButton[variant="segment"]:checked {{
    background: {SURFACE}; color: {INK}; font-weight: 600; border: 1px solid {LINE};
}}
QFrame[segmented="true"] {{
    background: {LINE_2}; border-radius: 9px; border: 1px solid {LINE};
}}

/* ---------- Champs ---------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox {{
    background: {SURFACE}; border: 1px solid {LINE}; border-radius: 8px;
    padding: 0 10px; min-height: 34px; color: {INK};
    selection-background-color: {BRAND_SOFT_2}; selection-color: {INK};
}}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover {{ border-color: #D9D6DE; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border: 1px solid {BRAND}; }}
QLineEdit[size="lg"] {{ min-height: 44px; padding: 0 14px; font-size: 14px; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{
    image: url("{chevron}"); width: 12px; height: 12px; margin-right: 10px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE}; border: 1px solid {LINE}; border-radius: 8px;
    padding: 4px; outline: none; selection-background-color: {BRAND_SOFT};
    selection-color: {INK};
}}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 0 8px; border-radius: 6px; }}

QCheckBox {{ spacing: 8px; color: {INK_2}; font-size: 12px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #CFCBD5; background: {SURFACE};
}}
QCheckBox::indicator:checked {{ background: {g}; border: none; image: url("{tick}"); }}

/* ---------- Tableaux ---------- */
QTableWidget, QTableView {{
    background: {SURFACE}; border: none; gridline-color: transparent;
    selection-background-color: {BRAND_SOFT}; selection-color: {INK};
    alternate-background-color: {SURFACE_2}; font-size: 13px;
}}
QTableWidget::item, QTableView::item {{
    padding: 0 10px; border-bottom: 1px solid {LINE_2};
}}
QTableWidget::item:selected {{ background: {BRAND_SOFT}; color: {INK}; }}
QHeaderView {{ background: {SURFACE}; }}
QHeaderView::section {{
    background: {SURFACE_2}; color: {MUTED}; border: none;
    border-bottom: 1px solid {LINE}; padding: 0 10px; height: 36px;
    font-size: 11px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {SURFACE_2}; border: none; }}

/* ---------- Barres de défilement ---------- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #D6D3DB; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #BEBAC5; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #D6D3DB; border-radius: 3px; min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- Progression ---------- */
QProgressBar {{ background: {LINE_2}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {g}; border-radius: 2px; }}

/* ---------- Divers ---------- */
QTextEdit {{ background: transparent; border: none; font-size: 13px; color: {INK_2}; }}
QMessageBox {{ background: {SURFACE}; }}
QMessageBox QLabel {{ color: {INK}; font-size: 13px; }}
QMessageBox QPushButton {{ min-width: 88px; }}
QInputDialog {{ background: {SURFACE}; }}

/* ---------- Calendrier des périodes ---------- */
QCalendarWidget {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 12px; }}
QCalendarWidget QWidget {{ alternate-background-color: {SURFACE}; background: {SURFACE}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background: {SURFACE}; border-bottom: 1px solid {LINE_2};
    min-height: 50px; padding: 4px 8px;
}}
QCalendarWidget QToolButton {{
    color: {INK}; background: transparent; border: none; border-radius: 8px;
    font-size: 15px; font-weight: 700; padding: 4px 8px;
}}
QCalendarWidget QToolButton:hover {{ background: {BRAND_SOFT}; color: {BRAND_DARK}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QSpinBox#qt_calendar_yearedit {{
    font-size: 15px; font-weight: 700; min-width: 70px; padding: 2px 6px;
}}
QCalendarWidget QAbstractItemView {{
    background: {SURFACE}; border: none; outline: 0;
    selection-background-color: transparent; selection-color: {INK};
}}
QCalendarWidget QMenu {{ font-size: 13px; }}
QWidget#period_calendar_foot {{ border-top: 1px solid {LINE_2}; }}
QPushButton#cal_link, QPushButton#cal_link_muted {{
    background: transparent; border: none; padding: 6px 4px;
    font-size: 13px; font-weight: 600; min-height: 0;
}}
QPushButton#cal_link {{ color: {BRAND}; }}
QPushButton#cal_link:hover {{ color: {BRAND_DARK}; }}
QPushButton#cal_link_muted {{ color: {MUTED}; }}
QPushButton#cal_link_muted:hover {{ color: {INK}; }}
"""


def apply(app) -> None:
    """À appeler une fois au démarrage (voir main.py)."""
    from PyQt6.QtGui import QPalette

    load_fonts(app)
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(PLACEHOLDER))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(BRAND))
    pal.setColor(QPalette.ColorRole.Window, QColor(PAPER))
    pal.setColor(QPalette.ColorRole.Base, QColor(SURFACE))
    pal.setColor(QPalette.ColorRole.Text, QColor(INK))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    app.setPalette(pal)
    app.setStyleSheet(app_qss())


def set_role(widget, role: str):
    """Raccourci : widget.setProperty('role', ...) pour les QLabel."""
    widget.setProperty("role", role)
    return widget


def set_variant(button, variant: str):
    button.setProperty("variant", variant)
    return button
