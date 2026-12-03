"""
FactureIA - Analyse de factures (interface web Streamlit)

Lancement :
    streamlit run streamlit_app.py

Le thème des composants natifs (boutons, zone de dépôt) est défini dans
.streamlit/config.toml ; la mise en page est définie dans le CSS ci-dessous.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import sys
import tempfile
from html import escape

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_UPLOAD_MB = 20
TVA_DEFAUT = 18.0
TOLERANCE_FCFA = 2.0

ANOMALIES = {
    "DOUBLON": ("Doublon", "Une facture identique existe déjà dans la base."),
    "TVA_INCOHERENTE": ("TVA incohérente", "Le montant de TVA ne correspond pas au taux appliqué."),
    "MONTANT_ABERRANT": ("Montant inhabituel", "Le montant s'écarte fortement des factures de ce fournisseur."),
}


# ----------------------------------------------------------------------------
# Configuration de la page
# ----------------------------------------------------------------------------

def _favicon():
    """Petit carré vert foncé : évite d'utiliser un emoji comme icône d'onglet."""
    try:
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((4, 4, 60, 60), radius=12, fill=(11, 93, 75, 255))
        for y, w in ((22, 30), (32, 30), (42, 18)):
            d.rounded_rectangle((17, y, 17 + w, y + 4), radius=2, fill=(255, 255, 255, 255))
        return img
    except Exception:
        return None


st.set_page_config(
    page_title="FactureIA",
    page_icon=_favicon(),
    layout="wide",
    initial_sidebar_state="collapsed",
)

LOGO_SVG = """
<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
  <defs><linearGradient id="fxg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#EC089E"/><stop offset="1" stop-color="#EF0F49"/></linearGradient></defs>
  <rect width="28" height="28" rx="7" fill="url(#fxg)"/>
  <rect x="7.5" y="9"  width="13" height="2" rx="1" fill="#fff"/>
  <rect x="7.5" y="13" width="13" height="2" rx="1" fill="#fff" opacity=".85"/>
  <rect x="7.5" y="17" width="8"  height="2" rx="1" fill="#fff" opacity=".7"/>
</svg>
"""

EMPTY_SVG = """
<svg width="120" height="140" viewBox="0 0 120 140" fill="none" aria-hidden="true">
  <rect x="18" y="10" width="84" height="116" rx="6" fill="#FFFFFF" stroke="#D9D6DE" stroke-width="1.5"/>
  <rect x="32" y="30" width="34" height="5" rx="2.5" fill="#ED0B72" opacity=".85"/>
  <rect x="32" y="44" width="56" height="3" rx="1.5" fill="#E9E7EC"/>
  <rect x="32" y="52" width="48" height="3" rx="1.5" fill="#E9E7EC"/>
  <rect x="32" y="60" width="52" height="3" rx="1.5" fill="#E9E7EC"/>
  <line x1="32" y1="80" x2="88" y2="80" stroke="#E9E7EC" stroke-width="1.5"/>
  <rect x="32" y="88" width="22" height="3" rx="1.5" fill="#E9E7EC"/>
  <rect x="66" y="88" width="22" height="3" rx="1.5" fill="#E9E7EC"/>
  <rect x="32" y="98" width="22" height="3" rx="1.5" fill="#E9E7EC"/>
  <rect x="62" y="96" width="26" height="7" rx="2" fill="#16181D"/>
