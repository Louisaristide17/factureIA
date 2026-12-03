"""
db_manager.py – Couche d'accès aux données SQLite.
Remplace les accès CSV (anomaly_detector) et JSON (auth_manager).
Toutes les fonctions retournent des dict ou des listes de dict.
"""
import threading
import time
from datetime import datetime
from .database import get_conn
from .passwords import (
    DEFAULT_PASSWORDS, hash_password, needs_rehash, password_problem,
    verify_password,
)


# ══════════════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════════════
def _row_to_dict(row) -> dict:
    return dict(row) if row else {}


# ══════════════════════════════════════════════════════════════════════
#  UTILISATEURS
# ══════════════════════════════════════════════════════════════════════
# Échecs de connexion récents par identifiant (en mémoire, par session)
_failures: dict[str, list[float]] = {}
_failures_lock = threading.Lock()
_MAX_FAILURES = 5          # au-delà, chaque essai attend
_WINDOW = 300              # secondes

# Comptes connectés avec un mot de passe par défaut : changement obligatoire
_must_change: set[str] = set()


def _throttle(username: str) -> None:
    now = time.time()
    with _failures_lock:
        recent = [t for t in _failures.get(username, []) if now - t < _WINDOW]
        _failures[username] = recent
        extra = len(recent) - _MAX_FAILURES + 1
    if extra > 0:
        time.sleep(min(2 * extra, 30))


def _record_failure(username: str) -> None:
    with _failures_lock:
        _failures.setdefault(username, []).append(time.time())


def authenticate(username: str, password: str) -> bool:
    _throttle(username)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT password_hash, actif FROM utilisateurs WHERE username = ?",
            (username,)
        ).fetchone()
        ok = bool(row and row["actif"]
                  and verify_password(password, row["password_hash"]))
        if not ok:
            _record_failure(username)
            return False
        # Ancien hash SHA-256 : remplacé par scrypt sans rien demander
        if needs_rehash(row["password_hash"]):
            conn.execute(
                "UPDATE utilisateurs SET password_hash = ? WHERE username = ?",
                (hash_password(password), username))
        conn.execute(
            "UPDATE utilisateurs SET last_login = ? WHERE username = ?",
            (datetime.now().isoformat(), username)
        )
    with _failures_lock:
        _failures.pop(username, None)
    if password.lower() in DEFAULT_PASSWORDS or len(password) < 6:
        _must_change.add(username)
    else:
        _must_change.discard(username)
    return True


def must_change_password(username: str) -> bool:
    return username in _must_change


def count_users() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]


def is_admin(username: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT role, actif FROM utilisateurs WHERE username = ?", (username,)
        ).fetchone()
    return bool(row and row["actif"] and row["role"] == "admin")


def register(username: str, email: str, password: str,
             created_by: str | None = None) -> tuple[bool, str]:
    """Crée un compte.

    - Base vide : le premier compte créé devient administrateur.
    - Ensuite : seul un administrateur connecté (created_by) peut créer un
      compte, depuis l'application. L'inscription libre depuis l'écran de
      connexion n'est plus possible.
    """
    username = (username or "").strip()
    if not username:
        return False, "Le nom d'utilisateur est obligatoire."
    problem = password_problem(password)
    if problem:
        return False, problem
    with get_conn() as conn:
        nb = conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]
        if nb > 0:
            creator = conn.execute(
                "SELECT role, actif FROM utilisateurs WHERE username = ?",
                (created_by or "",)
            ).fetchone()
            if not creator or not creator["actif"] or creator["role"] != "admin":
                return False, "Seul un administrateur peut créer un compte."
        exists = conn.execute(
            "SELECT id FROM utilisateurs WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            return False, f"Le nom d'utilisateur « {username} » est déjà pris."
        role = "admin" if nb == 0 else "user"
        conn.execute(
            "INSERT INTO utilisateurs(username, email, password_hash, role) VALUES (?,?,?,?)",
            (username, email, hash_password(password), role)
        )
    return True, ""


def change_password(username: str, old: str, new: str) -> tuple[bool, str]:
    problem = password_problem(new)
    if problem:
        return False, problem
    if old == new:
        return False, "Le nouveau mot de passe doit être différent de l'ancien."
    with get_conn() as conn:
        row = conn.execute(
            "SELECT password_hash FROM utilisateurs WHERE username = ?", (username,)
        ).fetchone()
        if not row or not verify_password(old, row["password_hash"]):
            return False, "Le mot de passe actuel est incorrect."
        conn.execute(
            "UPDATE utilisateurs SET password_hash = ? WHERE username = ?",
            (hash_password(new), username))
    _must_change.discard(username)
    return True, ""


def set_user_active(username: str, actif: bool, by: str) -> tuple[bool, str]:
    if not is_admin(by):
        return False, "Seul un administrateur peut modifier un compte."
    if username == by:
        return False, "Vous ne pouvez pas désactiver votre propre compte."
    with get_conn() as conn:
        conn.execute("UPDATE utilisateurs SET actif = ? WHERE username = ?",
                     (1 if actif else 0, username))
    return True, ""


def get_user(username: str) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, username, email, role, created_at, last_login "
            "FROM utilisateurs WHERE username = ?", (username,)
        ).fetchone()
    return _row_to_dict(row)


