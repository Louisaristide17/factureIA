"""
Réinitialisation du mot de passe d'un compte, à lancer sur le poste.

Lancement : double-clic sur reinitialiser_admin.bat
       ou : python -m core.reset_admin   (depuis le dossier de FactureIA)

Affiche les comptes de la base, demande lequel réinitialiser, puis un
nouveau mot de passe. Le compte choisi devient administrateur et est
réactivé. Le mot de passe n'est jamais affiché.

Cet outil n'ouvre aucun accès supplémentaire : il faut déjà pouvoir écrire
dans le dossier des données de l'utilisateur Windows pour s'en servir.
"""
from __future__ import annotations

import getpass
import os
import sys


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault("FACTUREIA_ROOT", root)
    sys.path.insert(0, root)

    from core.database import DB_PATH, init_db, get_conn
    from core.passwords import hash_password, password_problem

    print("\n  Réinitialisation d'un mot de passe FactureIA")
    print("  -------------------------------------------\n")
    print(f"  Base de données : {DB_PATH}\n")
    init_db()

    with get_conn() as conn:
        users = conn.execute(
            "SELECT username, role, actif FROM utilisateurs ORDER BY id").fetchall()

    if not users:
        print("  Aucun compte dans la base : lancez FactureIA, il vous proposera")
        print("  de créer le compte administrateur.")
        return 0

    print("  Comptes existants :")
    for i, u in enumerate(users, 1):
        role = "administrateur" if u["role"] == "admin" else "utilisateur"
        etat = "" if u["actif"] else ", désactivé"
        print(f"    {i}. {u['username']}  ({role}{etat})")

    default = next((u["username"] for u in users if u["role"] == "admin"),
                   users[0]["username"])
    print()
    choix = input(f"  Numéro ou nom du compte [Entrée = {default}] : ").strip()
    if not choix:
        username = default
    elif choix.isdigit() and 1 <= int(choix) <= len(users):
        username = users[int(choix) - 1]["username"]
    else:
        username = choix
    if username not in [u["username"] for u in users]:
        print(f"\n  Le compte « {username} » n'existe pas. Rien n'a été modifié.")
        return 1

    print(f"\n  Nouveau mot de passe pour « {username} »")
    print("  (8 caractères minimum, lettres et chiffres ; rien ne s'affiche quand vous tapez)")
    for _ in range(3):
        pwd = getpass.getpass("  Mot de passe : ")
        problem = password_problem(pwd)
        if problem:
            print(f"  {problem}")
            continue
        if getpass.getpass("  Confirmation : ") != pwd:
            print("  Les deux saisies sont différentes.")
            continue
        break
    else:
        print("\n  Rien n'a été modifié.")
        return 1

    with get_conn() as conn:
        conn.execute(
            "UPDATE utilisateurs SET password_hash = ?, role = 'admin', actif = 1 "
            "WHERE username = ?", (hash_password(pwd), username))

    print(f"\n  C'est fait. Connectez-vous à FactureIA avec « {username} »")
    print("  et ce nouveau mot de passe. Ce compte est administrateur.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Annulé.")
        sys.exit(1)