</svg>
"""

# ----------------------------------------------------------------------------
# Styles
# ----------------------------------------------------------------------------

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  --paper:   #F7F6F8;
  --surface: #FFFFFF;
  --ink:     #16151B;
  --ink-2:   #4A4853;
  --ink-3:   #8B8994;
  --line:    #E9E7EC;
  --line-2:  #F1EFF3;
  /* Couleur de marque : dégradé #EC089E -> #EF0F49 */
  --brand-1: #EC089E;
  --brand-2: #EF0F49;
  --accent:  #ED0B72;
  --accent-soft: #FDEAF3;
  --gradient: linear-gradient(120deg, var(--brand-1) 0%, var(--brand-2) 100%);
  --ok:      #0E8A5F;
  --ok-soft: #E3F4EC;
  --warn:    #9A5B00;
  --warn-soft: #FBF1E1;
  --error:   #A3261E;
  --radius:  10px;
  --mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
}

html, body, [data-testid="stAppViewContainer"], .stApp {
  background: var(--paper);
}
.stApp, .stApp p, .stApp div, .stApp button, .stApp label, .stApp h1, .stApp h2,
.stApp dt, .stApp dd, .stApp li, .stApp input {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
  -webkit-font-smoothing: antialiased;
}
.stApp { color: var(--ink); }
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stSidebar"],
[data-testid="stDecoration"], #MainMenu, footer { display: none !important; }
.block-container { padding: 0 2.5rem 4rem !important; max-width: 1360px; }

/* ---------- Barre supérieure ---------- */
.fx-topbar {
  display: flex; align-items: center; justify-content: space-between;
  padding: 18px 0; margin-bottom: 28px; border-bottom: 1px solid var(--line);
}
.fx-brand { display: flex; align-items: center; gap: 12px; }
.fx-brand-name { font-weight: 700; font-size: 17px; letter-spacing: -0.01em; }
.fx-brand-sep { width: 1px; height: 18px; background: var(--line); margin: 0 4px; }
.fx-brand-sub { font-size: 14px; color: var(--ink-2); }
.fx-meta { display: flex; gap: 8px; }
.fx-chip {
  font-size: 11.5px; font-weight: 500; color: var(--ink-2);
  border: 1px solid var(--line); border-radius: 999px; padding: 4px 10px;
  background: var(--surface);
}

/* ---------- Typo ---------- */
.fx-label {
  font-size: 11px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase;
  color: var(--ink-3); margin: 0 0 10px;
}

/* ---------- Panneau gauche ---------- */
.fx-note {
  font-size: 12.5px; line-height: 1.6; color: var(--ink-3);
  border-top: 1px solid var(--line); padding-top: 16px; margin-top: 20px;
}

[data-testid="stFileUploaderDropzone"] {
  background: var(--surface); border: 1.5px dashed #D9D6DE; border-radius: var(--radius);
  padding: 22px 16px;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--accent); background: #FFF8FB; }
/* Textes de la zone de dépôt en français (Streamlit les affiche en anglais) */
[data-testid="stFileUploaderDropzoneInstructions"] { display: none; }
[data-testid="stFileUploaderDropzone"] { flex-direction: column; gap: 10px; }
[data-testid="stFileUploaderDropzone"]::after {
  content: "PDF, JPG ou PNG · 20 Mo maximum"; font-size: 12.5px; color: var(--ink-3);
}
[data-testid="stFileUploaderDropzone"] button { font-size: 0 !important; width: 100%; }
[data-testid="stFileUploaderDropzone"] button * { display: none; }
[data-testid="stFileUploaderDropzone"] button::after {
  content: "Choisir un fichier"; font-size: 14px; font-weight: 500;
}

.stButton > button, .stDownloadButton > button {
  border-radius: 8px; font-weight: 500; font-size: 14px; height: 40px;
  box-shadow: none; transition: background .15s, border-color .15s, filter .15s;
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: var(--gradient); border: none; color: #fff;
}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  filter: brightness(.94); color: #fff;
}
/* Liseré de marque en haut de page */
[data-testid="stAppViewContainer"]::before {
  content: ""; position: fixed; top: 0; left: 0; right: 0; height: 3px;
  background: var(--gradient); z-index: 1000;
}

/* ---------- Carte générique ---------- */
.fx-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 20px 22px; margin-bottom: 16px;
}
.fx-card-title { font-size: 13px; font-weight: 600; margin: 0 0 14px; color: var(--ink); }

.fx-dl { display: grid; grid-template-columns: 140px 1fr; row-gap: 10px; column-gap: 16px; margin: 0; }
.fx-dl dt { font-size: 13px; color: var(--ink-3); }
.fx-dl dd { font-size: 14px; color: var(--ink); margin: 0; word-break: break-word; }
.fx-empty { color: var(--ink-3); }

/* ---------- En-tête du document ---------- */
.fx-doc-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; margin-bottom: 22px; }
.fx-doc-over { font-size: 12px; color: var(--ink-3); letter-spacing: .02em; margin-bottom: 6px; }
.fx-doc-title { font-size: 26px !important; font-weight: 700 !important; letter-spacing: -0.02em; line-height: 1.2 !important; margin: 0 !important; padding: 0 !important; }
.fx-doc-sub { font-size: 14px; color: var(--ink-2); margin-top: 8px; }

.fx-status {
  display: inline-flex; align-items: center; gap: 8px; white-space: nowrap;
  font-size: 12.5px; font-weight: 600; border-radius: 999px; padding: 6px 12px;
}
.fx-status::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
.fx-status.ok   { color: var(--ok); background: var(--ok-soft); }
.fx-status.warn { color: var(--warn);   background: var(--warn-soft); }

/* ---------- Montants ---------- */
.fx-amounts {
  display: grid; grid-template-columns: 1fr 1fr 1.25fr;
  border: 1px solid var(--line); border-radius: var(--radius); overflow: hidden;
  background: var(--surface); margin-bottom: 10px;
}
.fx-amount { padding: 18px 22px; border-right: 1px solid var(--line); }
.fx-amount:last-child { border-right: none; background: var(--gradient); color: #fff; }
.fx-amount .k { font-size: 12px; color: var(--ink-3); margin-bottom: 8px; }
.fx-amount:last-child .k { color: rgba(255,255,255,.78); }
.stApp .fx-amount .v { font-family: var(--mono); font-feature-settings: "tnum" 1; font-size: 22px; font-weight: 600; letter-spacing: -0.01em; }
.fx-amount .v small { font-family: 'Inter', sans-serif; font-size: 12px; font-weight: 500; color: var(--ink-3); margin-left: 6px; }
.fx-amount:last-child .v small { color: rgba(255,255,255,.78); }

.fx-check { font-size: 12.5px; color: var(--ink-3); margin: 0 0 24px 2px; }
.fx-check b { font-weight: 600; }
.fx-check.ok b   { color: var(--ok); }
.fx-check.warn b { color: var(--warn); }

/* ---------- Anomalies ---------- */
.fx-issue { display: flex; gap: 14px; padding: 12px 0; border-top: 1px solid var(--line-2); }
.fx-issue:first-of-type { border-top: none; padding-top: 0; }
.fx-issue-bar { width: 3px; border-radius: 2px; background: var(--warn); flex: none; }
.fx-issue-title { font-size: 14px; font-weight: 600; }
.fx-issue-text  { font-size: 13px; color: var(--ink-2); margin-top: 2px; }

/* ---------- Erreur ---------- */
.fx-error {
  background: var(--surface); border: 1px solid #EBC8C4; border-left: 3px solid var(--error);
  border-radius: var(--radius); padding: 20px 22px;
}
.fx-error-title { font-weight: 600; color: var(--error); margin-bottom: 4px; }
.fx-error-text  { font-size: 14px; color: var(--ink-2); }

/* ---------- Etat vide ---------- */
.fx-empty-state {
  background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  padding: 56px 40px; display: flex; gap: 48px; align-items: center;
}
.fx-empty-state h2 { font-size: 22px !important; font-weight: 700 !important; letter-spacing: -0.02em; margin: 0 0 8px !important; padding: 0 !important; }
.fx-empty-state p  { color: var(--ink-2); font-size: 14.5px; margin: 0 0 26px; max-width: 440px; line-height: 1.6; }
.fx-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
.stApp .fx-step-n { font-family: var(--mono); font-size: 12px; color: var(--accent); font-weight: 600; }
.fx-step-t { font-size: 14px; font-weight: 600; margin: 4px 0 2px; }
.fx-step-d { font-size: 12.5px; color: var(--ink-3); line-height: 1.5; }

/* ---------- Chargement (barre indéterminée : aucune fausse progression) ---------- */
.fx-loading { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 40px; }
.fx-loading-title { font-weight: 600; font-size: 16px; }
.fx-loading-sub { color: var(--ink-3); font-size: 13.5px; margin: 4px 0 20px; }
.fx-track { height: 3px; background: var(--line-2); border-radius: 3px; overflow: hidden; position: relative; }
.fx-track::after {
  content: ""; position: absolute; inset: 0 auto 0 0; width: 35%;
  background: var(--gradient); border-radius: 3px; animation: fx-slide 1.1s ease-in-out infinite;
}
@keyframes fx-slide { 0% { left: -35%; } 100% { left: 100%; } }

[data-testid="stExpander"] details { border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
[data-testid="stExpander"] summary { font-size: 13.5px; font-weight: 500; }

@media (max-width: 900px) {
  .block-container { padding: 0 1rem 3rem !important; }
  .fx-meta { display: none; }
  .fx-amounts { grid-template-columns: 1fr; }
  .fx-amount { border-right: none; border-bottom: 1px solid var(--line); }
  .fx-empty-state { flex-direction: column; padding: 32px 20px; gap: 24px; }
  .fx-steps { grid-template-columns: 1fr; }
  .fx-doc-head { flex-direction: column; }
}
</style>
""",
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