def list_users() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, email, role, actif, created_at FROM utilisateurs"
        ).fetchall()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
#  DOSSIERS
# ══════════════════════════════════════════════════════════════════════
def list_dossiers() -> list[dict]:
    """Retourne tous les dossiers avec le nombre de factures associées."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT d.id, d.nom, d.description, d.couleur, d.created_at,
                   COUNT(f.id) as nb_factures
            FROM dossiers d
            LEFT JOIN factures f ON f.dossier_id = d.id
            GROUP BY d.id
            ORDER BY d.nom
        """).fetchall()
    return [dict(r) for r in rows]


def create_dossier(nom: str, description: str = "", couleur: str = "#4f8ef7",
                   user_id: int = None) -> int:
    """Crée un nouveau dossier. Retourne son id."""
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO dossiers(nom, description, couleur, user_id) VALUES (?,?,?,?)",
            (nom.strip(), description.strip(), couleur, user_id)
        )
        return cur.lastrowid


def delete_dossier(dossier_id: int):
    """Supprime un dossier, ses factures (+ anomalies/articles via CASCADE),
    et les fournisseurs qui n'ont plus aucune facture après suppression."""
    with get_conn() as conn:
        # Supprime les factures du dossier (anomalies/articles supprimés par CASCADE)
        conn.execute("DELETE FROM factures WHERE dossier_id = ?", (dossier_id,))
        conn.execute("DELETE FROM dossiers WHERE id = ?", (dossier_id,))
        # Supprime les fournisseurs orphelins (plus aucune facture)
        conn.execute("""
            DELETE FROM fournisseurs
            WHERE id NOT IN (SELECT DISTINCT fournisseur_id FROM factures
                             WHERE fournisseur_id IS NOT NULL)
        """)


def assign_dossier(facture_id: int, dossier_id: int | None):
    """Associe une facture à un dossier (ou None pour retirer)."""
    with get_conn() as conn:
        conn.execute("UPDATE factures SET dossier_id = ? WHERE id = ?",
                     (dossier_id, facture_id))


def get_factures_by_dossier(dossier_id: int | None) -> list[dict]:
    """Retourne les factures d'un dossier (None = sans dossier)."""
    with get_conn() as conn:
        if dossier_id is None:
            rows = conn.execute("""
                SELECT f.id, f.filepath, f.numero_facture, f.designation,
                       f.fournisseur_nom, f.date_facture,
                       f.montant_ht, f.tva_taux, f.montant_tva, f.montant_ttc,
                       f.devise, f.statut, f.date_import,
                       GROUP_CONCAT(a.type, ', ') as anomalies
                FROM factures f
                LEFT JOIN anomalies a ON a.facture_id = f.id
                WHERE f.dossier_id IS NULL
                GROUP BY f.id ORDER BY f.date_import DESC
            """).fetchall()
        else:
            rows = conn.execute("""
                SELECT f.id, f.filepath, f.numero_facture, f.designation,
                       f.fournisseur_nom, f.date_facture,
                       f.montant_ht, f.tva_taux, f.montant_tva, f.montant_ttc,
                       f.devise, f.statut, f.date_import,
                       GROUP_CONCAT(a.type, ', ') as anomalies
                FROM factures f
                LEFT JOIN anomalies a ON a.facture_id = f.id
                WHERE f.dossier_id = ?
                GROUP BY f.id ORDER BY f.date_import DESC
            """, (dossier_id,)).fetchall()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
