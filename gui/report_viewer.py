"""
Visionneuse de rapport mensuel - FactureIA Desktop
Chaque facture affiche sa propre devise (EUR, USD, GBP, XOF...).
TVA affichee selon le taux reel de la facture.
"""
import os
import re
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTextEdit, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui  import QPixmap

from gui import theme


def _sup_row(nom: str, montant: str, pct: float) -> str:
    """Ligne « fournisseur / montant » suivie d'une barre de proportion."""
    from html import escape
    w = max(1, min(100, round(pct)))
    bar = (f'<table width="100%" cellspacing="0" cellpadding="0" bgcolor="{theme.LINE_2}">'
           f'<tr><td width="{w}%" bgcolor="{theme.BRAND}" style="font-size:3px;">&nbsp;</td>'
           f'<td style="font-size:3px;">&nbsp;</td></tr></table>')
    return (
        f'<tr><td style="padding-top:12px; color:{theme.INK}; font-size:13px;">{escape(nom)}</td>'
        f'<td align="right" style="padding-top:12px; font-size:13px; color:{theme.INK};">'
        f'<b>{montant}</b>&nbsp;&nbsp;<span style="color:{theme.MUTED};">{pct:.0f} %</span></td></tr>'
        f'<tr><td colspan="2" style="padding-top:6px;">{bar}</td></tr>'
    )

BG     = theme.PAPER
CARD   = theme.SURFACE
BORDER = theme.LINE
TEXT   = theme.INK
MUTED  = theme.MUTED
ACCENT = theme.BRAND
GREEN  = theme.SUCCESS
ORANGE = theme.WARNING
RED    = theme.DANGER

MOIS_FR = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
           "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def _fmt(v: float, devise: str = "XOF") -> str:
    """Formate un montant avec sa devise reelle."""
    return f"{v:,.0f} {devise}".replace(",", " ")


def _date_display(date_str: str) -> str:
    """YYYY-MM-DD -> DD-MM-YYYY pour l'affichage."""
    if not date_str or date_str in ("-", "Non disponible"):
        return date_str or "-"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date_str)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return date_str


def _taux_moyen(factures: list, devise: str) -> float:
    """Calcule le taux TVA moyen pondere pour une devise donnee."""
    taux_list = [
        float(f.get("tva_taux", 0) or 0)
        for f in factures
        if str(f.get("devise") or "XOF") == devise
        and float(f.get("tva_taux", 0) or 0) > 0
    ]
    return sum(taux_list) / len(taux_list) if taux_list else 0.0


class _KpiMini(QFrame):
    def __init__(self, label: str, value: str, color: str):
        super().__init__()
        self.setObjectName("kpi_mini")
        self.setStyleSheet(
            f"QFrame#kpi_mini{{background:{CARD};border:1px solid {BORDER};border-radius:12px;}}"
        )
        self.setMinimumHeight(92)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(6)
        self.sub_lbl = QLabel(label)
        self.sub_lbl.setStyleSheet(f"font-size:12px;color:{MUTED};background:transparent;")
        self._val = QLabel(value)
        self._val.setStyleSheet(
            f"font-size:19px;font-weight:700;color:{color};background:transparent;"
        )
        lay.addWidget(self.sub_lbl)
        lay.addWidget(self._val)

    def set_value(self, v: str):
        self._val.setText(v)

    def set_label(self, lbl: str):
        self.sub_lbl.setText(lbl)