NON_RENSEIGNE = '<span class="fx-empty">Non renseigné</span>'


def html(fragment: str, target=None) -> None:
    """Affiche un fragment HTML.

    Les lignes sont aplaties : sinon Markdown interprète une ligne indentée
    de 4 espaces comme un bloc de code et affiche les balises en clair.
    """
    flat = "".join(line.strip() for line in fragment.splitlines())
    (target or st).markdown(flat, unsafe_allow_html=True)


def h(v, defaut: str = "") -> str:
    """Echappe une valeur extraite avant insertion dans le HTML."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return defaut
    return escape(str(v).strip())


def num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(" ", "").replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def fmt_amount(v) -> str:
    n = num(v)
    if n is None:
        return '<span class="fx-empty">Non détecté</span>'
    return f"{n:,.0f}".replace(",", " ")


def taux_pct(t, defaut: float = TVA_DEFAUT) -> float:
    """Accepte 18, 0.18, '18', '18 %', '18,0'. Renvoie un taux en %."""
    n = num(str(t).replace("%", "")) if t is not None else None
    if n is None:
        return defaut
    return n * 100 if 0 < n <= 1 else n


def first(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


def human_size(n_bytes: int) -> str:
    if n_bytes < 1024 * 1024:
        return f"{n_bytes / 1024:.0f} Ko"
    return f"{n_bytes / 1024 / 1024:.1f} Mo".replace(".", ",")


def parse_anomaly(a) -> tuple[str, str]:
    """detect_all peut renvoyer des codes ('DOUBLON') ou des dicts."""
    if isinstance(a, dict):
        code = str(a.get("type") or a.get("code") or "")
        titre, texte = ANOMALIES.get(code, (code.replace("_", " ").capitalize() or "Anomalie", ""))
        detail = a.get("message") or a.get("description")
        return titre, str(detail) if detail else texte
    code = str(a)
    return ANOMALIES.get(code, (code.replace("_", " ").capitalize(), ""))


def dl(rows: list[tuple[str, object]]) -> str:
    items = "".join(f"<dt>{escape(k)}</dt><dd>{h(v, NON_RENSEIGNE)}</dd>" for k, v in rows)
    return f'<dl class="fx-dl">{items}</dl>'


def run_extraction(file_bytes: bytes, filename: str, mime: str) -> dict:
    mime = (mime or "").lower()
    ext = os.path.splitext(filename)[1].lower()
    if "pdf" in mime or ext == ".pdf":
        suffix = ".pdf"
    elif "png" in mime or ext == ".png":
        suffix = ".png"
    else:
        suffix = ".jpg"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name
    try:
        from core.extractor import InvoiceExtractor

        extractor = InvoiceExtractor()
        if not extractor.is_invoice(tmp_path):
            return {
                "is_invoice": False,
                "filename": filename,
                "error": "Ce document ne ressemble pas à une facture. "
                         "Vérifiez qu'il comporte un numéro, une date et des montants.",
            }

        data = extractor.extract_fields(tmp_path)
        data["is_invoice"] = True
        data["filename"] = filename

        try:
            from core.anomaly_detector import AnomalyDetector

            data["anomalies"] = AnomalyDetector().detect_all(data) or []
        except Exception:
            data["anomalies"] = []
        return data
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def normalise(r: dict) -> dict:
    """Rassemble les différents noms de clés possibles de l'extracteur."""
    ht = num(first(r, "montantHT", "montant_ht"))
    ttc = num(first(r, "montantTTC", "montant_ttc"))
    tva = num(first(r, "tva_montant", "montant_tva"))
    if tva is None and ht is not None and ttc is not None:
        tva = ttc - ht
    return {
        "fichier": r.get("filename", ""),
        "numero": first(r, "numeroFacture", "numero_facture", "numero"),
        "date": first(r, "date", "date_facture"),
        "echeance": first(r, "echeance", "date_echeance"),
        "fournisseur": first(r, "fournisseur", "fournisseur_nom"),
        "adresse": r.get("adresse"),
        "identifiant": first(r, "siret", "ncc", "rccm"),
        "client": first(r, "client", "client_nom"),
        "ht": ht,
        "tva": tva,
        "ttc": ttc,
        "taux": taux_pct(first(r, "tauxTVA", "tva_taux", "tva")),
        "devise": r.get("devise") or "FCFA",
        "categorie": r.get("categorie"),
    }