#  FOURNISSEURS
# ══════════════════════════════════════════════════════════════════════
def get_or_create_fournisseur(nom: str) -> int:
    """Retourne l'id du fournisseur, le crée si inexistant."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM fournisseurs WHERE nom = ?", (nom,)
        ).fetchone()
        if row:
            return row["id"]
        cur = conn.execute(
            "INSERT INTO fournisseurs(nom) VALUES (?)", (nom,)
        )
        return cur.lastrowid


def upsert_fournisseur(nom: str, ncc: str = None, telephone: str = None,
                       email: str = None, adresse: str = None) -> int:
    """Crée ou met à jour un fournisseur avec ses coordonnées. Retourne l'id."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM fournisseurs WHERE nom = ?", (nom,)
        ).fetchone()
        if row:
            fid = row["id"]
            # Met à jour uniquement les champs non-nuls reçus
            updates, params = [], []
            if ncc:       updates.append("ncc = ?");       params.append(ncc)
            if telephone: updates.append("telephone = ?"); params.append(telephone)
            if email:     updates.append("email = ?");     params.append(email)
            if adresse:   updates.append("adresse = ?");   params.append(adresse)
            if updates:
                params.append(fid)
                conn.execute(
                    f"UPDATE fournisseurs SET {', '.join(updates)} WHERE id = ?",
                    params
                )
            return fid
        cur = conn.execute(
            "INSERT INTO fournisseurs(nom, ncc, telephone, email, adresse) VALUES (?,?,?,?,?)",
            (nom, ncc, telephone, email, adresse)
        )
        return cur.lastrowid


def list_fournisseurs() -> list[dict]:
    """Retourne les fournisseurs avec le total TTC ventilé par devise."""
    with get_conn() as conn:
        # Infos de base
        fourn_rows = conn.execute(
            "SELECT f.id, f.nom, f.ncc, f.telephone, f.email "
            "FROM fournisseurs f ORDER BY f.nom"
        ).fetchall()

        # Totaux par fournisseur ET par devise
        totaux = conn.execute("""
            SELECT fournisseur_id,
                   devise,
                   COUNT(*) as nb,
                   COALESCE(SUM(montant_ttc), 0) as total
            FROM factures
            GROUP BY fournisseur_id, devise
        """).fetchall()

    # Regroupe les totaux par fournisseur_id
    from collections import defaultdict
    totaux_map = defaultdict(list)   # {fournisseur_id: [{"devise": ..., "total": ..., "nb": ...}]}
    for t in totaux:
        totaux_map[t["fournisseur_id"]].append({
            "devise": t["devise"] or "XOF",
            "total":  float(t["total"] or 0),
            "nb":     int(t["nb"] or 0),
        })

    result = []
    for f in fourn_rows:
        fid = f["id"]
        devises = totaux_map.get(fid, [])
        nb_total = sum(d["nb"] for d in devises)
        result.append({
            "id":          fid,
            "nom":         f["nom"],
            "ncc":         f["ncc"],
            "telephone":   f["telephone"],
            "email":       f["email"],
            "nb_factures": nb_total,
            "totaux_devise": devises,   # liste [{devise, total, nb}]
            # Garde total_ttc global pour compatibilité (tri)
            "total_ttc":   sum(d["total"] for d in devises),
        })

    # Trie par total décroissant
    result.sort(key=lambda x: x["total_ttc"], reverse=True)
    return result


def get_factures_by_fournisseur(fournisseur_id: int) -> list[dict]:
    """Retourne toutes les factures d'un fournisseur donné."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT f.id, f.numero_facture, f.designation, f.date_facture,
                   f.montant_ht, f.tva_taux, f.montant_tva, f.montant_ttc,
                   f.devise, f.statut, f.date_import, f.filepath,
                   GROUP_CONCAT(a.type, ', ') as anomalies
            FROM factures f
            LEFT JOIN anomalies a ON a.facture_id = f.id
            WHERE f.fournisseur_id = ?
            GROUP BY f.id
            ORDER BY f.date_import DESC
        """, (fournisseur_id,)).fetchall()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
