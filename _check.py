"""Affiche les factures en base (lecture seule)."""
import sys, os

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from core.database import get_conn


def n(v) -> float:
    """Les montants peuvent être NULL : sans ça, le formatage ,.0f plante."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


with get_conn() as conn:
    rows = conn.execute(
        "SELECT id, fournisseur_nom, date_facture, montant_ht, tva_taux, montant_tva, montant_ttc FROM factures"
    ).fetchall()
    print(f"{'ID':>4} | {'Fournisseur':20} | {'Date':12} | {'HT (FCFA)':>12} | {'Taux':>5} | {'TVA':>10} | {'TTC (FCFA)':>12}")
    print("-" * 90)
    for r in rows:
        d = dict(r)
        print(f"{d['id']:>4} | {str(d['fournisseur_nom'] or '–')[:20]:20} | {str(d['date_facture'] or '–'):12} | "
              f"{n(d['montant_ht']):>12,.0f} | {(n(d['tva_taux']) * 100 if 0 < n(d['tva_taux']) <= 1 else n(d['tva_taux'])):>4.0f}% | "
              f"{n(d['montant_tva']):>10,.0f} | {n(d['montant_ttc']):>12,.0f}")
    print(f"\n{len(rows)} facture(s).")
