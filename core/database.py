"""
Base de données SQLite – FactureIA Desktop
Gère toutes les tables : utilisateurs, fournisseurs, factures,
anomalies, articles, rapports, sessions, historique chat.
Migration automatique depuis CSV/JSON existants au premier lancement.
"""
import os
import sqlite3
import json
from datetime import datetime
from contextlib import contextmanager

from .paths import data_dir, root_dir

# ── Chemin DB ─────────────────────────────────────────────────────────
# %LOCALAPPDATA%\FactureIA\data sous Windows (voir core/paths.py). L'ancien
# calcul depuis __file__ pointait, dans l'exe, vers le dossier temporaire
# d'extraction de PyInstaller : la base était perdue à chaque fermeture.
DB_PATH = os.path.join(data_dir(), "factureia.db")
_LEGACY_DATA = os.path.join(root_dir(), "data")


# ══════════════════════════════════════════════════════════════════════
#  DDL – Schéma complet
# ══════════════════════════════════════════════════════════════════════
SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ── 1. Utilisateurs ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS utilisateurs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    email         TEXT    NOT NULL DEFAULT '',
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'user',   -- 'admin' | 'user'
    actif         INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    last_login    TEXT
);

-- ── 2. Sessions de connexion ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
    token      TEXT    NOT NULL UNIQUE,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT,
    ip_address TEXT
);

-- ── 3. Dossiers de classement ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS dossiers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nom         TEXT    NOT NULL UNIQUE,
    description TEXT,
    couleur     TEXT    DEFAULT '#4f8ef7',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    user_id     INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL
);

-- ── 4. Fournisseurs ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS fournisseurs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    nom        TEXT    NOT NULL UNIQUE,
    ncc        TEXT,                        -- Numéro Compte Contribuable
    rccm       TEXT,                        -- Registre Commerce
    telephone  TEXT,
    email      TEXT,
    adresse    TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ── 4. Factures ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS factures (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    filepath        TEXT    NOT NULL,
    numero_facture  TEXT,
    designation     TEXT,                          -- désignation / objet de la facture
    fournisseur_id  INTEGER REFERENCES fournisseurs(id) ON DELETE SET NULL,
    fournisseur_nom TEXT    NOT NULL DEFAULT '',   -- dénormalisation pour perf
    dossier_id      INTEGER REFERENCES dossiers(id) ON DELETE SET NULL,
    date_facture    TEXT,                          -- format DD/MM/YYYY
    date_import     TEXT    NOT NULL DEFAULT (datetime('now')),
    montant_ht      REAL    DEFAULT 0.0,
    tva_taux        REAL    DEFAULT 18.0,          -- taux TVA Côte d'Ivoire
    montant_tva     REAL    DEFAULT 0.0,
    montant_ttc     REAL    DEFAULT 0.0,
    devise          TEXT    NOT NULL DEFAULT 'FCFA',
    statut          TEXT    NOT NULL DEFAULT 'importée',
    -- 'importée' | 'extraite' | 'validée' | 'rejetée'
    texte_brut      TEXT,
    user_id         INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL,
    hash_fichier    TEXT                           -- SHA-256 du fichier source
);

CREATE INDEX IF NOT EXISTS idx_factures_fournisseur ON factures(fournisseur_nom);
CREATE INDEX IF NOT EXISTS idx_factures_date        ON factures(date_facture);
CREATE INDEX IF NOT EXISTS idx_factures_user        ON factures(user_id);

-- ── 5. Anomalies ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS anomalies (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    facture_id  INTEGER NOT NULL REFERENCES factures(id) ON DELETE CASCADE,
    type        TEXT    NOT NULL,
    -- 'DOUBLON' | 'TVA_INCOHERENTE' | 'MONTANT_ABERRANT'
    description TEXT,
    severite    TEXT    NOT NULL DEFAULT 'warning',  -- 'info'|'warning'|'error'
    resolue     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_anomalies_facture ON anomalies(facture_id);
CREATE INDEX IF NOT EXISTS idx_anomalies_type    ON anomalies(type);

-- ── 6. Articles / Lignes de facture ───────────────────────────────────
CREATE TABLE IF NOT EXISTS articles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    facture_id  INTEGER NOT NULL REFERENCES factures(id) ON DELETE CASCADE,
    description TEXT,
    quantite    REAL    DEFAULT 1.0,
    prix_unit   REAL    DEFAULT 0.0,
    montant_ht  REAL    DEFAULT 0.0,
    tva_taux    REAL    DEFAULT 18.0,
    montant_ttc REAL    DEFAULT 0.0
);

-- ── 7. Rapports générés ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS rapports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL,
    annee       INTEGER NOT NULL,
    mois        INTEGER NOT NULL,
    total_ht    REAL    DEFAULT 0.0,
    total_tva   REAL    DEFAULT 0.0,
    total_ttc   REAL    DEFAULT 0.0,
    nb_factures INTEGER DEFAULT 0,
    nb_anomalies INTEGER DEFAULT 0,
    pdf_path    TEXT,
    pie_path    TEXT,
    bar_path    TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(annee, mois, user_id)
);

