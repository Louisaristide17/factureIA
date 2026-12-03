"""
Agrégation des données – graphiques depuis SQLite, devise FCFA.
"""
import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import matplotlib.dates as mdates

from .paths import data_dir

DATA_DIR = data_dir()

FIG_W  = 12
FIG_H  = 5
DPI    = 130
# Couleurs alignées sur gui/theme.py (dégradé de marque #EC089E -> #EF0F49)
COLORS = ["#EC089E", "#3F3A4A", "#EF0F49", "#F2668B",
          "#7A1C5C", "#F59E0B", "#C4B5C8", "#0E8A5F",
          "#8B8994", "#FBB6CE"]
BG         = "#ffffff"
TEXT_DARK  = "#16151B"
TEXT_MID   = "#4A4853"
TEXT_MUTED = "#8B8994"
GRID_COLOR = "#EFEDF1"

def _use_inter():
    """Utilise la police Inter livrée avec l'application, si présente."""
    try:
        from matplotlib import font_manager
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gui", "fonts")
        found = False
        for f in os.listdir(d):
            if f.lower().endswith((".otf", ".ttf")):
                font_manager.fontManager.addfont(os.path.join(d, f))
                found = True
        if found:
            plt.rcParams["font.family"] = "Inter"
    except Exception:
        pass


_use_inter()

MOIS_FR = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
           "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def _fmt_amount(val: float, devise: str = "XOF") -> str:
    return f"{val:,.0f} {devise}".replace(",", " ")

# Alias pour compatibilité
def _fmt_short(val: float) -> str:
    """Montant compact pour les étiquettes de graphique : 2,6 M ; 850 k."""
    if val >= 1_000_000:
        return f"{val/1_000_000:.1f} M".replace(".", ",")
    if val >= 1_000:
        return f"{val/1_000:.0f} k"
    return f"{val:.0f}"


def _label_mois(lbl: str) -> str:
    """'2026-11' -> 'Nov. 26'."""
    try:
        y, m = str(lbl).split("-")[:2]
        court = ["", "Janv.", "Févr.", "Mars", "Avr.", "Mai", "Juin", "Juil.",
                 "Août", "Sept.", "Oct.", "Nov.", "Déc."][int(m)]
        return f"{court} {y[2:]}"
    except Exception:
        return str(lbl)


def _fmt_fcfa(val: float) -> str:
    return _fmt_amount(val, "XOF")


def _ensure_data_dir() -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    return DATA_DIR


