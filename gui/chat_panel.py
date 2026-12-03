"""
Assistant IA – FactureIA Desktop
Interface professionnelle : sidebar suggestions + zone chat + saisie
Données depuis SQLite via db_manager
"""
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QScrollArea, QFrame, QSizePolicy
)
from PyQt6.QtCore  import Qt, QThread, pyqtSignal, QTimer
from PyQt6.QtGui   import QColor, QFont

# ── Palette ───────────────────────────────────────────────────────────
from gui import theme
from gui.icons import icon
from gui.widgets import LogoMark

BG      = theme.PAPER
CARD    = theme.SURFACE
BORDER  = theme.LINE
ACCENT  = theme.BRAND
GREEN   = theme.SUCCESS
RED     = theme.DANGER
TEXT    = theme.INK
TEXT2   = theme.INK_2
MUTED   = theme.MUTED
BOT_BG  = theme.SURFACE
USER_BG = theme.gradient_css()


# ══════════════════════════════════════════════════════════════════════
#  Worker thread – interroge le chatbot sans bloquer l'UI
# ══════════════════════════════════════════════════════════════════════
class ChatWorker(QThread):
    answer_ready = pyqtSignal(str)
    partial      = pyqtSignal(str)   # réponse en cours d'écriture
    status       = pyqtSignal(str)   # étape en cours (affichée sous la conversation)
    error        = pyqtSignal(str)

    def __init__(self, question: str, username: str = "", use_llm: bool = True):
        super().__init__()
        self.question = question
        self.username = username
        self.use_llm  = use_llm

    def run(self):
        answer = None
        failed = False
        try:
            # 1. Groq (clé API dans .env), sinon Ollama
            if self.use_llm:
                try:
                    from core.llm_assistant import AssistantError, ask
                    try:
                        answer = ask(self.question, self.username,
                                     on_text=self.partial.emit,
                                     on_status=self.status.emit)
                    except AssistantError as e:
                        answer, failed = str(e), True
                except Exception as e:      # jamais de silence : on affiche la cause
                    from core.llm_assistant import log_error
                    log_error("assistant", e)
                    answer = ("L'assistant en ligne a rencontré une erreur inattendue "
                              f"({type(e).__name__} : {e}). Lancez diagnostic_assistant.bat "
                              "pour vérifier la configuration.")
                    failed = True

            # 2. Analyse locale (réponses calculées)
            if not answer:
                from core.db_manager import get_all_factures
                import pandas as pd
                rows = get_all_factures()
                df   = pd.DataFrame(rows) if rows else pd.DataFrame()
                if not df.empty:
                    df = df.rename(columns={
                        "fournisseur_nom": "fournisseur",
                        "date_facture":    "date",
                    })
                from core.chatbot import InvoiceChatbot
                answer = InvoiceChatbot(df, username=self.username).answer(self.question)

            # Historique (sert aussi de mémoire à l'assistant) ; les messages
            # d'erreur n'y sont pas enregistrés
            if self.use_llm and not failed:
                try:
                    from core.db_manager import save_message, get_user
                    u = get_user(self.username)
                    uid = u.get("id") if u else None
                    if uid:
                        save_message(uid, "user",      self.question)
                        save_message(uid, "assistant", answer)
                except Exception:
                    pass

        except Exception as e:
            try:
                from core.llm_assistant import log_error
                log_error("analyse locale", e)
            except Exception:
                pass
            answer = f"Une erreur est survenue : {type(e).__name__} : {e}"
        self.answer_ready.emit(answer or "")


# ══════════════════════════════════════════════════════════════════════
#  Bulle de message
# ══════════════════════════════════════════════════════════════════════
class Bubble(QFrame):
    def __init__(self, html: str, is_bot: bool):
        super().__init__()
        self.setObjectName("bubble")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lbl = QLabel()
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setText(html)
        lbl.setWordWrap(True)
        lbl.setOpenExternalLinks(False)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(lbl)
        self.label = lbl
        if not is_bot:
            # Évite qu'une question courte soit coupée sur trois lignes
            lbl.setMinimumWidth(min(460, lbl.fontMetrics().horizontalAdvance(html) + 8))

        if is_bot:
            self.setStyleSheet(f"""
                QFrame#bubble {{
                    background:{BOT_BG}; border:1px solid {BORDER};
                    border-radius:14px; border-top-left-radius:4px;
                }}
                QLabel {{ color:{TEXT}; font-size:13.5px; background:transparent; }}
            """)
        else:
            self.setStyleSheet(f"""
                QFrame#bubble {{
                    background:{USER_BG}; border:none;
                    border-radius:14px; border-top-right-radius:4px;
                }}
                QLabel {{ color:#ffffff; font-size:13px; background:transparent; }}
            """)