def export_csv(n: dict) -> bytes:
    out = io.StringIO()
    cols = ["fichier", "numero", "date", "echeance", "fournisseur", "identifiant", "client",
            "ht", "taux", "tva", "ttc", "devise", "categorie"]
    w = csv.DictWriter(out, fieldnames=cols, delimiter=";", extrasaction="ignore")
    w.writeheader()
    w.writerow({k: ("" if n.get(k) is None else n.get(k)) for k in cols})
    return out.getvalue().encode("utf-8-sig")   # ; + BOM : ouverture directe dans Excel FR


# ----------------------------------------------------------------------------
# Etat
# ----------------------------------------------------------------------------

st.session_state.setdefault("result", None)
st.session_state.setdefault("last_file", None)
st.session_state.setdefault("file_meta", None)
st.session_state.setdefault("upload_key", 0)


# ----------------------------------------------------------------------------
# Barre supérieure
# ----------------------------------------------------------------------------

html(
    f"""
<div class="fx-topbar">
  <div class="fx-brand">
    {LOGO_SVG}
    <span class="fx-brand-name">FactureIA</span>
    <span class="fx-brand-sep"></span>
    <span class="fx-brand-sub">Analyse de factures</span>
  </div>
  <div class="fx-meta">
    <span class="fx-chip">SYSCOHADA</span>
    <span class="fx-chip">TVA 18&nbsp;%</span>
    <span class="fx-chip">FCFA</span>
  </div>
</div>
"""
)

