"""
Lecture et mise à jour du fichier .env de FactureIA.

- sync_from_example() ajoute au .env les réglages présents dans .env.example
  mais absents du .env (par exemple GROQ_API_KEY après une mise à jour), sans
  jamais modifier les valeurs déjà renseignées.
- set_value() écrit ou remplace une ligne CLE=valeur.

Utilisable aussi en ligne de commande :
    python -m core.env_config                  (complète le .env)
    python -m core.env_config --groq           (demande la clé Groq et l'enregistre)
"""
from __future__ import annotations

import os
import re
import sys


def root_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.environ.get("FACTUREIA_ROOT") or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))


def env_path() -> str:
    return os.path.join(root_dir(), ".env")


def _read(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().splitlines()
    except OSError:
        return []


def _write(path: str, lines: list[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")


_KEY_RE = re.compile(r"^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=")


def _keys(lines: list[str], include_comments: bool = False) -> set[str]:
    found = set()
    for l in lines:
        if not include_comments and l.lstrip().startswith("#"):
            continue
        m = _KEY_RE.match(l)
        if m:
            found.add(m.group(1))
    return found


def sync_from_example() -> list[str]:
    """Ajoute au .env les blocs de .env.example qui lui manquent.
    Crée le .env s'il n'existe pas. Renvoie la liste des clés ajoutées."""
    root = root_dir()
    example = _read(os.path.join(root, ".env.example"))
    if not example:
        return []
    path = env_path()
    if not os.path.exists(path):
        # Fichier enregistré par erreur sous le nom .env.txt (Bloc-notes)
        txt = path + ".txt"
        if os.path.exists(txt):
            os.replace(txt, path)
        else:
            _write(path, example)
            return sorted(_keys(example))

    current = _read(path)
    present = _keys(current, include_comments=True)
    added: list[str] = []
    # On découpe .env.example en sections séparées par des lignes vides et
    # on recopie chaque section qui contient au moins une clé absente.
    sections, sec = [], []
    for l in example + [""]:
        if l.strip():
            sec.append(l)
        elif sec:
            sections.append(sec)
            sec = []
    extra: list[str] = []
    for sec in sections:
        missing = [k for k in _keys(sec, include_comments=False) if k not in present]
        if not missing:
            continue
        # On recopie les commentaires de la section et UNIQUEMENT les lignes
        # des clés absentes : une clé déjà présente n'est jamais dupliquée
        # (sinon la valeur d'exemple écraserait la vôtre).
        keep = []
        for l in sec:
            m = _KEY_RE.match(l)
            if l.lstrip().startswith("#") or not m or m.group(1) in missing:
                keep.append(l)
        extra += [""] + keep
        added += missing
    if extra:
        _write(path, current + extra)
    return added


def set_value(key: str, value: str) -> None:
    """Écrit CLE=valeur dans le .env (remplace la ligne si elle existe)."""
    sync_from_example()
    path = env_path()
    lines = _read(path)
    new = f"{key}={value}"
    for i, l in enumerate(lines):
        m = _KEY_RE.match(l)
        if m and m.group(1) == key and not l.lstrip().startswith("#"):
            lines[i] = new
            break
    else:
        lines += ["", new]
    _write(path, lines)
    os.environ[key] = value


def clean_key(raw: str) -> str:
    """Retire espaces, guillemets et un éventuel « GROQ_API_KEY= » collé avec."""
    k = raw.strip().strip('"').strip("'").strip()
    if "=" in k and k.split("=", 1)[0].strip().isupper():
        k = k.split("=", 1)[1].strip().strip('"').strip("'")
    return re.sub(r"\s+", "", k)


def _cli() -> int:
    added = sync_from_example()
    if added:
        print("  Lignes ajoutées au fichier .env : " + ", ".join(added))
    if "--groq" in sys.argv:
        print("\n  Collez votre clé Groq (clic droit dans cette fenêtre), puis Entrée :")
        key = clean_key(input("  > "))
        if not key.startswith("gsk_"):
            print("\n  Cette clé ne commence pas par gsk_. Rien n'a été enregistré.")
            return 1
        set_value("GROQ_API_KEY", key)
        print(f"\n  Clé enregistrée dans {env_path()}")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