#  FACTURES
# ══════════════════════════════════════════════════════════════════════
def save_facture(data: dict, user_id: int = None, dossier_id: int = None) -> int:
    """Insère une facture extraite et ses anomalies. Retourne l'id inséré."""
    nom = str(data.get("fournisseur") or data.get("fournisseur_nom") or "Inconnu").strip()

    # Upsert fournisseur avec coordonnées extraites
    fid = upsert_fournisseur(
        nom       = nom,
        ncc       = data.get("siret") or None,          # siret contient NCC/RCCM
        telephone = data.get("telephone") or None,
        email     = data.get("email_fournisseur") or None,
        adresse   = data.get("adresse") or None,
    )

    montant_ht  = float(data.get("montantHT")  or data.get("montant_ht")  or 0)
    montant_ttc = float(data.get("montantTTC") or data.get("montant_ttc") or 0)
    tva_montant = float(data.get("tva_montant") or 0)
    taux_tva    = float(data.get("tauxTVA")    or data.get("tva") or 0)
    # Normalise taux : 0.18 → 18 pour stockage
    if taux_tva <= 1 and taux_tva > 0:
        taux_tva = taux_tva * 100

    # Recalcule TVA si absente
    if tva_montant == 0 and montant_ttc > montant_ht > 0:
        tva_montant = round(montant_ttc - montant_ht, 2)

    # Numéro de facture
    numero = data.get("numeroFacture") or data.get("numero_facture") or None
    if numero and str(numero).strip().lower() in ("non disponible", "none", ""):
        numero = None

    # Désignation
    designation = data.get("designation") or data.get("categorie") or None
    if designation and str(designation).strip().lower() in ("non disponible", "none", ""):
        designation = None

    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO factures
                (filepath, fournisseur_id, fournisseur_nom, date_facture,
                 numero_facture, designation, dossier_id,
                 montant_ht, tva_taux, montant_tva, montant_ttc,
                 devise, texte_brut, statut, user_id, hash_fichier)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            str(data.get("filepath", "")),
            fid, nom,
            str(data.get("date", "")),
            numero,
            designation,
            dossier_id,
            montant_ht, taux_tva, tva_montant, montant_ttc,
            str(data.get("devise") or "XOF"),
            str(data.get("texte_brut", ""))[:2000],
            "extraite",
            user_id,
            data.get("hash_fichier")
        ))
        facture_id = cur.lastrowid

        # Anomalies
        anomalies = data.get("anomalies", [])
        if isinstance(anomalies, str):
            import ast
            try:
                anomalies = ast.literal_eval(anomalies)
            except Exception:
                anomalies = []
        for anom in anomalies:
            conn.execute("""
                INSERT INTO anomalies(facture_id, type, severite)
                VALUES (?,?,?)
            """, (facture_id, str(anom),
                  "error" if anom == "DOUBLON" else "warning"))

    return facture_id


def get_all_factures() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT f.id, f.filepath, f.numero_facture, f.designation,
                   f.fournisseur_nom, f.date_facture,
                   f.montant_ht, f.tva_taux, f.montant_tva, f.montant_ttc,
                   f.devise, f.statut, f.date_import,
                   f.dossier_id,
                   d.nom as dossier_nom,
                   GROUP_CONCAT(a.type, ', ') as anomalies
            FROM factures f
            LEFT JOIN anomalies a ON a.facture_id = f.id
            LEFT JOIN dossiers d ON d.id = f.dossier_id
            GROUP BY f.id
            ORDER BY f.date_import DESC
        """).fetchall()
    return [dict(r) for r in rows]


def get_factures_periode(year: int, month: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT f.id, f.fournisseur_nom, f.date_facture,
                   f.montant_ht, f.montant_tva, f.montant_ttc, f.tva_taux,
                   f.devise,
                   GROUP_CONCAT(a.type, ', ') as anomalies
            FROM factures f
            LEFT JOIN anomalies a ON a.facture_id = f.id
            WHERE (
                -- Format ISO YYYY-MM-DD
                (f.date_facture LIKE '____-__-__'
                 AND strftime('%Y', f.date_facture) = ?
                 AND strftime('%m', f.date_facture) = ?)
                OR
                -- Format DD/MM/YYYY
                (f.date_facture LIKE '__/__/____'
                 AND substr(f.date_facture,7,4) = ?
                 AND substr(f.date_facture,4,2) = ?)
                OR
                -- Format DD-MM-YYYY
                (f.date_facture LIKE '__-__-____'
                 AND substr(f.date_facture,7,4) = ?
                 AND substr(f.date_facture,4,2) = ?)
            )
            GROUP BY f.id
            ORDER BY f.date_facture
        """, (str(year), f"{month:02d}",
              str(year), f"{month:02d}",
              str(year), f"{month:02d}")).fetchall()
    return [dict(r) for r in rows]


