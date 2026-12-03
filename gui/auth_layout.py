"""
Mise en page des écrans de connexion et d'inscription.

Fond sombre éclairé par deux halos aux couleurs de la marque, et au centre
une carte en deux parties : le formulaire à gauche, un aperçu du produit à
droite (indicateur, graphique, factures contrôlées). En fenêtre étroite,
l'aperçu disparaît et seule la carte du formulaire reste.

API conservée : AuthShell().form_host reçoit le formulaire.
"""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient,
)
from PyQt6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget,
)

from gui import theme
from gui.icons import pixmap
from gui.widgets import LogoMark


def _shadow(w: QWidget, blur=48, y=18, alpha=70, color=(10, 6, 20)):
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y)
    eff.setColor(QColor(*color, alpha))
    w.setGraphicsEffect(eff)


# ══════════════════════════════════════════════════════════════════════
#  Fond
# ══════════════════════════════════════════════════════════════════════
class AuroraBackground(QWidget):
    """Fond sombre, deux halos de couleur et une trame de points discrète."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#110E15"))

        def glow(cx, cy, r, color, alpha):
            g = QRadialGradient(QPointF(cx, cy), r)
            c = QColor(color)
            c.setAlpha(alpha)
            g.setColorAt(0.0, c)
            c2 = QColor(color)
            c2.setAlpha(0)
            g.setColorAt(1.0, c2)
            p.fillRect(self.rect(), QBrush(g))

        glow(w * 0.12, h * 0.05, max(w, h) * 0.55, theme.BRAND_1, 120)
        glow(w * 0.95, h * 1.02, max(w, h) * 0.55, theme.BRAND_2, 95)
        glow(w * 0.60, h * 0.45, max(w, h) * 0.35, "#5B1A7A", 40)

        # Trame de points
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 14))
        step = 28
        for x in range(step // 2, w, step):
            for y in range(step // 2, h, step):
                p.drawEllipse(QPointF(x, y), 0.9, 0.9)
        p.end()


# ══════════════════════════════════════════════════════════════════════
#  Aperçu du produit (partie droite de la carte)
# ══════════════════════════════════════════════════════════════════════
class _MiniCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mini")
        self.setStyleSheet(
            "QFrame#mini { background: #FFFFFF; border-radius: 14px; }"
            "QFrame#mini QLabel { background: transparent; }"
        )
        _shadow(self, blur=40, y=14, alpha=80, color=(60, 0, 30))


class _MiniBars(QWidget):
    """Petit histogramme dessiné (six mois, le dernier mis en avant)."""

    VALUES = [0.80, 0.76, 0.42, 0.66, 0.86, 0.97]
    LABELS = ["Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov."]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(96)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        base = h - 18
        n = len(self.VALUES)
        slot = w / n
        bw = min(26.0, slot * 0.52)
        f = p.font()
        f.setPixelSize(10)
        p.setFont(f)
        for i, v in enumerate(self.VALUES):
            x = i * slot + (slot - bw) / 2
            bh = (base - 4) * v
            r = QRectF(x, base - bh, bw, bh)
            path = QPainterPath()
            path.addRoundedRect(r, 5, 5)
            if i == n - 1:
                p.fillPath(path, QBrush(theme.brand_gradient(0, r.top(), 0, r.bottom())))
            else:
                p.fillPath(path, QColor(theme.BRAND_SOFT_2))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(i * slot, base + 4, slot, 14),
                       Qt.AlignmentFlag.AlignHCenter, self.LABELS[i])
        p.end()


def _lbl(text: str, css: str) -> QLabel:
    l = QLabel(text)
    l.setStyleSheet(css + " background: transparent;")
    return l


def _chip(text: str, fg: str, bg: str) -> QLabel:
    c = QLabel(text)
    c.setStyleSheet(f"color:{fg}; background:{bg}; border-radius:9px; padding:2px 9px;"
                    "font-size:11px; font-weight:600;")
    return c


class ShowcasePanel(QWidget):
    """Partie droite : dégradé de marque et faux écran de l'application."""

    RADIUS = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 44, 48, 36)
        lay.setSpacing(0)

        lay.addWidget(_lbl("FACTUREIA DESKTOP",
                           "color: rgba(255,255,255,0.72); font-size:11px; font-weight:700;"))
        lay.addSpacing(10)
        head = _lbl("Chaque facture vérifiée\navant d'arriver en comptabilité.",
                    "color:#FFFFFF; font-size:26px; font-weight:700;")
        lay.addWidget(head)
        lay.addSpacing(30)

        # Carte 1 : indicateur
        kpi = _MiniCard()
        kl = QVBoxLayout(kpi)
        kl.setContentsMargins(20, 16, 20, 16)
        kl.setSpacing(4)
        r1 = QHBoxLayout()
        r1.addWidget(_lbl("Total TTC  ·  novembre", f"color:{theme.MUTED}; font-size:12px;"))
        r1.addStretch()
        r1.addWidget(_chip("+10 % sur octobre", theme.SUCCESS, theme.SUCCESS_SOFT))
        kl.addLayout(r1)
        r2 = QHBoxLayout()
        r2.setSpacing(6)
        r2.addWidget(_lbl("2 718 720", f"color:{theme.INK}; font-size:26px; font-weight:700;"))
        r2.addWidget(_lbl("FCFA", f"color:{theme.MUTED}; font-size:13px; font-weight:600;"),
                     0, Qt.AlignmentFlag.AlignBottom)
        r2.addStretch()
        kl.addLayout(r2)
        kl.addSpacing(6)
        kl.addWidget(_MiniBars())
        row_k = QHBoxLayout()
        row_k.addWidget(kpi)
        row_k.addSpacing(56)
        lay.addLayout(row_k)
        lay.addSpacing(16)

        # Carte 2 : factures contrôlées
        inv = _MiniCard()
        il = QVBoxLayout(inv)
        il.setContentsMargins(18, 14, 18, 14)
        il.setSpacing(10)
        il.addWidget(_lbl("Dernières factures importées",
                          f"color:{theme.INK}; font-size:13px; font-weight:600;"))
        for nom, detail, badge, kind in (
            ("SODECI", "F-2611-003  ·  712 720 FCFA", "Conforme", "ok"),
            ("Total Energies", "F-2611-014  ·  333 940 FCFA", "TVA à vérifier", "warn"),
        ):
            row = QHBoxLayout()
            row.setSpacing(12)
            ic = QLabel()
            ic.setFixedSize(34, 34)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setStyleSheet(f"background:{theme.BRAND_SOFT}; border-radius:9px;")
            ic.setPixmap(pixmap("invoice", theme.BRAND, 18))
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(_lbl(nom, f"color:{theme.INK}; font-size:13px; font-weight:600;"))
            col.addWidget(_lbl(detail, f"color:{theme.MUTED}; font-size:11.5px;"))
            row.addWidget(ic)
            row.addLayout(col)
            row.addStretch()
            if kind == "ok":
                row.addWidget(_chip(badge, theme.SUCCESS, theme.SUCCESS_SOFT))
            else:
                row.addWidget(_chip(badge, theme.WARNING, "#FDF1DE"))
            il.addLayout(row)
        row_i = QHBoxLayout()
        row_i.addSpacing(56)
        row_i.addWidget(inv)
        lay.addLayout(row_i)

        lay.addStretch()
        lay.addSpacing(24)

        feats = QHBoxLayout()
        feats.setSpacing(22)
        for t in ("Extraction automatique", "Contrôle de la TVA", "Rapports PDF"):
            f = QHBoxLayout()
            f.setSpacing(7)
            ic = QLabel()
            ic.setPixmap(pixmap("check-circle", "#FFFFFF", 16, 2.0))
            ic.setStyleSheet("background: transparent;")
            f.addWidget(ic)
            f.addWidget(_lbl(t, "color: rgba(255,255,255,0.9); font-size:12px; font-weight:500;"))
            feats.addLayout(f)
        feats.addStretch()
        lay.addLayout(feats)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, r = self.width(), self.height(), self.RADIUS
        # Seuls les coins de droite sont arrondis (ceux de la carte)
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(w - r, 0)
        path.quadTo(w, 0, w, r)
        path.lineTo(w, h - r)
        path.quadTo(w, h, w - r, h)
        path.lineTo(0, h)
        path.closeSubpath()
        p.fillPath(path, QBrush(theme.brand_gradient(0, 0, w, h)))

        # Reflets : halo clair en haut et anneaux discrets
        p.save()
        p.setClipPath(path)
        g = QRadialGradient(QPointF(w * 0.85, h * 0.05), w * 0.7)
        g.setColorAt(0, QColor(255, 255, 255, 60))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), QBrush(g))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        cx, cy = w * 1.02, h * 0.98
        for rad in range(80, 900, 64):
            p.drawEllipse(QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad))
        p.restore()
        p.end()