-- ── 8. Historique des conversations IA ───────────────────────────────
CREATE TABLE IF NOT EXISTS chat_historique (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES utilisateurs(id) ON DELETE CASCADE,
    role       TEXT    NOT NULL,   -- 'user' | 'assistant'
    message    TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_chat_user ON chat_historique(user_id);

-- ── 9. Paramètres application ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS parametres (
    cle        TEXT PRIMARY KEY,
    valeur     TEXT,
    description TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Valeurs par défaut
INSERT OR IGNORE INTO parametres(cle, valeur, description) VALUES
    ('devise',        'FCFA',           'Devise utilisée'),
    ('tva_defaut',    '18.0',           'Taux TVA par défaut (%)'),
    ('smtp_host',     'smtp.gmail.com', 'Serveur SMTP'),
    ('smtp_port',     '587',            'Port SMTP'),
    ('version_db',    '1.0.0',          'Version du schéma');
"""


# ══════════════════════════════════════════════════════════════════════
#  Gestionnaire de connexion
# ══════════════════════════════════════════════════════════════════════
@contextmanager
def get_conn():
    """Context manager : connexion SQLite thread-safe."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════
#  Initialisation & migration
# ══════════════════════════════════════════════════════════════════════
def init_db():
    """Crée le schéma et migre les données CSV/JSON existantes (une seule fois)."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)

    # Migration ALTER TABLE pour les DB existantes (colonnes ajoutées après création)
    _migrate_alter_columns()

    _migrate_users()

    # Migration CSV : uniquement si pas encore faite
    with get_conn() as conn:
        flag = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = 'csv_migrated'"
        ).fetchone()
    if not flag:
        _migrate_invoices()
        with get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO parametres(cle, valeur, description) VALUES (?,?,?)",
                ("csv_migrated", "1", "Migration CSV initiale effectuée")
            )

    print(f"[DB] Base initialisée : {DB_PATH}")


def _migrate_alter_columns():
    """Ajoute les colonnes manquantes sur une DB existante (idempotent)."""
    alterations = [
        ("factures",     "designation",     "TEXT"),
        ("factures",     "numero_facture",  "TEXT"),
        ("factures",     "dossier_id",      "INTEGER"),
        ("fournisseurs", "ncc",             "TEXT"),
        ("fournisseurs", "telephone",       "TEXT"),
        ("fournisseurs", "email",           "TEXT"),
        ("fournisseurs", "adresse",         "TEXT"),
    ]
    with get_conn() as conn:
        for table, col, col_type in alterations:
            existing = [
                row[1] for row in
                conn.execute(f"PRAGMA table_info({table})").fetchall()
            ]
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
                print(f"[DB] Migration : {table}.{col} ajouté.")


def _migrate_users():
    """Importe un ancien users.json → table utilisateurs.

    Aucun compte n'est plus créé par défaut (l'ancien admin/admin123 était
    connu de tous) : au premier lancement, l'écran de connexion demande de
    créer le compte administrateur.
    """
    json_path = next((p for p in (os.path.join(data_dir(), "users.json"),
                                  os.path.join(_LEGACY_DATA, "users.json"))
                      if os.path.exists(p)), None)
    if not json_path:
        return

    with open(json_path, encoding="utf-8") as f:
        users = json.load(f)

    with get_conn() as conn:
        for username, info in users.items():
            stored = info.get("password") or ""
            if not stored:
                continue          # pas de mot de passe : compte ignoré
            conn.execute("""
                INSERT OR IGNORE INTO utilisateurs(username, email, password_hash, role)
                VALUES (?, ?, ?, ?)
            """, (
                username,
                info.get("email", ""),
                stored,
                "admin" if username == "admin" else "user"
            ))
    print(f"[DB] {len(users)} utilisateur(s) migrés.")


def _migrate_invoices():
    """Importe invoices_db.csv → tables factures + anomalies + fournisseurs."""
    csv_paths = [
        os.path.join(data_dir(), "invoices_db.csv"),
        os.path.join(_LEGACY_DATA, "invoices_db.csv"),
    ]
    csv_path = next((p for p in csv_paths if os.path.exists(p)), None)
    if not csv_path:
        return

    import pandas as pd
    df = pd.read_csv(csv_path)
    if df.empty:
        return

    with get_conn() as conn:
        imported = 0
        for _, row in df.iterrows():
            # Fournisseur
            nom = str(row.get("fournisseur", "Inconnu")).strip()
            conn.execute(
                "INSERT OR IGNORE INTO fournisseurs(nom) VALUES (?)", (nom,)
            )
            fid = conn.execute(
                "SELECT id FROM fournisseurs WHERE nom = ?", (nom,)
            ).fetchone()["id"]

            # Facture
            montant_ht  = float(row.get("montant_ht",  0) or 0)
            tva_taux    = float(row.get("tva",         18) or 18)
            montant_ttc = float(row.get("montant_ttc", 0) or 0)
            montant_tva = round(montant_ttc - montant_ht, 2)

            cur = conn.execute("""
                INSERT OR IGNORE INTO factures
                    (filepath, fournisseur_id, fournisseur_nom, date_facture,
                     montant_ht, tva_taux, montant_tva, montant_ttc,
                     texte_brut, statut)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (
                str(row.get("filepath", "")),
                fid, nom,
                str(row.get("date", "")),
                montant_ht, tva_taux, montant_tva, montant_ttc,
                str(row.get("texte_brut", ""))[:1000],
                "extraite"
            ))
            facture_id = cur.lastrowid
            if not facture_id:
                continue

            # Anomalies
            anom_raw = str(row.get("anomalies", "[]"))
            for anom_type in ["DOUBLON", "TVA_INCOHERENTE", "MONTANT_ABERRANT"]:
                if anom_type in anom_raw:
                    conn.execute("""
                        INSERT INTO anomalies(facture_id, type, severite)
                        VALUES (?, ?, ?)
                    """, (facture_id, anom_type,
                          "error" if anom_type == "DOUBLON" else "warning"))
            imported += 1

    print(f"[DB] {imported} facture(s) migrée(s) depuis CSV.")