# ══════════════════════════════════════════════════════════════════════
#  Bouton suggestion
# ══════════════════════════════════════════════════════════════════════
class SuggBtn(QPushButton):
    def __init__(self, icon_name: str, label: str):
        super().__init__(label)
        self.setObjectName("sugg_btn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setIcon(icon(icon_name, theme.MUTED, 16))


# ══════════════════════════════════════════════════════════════════════
#  Indicateur de frappe (3 points animés)
# ══════════════════════════════════════════════════════════════════════
class TypingIndicator(QLabel):
    def __init__(self):
        super().__init__("L'assistant rédige une réponse")
        self._base = "L'assistant rédige une réponse"
        self._dots = 0
        self._tmr  = QTimer(self)
        self._tmr.setInterval(400)
        self._tmr.timeout.connect(self._tick)
        self.setStyleSheet(f"color:{MUTED}; font-size:12px; background:transparent; padding-left:44px;")

    def set_message(self, text: str):
        self._base = text
        self.setText(text)

    def start(self):
        self._base = "L'assistant rédige une réponse"
        self._tmr.start()
        self.show()

    def stop(self):
        self._tmr.stop()
        self.hide()

    def _tick(self):
        self._dots = (self._dots + 1) % 4
        self.setText(self._base + "." * self._dots)


# ══════════════════════════════════════════════════════════════════════
#  Panel principal
# ══════════════════════════════════════════════════════════════════════
class ChatPanel(QWidget):

    def __init__(self):
        super().__init__()
        self._username = ""
        self._build_ui()
        self._apply_styles()

    def set_username(self, name: str):
        self._username = name
        self._clear_messages()
        self._show_welcome()

    # ──────────────────────────────────────────────────────────────────
    #  Construction UI
    # ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._mk_header())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._mk_sidebar(), 0)
        body.addWidget(self._mk_chat(),    1)
        root.addLayout(body)

    # ── En-tête ───────────────────────────────────────────────────────
    def _mk_header(self) -> QFrame:
        hdr = QFrame()
        hdr.setObjectName("ch_hdr")
        hdr.setFixedHeight(84)
        lay = QHBoxLayout(hdr)
        lay.setContentsMargins(36, 0, 36, 0)
        lay.setSpacing(14)

        ico = LogoMark(40)

        col = QVBoxLayout()
        col.setSpacing(1)
        t1 = QLabel("Assistant IA")
        t1.setObjectName("ch_title")
        t2 = QLabel("Questions sur vos factures, la TVA et la comptabilité SYSCOHADA")
        t2.setObjectName("ch_sub")
        col.addStretch()
        col.addWidget(t1); col.addWidget(t2)
        col.addStretch()

        lay.addWidget(ico, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(col)
        lay.addStretch()

        return hdr

    # ── Sidebar ───────────────────────────────────────────────────────
    def _mk_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("ch_side")
        side.setFixedWidth(260)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(20, 22, 20, 22)
        lay.setSpacing(6)

        lbl = QLabel("QUESTIONS FRÉQUENTES")
        lbl.setObjectName("side_title")
        lay.addWidget(lbl)
        lay.addSpacing(6)

        SUGG = [
            ("calendar",  "Dépenses ce mois"),
            ("chart",     "Évolution sur six mois"),
            ("alert",     "Anomalies détectées"),
            ("suppliers", "Fournisseur principal"),
            ("layers",    "Résumé global"),
            ("wallet",    "TVA récupérable"),
            ("lightbulb", "Réduire mes charges"),
        ]
        for icon, label in SUGG:
            btn = SuggBtn(icon, label)
            btn.clicked.connect(lambda _, l=label: self._send(l))
            lay.addWidget(btn)

        lay.addStretch()
        return side

    # ── Zone chat ─────────────────────────────────────────────────────
    def _mk_chat(self) -> QFrame:
        cont = QFrame()
        cont.setObjectName("ch_cont")
        lay = QVBoxLayout(cont)
        lay.setContentsMargins(36, 24, 36, 24)
        lay.setSpacing(0)

        # Scroll
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setObjectName("ch_scroll")

        self._msg_w = QWidget()
        self._msg_w.setObjectName("ch_msgs")
        self._msg_lay = QVBoxLayout(self._msg_w)
        self._msg_lay.setContentsMargins(4, 4, 4, 4)
        self._msg_lay.setSpacing(14)
        self._msg_lay.addStretch()

        self._scroll.setWidget(self._msg_w)
        lay.addWidget(self._scroll)

        # Indicateur frappe
        self._typing = TypingIndicator()
        self._typing.hide()
        lay.addWidget(self._typing, 0, Qt.AlignmentFlag.AlignLeft)

        lay.addSpacing(10)

        # Barre de saisie
        bar = QFrame()
        bar.setObjectName("ch_bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 8, 8, 8)
        bl.setSpacing(8)

        self._input = QLineEdit()
        self._input.setObjectName("ch_input")
        self._input.setPlaceholderText("Posez votre question…")
        self._input.setFixedHeight(42)
        self._input.returnPressed.connect(self._on_send)

        self._btn_send = QPushButton("Envoyer")
        self._btn_send.setObjectName("btn_send")
        self._btn_send.setIcon(icon("send", "#FFFFFF", 16))
        self._btn_send.setFixedHeight(42)
        self._btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_send.clicked.connect(self._on_send)

        bl.addWidget(self._input)
        bl.addWidget(self._btn_send)
        lay.addWidget(bar)
        return cont

    # ──────────────────────────────────────────────────────────────────
    #  Logique
    # ──────────────────────────────────────────────────────────────────
    def _clear_messages(self):
        while self._msg_lay.count() > 1:
            item = self._msg_lay.takeAt(0)
            if item.layout():
                while item.layout().count():
                    w = item.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
            elif item.widget():
                item.widget().deleteLater()

    def _start_worker(self, worker: "ChatWorker"):
        """Garde une référence à chaque thread jusqu'à sa fin.

        L'ancienne version écrasait self._worker : si un thread tournait encore
        (message d'accueil, ou touche Entrée pendant une réponse), Qt détruisait
        un thread actif et la réponse n'arrivait jamais.
        """
        if not hasattr(self, "_workers"):
            self._workers = set()
        self._workers.add(worker)
        worker.finished.connect(lambda w=worker: self._workers.discard(w))
        worker.start()

    def _show_welcome(self):
        # Un seul message d'accueil, même si set_username est appelé deux fois
        self._welcome_gen = getattr(self, "_welcome_gen", 0) + 1
        gen = self._welcome_gen
        w = ChatWorker("bonjour", self._username, use_llm=False)
        w.answer_ready.connect(
            lambda text, g=gen: g == self._welcome_gen and self._add_bot(self._md_to_html(text)))
        self._start_worker(w)

    def _send(self, text: str):
        self._input.setText(text)
        self._on_send()

    def _on_send(self):
        q = self._input.text().strip()
        if not q or getattr(self, "_busy", False):
            return            # une réponse est déjà en cours
        self._busy = True
        self._add_user(q)
        self._input.clear()
        self._btn_send.setEnabled(False)
        self._typing.start()

        self._live_bubble = None
        w = ChatWorker(q, self._username)
        w.partial.connect(self._on_partial)
        w.status.connect(self._typing.set_message)
        w.answer_ready.connect(self._on_answer)
        self._start_worker(w)

    def _on_partial(self, text: str):
        """Affiche la réponse au fur et à mesure qu'elle est écrite."""
        try:
            html = self._md_to_html(text)
        except Exception:
            html = text
        if getattr(self, "_live_bubble", None) is None:
            self._typing.stop()
            self._live_bubble = self._add_bot(html)
        else:
            self._live_bubble.label.setText(html)
            self._scroll_bottom()

    def _on_answer(self, answer: str):
        self._busy = False
        self._typing.stop()
        answer = answer or ("L'assistant n'a renvoyé aucune réponse. Lancez "
                            "diagnostic_assistant.bat pour en trouver la cause.")
        try:
            html = self._md_to_html(answer)
        except Exception:
            import html as _h
            html = _h.escape(answer)
        if getattr(self, "_live_bubble", None) is not None:
            self._live_bubble.label.setText(html)
            self._live_bubble = None
            self._scroll_bottom()
        else:
            self._add_bot(html)
        self._btn_send.setEnabled(True)
        self._input.setFocus()

    @staticmethod
    def _md_to_html(text: str) -> str:
        """Markdown courant (gras, italique, listes, titres) vers HTML Qt."""
        import html as _h
        import re

        def inline(t: str) -> str:
            t = _h.escape(t, quote=False)
            t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
            t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
            t = re.sub(r"`([^`]+)`", r"<span style='font-family:Consolas,monospace;'>\1</span>", t)
            return t

        out, liste = [], None
        para: list[str] = []

        def flush_para():
            if para:
                out.append("<p style='margin:0 0 8px 0;'>" + "<br>".join(para) + "</p>")
                para.clear()

        def close_list():
            nonlocal liste
            if liste:
                out.append(f"</{liste}>")
                liste = None

        for raw in text.replace("\r", "").split("\n"):
            line = raw.rstrip()
            m_ul = re.match(r"^\s*[-*•]\s+(.*)", line)
            m_ol = re.match(r"^\s*(\d+)[.)]\s+(.*)", line)
            m_h = re.match(r"^\s*#{1,6}\s+(.*)", line)
            if not line.strip():
                flush_para(); close_list()
            elif m_h:
                flush_para(); close_list()
                out.append(f"<p style='margin:6px 0 4px 0;'><b>{inline(m_h.group(1))}</b></p>")
            elif m_ul or m_ol:
                flush_para()
                kind = "ul" if m_ul else "ol"
                if liste != kind:
                    close_list()
                    out.append(f"<{kind} style='margin:0 0 8px 0; -qt-list-indent:1;'>")
                    liste = kind
                item = m_ul.group(1) if m_ul else m_ol.group(2)
                out.append(f"<li style='margin-bottom:3px;'>{inline(item)}</li>")
            elif re.match(r"^\s*[-=_]{3,}\s*$", line):
                flush_para(); close_list()
            else:
                close_list()
                para.append(inline(line.strip()))
        flush_para(); close_list()
        return "".join(out)

    # ── Ajout de bulles ───────────────────────────────────────────────
    def _add_bot(self, html: str):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        av = LogoMark(32)

        bubble = Bubble(html, is_bot=True)
        bubble.setMaximumWidth(700)

        row.addWidget(av, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(bubble)
        row.addStretch()
        self._insert(row)
        return bubble

    def _add_user(self, text: str):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        bubble = Bubble(text, is_bot=False)
        bubble.setMaximumWidth(580)
        row.addStretch()
        row.addWidget(bubble)
        self._insert(row)

    def _insert(self, row: QHBoxLayout):
        n = self._msg_lay.count()
        self._msg_lay.insertLayout(n - 1, row)
        self._scroll_bottom()

    def _scroll_bottom(self):
        QTimer.singleShot(60, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    # ──────────────────────────────────────────────────────────────────
    #  Styles
    # ──────────────────────────────────────────────────────────────────
    def _apply_styles(self):
        t = theme
        self.setStyleSheet(f"""
            ChatPanel, QFrame#ch_cont, QWidget#ch_msgs, QScrollArea#ch_scroll {{
                background: {t.PAPER};
            }}
            QFrame#ch_hdr {{ background: {t.PAPER}; border-bottom: 1px solid {t.LINE}; }}
            QLabel#ch_title {{ font-size: 20px; font-weight: 700; color: {t.INK}; }}
            QLabel#ch_sub {{ font-size: 12px; color: {t.MUTED}; }}

            QFrame#ch_side {{ background: {t.SURFACE}; border: none; border-right: 1px solid {t.LINE}; }}
            QLabel#side_title {{ font-size: 10px; font-weight: 600; color: {t.MUTED}; }}
            QPushButton#sugg_btn {{
                background: transparent; border: 1px solid transparent; border-radius: 8px;
                text-align: left; padding: 0 10px; color: {t.INK_2}; font-size: 13px;
                font-weight: 400;
            }}
            QPushButton#sugg_btn:hover {{ background: {t.BRAND_SOFT}; color: {t.INK}; }}

            QFrame#ch_bar {{
                background: {t.SURFACE}; border: 1px solid {t.LINE}; border-radius: 12px;
            }}
            QLineEdit#ch_input {{
                background: transparent; border: none; font-size: 14px; min-height: 0;
            }}
            QLineEdit#ch_input:focus {{ border: none; }}
            QPushButton#btn_send {{
                background: {t.gradient_css()}; color: #FFFFFF; border: none;
                border-radius: 8px; padding: 0 18px; font-weight: 600; min-width: 110px;
            }}
            QPushButton#btn_send:hover {{ background: {t.gradient_hover_css()}; }}
            QPushButton#btn_send:disabled {{ background: {t.BRAND_SOFT_2}; }}
        """)