col_left, col_right = st.columns([1, 2.6], gap="large")


# ----------------------------------------------------------------------------
# Panneau gauche
# ----------------------------------------------------------------------------

with col_left:
    html('<div class="fx-label">Document</div>')
    uploaded = st.file_uploader(
        "Déposer une facture",
        type=["pdf", "jpg", "jpeg", "png"],
        label_visibility="collapsed",
        key=f"uploader_{st.session_state.upload_key}",
        help=f"PDF, JPG ou PNG, {MAX_UPLOAD_MB} Mo maximum.",
    )

    result = st.session_state.result
    if result is not None:
        if st.button("Nouvelle analyse", use_container_width=True):
            st.session_state.result = None
            st.session_state.last_file = None
            st.session_state.file_meta = None
            st.session_state.upload_key += 1   # vide la zone de dépôt
            st.rerun()

    if result and result.get("is_invoice") and not result.get("error"):
        n = normalise(result)
        base = os.path.splitext(n["fichier"] or "facture")[0]
        html('<div class="fx-label" style="margin-top:22px">Exporter</div>')
        c1, c2 = st.columns(2)
        with c1:
            st.download_button(
                "CSV", data=export_csv(n), file_name=f"{base}_{dt.date.today()}.csv",
                mime="text/csv", use_container_width=True, type="primary",
            )
        with c2:
            st.download_button(
                "JSON", data=json.dumps(n, ensure_ascii=False, indent=2).encode("utf-8"),
                file_name=f"{base}_{dt.date.today()}.json", mime="application/json",
                use_container_width=True,
            )

    html(
        '<div class="fx-note">Le traitement est effectué localement. '
        "Aucun document n'est transmis à un service externe.</div>"
    )