# ══════════════════════════════════════════════════════════════════════
#  Données depuis SQLite
# ══════════════════════════════════════════════════════════════════════
def _get_df_from_db() -> pd.DataFrame:
    """Charge toutes les factures depuis SQLite en DataFrame normalisé."""
    try:
        from core.db_manager import get_all_factures
        rows = get_all_factures()
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        # Normalise les noms de colonnes
        if "fournisseur_nom" in df.columns:
            df["fournisseur"] = df["fournisseur_nom"]
        if "date_facture" in df.columns:
            df["date"] = df["date_facture"]
        for col in ("montant_ht", "montant_tva", "montant_ttc", "tva_taux"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        df["date_parsed"] = pd.to_datetime(df["date"], errors="coerce")
        return df
    except Exception as e:
        print(f"[Aggregator] Erreur chargement DB : {e}")
        return pd.DataFrame()


def _filter_month(df: pd.DataFrame, year: int, month: int) -> pd.DataFrame:
    if df.empty or "date_parsed" not in df.columns:
        return pd.DataFrame()
    mask = (df["date_parsed"].dt.year == year) & (df["date_parsed"].dt.month == month)
    return df[mask].copy()


# ══════════════════════════════════════════════════════════════════════
#  Rapport mensuel — retourne les données pour l'UI et le PDF
# ══════════════════════════════════════════════════════════════════════
def monthly_report(df_ignored, year: int, month: int):
    """
    Calcule le bilan mensuel depuis SQLite.
    Retourne : (stats_dict, by_supplier_series, line_chart_path)
    """
    df = _get_df_from_db()
    month_df = _filter_month(df, year, month)

    if month_df.empty:
        return {"total_ht": 0, "total_tva": 0, "total_ttc": 0,
                "nb_factures": 0, "nb_anomalies": 0}, pd.Series(dtype=float), None

    total_ht  = month_df["montant_ht"].sum()  if "montant_ht"  in month_df.columns else 0
    total_tva = month_df["montant_tva"].sum() if "montant_tva" in month_df.columns else 0
    total_ttc = month_df["montant_ttc"].sum() if "montant_ttc" in month_df.columns else 0
    nb_f      = len(month_df)

    # Correction TVA : si le taux apparent s'écarte de 18% CI de plus de 3 pts → recalcul
    TVA_CI = 0.18
    if total_ht > 0 and abs((total_tva / total_ht) - TVA_CI) > 0.03:
        total_tva = round(total_ht * TVA_CI, 0)
        total_ttc = round(total_ht + total_tva, 0)

    # Anomalies du mois
    try:
        from core.db_manager import get_anomalies
        all_anom = get_anomalies()
        facture_ids = set(month_df["id"].tolist()) if "id" in month_df.columns else set()
        nb_anom = sum(1 for a in all_anom if a.get("facture_id") in facture_ids)
    except Exception:
        nb_anom = 0

    stats = {
        "total_ht":    round(total_ht,  0),
        "total_tva":   round(total_tva, 0),
        "total_ttc":   round(total_ttc, 0),
        "nb_factures": nb_f,
        "nb_anomalies": nb_anom,
    }

    by_supplier = (month_df.groupby("fournisseur")["montant_ttc"]
                   .sum().sort_values(ascending=False))

    # Graphique linéaire sur les 12 derniers mois (contexte)
    line_path = generate_line_chart(df, year, month)

    return stats, by_supplier, line_path


# ══════════════════════════════════════════════════════════════════════
#  Graphique LINÉAIRE — évolution mensuelle (remplace le camembert)
# ══════════════════════════════════════════════════════════════════════
def generate_line_chart(df: pd.DataFrame = None, year: int = None,
                        month: int = None) -> str | None:
    """
    Courbe d'évolution mensuelle TTC sur les 12 derniers mois.
    Marque le mois sélectionné d'un point rouge.
    """
    if df is None:
        df = _get_df_from_db()
    if df.empty or "date_parsed" not in df.columns:
        return None

    df2 = df.copy()
    df2["montant_ttc"] = pd.to_numeric(df2["montant_ttc"], errors="coerce").fillna(0)
    df2 = df2.dropna(subset=["date_parsed"])
    if df2.empty:
        return None

    df2["mois"] = df2["date_parsed"].dt.to_period("M")
    by_month = df2.groupby("mois")["montant_ttc"].sum().sort_index().tail(12)
    if by_month.empty:
        return None

    labels = [str(p) for p in by_month.index]
    values = by_month.values.tolist()
    x      = list(range(len(labels)))
    max_v  = max(values) if max(values) > 0 else 1

    fig, ax = plt.subplots(figsize=(FIG_W, FIG_H), facecolor=BG, dpi=DPI)

    # Aire sous la courbe
    ax.fill_between(x, values, alpha=0.10, color=COLORS[0])

    # Courbe principale
    ax.plot(x, values, color=COLORS[0], linewidth=2.5,
            marker="o", markersize=6, markerfacecolor=BG,
            markeredgecolor=COLORS[0], markeredgewidth=2, zorder=4)

    # Valeurs au-dessus de chaque point
    for xi, val in zip(x, values):
        if val > 0:
            ax.annotate(
                _fmt_fcfa(val),
                xy=(xi, val),
                xytext=(0, 10), textcoords="offset points",
                ha="center", va="bottom",
                fontsize=8, color=TEXT_MID, fontweight="600"
            )

    # Marque le mois sélectionné
    if year and month:
        target = f"{year}-{month:02d}"
        for i, lbl in enumerate(labels):
            if lbl == target:
                ax.plot(i, values[i], "o", color="#EF0F49",
                        markersize=10, zorder=5)
                ax.axvline(i, color="#EF0F49", linewidth=1,
                           linestyle="--", alpha=0.4)
                break

    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30, ha="right",
                       fontsize=9, color=TEXT_MID)
    ax.tick_params(axis="y", labelsize=9, colors=TEXT_MUTED)

    def _fmt_y(v, _):
        if v >= 1_000_000:
            return f"{v/1_000_000:.1f}M"
        if v >= 1_000:
            return f"{v/1_000:.0f}k"
        return str(int(v))

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_y))
    ax.set_ylabel("Montant TTC", fontsize=10, color=TEXT_MUTED, labelpad=8)
    ax.set_facecolor("#FFFFFF")
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax.grid(axis="x", color=GRID_COLOR, linewidth=0.4, zorder=0, linestyle=":")
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    for spine in ["left", "bottom"]:
        ax.spines[spine].set_edgecolor("#E9E7EC")
        ax.spines[spine].set_linewidth(0.8)

    title = "Évolution mensuelle – TTC"
    if year and month:
        title += f"  ·  {MOIS_FR[month]} {year} en surbrillance"
    ax.set_title(title, color=TEXT_DARK, fontsize=12,
                 fontweight="bold", pad=14)
    fig.patch.set_facecolor(BG)
    plt.tight_layout(pad=1.8)

    out = os.path.join(_ensure_data_dir(), f"line_{year}_{month:02d}.png"
                       if year and month else "_line_dash.png")
    fig.savefig(out, bbox_inches="tight", facecolor=BG, dpi=DPI)
    plt.close(fig)
    return out