class ReportViewer(QWidget):
    """Rapport mensuel : histogramme + KPI + detail fournisseurs."""

    def __init__(self):
        super().__init__()
        self._last_pdf_path = ""
        self._last_summary  = ""
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # KPI row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_ttc  = _KpiMini("Total TTC",    "--", ACCENT)
        self._kpi_ht   = _KpiMini("Total HT",     "--", TEXT)
        self._kpi_tva  = _KpiMini("Total TVA",    "--", TEXT)
        self._kpi_nb   = _KpiMini("Factures",     "0",  TEXT)
        self._kpi_anom = _KpiMini("Anomalies",    "0",  ORANGE)
        for k in (self._kpi_ttc, self._kpi_ht, self._kpi_tva,
                  self._kpi_nb, self._kpi_anom):
            kpi_row.addWidget(k)
        root.addLayout(kpi_row)

        # Histogramme
        chart_card = QFrame()
        chart_card.setObjectName("chart_card")
        chart_card.setStyleSheet(
            f"QFrame#chart_card{{background:{CARD};border:1px solid {BORDER};border-radius:12px;}}"
        )
        chart_lay = QVBoxLayout(chart_card)
        chart_lay.setContentsMargins(20, 18, 20, 18)
        lbl_ct = QLabel("Évolution mensuelle du montant TTC")
        lbl_ct.setStyleSheet(
            f"font-size:15px;font-weight:600;color:{TEXT};background:transparent;"
        )
        chart_lay.addWidget(lbl_ct)
        from gui.widgets import ChartView
        self.chart_label = ChartView(
            "Choisissez une période puis cliquez sur « Générer le rapport ».",
            max_height=320)
        chart_lay.addWidget(self.chart_label)
        root.addWidget(chart_card)

        # Bas : fournisseurs + resume
        bottom = QHBoxLayout()
        bottom.setSpacing(12)

        sup_card = QFrame()
        sup_card.setObjectName("sup_card")
        sup_card.setStyleSheet(
            f"QFrame#sup_card{{background:{CARD};border:1px solid {BORDER};border-radius:12px;}}"
        )
        sup_lay = QVBoxLayout(sup_card)
        sup_lay.setContentsMargins(20, 18, 20, 18)
        sup_lay.setSpacing(6)
        sup_lay.addWidget(self._lbl("Détail par fournisseur"))
        self._sup_area = QTextEdit()
        self._sup_area.setReadOnly(True)
        self._sup_area.setObjectName("sup_text")
        self._sup_area.setStyleSheet(
            "QTextEdit#sup_text{background:transparent;border:none;font-size:13px;}"
        )
        sup_lay.addWidget(self._sup_area)
        bottom.addWidget(sup_card, 3)

        sum_card = QFrame()
        sum_card.setObjectName("sum_card")
        sum_card.setStyleSheet(
            f"QFrame#sum_card{{background:{CARD};border:1px solid {BORDER};border-radius:12px;}}"
        )
        sum_lay = QVBoxLayout(sum_card)
        sum_lay.setContentsMargins(20, 18, 20, 18)
        sum_lay.setSpacing(6)
        sum_lay.addWidget(self._lbl("Résumé comptable"))
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setObjectName("summary_text")
        self.summary_text.setPlaceholderText("Le résumé apparaîtra ici après génération.")
        self.summary_text.setStyleSheet(
            "QTextEdit#summary_text{background:transparent;border:none;font-size:12px;font-family:Consolas,'Cascadia Mono',monospace;}"
        )
        sum_lay.addWidget(self.summary_text)
        bottom.addWidget(sum_card, 2)

        root.addLayout(bottom)

    def _lbl(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setStyleSheet(
            f"font-size:15px;font-weight:600;color:{TEXT};background:transparent;"
        )
        return l

    def reset(self):
        """Remet le rapport à zéro (appelé après suppression d'un dossier)."""
        for k in (self._kpi_ht, self._kpi_tva, self._kpi_ttc):
            k.set_value("--")
        self._kpi_nb.set_value("0")
        self._kpi_anom.set_value("0")
        self.chart_label.clear()
        self.chart_label.setText("Générez un rapport pour afficher le graphique")
        self._sup_area.clear()
        self.summary_text.clear()
        self.summary_text.setPlaceholderText("Le résumé apparaîtra ici après génération.")
        self._last_pdf_path = ""
        self._last_summary  = ""

    # ------------------------------------------------------------------
    def generate(self, month: int, year: int, day: int = 0):
        """Genere le rapport mensuel depuis SQLite.
        Si day > 0, filtre uniquement les factures du jour exact.
        """
        try:
            from core.aggregator import monthly_report, generate_histogram
            from core.db_manager import get_factures_periode
            from collections import defaultdict

            stats, by_supplier, _ = monthly_report(None, year, month)
            nb_f    = int(stats.get("nb_factures",  0))
            nb_anom = int(stats.get("nb_anomalies", 0))

            # Factures du mois
            factures_mois = get_factures_periode(year, month)

            # ── Filtre strict par jour si day > 0 ────────────────────
            if day > 0:
                import re
                def _match_day(date_str, y, m, d):
                    """Retourne True si la date correspond exactement à y-m-d."""
                    if not date_str:
                        return False
                    # YYYY-MM-DD
                    mt = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(date_str))
                    if mt:
                        return (int(mt.group(1)) == y and
                                int(mt.group(2)) == m and
                                int(mt.group(3)) == d)
                    # DD-MM-YYYY ou DD/MM/YYYY
                    mt = re.match(r"(\d{2})[-/](\d{2})[-/](\d{4})", str(date_str))
                    if mt:
                        return (int(mt.group(3)) == y and
                                int(mt.group(2)) == m and
                                int(mt.group(1)) == d)
                    return False

                factures = [f for f in factures_mois
                            if _match_day(f.get("date_facture"), year, month, day)]
                # Recalcule nb_f pour le jour
                nb_f = len(factures)
            else:
                factures = factures_mois

            # ── Totaux STRICTS par devise — jamais melanger EUR et XOF ──
            totaux = defaultdict(lambda: {
                "ht": 0.0, "tva": 0.0, "ttc": 0.0,
                "nb": 0, "taux_list": []
            })
            for fac in factures:
                dev  = str(fac.get("devise") or "XOF")
                ht   = float(fac.get("montant_ht",  0) or 0)
                tva  = float(fac.get("montant_tva", 0) or 0)
                ttc  = float(fac.get("montant_ttc", 0) or 0)
                taux = float(fac.get("tva_taux", 0) or 0)
                # Recalcule TVA si manquante
                if tva == 0 and ht > 0 and taux > 0:
                    tr  = taux / 100.0 if taux > 1 else taux
                    tva = round(ht * tr, 0)
                    if ttc == 0:
                        ttc = round(ht + tva, 0)
                totaux[dev]["ht"]  += ht
                totaux[dev]["tva"] += tva
                totaux[dev]["ttc"] += ttc
                totaux[dev]["nb"]  += 1
                if taux > 0:
                    totaux[dev]["taux_list"].append(taux)

            # ── KPI : devise avec le plus grand volume TTC ────────────
            devises = list(totaux.keys())
            if devises:
                dev_kpi = max(devises, key=lambda d: totaux[d]["ttc"])
                t       = totaux[dev_kpi]
                taux_kpi = (sum(t["taux_list"]) / len(t["taux_list"])
                            if t["taux_list"] else 0.0)
                suffix  = " *" if len(devises) > 1 else ""
                self._kpi_ht.set_value(_fmt(t["ht"],  dev_kpi) + suffix)
                self._kpi_tva.set_value(_fmt(t["tva"], dev_kpi) + suffix)
                self._kpi_ttc.set_value(_fmt(t["ttc"], dev_kpi) + suffix)
                # Label TVA avec le bon taux
                taux_lbl = f"Total TVA ({taux_kpi:.0f}%)" if taux_kpi > 0 else "Total TVA"
                self._kpi_tva.set_label(taux_lbl)
                self._kpi_ht.set_label("Total HT")
                self._kpi_ttc.set_label("Total TTC")
            else:
                for k in (self._kpi_ht, self._kpi_tva, self._kpi_ttc):
                    k.set_value("--")

            self._kpi_nb.set_value(str(nb_f))
            self._kpi_anom.set_value(str(nb_anom))

            # ── Histogramme ───────────────────────────────────────────
            hist_path = generate_histogram(year=year, month=month)
            if hist_path and os.path.exists(hist_path):
                self.chart_label.set_image(hist_path)
            else:
                self.chart_label.setText("Aucune donnée pour cette période.")

            # ── Detail fournisseurs — devise propre a chaque fournisseur
            if not by_supplier.empty:
                lines_sup = []
                for sup, _ in by_supplier.items():
                    facs_sup = [f for f in factures
                                if str(f.get("fournisseur_nom", "")) == str(sup)]
                    if not facs_sup:
                        continue
                    dev_sup = str(facs_sup[0].get("devise") or "XOF")
                    ttc_sup = sum(float(f.get("montant_ttc", 0) or 0) for f in facs_sup)
                    ttc_dev = totaux[dev_sup]["ttc"]
                    pct     = (ttc_sup / ttc_dev * 100) if ttc_dev > 0 else 0
                    lines_sup.append(_sup_row(str(sup), _fmt(ttc_sup, dev_sup), pct))
                self._sup_area.setHtml(
                    '<table width="100%" cellspacing="0" cellpadding="0">'
                    + "".join(lines_sup) + "</table>")
            else:
                self._sup_area.setText("Aucune facture pour cette période.")

            # ── Resume comptable groupe par devise ───────────────────
            mois_label = MOIS_FR[month] if 1 <= month <= 12 else str(month)
            lines = [
                f"Rapport  {mois_label} {year}",
                "-" * 36,
                f"Factures analysées : {nb_f}",
                f"Anomalies          : {nb_anom}",
                "",
                "Récapitulatif par devise :",
            ]
            for dev, t in sorted(totaux.items()):
                taux_pct = (sum(t["taux_list"]) / len(t["taux_list"])
                            if t["taux_list"] else 0.0)
                lines.append(f"\n  [{dev}]  ({t['nb']} facture(s))")
                lines.append(f"    Base HT      : {_fmt(t['ht'],  dev)}")
                lines.append(f"    TVA ({taux_pct:.0f}%)    : {_fmt(t['tva'], dev)}")
                lines.append(f"    Total TTC    : {_fmt(t['ttc'], dev)}")

            if factures:
                lines.append("\nDétail des factures :")
                for fac in sorted(factures,
                                  key=lambda f: str(f.get("date_facture") or "")):
                    nom  = str(fac.get("fournisseur_nom", "-"))[:28]
                    ht   = float(fac.get("montant_ht",  0) or 0)
                    tva  = float(fac.get("montant_tva", 0) or 0)
                    ttc  = float(fac.get("montant_ttc", 0) or 0)
                    date = _date_display(str(fac.get("date_facture", "-")))
                    dev  = str(fac.get("devise") or "XOF")
                    taux = float(fac.get("tva_taux", 0) or 0)
                    lines.append(f"\n  {nom}  ({date})  [{dev}]")
                    lines.append(f"    HT              : {_fmt(ht,  dev)}")
                    lines.append(f"    TVA ({taux:.0f}%)       : {_fmt(tva, dev)}")
                    lines.append(f"    TTC             : {_fmt(ttc, dev)}")

            self.summary_text.setText("\n".join(lines))
            self._last_summary = "\n".join(lines)

            self._generate_pdf(year, month, stats, by_supplier,
                               factures or [], hist_path)

        except Exception as e:
            from core.llm_assistant import log_error
            log_error("rapport", e)
            self.summary_text.setText(
                "Le rapport n'a pas pu être généré. "
                f"({type(e).__name__}) Le détail est noté dans le journal de FactureIA.")

    def _generate_pdf(self, year, month, stats, by_supplier,
                      factures, hist_path):
        try:
            from utils.pdf_generator import generate_report
            from core.paths import data_dir as _data_dir
            data_dir = _data_dir()
            pdf_path = os.path.join(data_dir, f"rapport_{year}_{month:02d}.pdf")
            generate_report(
                stats=stats,
                by_supplier=by_supplier,
                factures=factures,
                chart_path=hist_path,
                output_path=pdf_path,
                year=year,
                month=month,
            )
            self._last_pdf_path = pdf_path
            self.summary_text.append(f"\nPDF : {pdf_path}")
        except Exception as e:
            self.summary_text.append(f"\nPDF non généré : {e}")
