"""
Génération du rapport PDF mensuel – FactureIA Desktop
Chaque facture est affichée avec sa propre devise (EUR, USD, GBP, XOF...).
TVA affichée selon le taux réel de chaque facture.
"""
import os
import re
import pandas as pd
from collections import defaultdict
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle

# ── Palette PDF ───────────────────────────────────────────────────────
C_HEADER  = colors.HexColor("#16151B")
C_ACCENT  = colors.HexColor("#ED0B72")
C_GREEN   = colors.HexColor("#16a34a")
C_ORANGE  = colors.HexColor("#d97706")
C_RED     = colors.HexColor("#dc2626")
C_TEXT    = colors.HexColor("#0f172a")
C_MUTED   = colors.HexColor("#64748b")
C_BORDER  = colors.HexColor("#E9E7EC")
C_ROW_ALT = colors.HexColor("#FBFAFC")
C_WHITE   = colors.white

MOIS_FR = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
           "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def _fmt(v: float, devise: str = "XOF") -> str:
    """Formate un montant avec sa devise réelle."""
    return f"{v:,.0f} {devise}".replace(",", " ")


def _date_display(date_str: str) -> str:
    """YYYY-MM-DD → DD-MM-YYYY pour l'affichage."""
    if not date_str or date_str in ("-", "Non disponible"):
        return date_str or "-"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(date_str))
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return str(date_str)


def _build_totaux(factures: list) -> dict:
    """
    Calcule les totaux STRICTS par devise.
    Retourne : {devise: {ht, tva, ttc, nb, taux_list}}
    """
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
            tr = taux / 100.0 if taux > 1 else taux
            tva = round(ht * tr, 0)
            if ttc == 0:
                ttc = round(ht + tva, 0)
        totaux[dev]["ht"]  += ht
        totaux[dev]["tva"] += tva
        totaux[dev]["ttc"] += ttc
        totaux[dev]["nb"]  += 1
        if taux > 0:
            totaux[dev]["taux_list"].append(taux)
    return dict(totaux)