# ══════════════════════════════════════════════════════════════════════
#  Histogramme — évolution mensuelle TTC (remplace bar_chart partout)
# ══════════════════════════════════════════════════════════════════════
def generate_histogram(df: pd.DataFrame = None, year: int = None,
                       month: int = None, devise: str = None) -> str | None:
    """
    Histogramme TTC par mois — filtré par devise si spécifiée.
    """
    if df is None:
        df = _get_df_from_db()
    if df.empty:
        return None

    df2 = df.copy()
    df2["montant_ttc"] = pd.to_numeric(df2["montant_ttc"], errors="coerce").fillna(0)
    df2 = df2.dropna(subset=["date_parsed"])

    # ── Filtre par devise ──
    if devise and devise != "Toutes devises":
        if "devise" in df2.columns:
            df2 = df2[df2["devise"] == devise]
        if df2.empty:
            return None

    df2["mois"] = df2["date_parsed"].dt.to_period("M")
    by_month = df2.groupby("mois")["montant_ttc"].sum().sort_index().tail(12)
    if by_month.empty:
        return None

    labels   = [str(p) for p in by_month.index]
    vals     = by_month.values.tolist()
    max_v    = max(vals) if max(vals) > 0 else 1

    bar_colors = []
    target = f"{year}-{month:02d}" if (year and month) else None
    for lbl in labels:
        bar_colors.append(COLORS[2] if lbl == target else COLORS[0])

    fig, ax = plt.subplots(figsize=(8.4, 4.6), facecolor=BG, dpi=DPI)

    bars = ax.bar(
        range(len(labels)), vals,
        width=0.65, color=bar_colors,
        zorder=3, edgecolor=BG, linewidth=0.5
    )

    # Valeur au-dessus de chaque barre
    for i, val in enumerate(vals):
        if val > 0:
            ax.text(
                i, val + max_v * 0.015,
                _fmt_short(val),
                ha="center", va="bottom",
                fontsize=9, color=TEXT_MID, fontweight="600"
            )

    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([_label_mois(l) for l in labels],
                       fontsize=9.5, color=TEXT_MID)
    ax.tick_params(axis="x", length=0, pad=6)
    ax.tick_params(axis="y", labelsize=10, colors=TEXT_MUTED)

    def _fmt_y(v, _):
        if v >= 1_000_000: return f"{v/1_000_000:.1f} M".replace(".", ",")
        if v >= 1_000:     return f"{v/1_000:.0f} k"
        return str(int(v))

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_y))
    ax.set_facecolor("#FFFFFF")
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.6, zorder=0)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    for spine in ["left", "bottom"]:
        ax.spines[spine].set_edgecolor("#E9E7EC")
        ax.spines[spine].set_linewidth(0.8)

    # Marge haute pour que les annotations ne soient pas coupées
    ax.set_ylim(0, max_v * 1.18)

    from matplotlib.patches import Patch
    legend_items = [Patch(facecolor=COLORS[0], label="TTC mensuel")]
    if target and COLORS[2] in bar_colors:
        legend_items.append(Patch(facecolor=COLORS[2],
                                  label=f"{MOIS_FR[month]} {year}"))
    if len(legend_items) > 1:
        ax.legend(handles=legend_items, fontsize=9, frameon=False,
                  labelcolor=TEXT_MID, loc="upper left")

    # Le titre est porté par la carte de l'interface (pas de doublon ici)
    for spine in ["left"]:
        ax.spines[spine].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.patch.set_facecolor(BG)
    plt.tight_layout(pad=1.0)

    # Nom de fichier inclut la devise pour éviter les conflits de cache
    dev_suffix = f"_{devise}" if devise and devise != "Toutes devises" else ""
    fname = f"hist_{year}_{month:02d}{dev_suffix}.png" if (year and month) else f"_hist_dash{dev_suffix}.png"
    out = os.path.join(_ensure_data_dir(), fname)
    fig.savefig(out, bbox_inches="tight", facecolor=BG, dpi=DPI)
    plt.close(fig)
    return out


