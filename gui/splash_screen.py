"""
Écran de démarrage - FactureIA Desktop

Animation d'environ 2,8 s, entièrement dessinée (aucune image) :
  1. le carré du logo apparaît en grandissant ;
  2. la feuille de la facture monte dans le carré, puis ses lignes se tracent ;
  3. le logo glisse vers la gauche et le nom « Facture IA » s'écrit lettre
     par lettre ;
  4. une fine barre de chargement se remplit, puis la fenêtre s'efface.

Émet `loading_done` au début du fondu de sortie : la fenêtre suivante
s'affiche alors derrière l'écran de démarrage, qui s'efface par-dessus.
Il n'y a donc aucun moment vide entre les deux fenêtres.
`prepare_next` est émis vers la fin de l'animation (le nom est écrit) pour
construire la fenêtre suivante à l'avance.
"""
from PyQt6.QtCore import (
    QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QWidget

from gui import theme

# ── Chronologie (millisecondes) ─────────────────────────────────────────
T_SQUARE = (0, 520)        # le carré apparaît
T_SHEET = (300, 780)       # la feuille monte
T_LINES = (700, 1180)      # les lignes se tracent
T_SLIDE = (1150, 1650)     # le logo glisse à gauche
T_NAME = (1300, 1950)      # le nom s'écrit
T_TAG = (1800, 2250)       # le sous-titre apparaît
T_BAR = (300, 2550)        # barre de chargement
T_PREPARE = 1980           # le nom est écrit : on prépare la connexion
T_OUT = (2600, 2950)       # fondu de sortie, la connexion apparaît dessous
T_END = T_OUT[1]

BG = "#110E15"
NAME_1 = "Facture"
NAME_2 = "IA"
TAGLINE = "Analyse et contrôle de vos factures fournisseurs"

_OUT_CUBIC = QEasingCurve(QEasingCurve.Type.OutCubic)
_OUT_BACK = QEasingCurve(QEasingCurve.Type.OutBack)
_IN_OUT = QEasingCurve(QEasingCurve.Type.InOutCubic)


def _phase(t: float, span: tuple, curve: QEasingCurve = _OUT_CUBIC) -> float:
    """Avancement 0 → 1 de l'étape `span` à l'instant t, avec easing."""
    a, b = span
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    return curve.valueForProgress((t - a) / (b - a))


def _lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


class SplashScreen(QWidget):
    loading_done = pyqtSignal()
    prepare_next = pyqtSignal()

    W, H = 600, 360
    LOGO = 76

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SplashScreen
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.W, self.H)
        self._t = 0.0
        self._finished = False
        self._prepared = False
        self._handed_over = False

        self._font_name = QFont(theme.FONT_FAMILY)
        self._font_name.setPixelSize(44)
        self._font_name.setWeight(QFont.Weight.Bold)
        self._font_name.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 98)
        self._font_tag = QFont(theme.FONT_FAMILY)
        self._font_tag.setPixelSize(14)

        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(float(T_END))
        self._anim.setDuration(T_END)
        self._anim.valueChanged.connect(self._tick)
        self._anim.finished.connect(self._close_after_fade)
        self._center()

    # ── Logique ──────────────────────────────────────────────────────
    def start(self):
        self.show()
        self._anim.start()
        QTimer.singleShot(T_END + 2500, self._close_after_fade)   # sécurité

    def set_time(self, ms: float):
        """Fige l'animation à un instant donné (aperçus et tests)."""
        self._t = float(ms)
        self.setWindowOpacity(1.0)
        self.update()

    def _tick(self, value):
        self._t = float(value)
        if not self._prepared and self._t >= T_PREPARE:
            self._prepared = True
            self.prepare_next.emit()
        if not self._handed_over and self._t >= T_OUT[0]:
            self._hand_over()
        self.setWindowOpacity(1.0 - _phase(self._t, T_OUT, _IN_OUT))
        self.update()

    def _hand_over(self):
        """Affiche la fenêtre suivante sous l'écran de démarrage."""
        if self._handed_over:
            return
        self._handed_over = True
        if not self._prepared:
            self._prepared = True
            self.prepare_next.emit()
        self.loading_done.emit()
        self.raise_()            # reste au-dessus pendant le fondu

    def _close_after_fade(self):
        if self._finished:
            return
        self._hand_over()
        self._finished = True
        self._anim.stop()
        self.close()

    def _center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2,
                  screen.center().y() - self.height() // 2)

    # ── Dessin ───────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = self._t

        card = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(card, 18, 18)
        p.fillPath(clip, QColor(BG))
        p.save()
        p.setClipPath(clip)

        # Halo rose derrière le logo, qui suit son déplacement
        slide = _phase(t, T_SLIDE, _IN_OUT)
        name_w = self._name_width()
        gap = 22
        group_w = self.LOGO + gap + name_w
        cx_center = self.W / 2 - self.LOGO / 2
        cx_left = self.W / 2 - group_w / 2
        logo_x = _lerp(cx_center, cx_left, slide)
        logo_y = self.H / 2 - self.LOGO / 2 - 14

        glow_k = _phase(t, T_SQUARE)
        if glow_k > 0:
            c = QPointF(logo_x + self.LOGO / 2, logo_y + self.LOGO / 2)
            g = QRadialGradient(c, 230)
            col = QColor(theme.BRAND_1)
            col.setAlpha(int(70 * glow_k))
            g.setColorAt(0, col)
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(card, QBrush(g))

        self._paint_logo(p, QRectF(logo_x, logo_y, self.LOGO, self.LOGO), t)
        self._paint_name(p, logo_x + self.LOGO + gap, logo_y, t)
        self._paint_tagline(p, t)
        self._paint_bar(p, card, t)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(clip)
        p.end()

    def _paint_logo(self, p: QPainter, box: QRectF, t: float):
        k = _phase(t, T_SQUARE, _OUT_BACK)
        if k <= 0:
            return
        s = self.LOGO * max(0.0, k)
        r = QRectF(box.center().x() - s / 2, box.center().y() - s / 2, s, s)
        p.save()
        p.setOpacity(min(1.0, _phase(t, T_SQUARE) * 1.4))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(theme.brand_gradient(r.left(), r.top(), r.right(), r.bottom())))
        p.drawRoundedRect(r, s * 0.26, s * 0.26)
        p.restore()

        # Feuille : géométrie identique à theme.paint_logo, à taille finale
        S = self.LOGO
        sheet_k = _phase(t, T_SHEET)
        if sheet_k <= 0:
            return
        w, h = S * 0.44, S * 0.56
        x = box.center().x() - w / 2
        y = box.center().y() - h / 2 + (1 - sheet_k) * S * 0.30
        fold = S * 0.13
        rr = S * 0.04
        path = QPainterPath()
        path.moveTo(x, y + rr)
        path.quadTo(x, y, x + rr, y)
        path.lineTo(x + w - fold, y)
        path.lineTo(x + w, y + fold)
        path.lineTo(x + w, y + h - rr)
        path.quadTo(x + w, y + h, x + w - rr, y + h)
        path.lineTo(x + rr, y + h)
        path.quadTo(x, y + h, x, y + h - rr)
        path.closeSubpath()

        sq = QPainterPath()
        sq.addRoundedRect(QRectF(box), S * 0.26, S * 0.26)
        p.save()
        p.setClipPath(sq)            # la feuille sort du bas du carré
        p.setOpacity(sheet_k)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawPath(path)
        p.restore()

        # Lignes de la facture, tracées l'une après l'autre
        lines_t = _phase(t, T_LINES, QEasingCurve(QEasingCurve.Type.Linear))
        if lines_t <= 0:
            return
        lx1, lx2 = x + w * 0.22, x + w * 0.78
        segs = [
            (QPointF(lx1, y + h * 0.30), QPointF(lx2, y + h * 0.30), theme.BRAND_2),
            (QPointF(lx1, y + h * 0.46), QPointF(lx2 - w * 0.18, y + h * 0.46), theme.BRAND_2),
            (QPointF(x + w * 0.48, y + h * 0.74), QPointF(lx2, y + h * 0.74), theme.BRAND_1),
        ]
        p.save()
        for i, (a, b, color) in enumerate(segs):
            local = _OUT_CUBIC.valueForProgress(min(1.0, max(0.0, lines_t * 3 - i)))
            if local <= 0:
                continue
            pen = QPen(QColor(color), max(1.0, S * 0.045))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(a, QPointF(_lerp(a.x(), b.x(), local), _lerp(a.y(), b.y(), local)))
        p.restore()

    def _name_width(self) -> float:
        fm = QFontMetricsF(self._font_name)
        return fm.horizontalAdvance(f"{NAME_1} {NAME_2}")

    def _paint_name(self, p: QPainter, x0: float, logo_y: float, t: float):
        if t < T_NAME[0]:
            return
        fm = QFontMetricsF(self._font_name)
        base_y = logo_y + self.LOGO / 2 + (fm.ascent() - fm.descent()) / 2
        text = f"{NAME_1} {NAME_2}"
        n = len(text)
        span = T_NAME[1] - T_NAME[0]
        step = span * 0.55 / max(1, n - 1)        # décalage entre lettres
        dur = span * 0.45                          # durée d'une lettre
        grad = theme.brand_gradient(
            x0 + fm.horizontalAdvance(NAME_1 + " "), 0,
            x0 + fm.horizontalAdvance(text), 0)

        p.save()
        p.setFont(self._font_name)
        x = x0
        for i, ch in enumerate(text):
            a = T_NAME[0] + i * step
            k = _phase(t, (a, a + dur))
            adv = fm.horizontalAdvance(ch)
            if k > 0 and ch != " ":
                dy = (1 - k) * 14
                p.setOpacity(k)
                if i >= len(NAME_1) + 1:          # « IA » au dégradé de marque
                    path = QPainterPath()
                    path.addText(QPointF(x, base_y + dy), self._font_name, ch)
                    p.fillPath(path, QBrush(grad))
                else:
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(QPointF(x, base_y + dy), ch)
            x += adv
        p.restore()

    def _paint_tagline(self, p: QPainter, t: float):
        k = _phase(t, T_TAG)
        if k <= 0:
            return
        p.save()
        p.setOpacity(k)
        p.setFont(self._font_tag)
        p.setPen(QColor(255, 255, 255, 150))
        r = QRectF(0, self.H / 2 + 46 + (1 - k) * 8, self.W, 24)
        p.drawText(r, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, TAGLINE)
        p.restore()

    def _paint_bar(self, p: QPainter, card: QRectF, t: float):
        k = _phase(t, T_BAR, _IN_OUT)
        track_w = 160
        x = self.W / 2 - track_w / 2
        y = self.H - 46
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(QRectF(x, y, track_w, 3), 1.5, 1.5)
        if k > 0:
            p.setBrush(QBrush(theme.brand_gradient(x, 0, x + track_w, 0)))
            p.drawRoundedRect(QRectF(x, y, track_w * k, 3), 1.5, 1.5)
        p.restore()