def check_duplicate(fournisseur: str, montant_ttc: float) -> bool:
    with get_conn() as conn:
        row = conn.execute("""
            SELECT id FROM factures
            WHERE fournisseur_nom = ?
              AND ABS(montant_ttc - ?) < 0.01
            LIMIT 1
        """, (fournisseur, montant_ttc)).fetchone()
    return row is not None


def get_stats_dashboard() -> dict:
    """Retourne les KPI pour le tableau de bord."""
    with get_conn() as conn:
        stats = conn.execute("""
            SELECT
                COUNT(*)                        AS nb_factures,
                COALESCE(SUM(montant_ttc), 0)   AS total_ttc,
                COALESCE(SUM(montant_ht),  0)   AS total_ht,
                COALESCE(SUM(montant_tva), 0)   AS total_tva
            FROM factures
        """).fetchone()
        nb_anom = conn.execute(
            "SELECT COUNT(*) AS n FROM anomalies WHERE resolue = 0"
        ).fetchone()["n"]
    return {
        "nb_factures": stats["nb_factures"],
        "total_ttc":   stats["total_ttc"],
        "total_ht":    stats["total_ht"],
        "total_tva":   stats["total_tva"],
        "nb_anomalies": nb_anom,
    }


def get_depenses_par_fournisseur() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT fournisseur_nom, SUM(montant_ttc) AS total
            FROM factures
            GROUP BY fournisseur_nom
            ORDER BY total DESC
        """).fetchall()
    return [dict(r) for r in rows]


def get_evolution_mensuelle() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT
                substr(date_facture,7,4)||'-'||substr(date_facture,4,2) AS mois,
                SUM(montant_ttc) AS total
            FROM factures
            WHERE date_facture IS NOT NULL AND date_facture != ''
            GROUP BY mois
            ORDER BY mois
        """).fetchall()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════
#  ANOMALIES
# ══════════════════════════════════════════════════════════════════════
def get_anomalies(resolues: bool = False) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT a.id, a.type, a.severite, a.resolue, a.created_at,
                   f.fournisseur_nom, f.date_facture, f.montant_ttc
            FROM anomalies a
            JOIN factures f ON f.id = a.facture_id
            WHERE a.resolue = ?
            ORDER BY a.created_at DESC
        """, (1 if resolues else 0,)).fetchall()
    return [dict(r) for r in rows]


def resoudre_anomalie(anomalie_id: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE anomalies SET resolue = 1 WHERE id = ?", (anomalie_id,)
        )


# ══════════════════════════════════════════════════════════════════════
#  RAPPORTS
# ══════════════════════════════════════════════════════════════════════
def save_rapport(year: int, month: int, data: dict, user_id: int = None) -> int:
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO rapports
                (user_id, annee, mois, total_ht, total_tva, total_ttc,
                 nb_factures, nb_anomalies, pdf_path, pie_path, bar_path)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (
            user_id, year, month,
            data.get("total_ht", 0),
            data.get("total_tva", 0),
            data.get("total_ttc", 0),
            data.get("nb_factures", 0),
            data.get("nb_anomalies", 0),
            data.get("pdf_path"),
            data.get("pie_path"),
            data.get("bar_path"),
        ))
        row = conn.execute(
            "SELECT last_insert_rowid() AS id"
        ).fetchone()
        return row["id"]


def get_last_rapport() -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM rapports ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return _row_to_dict(row)


# ══════════════════════════════════════════════════════════════════════
#  CHAT HISTORIQUE
# ══════════════════════════════════════════════════════════════════════
def save_message(user_id: int, role: str, message: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_historique(user_id, role, message) VALUES (?,?,?)",
            (user_id, role, message)
        )


def get_historique(user_id: int, limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT role, message, created_at
            FROM chat_historique
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (user_id, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


# ══════════════════════════════════════════════════════════════════════
#  PARAMÈTRES
# ══════════════════════════════════════════════════════════════════════
def get_param(cle: str, defaut: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT valeur FROM parametres WHERE cle = ?", (cle,)
        ).fetchone()
    return row["valeur"] if row else defaut


def set_param(cle: str, valeur: str):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO parametres(cle, valeur, updated_at)
            VALUES (?,?, datetime('now'))
            ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur,
                                           updated_at=excluded.updated_at
        """, (cle, valeur))
