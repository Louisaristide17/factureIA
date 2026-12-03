"""
Script de correction des données en base SQLite et CSV.
Corrige :
  1. montant_ht aberrant (date capturée comme montant)
  2. montant_tva négatif
  3. fournisseur_nom incorrect ("NCC : ..." au lieu du vrai nom)
  4. date_facture mal formatée
  5. Recalcule HT = TTC / (1 + taux) si un taux de TVA est présent
  6. Exonère la TVA si aucune TVA visible

Usage : python _fix_data.py             (applique les corrections)
        python _fix_data.py --dry-run   (affiche seulement ce qui changerait)
"""
import sys, os, re, sqlite3

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from core.database import get_conn

DRY_RUN = "--dry-run" in sys.argv
TVA_CI  = 18.0     # taux standard Côte d'Ivoire, en %
TOLERANCE = 2.0    # écart toléré (FCFA) entre HT + TVA et TTC

# Lignes en majuscules qui ne sont PAS un nom de fournisseur
MOTS_EXCLUS = {"FACTURE", "FACTURE PROFORMA", "DEVIS", "BON DE LIVRAISON", "REÇU", "RECU"}
RE_FOURNISSEUR = re.compile(
    r"^([A-Z][A-Z0-9 &\.\-']{3,40}(?:SARL|SAS|SA|EURL|CI)?)[ \t]*$", re.MULTILINE
)
RE_DATE = re.compile(r"(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})")


def fix_date(d: str) -> str:
    """Normalise DD/MM/YYYY → YYYY-MM-DD."""
    if not d:
        return d
    m = RE_DATE.match(d)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return d


def taux_pct(t) -> float:
    """Le taux peut être stocké en 18 ou en 0.18 : on travaille toujours en %."""
    try:
        t = float(t or 0)
    except (TypeError, ValueError):
        return 0.0
    return t * 100 if 0 < t <= 1 else t


def is_date_as_amount(val, ttc) -> bool:
    """Détecte si un montant est en réalité une date (ex: 20032026)."""
    if val is None or ttc is None or val != val or ttc != ttc:   # None ou NaN
        return False
    return ttc > 0 and val > ttc * 10


def trouve_fournisseur(texte: str):
    for m in RE_FOURNISSEUR.finditer(texte):
        nom = m.group(1).strip()
        if nom not in MOTS_EXCLUS and not nom.startswith("NCC"):
            return nom
    return None


def est_coherent(ht, tva, ttc) -> bool:
    return ht > 0 and ttc > 0 and tva >= 0 and abs(ht + tva - ttc) <= TOLERANCE