def generate_report(
    stats: dict,
    by_supplier: pd.Series,
    factures: list,
    chart_path: str | None,
    output_path: str,
    year: int,
    month: int,
):
    """Génère le rapport PDF mensuel complet avec multi-devises."""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    c    = canvas.Canvas(output_path, pagesize=A4)
    W, H = A4
    y    = H

    # ── Calcul des totaux par devise ──────────────────────────────────
    totaux = _build_totaux(factures)
    nb_f   = stats.get("nb_factures", 0)
    nb_anom= stats.get("nb_anomalies", 0)

    # Devise principale = celle avec le plus grand volume TTC
    if totaux:
        dev_principal = max(totaux.keys(), key=lambda d: totaux[d]["ttc"])
    else:
        dev_principal = "XOF"

    def new_page():
        nonlocal y
        c.showPage()
        y = H
        _draw_header(c, W, H, year, month)
        y = H - 80

    def check_space(needed: float):
        if y < needed + 40:
            new_page()

    # ── En-tête ──────────────────────────────────────────────────────
    _draw_header(c, W, H, year, month)
    y = H - 80

    # ── Bloc KPI par devise dominante ─────────────────────────────────
    y -= 10
    if totaux:
        t      = totaux[dev_principal]
        taux_kpi = (sum(t["taux_list"]) / len(t["taux_list"])
                    if t["taux_list"] else 0.0)
        multi  = " *" if len(totaux) > 1 else ""
        kpis = [
            ("Base HT",              _fmt(t["ht"],  dev_principal) + multi, C_ACCENT),
            (f"TVA ({taux_kpi:.0f}%)", _fmt(t["tva"], dev_principal) + multi, C_ORANGE),
            ("Total TTC",            _fmt(t["ttc"], dev_principal) + multi, C_GREEN),
            ("Factures",             str(nb_f),     C_TEXT),
            ("Anomalies",            str(nb_anom),  C_RED),
        ]
    else:
        kpis = [
            ("Base HT",   "–", C_ACCENT),
            ("TVA",       "–", C_ORANGE),
            ("Total TTC", "–", C_GREEN),
            ("Factures",  str(nb_f),    C_TEXT),
            ("Anomalies", str(nb_anom), C_RED),
        ]

    box_w = (W - 80) / len(kpis)
    for i, (lbl, val, col) in enumerate(kpis):
        bx = 40 + i * box_w
        c.setStrokeColor(C_BORDER)
        c.setFillColor(C_WHITE)
        c.roundRect(bx, y - 44, box_w - 8, 44, 6, fill=True, stroke=True)
        c.setFillColor(col)
        c.setFont("Helvetica-Bold", 9)
        c.drawCentredString(bx + (box_w - 8) / 2, y - 20, val)
        c.setFillColor(C_MUTED)
        c.setFont("Helvetica", 7)
        c.drawCentredString(bx + (box_w - 8) / 2, y - 34, lbl)
    y -= 60

    # Note multi-devises si applicable
    if len(totaux) > 1:
        c.setFillColor(C_MUTED)
        c.setFont("Helvetica", 8)
        devises_str = ", ".join(sorted(totaux.keys()))
        c.drawString(40, y, f"* Montants en {dev_principal} · Devises présentes : {devises_str}")
        y -= 14

    # ── Graphique ─────────────────────────────────────────────────────
    if chart_path and os.path.exists(chart_path):
        img_h = 160
        check_space(img_h + 20)
        y -= 10
        c.setFillColor(C_TEXT)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(40, y, "Évolution mensuelle – TTC")
        y -= 8
        c.drawImage(chart_path, 40, y - img_h, width=W - 80, height=img_h,
                    preserveAspectRatio=True)
        y -= img_h + 16

    # ── Récapitulatif par devise ──────────────────────────────────────
    if len(totaux) > 1:
        check_space(60 + len(totaux) * 20)
        y -= 6
        c.setFillColor(C_TEXT)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(40, y, "Récapitulatif par devise")
        y -= 14

        rows_dev = [["Devise", "Base HT", "TVA (%)", "Total TTC", "Nb"]]
        for dev in sorted(totaux.keys()):
            t = totaux[dev]
            taux_pct = (sum(t["taux_list"]) / len(t["taux_list"])
                        if t["taux_list"] else 0.0)
            rows_dev.append([
                dev,
                _fmt(t["ht"],  dev),
                f"{taux_pct:.0f}%  {_fmt(t['tva'], dev)}",
                _fmt(t["ttc"], dev),
                str(t["nb"]),
            ])

        td = Table(rows_dev, colWidths=[50, 120, 120, 120, 40])
        td.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), C_HEADER),
            ("TEXTCOLOR",   (0, 0), (-1, 0), C_WHITE),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_ROW_ALT]),
            ("TEXTCOLOR",   (0, 1), (-1, -1), C_TEXT),
            ("GRID",        (0, 0), (-1, -1), 0.4, C_BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING",(0, 0), (-1, -1), 8),
            ("TOPPADDING",  (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING",(0,0), (-1, -1), 5),
            ("ALIGN",       (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN",       (0, 0), (0, -1),  "CENTER"),
        ]))
        tw, th = td.wrapOn(c, W - 80, H)
        check_space(th + 20)
        td.drawOn(c, 40, y - th)
        y -= th + 20

    # ── Tableau fournisseurs — devise par fournisseur ─────────────────
    if not by_supplier.empty:
        check_space(60)
        y -= 6
        c.setFillColor(C_TEXT)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(40, y, "Dépenses par fournisseur")
        y -= 14

        rows_s = [["Fournisseur", "Devise", "Montant TTC", "Part (%)"]]
        for sup, _ in by_supplier.items():
            facs_sup = [f for f in factures
                        if str(f.get("fournisseur_nom", "")) == str(sup)]
            if not facs_sup:
                continue
            dev_sup  = str(facs_sup[0].get("devise") or "XOF")
            ttc_sup  = sum(float(f.get("montant_ttc", 0) or 0) for f in facs_sup)
            ttc_dev  = totaux.get(dev_sup, {}).get("ttc", 0)
            pct      = (ttc_sup / ttc_dev * 100) if ttc_dev > 0 else 0
            rows_s.append([str(sup)[:30], dev_sup,
                           _fmt(ttc_sup, dev_sup), f"{pct:.1f} %"])

        t = Table(rows_s, colWidths=[220, 55, 120, 75])
        t.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), C_HEADER),
            ("TEXTCOLOR",   (0, 0), (-1, 0), C_WHITE),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_ROW_ALT]),
            ("TEXTCOLOR",   (0, 1), (-1, -1), C_TEXT),
            ("GRID",        (0, 0), (-1, -1), 0.4, C_BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING",(0, 0), (-1, -1), 8),
            ("TOPPADDING",  (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING",(0,0), (-1, -1), 5),
            ("ALIGN",       (1, 0), (-1, -1), "CENTER"),
            ("ALIGN",       (2, 0), (2, -1),  "RIGHT"),
            ("ALIGN",       (3, 0), (3, -1),  "RIGHT"),
        ]))
        tw, th = t.wrapOn(c, W - 80, H)
        check_space(th + 20)
        t.drawOn(c, 40, y - th)
        y -= th + 20

    # ── Détail des factures — devise propre à chaque ligne ────────────
    if factures:
        check_space(60)
        y -= 6
        c.setFillColor(C_TEXT)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(40, y, "Détail des factures du mois")
        y -= 14

        rows_f = [["Fournisseur", "Date", "HT", "TVA (%)", "TTC"]]
        for fac in sorted(factures,
                          key=lambda f: str(f.get("date_facture") or "")):
            dev  = str(fac.get("devise") or "XOF")
            taux = float(fac.get("tva_taux", 0) or 0)
            ht   = float(fac.get("montant_ht",  0) or 0)
            tva  = float(fac.get("montant_tva", 0) or 0)
            ttc  = float(fac.get("montant_ttc", 0) or 0)
            date = _date_display(str(fac.get("date_facture", "-")))
            rows_f.append([
                str(fac.get("fournisseur_nom", "–"))[:28],
                date,
                _fmt(ht,  dev),
                f"{taux:.0f}%  {_fmt(tva, dev)}",
                _fmt(ttc, dev),
            ])

        tf = Table(rows_f, colWidths=[155, 65, 85, 90, 90])
        tf.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), C_HEADER),
            ("TEXTCOLOR",   (0, 0), (-1, 0), C_WHITE),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_ROW_ALT]),
            ("TEXTCOLOR",   (0, 1), (-1, -1), C_TEXT),
            ("GRID",        (0, 0), (-1, -1), 0.4, C_BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING",(0, 0), (-1, -1), 6),
            ("TOPPADDING",  (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING",(0,0), (-1, -1), 4),
            ("ALIGN",       (2, 0), (-1, -1), "RIGHT"),
        ]))
        tw, th = tf.wrapOn(c, W - 80, H)
        check_space(th + 20)
        tf.drawOn(c, 40, y - th)
        y -= th + 20

    # ── Pied de page ─────────────────────────────────────────────────
    c.setFillColor(C_MUTED)
    c.setFont("Helvetica", 8)
    devises_str = ", ".join(sorted(totaux.keys())) if totaux else "XOF"
    c.drawCentredString(
        W / 2, 28,
        f"FactureIA Desktop  ·  Rapport {MOIS_FR[month]} {year}"
        f"  ·  Devises : {devises_str}  ·  Généré automatiquement"
    )
    c.save()
    return output_path


def _draw_header(c, W: float, H: float, year: int, month: int):
    c.setFillColor(C_HEADER)
    c.rect(0, H - 58, W, 58, fill=True, stroke=False)
    c.setFillColor(C_ACCENT)
    c.rect(0, H - 58, 5, 58, fill=True, stroke=False)
    c.setFillColor(C_WHITE)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(22, H - 30, "FactureIA Desktop")
    c.setFont("Helvetica", 10)
    mois_label = MOIS_FR[month] if 1 <= month <= 12 else str(month)
    c.drawString(22, H - 48, f"Rapport mensuel  ·  {mois_label} {year}")
    c.setFillColor(C_ACCENT)
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(W - 30, H - 38, "Rapport mensuel  ·  Multi-devises")
