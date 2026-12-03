"""
Script de remise à zéro avant compilation PyInstaller.
- Vide toutes les tables de données (factures, dossiers, fournisseurs, anomalies, rapports, chat)
- Supprime tous les comptes : au prochain lancement, FactureIA demande de
  créer le compte administrateur (plus de compte par défaut)
- Supprime les fichiers générés (PNG, PDF de rapport, CSV)
- Conserve le schéma DB intact

Usage : python _reset_for_build.py          (demande confirmation)
        python _reset_for_build.py --yes    (sans confirmation)
"""
import os
import sys
import shutil
import sqlite3

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ.setdefault("FACTUREIA_ROOT", ROOT)
from core.paths import data_dir   # noqa: E402

DATA = data_dir()          # %LOCALAPPDATA%\FactureIA\data sous Windows
DB   = os.path.join(DATA, "factureia.db")

load_dotenv(os.path.join(ROOT, ".env"))


def _table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def reset_db():
    if not os.path.exists(DB):
        print("[RESET] Aucune DB trouvée, rien à faire.")
        return

    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        # Ordre enfants → parents (clés étrangères)
        tables = [
            "chat_historique",
            "anomalies",
            "articles",
            "factures",
            "rapports",
            "dossiers",
            "fournisseurs",
            "sessions",
            "utilisateurs",
        ]
        for t in tables:
            if _table_exists(conn, t):
                conn.execute(f"DELETE FROM {t}")
                print(f"  [DB] Table '{t}' vidée.")
            else:
                print(f"  [DB] Table '{t}' absente, ignorée.")

        # sqlite_sequence n'existe que si une table utilise AUTOINCREMENT
        if _table_exists(conn, "sqlite_sequence"):
            conn.execute("DELETE FROM sqlite_sequence")

        print("  [DB] Aucun compte : le compte administrateur sera créé au prochain lancement.")

        if _table_exists(conn, "parametres"):
            conn.execute("UPDATE parametres SET valeur = '' WHERE cle = 'dash_dossier_id'")
            conn.execute("DELETE FROM parametres WHERE cle = 'csv_migrated'")

        conn.commit()
        print("[RESET] Base de données remise à zéro.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def reset_data_files():
    """Supprime les fichiers générés dans data/ (PNG, PDF rapports, CSV, .remember)."""
    if not os.path.isdir(DATA):
        print("[RESET] Dossier data/ absent, rien à supprimer.")
        return

    extensions_to_delete = {".png", ".pdf", ".csv"}
    files_to_delete      = {".remember", "users.json"}
    deleted = 0

    for fname in os.listdir(DATA):
        fpath = os.path.join(DATA, fname)
        if not os.path.isfile(fpath):
            continue
        ext = os.path.splitext(fname)[1].lower()
        if ext in extensions_to_delete or fname in files_to_delete:
            os.remove(fpath)
            print(f"  [DATA] Supprimé : {fname}")
            deleted += 1

    fourn_dir = os.path.join(DATA, "fournisseurs")
    if os.path.exists(fourn_dir):
        shutil.rmtree(fourn_dir)
        os.makedirs(fourn_dir, exist_ok=True)
        print("  [DATA] Dossier fournisseurs vidé.")

    print(f"[RESET] {deleted} fichier(s) supprimé(s) dans data/.")


if __name__ == "__main__":
    print("=" * 50)
    print("  RESET AVANT COMPILATION — FactureIA Desktop")
    print("=" * 50)
    if "--yes" not in sys.argv:
        rep = input("Toutes les factures et données de data/ seront EFFACÉES. Continuer ? (oui/non) ")
        if rep.strip().lower() not in ("oui", "o", "yes", "y"):
            sys.exit("Abandon, rien n'a été modifié.")
    reset_db()
    reset_data_files()
    print("=" * 50)
    print("  Prêt pour la compilation PyInstaller.")
    print("=" * 50)