# ── Alias pour compatibilité ──────────────────────────────────────────
def generate_bar_chart(df: pd.DataFrame = None) -> str | None:
    """Alias vers generate_histogram — conservé pour compatibilité."""
    return generate_histogram(df)



# ══════════════════════════════════════════════════════════════════════
#  _generate_pie — conservé pour le dashboard (appelé par main_window)
# ══════════════════════════════════════════════════════════════════════
def _generate_pie(by_supplier: pd.Series, year: int, month: int,
                  devise: str = None, suffix: str = "") -> str | None:
    """Camembert donut — filtré par devise si spécifiée."""
    if by_supplier.empty:
        return None

    # Limite à 8 fournisseurs max
    if len(by_supplier) > 8:
        top    = by_supplier.head(8)
        autres = by_supplier.iloc[8:].sum()
        by_supplier = pd.concat([top, pd.Series({"Autres": autres})])

    fig, ax = plt.subplots(figsize=(8.4, 4.6), facecolor=BG, dpi=DPI)

    wedges, _ = ax.pie(
        by_supplier.values,
        labels=None,
        autopct=None,
        colors=COLORS[:len(by_supplier)],
        startangle=90,
        wedgeprops={"width": 0.55, "edgecolor": BG, "linewidth": 2.5},
    )

    total = by_supplier.sum()
    # Affiche le total avec la devise
    dev_label = devise if devise and devise != "Toutes devises" else "XOF"
    ax.text(0, 0.06, _fmt_amount(total, dev_label),
            ha="center", va="center",
            fontsize=12, fontweight="bold", color=TEXT_DARK)
    ax.text(0, -0.16, "Total TTC",
            ha="center", va="center",
            fontsize=9.5, color=TEXT_MUTED)

    legend_labels = []
    for name, val in by_supplier.items():
        pct = val / total * 100 if total > 0 else 0
        nom = name if len(name) <= 22 else name[:21] + "…"
        legend_labels.append(f"{nom}   {pct:.0f} %")

    ax.legend(
        wedges, legend_labels,
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        fontsize=10, handlelength=0.9, handleheight=0.9, labelspacing=0.9,
        frameon=False,
        labelcolor=TEXT_MID,
    )

    ax.set_facecolor(BG)
    fig.patch.set_facecolor(BG)
    plt.tight_layout(pad=1.5)

    dev_suffix = f"_{devise}" if devise and devise != "Toutes devises" else ""
    out = os.path.join(_ensure_data_dir(), f"pie_{year}_{month:02d}{dev_suffix}{suffix}.png")
    fig.savefig(out, bbox_inches="tight", facecolor=BG, dpi=DPI)
    plt.close(fig)
    return out
