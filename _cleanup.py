"""
Nettoyage final des données en base.

Usage : python _cleanup.py          (affiche ce qui sera supprimé et demande confirmation)
        python _cleanup.py --yes    (sans confirmation)
"""
import sys, os, sqlite3

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from core.database import get_conn


def n(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


with get_conn() as conn:
    # 1. Nettoie les noms de fournisseur coupés par un saut de ligne
    rows = conn.execute("SELECT id, fournisseur_nom FROM factures").fetchall()
    renamed = 0
    for r in rows:
        nom = r["fournisseur_nom"] or ""
        nom_clean = nom.split("\n")[0].strip()
        if nom_clean != nom:
            conn.execute("UPDATE factures SET fournisseur_nom=? WHERE id=?", (nom_clean, r["id"]))
            renamed += 1
    print(f"{renamed} nom(s) de fournisseur nettoyé(s).")

    # 2. Factures vides (HT et TTC à 0 ou NULL) : on les montre AVANT de supprimer
    cond = "COALESCE(montant_ttc, 0) = 0 AND COALESCE(montant_ht, 0) = 0"
    vides = conn.execute(f"SELECT id, fournisseur_nom, date_facture FROM factures WHERE {cond}").fetchall()
    if vides:
        print(f"\n{len(vides)} facture(s) sans montant :")
        for v in vides:
            print(f"  id={v['id']}  {v['fournisseur_nom'] or '–'}  {v['date_facture'] or '–'}")
        ok = "--yes" in sys.argv or input("Les supprimer ? (oui/non) ").strip().lower() in ("oui", "o", "yes", "y")
        if ok:
            try:
                deleted = conn.execute(f"DELETE FROM factures WHERE {cond}").rowcount
                print(f"Supprimé {deleted} facture(s) vide(s).")
            except sqlite3.IntegrityError as e:
                print(f"Suppression refusée par la base (articles/anomalies liés) : {e}")
        else:
            print("Aucune facture supprimée.")
    else:
        print("Aucune facture vide.")

    # 3. Résultat final
    rows = conn.execute(
        "SELECT id, fournisseur_nom, date_facture, montant_ht, montant_tva, montant_ttc FROM factures"
    ).fetchall()
    print(f"\n{'ID':>4} | {'Fournisseur':22} | {'Date':12} | {'HT':>12} | {'TVA':>10} | {'TTC':>12}")
    print("-" * 82)
    for r in rows:
        d = dict(r)
        print(f"{d['id']:>4} | {str(d['fournisseur_nom'] or '–')[:22]:22} | "
              f"{str(d['date_facture'] or '–'):12} | "
              f"{n(d['montant_ht']):>12,.0f} | {n(d['montant_tva']):>10,.0f} | {n(d['montant_ttc']):>12,.0f}")