with get_conn() as conn:
    rows = conn.execute(
        "SELECT id, fournisseur_nom, date_facture, "
        "montant_ht, tva_taux, montant_tva, montant_ttc, texte_brut "
        "FROM factures"
    ).fetchall()

    fixed = 0
    coherentes = []
    for row in rows:
        r = dict(row)
        fid         = r["id"]
        ht          = r["montant_ht"]  or 0.0
        tva_taux    = taux_pct(r["tva_taux"])
        tva_montant = r["montant_tva"] or 0.0
        ttc         = r["montant_ttc"] or 0.0
        date_raw    = r["date_facture"] or ""
        fournisseur = r["fournisseur_nom"] or ""
        texte       = r["texte_brut"] or ""

        new_ht   = ht
        new_tva  = tva_montant
        new_ttc  = ttc
        new_date = fix_date(date_raw)
        new_four = fournisseur

        # ── Fournisseur mal extrait ──
        # (l'ancien script mettait "AMK GROUP SARL" à TOUTES les factures
        #  non reconnues, ce qui faussait les fournisseurs)
        if fournisseur.startswith("NCC :") or fournisseur.startswith("(le"):
            nom = trouve_fournisseur(texte)
            if nom:
                new_four = nom
            else:
                print(f"[id={fid}] Fournisseur introuvable dans le texte, à corriger à la main.")

        # ── HT aberrant (date capturée comme montant) ──
        if is_date_as_amount(ht, ttc):
            if tva_taux > 0:
                new_ht  = round(ttc / (1 + tva_taux / 100), 0)
                new_tva = round(ttc - new_ht, 0)
            else:
                new_ht  = ttc
                new_tva = 0.0

        # ── TVA négative ──
        elif tva_montant < 0:
            if ttc > 0 and 0 < ht < ttc:
                new_tva = round(ttc - ht, 0)
            elif ttc > 0 and tva_taux > 0:
                new_ht  = round(ttc / (1 + tva_taux / 100), 0)
                new_tva = round(ttc - new_ht, 0)

        # ── HT = 0 avec TTC > 0 ──
        elif ht == 0 and ttc > 0:
            if tva_taux > 0:
                new_ht  = round(ttc / (1 + tva_taux / 100), 0)
                new_tva = round(ttc - new_ht, 0)
            else:
                new_ht  = ttc
                new_tva = 0.0

        # ── TTC = 0 avec HT > 0 ──
        elif ttc == 0 and ht > 0:
            if tva_taux > 0:
                new_tva = round(ht * tva_taux / 100, 0)
                new_ttc = round(ht + new_tva, 0)
            else:
                new_ttc = ht
                new_tva = 0.0

        if est_coherent(new_ht, new_tva, new_ttc):
            coherentes.append(fid)

        if (new_ht != ht or new_tva != tva_montant or new_ttc != ttc
                or new_date != date_raw or new_four != fournisseur):
            if not DRY_RUN:
                conn.execute("""
                    UPDATE factures
                    SET montant_ht      = ?,
                        montant_tva     = ?,
                        montant_ttc     = ?,
                        date_facture    = ?,
                        fournisseur_nom = ?
                    WHERE id = ?
                """, (new_ht, new_tva, new_ttc, new_date, new_four, fid))

            print(f"[FIX id={fid}] {fournisseur} → {new_four}")
            print(f"  HT:  {ht:>15,.0f}  →  {new_ht:>12,.0f} FCFA")
            print(f"  TVA: {tva_montant:>15,.0f}  →  {new_tva:>12,.0f} FCFA")
            print(f"  TTC: {ttc:>15,.0f}  →  {new_ttc:>12,.0f} FCFA")
            print(f"  Date: {date_raw}  →  {new_date}")
            fixed += 1

    # ── Anomalies TVA : on ne marque résolues QUE celles des factures
    #    redevenues cohérentes (avant : toutes, sans vérification) ──
    if coherentes and not DRY_RUN:
        marks = ",".join("?" * len(coherentes))
        try:
            n = conn.execute(
                f"UPDATE anomalies SET resolue = 1 "
                f"WHERE type = 'TVA_INCOHERENTE' AND facture_id IN ({marks})",
                coherentes,
            ).rowcount
            print(f"{n} anomalie(s) TVA marquée(s) résolue(s).")
        except sqlite3.OperationalError as e:
            print(f"Anomalies non mises à jour (colonne attendue : facture_id) : {e}")

mode = " (simulation, rien n'a été écrit)" if DRY_RUN else ""
print(f"\n✅ {fixed} facture(s) corrigée(s) en base SQLite{mode}.")

# ── Correction du CSV ──────────────────────────────────────────────────
csv_path = os.path.join("data", "invoices_db.csv")
if os.path.exists(csv_path):
    import pandas as pd

    df = pd.read_csv(csv_path)
    df["montant_ht"]  = pd.to_numeric(df["montant_ht"], errors="coerce")
    df["montant_ttc"] = pd.to_numeric(df["montant_ttc"], errors="coerce")
    df["tva"]         = pd.to_numeric(df["tva"], errors="coerce").fillna(TVA_CI).map(taux_pct)

    def fix_row(row):
        ht, ttc, tva = row["montant_ht"], row["montant_ttc"], row["tva"]
        if is_date_as_amount(ht, ttc):
            row["montant_ht"] = round(ttc / (1 + tva / 100), 0) if tva > 0 else ttc
        return row

    df = df.apply(fix_row, axis=1)
    if not DRY_RUN:
        df.to_csv(csv_path, index=False)
    print(f"✅ CSV corrigé : {csv_path}{mode}")
