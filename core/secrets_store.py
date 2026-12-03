"""
Stockage protégé des secrets (mot de passe d'envoi des e-mails).

Sous Windows, les secrets sont rangés dans le Gestionnaire d'identification
Windows (« Identifiants Windows », chiffrés par DPAPI et liés à la session de
l'utilisateur) grâce à la bibliothèque keyring. Ils n'apparaissent donc ni
dans le fichier .env, ni dans la base, ni dans l'exe.

Si keyring n'est pas disponible, ou pour les anciennes installations, la
valeur du fichier .env (variable d'environnement du même nom) est utilisée.
"""
from __future__ import annotations

import os

SERVICE = "FactureIA"

try:
    import keyring
    from keyring.errors import KeyringError
except Exception:          # bibliothèque absente
    keyring = None

    class KeyringError(Exception):
        pass


def available() -> bool:
    if keyring is None:
        return False
    try:
        backend = keyring.get_keyring()
        return "fail" not in type(backend).__module__.lower()
    except Exception:
        return False


def get_secret(name: str) -> str:
    if keyring is not None:
        try:
            v = keyring.get_password(SERVICE, name)
            if v:
                return v
        except Exception:
            pass
    return os.getenv(name, "").strip()


def set_secret(name: str, value: str) -> None:
    """Enregistre le secret. Lève RuntimeError si aucun coffre n'est utilisable."""
    if not available():
        raise RuntimeError(
            "Le coffre-fort de Windows n'est pas disponible : "
            "relancez installer.bat pour installer la bibliothèque keyring.")
    try:
        keyring.set_password(SERVICE, name, value)
    except KeyringError as e:
        raise RuntimeError(f"Enregistrement impossible dans le coffre-fort Windows : {e}")


def delete_secret(name: str) -> None:
    if keyring is None:
        return
    try:
        keyring.delete_password(SERVICE, name)
    except Exception:
        pass


def stored_in_vault(name: str) -> bool:
    if keyring is None:
        return False
    try:
        return bool(keyring.get_password(SERVICE, name))
    except Exception:
        return False
