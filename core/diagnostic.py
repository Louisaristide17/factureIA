"""
Diagnostic de l'assistant FactureIA.

Lancement : double-clic sur diagnostic_assistant.bat
       ou : python -m core.diagnostic   (depuis le dossier de FactureIA)

Vérifie, dans l'ordre : le fichier .env, la clé Groq, une vraie question
envoyée à Groq, puis Ollama.
La clé n'est jamais affichée en entier.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if getattr(sys, "frozen", False):
    ROOT = os.path.dirname(sys.executable)
OK, KO, INFO = "[ OK ]", "[ERREUR]", "[ info ]"


def line(tag: str, msg: str):
    print(f"  {tag} {msg}")


def main() -> int:
    print("\n  Diagnostic de l'assistant FactureIA")
    print("  ----------------------------------\n")
    problems = 0

    # 1. Fichier .env (créé ou complété automatiquement depuis .env.example)
    try:
        os.environ.setdefault("FACTUREIA_ROOT", ROOT)
        from core.env_config import sync_from_example
        added = sync_from_example()
        if added:
            line(INFO, "Lignes ajoutées automatiquement au .env : " + ", ".join(added))
    except Exception as e:
        line(INFO, f"Le .env n'a pas pu être complété automatiquement : {e}")
    env_path = os.path.join(ROOT, ".env")
    if os.path.exists(env_path):
        line(OK, f"Fichier .env trouvé : {env_path}")
    else:
        problems += 1
        line(KO, f"Aucun fichier .env dans {ROOT}")
        if os.path.exists(os.path.join(ROOT, ".env.example")):
            line(INFO, "Copiez .env.example, renommez la copie en .env, puis collez votre clé.")
        if os.path.exists(os.path.join(ROOT, ".env.txt")):
            line(INFO, "Un fichier .env.txt existe : renommez-le en .env (sans .txt).")
    try:
        from dotenv import load_dotenv
        load_dotenv(env_path, override=True)
    except ImportError:
        problems += 1
        line(KO, "python-dotenv n'est pas installé : relancez installer.bat.")

    # 2. Clé API Groq
    raw = os.getenv("GROQ_API_KEY", "")
    key = raw.strip().strip('"').strip("'")
    if not key:
        problems += 1
        line(KO, "GROQ_API_KEY est vide dans .env.")
        line(INFO, "Sans clé, l'assistant donne seulement des réponses calculées.")
        if os.getenv("ANTHROPIC_API_KEY"):
            line(INFO, "Une ancienne ligne ANTHROPIC_API_KEY existe : elle n'est plus utilisée.")
    else:
        masque = key[:8] + "…" + key[-4:] if len(key) > 16 else "(trop courte)"
        if not key.startswith("gsk_"):
            problems += 1
            line(KO, f"La clé ne commence pas par gsk_ : {masque}")
        elif raw != raw.strip() or " " in key:
            problems += 1
            line(KO, f"La clé contient des espaces : {masque}. Supprimez-les dans .env.")
        else:
            line(OK, f"Clé Groq présente : {masque}")

    # 3-4. Vraie question à Groq
    if key:
        import urllib.error
        from core import llm_assistant as L
        model = L.groq_model()
        print(f"\n  Envoi d'une question de test à Groq ({model})…")
        try:
            os.environ["GROQ_API_KEY"] = key
            with L.groq_request({
                "model": model, "max_completion_tokens": 300,
                "messages": [{"role": "user", "content": "Réponds seulement : « Assistant prêt. »"}],
            }, key, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            txt = (data["choices"][0]["message"].get("content") or "").strip()
            line(OK, f"Groq a répondu : {txt}")
        except L._HttpError as e:
            problems += 1
            hints = {
                401: "Clé refusée. Recopiez-la depuis console.groq.com > API Keys.",
                403: "Accès refusé. Désactivez un éventuel VPN ou proxy.",
                404: "Modèle introuvable : retirez la ligne GROQ_MODEL du fichier .env.",
                429: "Limite gratuite atteinte : patientez une minute.",
            }
            line(KO, f"Erreur {e.status} : {e.message}")
            if e.status in hints:
                line(INFO, hints[e.status])
        except (urllib.error.URLError, OSError) as e:
            problems += 1
            line(KO, f"Impossible de joindre api.groq.com : {e}")
            line(INFO, "Vérifiez Internet, un pare-feu, un antivirus ou un proxy d'entreprise.")
        except Exception as e:
            problems += 1
            line(KO, f"Erreur inattendue : {type(e).__name__} : {e}")

    # 5. Ollama
    print()
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2) as r:
            models = [m.get("name") for m in json.loads(r.read().decode()).get("models", [])]
        line(OK, f"Ollama est lancé. Modèles : {', '.join(models) or 'aucun'}")
        want = os.getenv("OLLAMA_MODEL", "mistral")
        if not any(str(m).split(":")[0] == want for m in models):
            line(INFO, f"Le modèle « {want} » manque : tapez « ollama pull {want} » si vous voulez l'utiliser.")
    except Exception:
        line(INFO, "Ollama n'est pas lancé (facultatif si la clé Groq fonctionne).")

    # 6. Dernières erreurs notées par l'application
    from core.paths import data_dir
    log = os.path.join(data_dir(), "assistant.log")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            last = f.read().strip().splitlines()[-12:]
        print(f"\n  Dernières erreurs notées par FactureIA ({log}) :")
        for l in last:
            print("    " + l)

    print()
    if problems:
        print(f"  {problems} problème(s) trouvé(s). Corrigez-les puis relancez ce diagnostic.")
    else:
        print("  Tout est en ordre. Redémarrez FactureIA pour utiliser l'assistant.")
    print()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