# ----------------------------------------------------------------------------
# Panneau droit
# ----------------------------------------------------------------------------

with col_right:
    if uploaded is not None:
        file_id = f"{uploaded.name}_{uploaded.size}"
        if st.session_state.last_file != file_id:
            st.session_state.last_file = file_id
            file_bytes = uploaded.getvalue()
            st.session_state.file_meta = {
                "name": uploaded.name,
                "size": human_size(len(file_bytes)),
                "time": dt.datetime.now().strftime("%H:%M"),
            }

            if len(file_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
                st.session_state.result = {
                    "is_invoice": False, "filename": uploaded.name,
                    "error": f"Le fichier dépasse {MAX_UPLOAD_MB} Mo.",
                }
            else:
                loader = st.empty()
                html(
                    f"""
<div class="fx-loading">
  <div class="fx-loading-title">Analyse en cours</div>
  <div class="fx-loading-sub">{h(uploaded.name)} &middot; lecture du texte et des montants</div>
  <div class="fx-track"></div>
</div>""",
                    loader,
                )
                try:
                    st.session_state.result = run_extraction(file_bytes, uploaded.name, uploaded.type)
                except Exception as e:
                    st.session_state.result = {
                        "is_invoice": False, "filename": uploaded.name,
                        "error": f"L'analyse a échoué : {e}",
                    }
                loader.empty()
            st.rerun()

    result = st.session_state.result

    # --- Etat initial -------------------------------------------------------
    if result is None:
        html(
            f"""
<div class="fx-empty-state">
  <div>{EMPTY_SVG}</div>
  <div>
    <h2>Analysez une facture en quelques secondes</h2>
    <p>Déposez un PDF ou une photo de facture. FactureIA en extrait le fournisseur,
       les dates et les montants, vérifie la TVA et signale les anomalies.</p>
    <div class="fx-steps">
      <div><div class="fx-step-n">01</div><div class="fx-step-t">Déposer</div>
           <div class="fx-step-d">PDF, JPG ou PNG, jusqu'à {MAX_UPLOAD_MB}&nbsp;Mo.</div></div>
      <div><div class="fx-step-n">02</div><div class="fx-step-t">Vérifier</div>
           <div class="fx-step-d">Montants, TVA et contrôles de cohérence.</div></div>
      <div><div class="fx-step-n">03</div><div class="fx-step-t">Exporter</div>
           <div class="fx-step-d">CSV compatible Excel ou JSON.</div></div>
    </div>
  </div>
</div>"""
        )

    # --- Erreur -------------------------------------------------------------
    elif not result.get("is_invoice") or result.get("error"):
        html(
            f"""
<div class="fx-error">
  <div class="fx-error-title">Analyse impossible</div>
  <div class="fx-error-text">{h(result.get("error"), "Ce fichier n'a pas été reconnu comme une facture.")}</div>
</div>"""
        )

    # --- Résultat -----------------------------------------------------------
    else:
        n = normalise(result)
        anomalies = result.get("anomalies") or []
        devise = h(n["devise"])

        if anomalies:
            pluriel = "s" if len(anomalies) > 1 else ""
            status = f'<span class="fx-status warn">{len(anomalies)} point{pluriel} à vérifier</span>'
        else:
            status = '<span class="fx-status ok">Aucune anomalie</span>'

        parties = []
        if n["date"]:
            parties.append(f"Émise le {h(n['date'])}")
        if n["echeance"]:
            parties.append(f"échéance le {h(n['echeance'])}")
        if n["categorie"]:
            parties.append(h(n["categorie"]))
        sous_titre = " &middot; ".join(parties) or "Dates non détectées"
        numero = f"n° {h(n['numero'])}" if n["numero"] else "(numéro non détecté)"

        html(
            f"""
<div class="fx-doc-head">
  <div>
    <div class="fx-doc-over">Facture {numero}</div>
    <h1 class="fx-doc-title">{h(n['fournisseur'], 'Fournisseur non identifié')}</h1>
    <div class="fx-doc-sub">{sous_titre}</div>
  </div>
  {status}
</div>

<div class="fx-amounts">
  <div class="fx-amount"><div class="k">Montant HT</div>
    <div class="v">{fmt_amount(n['ht'])}<small>{devise}</small></div></div>
  <div class="fx-amount"><div class="k">TVA {n['taux']:.0f}&nbsp;%</div>
    <div class="v">{fmt_amount(n['tva'])}<small>{devise}</small></div></div>
  <div class="fx-amount"><div class="k">Total TTC</div>
    <div class="v">{fmt_amount(n['ttc'])}<small>{devise}</small></div></div>
</div>
"""
        )

        # Contrôle arithmétique HT + TVA = TTC
        if None not in (n["ht"], n["tva"], n["ttc"]):
            ecart = n["ttc"] - (n["ht"] + n["tva"])
            if abs(ecart) <= TOLERANCE_FCFA:
                check = '<div class="fx-check ok"><b>Contrôle réussi</b> &middot; HT + TVA = TTC</div>'
            else:
                check = (f'<div class="fx-check warn"><b>Écart de {fmt_amount(abs(ecart))} {devise}</b>'
                         f' &middot; HT + TVA ne correspond pas au TTC</div>')
        else:
            check = '<div class="fx-check">Contrôle HT + TVA = TTC impossible : un montant manque</div>'
        html(check)

        c1, c2 = st.columns(2, gap="medium")
        with c1:
            html(
                '<div class="fx-card"><div class="fx-card-title">Émetteur</div>'
                + dl([("Raison sociale", n["fournisseur"]), ("Adresse", n["adresse"]),
                      ("NCC / RCCM", n["identifiant"])])
                + "</div>"
            )
        with c2:
            html(
                '<div class="fx-card"><div class="fx-card-title">Facture</div>'
                + dl([("Numéro", n["numero"]), ("Date d'émission", n["date"]),
                      ("Échéance", n["echeance"]), ("Client", n["client"])])
                + "</div>"
            )

        if anomalies:
            items = ""
            for titre, detail in map(parse_anomaly, anomalies):
                texte = f'<div class="fx-issue-text">{escape(detail)}</div>' if detail else ""
                items += (f'<div class="fx-issue"><div class="fx-issue-bar"></div><div>'
                          f'<div class="fx-issue-title">{escape(titre)}</div>{texte}</div></div>')
            html(
                f'<div class="fx-card"><div class="fx-card-title">Points à vérifier</div>{items}</div>'
            )

        articles = result.get("articles")
        if isinstance(articles, list) and articles:
            html('<div class="fx-label" style="margin-top:8px">Lignes de facture</div>')
            try:
                import pandas as pd

                table = pd.DataFrame(articles).style.format(thousands="\u202f", precision=0)
            except Exception:
                table = articles
            st.dataframe(table, use_container_width=True, hide_index=True)

        texte_brut = result.get("texte_brut")
        if texte_brut:
            with st.expander("Texte extrait du document"):
                st.code(str(texte_brut)[:8000], language=None)
