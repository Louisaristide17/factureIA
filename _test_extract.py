"""
Test rapide de l'extracteur sur un fichier.

Usage : python _test_extract.py chemin/vers/facture.pdf
"""
import sys, os

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)   # '.' ne marchait que si on lançait depuis ce dossier

from core.extractor import InvoiceExtractor

if len(sys.argv) < 2:
    sys.exit("Usage : python _test_extract.py <fichier.pdf|.jpg|.png>")

path = sys.argv[1]
if not os.path.isfile(path):
    sys.exit(f"Fichier introuvable : {path}")

ext = InvoiceExtractor()

text = ext.extract_text(path) or ""
print("=== TEXTE BRUT ===")
print(text[:2000])

print("\n=== EST UNE FACTURE ? ===")
try:
    print(ext.is_invoice(path))
except AttributeError:
    print("(is_invoice non disponible)")

print("\n=== EXTRACTION ===")
result = ext.extract_fields(path)
for k, v in result.items():
    if k not in ("texte_brut", "articles"):
        print(f"{k:20s}: {v}")
