"""
utils/ollama_setup.py
Détecte, installe et démarre Ollama automatiquement au premier lancement.
Fonctionne sur Windows. Télécharge OllamaSetup.exe si absent.
"""
import os
import sys
import shutil
import subprocess
import urllib.request
import tempfile

OLLAMA_MODEL   = "mistral"
OLLAMA_WIN_URL = "https://ollama.com/download/OllamaSetup.exe"
OLLAMA_API     = "http://localhost:11434"


def _hidden() -> dict:
    """Options qui empêchent Windows d'ouvrir une fenêtre d'invite de
    commandes quand l'application (lancée sans console) exécute ollama."""
    if sys.platform != "win32":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0      # SW_HIDE
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": si,
            "stdin": subprocess.DEVNULL}


def is_ollama_installed() -> bool:
    """Vérifie si la commande ollama est disponible dans le PATH."""
    return shutil.which("ollama") is not None


def is_ollama_running() -> bool:
    """Vérifie si le serveur Ollama répond sur le port 11434."""
    try:
        import urllib.request
        urllib.request.urlopen(OLLAMA_API, timeout=2)
        return True
    except Exception:
        return False


def is_model_available(model: str = OLLAMA_MODEL) -> bool:
    """Vérifie si le modèle est déjà téléchargé localement."""
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True, text=True, timeout=10, **_hidden()
        )
        return model in result.stdout
    except Exception:
        return False


def start_ollama_server():
    """Démarre ollama serve en arrière-plan (non-bloquant)."""
    if is_ollama_running():
        return
    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **_hidden(),
        )
    except Exception as e:
        print(f"[Ollama] Impossible de démarrer le serveur : {e}")


def download_ollama_installer(progress_cb=None) -> str:
    """
    Télécharge OllamaSetup.exe dans un dossier temp.
    progress_cb(pct: int, msg: str) — optionnel.
    Retourne le chemin du fichier téléchargé.
    """
    dest = os.path.join(tempfile.gettempdir(), "OllamaSetup.exe")

    def _reporthook(block, block_size, total):
        if total > 0 and progress_cb:
            pct = min(int(block * block_size / total * 100), 99)
            progress_cb(pct, f"Téléchargement Ollama… {pct}%")

    if progress_cb:
        progress_cb(0, "Connexion au serveur Ollama…")

    urllib.request.urlretrieve(OLLAMA_WIN_URL, dest, reporthook=_reporthook)
    return dest


def install_ollama_silent(installer_path: str, progress_cb=None):
    """Lance l'installeur Ollama en mode silencieux et attend la fin."""
    if progress_cb:
        progress_cb(0, "Installation d'Ollama en cours…")
    subprocess.run(
        [installer_path, "/S"],   # /S = silent install (NSIS)
        check=True
    )
    if progress_cb:
        progress_cb(100, "Ollama installé.")


def pull_model(model: str = OLLAMA_MODEL, progress_cb=None):
    """
    Télécharge le modèle via `ollama pull`.
    Streame la sortie pour mettre à jour progress_cb.
    """
    if progress_cb:
        progress_cb(0, f"Téléchargement du modèle {model}…")

    proc = subprocess.Popen(
        ["ollama", "pull", model],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        **_hidden(),
    )

    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        # Extrait le pourcentage si présent dans la ligne (ex: "pulling 45%")
        import re
        m = re.search(r"(\d+)%", line)
        if m and progress_cb:
            progress_cb(int(m.group(1)), f"Modèle {model} : {line}")
        elif progress_cb:
            progress_cb(None, line)

    proc.wait()
    if progress_cb:
        progress_cb(100, f"Modèle {model} prêt.")
