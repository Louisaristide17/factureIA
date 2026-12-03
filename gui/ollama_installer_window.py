"""
gui/ollama_installer_window.py
Fenêtre affichée au premier lancement si Ollama n'est pas installé.
Gère le téléchargement, l'installation et le pull du modèle.
"""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar, QApplication
from PyQt6.QtCore    import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui     import QPainter, QColor, QBrush, QPainterPath

from gui import theme
from gui.icons import pixmap

S_BG     = theme.PAPER
S_CARD   = theme.SURFACE
S_BORDER = theme.LINE
S_ACCENT = theme.BRAND
S_GREEN  = theme.SUCCESS
S_TEXT   = theme.INK
S_MUTED  = theme.MUTED
S_WARN   = theme.WARNING


# ══════════════════════════════════════════════════════════════════════
#  Thread d'installation
# ══════════════════════════════════════════════════════════════════════
class OllamaInstallWorker(QThread):
    progress = pyqtSignal(int, str)   # (pct ou -1, message)
    finished = pyqtSignal(bool, str)  # (succès, message)

    def run(self):
        from utils.ollama_setup import (
            is_ollama_installed, is_model_available,
            download_ollama_installer, install_ollama_silent,
            start_ollama_server, pull_model, is_ollama_running
        )
        import time

        try:
            # ── Étape 1 : installer Ollama si absent ──────────────────
            if not is_ollama_installed():
                self.progress.emit(0, "Téléchargement d'Ollama…")
                installer = download_ollama_installer(
                    progress_cb=lambda p, m: self.progress.emit(
                        int(p * 0.4) if p else 0, m   # 0–40%
                    )
                )
                self.progress.emit(40, "Installation d'Ollama…")
                install_ollama_silent(installer)
                time.sleep(2)   # laisse le PATH se mettre à jour

            self.progress.emit(45, "Démarrage du serveur Ollama…")

            # ── Étape 2 : démarrer le serveur ─────────────────────────
            start_ollama_server()
            # Attendre que le serveur réponde (max 15s)
            for _ in range(15):
                if is_ollama_running():
                    break
                time.sleep(1)

            if not is_ollama_running():
                self.finished.emit(False, "Impossible de démarrer Ollama.")
                return

            self.progress.emit(50, "Serveur Ollama actif.")

            # ── Étape 3 : télécharger le modèle si absent ─────────────
            if not is_model_available():
                self.progress.emit(50, "Téléchargement du modèle Mistral (~4 Go)…")
                pull_model(
                    progress_cb=lambda p, m: self.progress.emit(
                        50 + int((p or 0) * 0.5), m   # 50–100%
                    )
                )
            else:
                self.progress.emit(100, "Modèle Mistral déjà disponible.")

            self.finished.emit(True, "Ollama est prêt.")

        except Exception as e:
            self.finished.emit(False, str(e))


# ══════════════════════════════════════════════════════════════════════
#  Fenêtre d'installation
# ══════════════════════════════════════════════════════════════════════
class OllamaInstallerWindow(QWidget):
    """
    Affiché au premier lancement si Ollama est absent.
    Émet `done(success)` quand terminé.
    """
    done = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self._finished = False
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(480, 300)
        self._build_ui()
        self._center()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        card = QWidget()
        card.setObjectName("oi_card")
        card.setStyleSheet(f"""
            QWidget#oi_card {{
                background-color: {S_CARD};
                border-radius: 14px;
                border: 1px solid {S_BORDER};
            }}
        """)
        outer.addWidget(card)

        cl = QVBoxLayout(card)
        cl.setContentsMargins(40, 30, 40, 30)
        cl.setSpacing(0)
        cl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        ico = QLabel()
        ico.setFixedSize(48, 48)
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setPixmap(pixmap("cpu", "#FFFFFF", 24, 1.8))
        ico.setStyleSheet(f"background:{theme.gradient_css('d')}; border-radius:12px;")
        cl.addWidget(ico, 0, Qt.AlignmentFlag.AlignCenter)
        cl.addSpacing(14)

        lbl_title = QLabel("Installation du moteur d'analyse")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_title.setStyleSheet(
            f"font-size:17px; font-weight:700; color:{S_TEXT}; background:transparent;"
        )
        cl.addWidget(lbl_title)
        cl.addSpacing(4)

        lbl_sub = QLabel("Ollama et le modèle Mistral sont installés sur cet ordinateur\npour l'assistant. Cette étape n'a lieu qu'une fois.")
        lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet(f"font-size:11px; color:{S_MUTED}; background:transparent;")
        cl.addWidget(lbl_sub)
        cl.addSpacing(24)

        self._lbl_step = QLabel("Initialisation…")
        self._lbl_step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_step.setStyleSheet(f"font-size:11px; color:{S_MUTED}; background:transparent;")
        cl.addWidget(self._lbl_step)
        cl.addSpacing(8)

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(5)
        self._bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: {S_BORDER};
                border-radius: 2px; border: none;
            }}
            QProgressBar::chunk {{
                background: {theme.gradient_css()};
                border-radius: 2px;
            }}
        """)
        cl.addWidget(self._bar)
        cl.addSpacing(10)

        self._lbl_warn = QLabel("")
        self._lbl_warn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_warn.setWordWrap(True)
        self._lbl_warn.setStyleSheet(f"font-size:10px; color:{S_WARN}; background:transparent;")
        cl.addWidget(self._lbl_warn)

    def start(self):
        self.show()
        self._worker = OllamaInstallWorker()
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, pct: int, msg: str):
        if pct >= 0:
            self._bar.setValue(pct)
        self._lbl_step.setText(msg)

    def _on_finished(self, success: bool, msg: str):
        if self._finished:
            return
        self._finished = True
        if success:
            self._bar.setValue(100)
            self._lbl_step.setStyleSheet(
                f"font-size:12px; color:{S_GREEN}; background:transparent; font-weight:700;"
            )
            self._lbl_step.setText("Installation terminée")
            QTimer.singleShot(800, lambda: self._close_and_emit(True))
        else:
            self._lbl_step.setText("L'installation n'a pas abouti")
            self._lbl_warn.setText(
                f"{msg}\n\nL'assistant sera désactivé. "
                "Installez Ollama manuellement sur ollama.com"
            )
            # Continue quand même après 4s
            QTimer.singleShot(4000, lambda: self._close_and_emit(False))

    def _close_and_emit(self, success: bool):
        self.hide()
        self.done.emit(success)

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
