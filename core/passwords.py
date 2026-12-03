"""
Hachage des mots de passe (scrypt, bibliothèque standard).

Format stocké : scrypt$<n>$<r>$<p>$<sel base64>$<hash base64>

Les anciens hashes SHA-256 sans sel (64 caractères hexadécimaux) restent
acceptés à la connexion, puis sont remplacés automatiquement par un hash
scrypt (voir core.db_manager.authenticate).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

_N, _R, _P = 2 ** 14, 8, 1
_DKLEN = 32
MIN_LENGTH = 8

# Mots de passe livrés par défaut dans les anciennes versions : un compte qui
# les utilise encore doit en changer à la connexion.
DEFAULT_PASSWORDS = {"admin123", "factureia2024", "changez-moi", "admin", "password"}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt,
                        n=_N, r=_R, p=_P, dklen=_DKLEN)
    return "scrypt${}${}${}${}${}".format(
        _N, _R, _P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(dk).decode("ascii"))


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("scrypt$"):
        try:
            _, n, r, p, salt, h = stored.split("$")
            dk = hashlib.scrypt(password.encode("utf-8"),
                                salt=base64.b64decode(salt),
                                n=int(n), r=int(r), p=int(p),
                                dklen=len(base64.b64decode(h)))
            return hmac.compare_digest(dk, base64.b64decode(h))
        except (ValueError, TypeError):
            return False
    # Ancien format : SHA-256 hexadécimal sans sel
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def needs_rehash(stored: str) -> bool:
    return not (stored or "").startswith(f"scrypt${_N}${_R}${_P}$")


def password_problem(password: str) -> str:
    """Message d'erreur si le mot de passe est trop faible, sinon ''."""
    if len(password) < MIN_LENGTH:
        return f"Le mot de passe doit contenir au moins {MIN_LENGTH} caractères."
    if password.lower() in DEFAULT_PASSWORDS:
        return "Ce mot de passe est trop courant. Choisissez-en un autre."
    if password.isdigit() or password.isalpha():
        return "Mélangez des lettres et des chiffres (ou des symboles)."
    return ""