# ══════════════════════════════════════════════════════════════════════
#  Carte centrale
# ══════════════════════════════════════════════════════════════════════
class _AuthCard(QWidget):
    RADIUS = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        _shadow(self, blur=80, y=30, alpha=150, color=(0, 0, 0))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self.RADIUS, self.RADIUS)
        p.fillPath(path, QColor(theme.SURFACE))
        p.end()


class AuthShell(AuroraBackground):
    """Fond + barre du haut + carte (formulaire et aperçu)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(48, 32, 48, 28)
        root.setSpacing(0)

        # Barre du haut
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(LogoMark(34))
        name = QLabel("FactureIA")
        name.setStyleSheet("color:#FFFFFF; font-size:18px; font-weight:700; background:transparent;")
        top.addWidget(name)
        top.addStretch()
        tag = QLabel("Côte d'Ivoire  ·  SYSCOHADA  ·  TVA 18 %")
        tag.setStyleSheet("color: rgba(255,255,255,0.55); font-size:12px; background:transparent;")
        top.addWidget(tag)
        root.addLayout(top)
        root.addStretch(1)

        # Carte
        self.card = _AuthCard()
        self.card.setMaximumWidth(1120)
        self.card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        cl = QHBoxLayout(self.card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        left = QWidget()
        left.setObjectName("auth_left")
        left.setStyleSheet("QWidget#auth_left { background: transparent; }")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(56, 48, 56, 40)
        ll.addStretch()
        self.form_host = QWidget()
        self.form_host.setMinimumWidth(320)
        self.form_host.setMaximumWidth(380)
        ll.addWidget(self.form_host, 0, Qt.AlignmentFlag.AlignHCenter)
        ll.addStretch()
        cl.addWidget(left, 9)

        self.brand = ShowcasePanel()      # nom conservé pour compatibilité
        cl.addWidget(self.brand, 11)

        hold = QHBoxLayout()
        hold.addStretch()
        hold.addWidget(self.card, 100)
        hold.addStretch()
        root.addLayout(hold)
        root.addStretch(1)

        foot = QLabel("Version 1.4  ·  Vos factures restent enregistrées sur cet ordinateur")
        foot.setStyleSheet("color: rgba(255,255,255,0.45); font-size:11.5px; background:transparent;")
        root.addSpacing(18)
        root.addWidget(foot, 0, Qt.AlignmentFlag.AlignHCenter)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        wide = self.width() >= 1120
        self.brand.setVisible(wide)
        self.card.setMaximumWidth(1120 if wide else 520)
