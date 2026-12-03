"""
Emplacements des fichiers de FactureIA.

- root_dir() : dossier de l'application (main.py, ou FactureIA.exe une fois
  compilé). On y trouve .env et .env.example.
- data_dir() : dossier des données (base SQLite, rapports, journaux, copies
  des factures).

Sous Windows, les données sont rangées dans le profil de l'utilisateur :
    %LOCALAPPDATA%\\FactureIA\\data
Ce dossier n'est lisible que par cet utilisateur Windows (et les
administrateurs du poste), il survit aux mises à jour de l'exe et
fonctionne même si FactureIA est installé dans C:\\Program Files.

Avant la v1.4, l'exe PyInstaller ouvrait la base dans son dossier
d'extraction temporaire (%TEMP%\\_MEIxxxx) : les données étaient perdues à
chaque fermeture. Au premier lancement, l'ancien dossier data\\ situé à côté
de l'application est recopié dans le nouvel emplacement.
"""
from __future__ import annotations

import os
import shutil
import sys

_MIGRATION_FLAG = ".migre_depuis_ancien_dossier"
_cache: str | None = None


def root_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.environ.get("FACTUREIA_ROOT") or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))


def _legacy_data_dir() -> str:
    return os.path.join(root_dir(), "data")


def _target_data_dir() -> str:
    override = os.environ.get("FACTUREIA_DATA")
    if override:
        return override
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "FactureIA", "data")
    # Hors Windows (développement) : on garde data/ à côté du code
    return _legacy_data_dir()


def _migrate_legacy(target: str) -> None:
    """Recopie une seule fois l'ancien dossier data\\ s'il contient une base."""
    legacy = _legacy_data_dir()
    if os.path.normcase(os.path.abspath(legacy)) == os.path.normcase(os.path.abspath(target)):
        return
    if os.path.exists(os.path.join(target, "factureia.db")):
        return
    if os.path.exists(os.path.join(target, _MIGRATION_FLAG)):
        return
    if not os.path.exists(os.path.join(legacy, "factureia.db")):
        return
    try:
        shutil.copytree(legacy, target, dirs_exist_ok=True)
        with open(os.path.join(target, _MIGRATION_FLAG), "w", encoding="utf-8") as f:
            f.write(legacy)
    except OSError as e:
        print(f"[Données] Reprise de l'ancien dossier impossible : {e}")


def data_dir() -> str:
    global _cache
    if _cache is None:
        target = _target_data_dir()
        os.makedirs(target, exist_ok=True)
        _migrate_legacy(target)
        _cache = target
    return _cache


def data_path(*parts: str) -> str:
    return os.path.join(data_dir(), *parts)
