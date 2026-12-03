"""
Assistant conversationnel de FactureIA.

Ordre de priorité pour répondre à une question :
  1. Groq (API en ligne) si GROQ_API_KEY est défini dans le fichier .env
  2. Ollama (modèle local), si le service tourne sur l'ordinateur
  3. Sinon, l'analyse locale de core/chatbot.py (réponses calculées)

La clé API n'est JAMAIS écrite dans le code ni dans l'exe : elle est lue
dans le fichier .env placé à côté de main.py (ou de FactureIA.exe).

Variables .env :
    GROQ_API_KEY=gsk_...                 (obligatoire pour Groq)
    GROQ_MODEL=openai/gpt-oss-120b       (facultatif)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
from typing import Callable

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
# Si le modèle choisi n'existe plus chez Groq, on essaie les suivants.
FALLBACK_MODELS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile",
                   "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "mistral")
USER_AGENT = "FactureIA-Desktop/1.4"

MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


class AssistantError(Exception):
    """Erreur à montrer telle quelle à l'utilisateur."""


# ══════════════════════════════════════════════════════════════════════
#  Configuration
# ══════════════════════════════════════════════════════════════════════
def _api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip().strip('"').strip("'")
    if not key or key.startswith("gsk_xxxx") or key == "votre-cle-api":
        return ""
    return key


def online_configured() -> bool:
    return bool(_api_key())


claude_configured = online_configured   # ancien nom, conservé pour compatibilité


def groq_model() -> str:
    return os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def ollama_available(timeout: float = 0.6) -> bool:
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=timeout):
            return True
    except Exception:
        return False


def provider_label() -> tuple[str, str]:
    """(titre, détail) affichés dans le panneau « État » de l'assistant."""
    if online_configured():
        return "Groq connecté", groq_model()
    if ollama_available():
        return "Modèle local (Ollama)", OLLAMA_MODEL
    return "Analyse locale", "Ajoutez une clé Groq pour des réponses rédigées"


# ══════════════════════════════════════════════════════════════════════
#  Contexte : ce que l'assistant sait des factures
# ══════════════════════════════════════════════════════════════════════
def _n(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ")


def build_data_context(rows: list[dict] | None = None) -> str:
    """Résumé chiffré de la base, envoyé au modèle avec chaque question.

    Les calculs sont faits ici (en Python) pour que le modèle n'ait pas à
    additionner lui-même : il s'appuie sur des chiffres exacts.
    """
    if rows is None:
        try:
            from core.db_manager import get_all_factures
            rows = get_all_factures()
        except Exception:
            rows = []
    if not rows:
        return "La base ne contient encore aucune facture."

    def f(r, *keys):
        for k in keys:
            v = r.get(k)
            if v not in (None, ""):
                try:
                    return float(v)
                except (TypeError, ValueError):
                    pass
        return 0.0

    par_devise: dict[str, dict] = {}
    par_fourn: dict[tuple, dict] = {}
    par_mois: dict[tuple, float] = {}
    anomalies = []
    for r in rows:
        dev = str(r.get("devise") or "XOF")
        ht, tva, ttc = f(r, "montant_ht"), f(r, "montant_tva"), f(r, "montant_ttc")
        d = par_devise.setdefault(dev, {"ht": 0, "tva": 0, "ttc": 0, "nb": 0})
        d["ht"] += ht; d["tva"] += tva; d["ttc"] += ttc; d["nb"] += 1
        nom = str(r.get("fournisseur_nom") or r.get("fournisseur") or "Inconnu")
        p = par_fourn.setdefault((nom, dev), {"ttc": 0, "nb": 0})
        p["ttc"] += ttc; p["nb"] += 1
        date = str(r.get("date_facture") or r.get("date") or "")
        mois = _mois_de(date)
        if mois:
            par_mois[(mois, dev)] = par_mois.get((mois, dev), 0) + ttc
        nb_anom = int(f(r, "nb_anomalies"))
        if nb_anom or r.get("anomalies"):
            anomalies.append(f"{nom} ({date}, {_n(ttc)} {dev})")

    lignes = [f"Date du jour : {dt.date.today():%d/%m/%Y}",
              f"Nombre total de factures : {len(rows)}", "", "Totaux par devise :"]
    for dev, d in sorted(par_devise.items(), key=lambda x: -x[1]["ttc"]):
        lignes.append(f"- {dev} : {d['nb']} facture(s), HT {_n(d['ht'])}, "
                      f"TVA {_n(d['tva'])}, TTC {_n(d['ttc'])}")

    lignes += ["", "Fournisseurs (TTC cumulé, du plus important au plus faible) :"]
    for (nom, dev), p in sorted(par_fourn.items(), key=lambda x: -x[1]["ttc"])[:15]:
        lignes.append(f"- {nom} : {_n(p['ttc'])} {dev} sur {p['nb']} facture(s)")

    if par_mois:
        lignes += ["", "TTC par mois :"]
        for (mois, dev), v in sorted(par_mois.items())[-18:]:
            a, m = mois.split("-")
            lignes.append(f"- {MOIS[int(m)]} {a} : {_n(v)} {dev}")

    lignes += ["", f"Factures signalées comme anomalies : {len(anomalies)}"]
    lignes += [f"- {a}" for a in anomalies[:15]]

    recentes = sorted(rows, key=lambda r: str(r.get("date_facture") or ""), reverse=True)[:12]
    lignes += ["", "Dernières factures (date, fournisseur, désignation, HT, TVA, TTC) :"]
    for r in recentes:
        lignes.append(
            f"- {r.get('date_facture') or '?'} | {r.get('fournisseur_nom') or '?'} | "
            f"{r.get('designation') or '-'} | {_n(f(r, 'montant_ht'))} | "
            f"{_n(f(r, 'montant_tva'))} | {_n(f(r, 'montant_ttc'))} {r.get('devise') or 'XOF'}"
        )
    return "\n".join(lignes)


def _mois_de(date: str) -> str | None:
    """'2026-11-07' ou '07-11-2026' ou '07/11/2026' -> '2026-11'."""
    s = date.strip().replace("/", "-")
    p = s.split("-")
    try:
        if len(p) >= 2 and len(p[0]) == 4:
            return f"{int(p[0]):04d}-{int(p[1]):02d}"
        if len(p) == 3 and len(p[2]) == 4:
            return f"{int(p[2]):04d}-{int(p[1]):02d}"
    except ValueError:
        pass
    return None


# ══════════════════════════════════════════════════════════════════════
#  Consignes de l'assistant
# ══════════════════════════════════════════════════════════════════════
SYSTEM_PROMPT = """\
Tu es l'assistant de FactureIA, un logiciel de suivi des factures fournisseurs \
utilisé par des entreprises en Côte d'Ivoire. Tu parles à {user}, qui gère \
la comptabilité fournisseurs de son entreprise.

Ton rôle : aider {user} à comprendre ses dépenses, repérer ce qui mérite son \
attention et répondre à ses questions de comptabilité et de fiscalité \
ivoiriennes (SYSCOHADA révisé, TVA à 18 %, DGI, retenues à la source, \
échéances de déclaration).

Comment répondre :
- Écris en français, sur un ton chaleureux et professionnel, comme un \
contrôleur de gestion expérimenté qui conseille un collègue. Pas de formules \
robotiques ni de remplissage.
- Commence par la réponse directe (le chiffre ou la conclusion), puis explique \
ce qu'elle signifie et, quand c'est utile, ce que tu recommandes de faire.
- Appuie-toi uniquement sur les données ci-dessous pour tout ce qui concerne \
les factures de {user}. N'invente jamais un montant, un fournisseur ou une \
date. Si l'information manque, dis-le simplement et indique comment l'obtenir.
- Ne mélange jamais deux devises dans un même total.
- Écris les montants avec une espace entre les milliers et la devise après \
le montant (exemple : 1 475 000 FCFA ; XOF et FCFA désignent la même devise).
- Mise en forme : paragraphes courts, listes à puces quand il y a plusieurs \
éléments, gras pour les chiffres clés. Pas de tableaux, pas d'emojis, pas de \
titres de plus d'un niveau.
- Longueur : adapte-toi à la question. Une question simple appelle trois ou \
quatre phrases ; une analyse peut aller plus loin, sans dépasser une page.
- Pour les questions de droit fiscal, donne la règle générale et rappelle \
qu'il faut confirmer auprès d'un expert-comptable ou de la DGI pour un cas \
particulier.
- Si la question n'a rien à voir avec la gestion, la comptabilité ou les \
factures, réponds poliment en une phrase que ce n'est pas ton domaine et \
propose une question utile.

Données actuelles de {user} (calculées par le logiciel, elles sont exactes) :
<donnees>
{data}
</donnees>
"""


def build_system_prompt(username: str = "", data: str | None = None) -> str:
    return SYSTEM_PROMPT.format(user=username or "l'utilisateur",
                                data=data if data is not None else build_data_context())


def _history(username: str, limit: int = 12) -> list[dict]:
    """Derniers échanges de la conversation, au format attendu par l'API."""
    try:
        from core.db_manager import get_historique, get_user
        u = get_user(username) if username else None
        rows = get_historique(u["id"], limit) if u else []
    except Exception:
        rows = []
    msgs: list[dict] = []
    for r in rows:
        role = "assistant" if r.get("role") == "assistant" else "user"
        text = str(r.get("message") or "").strip()
        if not text:
            continue
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + text
        else:
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user":   # question restée sans réponse
        msgs.pop()
    return msgs


# ══════════════════════════════════════════════════════════════════════
#  Appels aux modèles
# ══════════════════════════════════════════════════════════════════════
def log_error(where: str, exc: BaseException) -> None:
    """Note l'erreur dans data/assistant.log (utile pour le diagnostic)."""
    try:
        import traceback
        from core.paths import data_dir
        path = os.path.join(data_dir(), "assistant.log")
        # Rotation simple : au-delà de 1 Mo, l'ancien journal est renommé
        if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".1")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n")
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except Exception:
        pass


def ask(question: str, username: str = "",
        on_text: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None) -> str | None:
    """Répond à la question. Renvoie None si aucun modèle n'est disponible
    (l'appelant utilise alors l'analyse locale). Lève AssistantError avec un
    message lisible quand la configuration pose problème.

    on_text(texte_partiel) est appelé au fil de l'écriture de la réponse ;
    on_status(message) décrit l'étape en cours.
    """
    say = on_status or (lambda _m: None)
    system = build_system_prompt(username)
    messages = _history(username) + [{"role": "user", "content": question}]

    if online_configured():
        say("Rédaction de la réponse")
        answer = _ask_groq(system, messages, on_text)
        if answer:
            return answer
        say("Nouvel essai")

    if ollama_available():
        say("Rédaction de la réponse")
        return _ask_ollama(system, messages, on_text)
    return None


# ══════════════════════════════════════════════════════════════════════
#  Groq (API compatible OpenAI, appelée sans bibliothèque supplémentaire)
# ══════════════════════════════════════════════════════════════════════
class _HttpError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code} {message}")
        self.status, self.code, self.message = status, code, message


def groq_request(payload: dict, key: str, timeout: float = 60.0):
    """Ouvre la requête vers Groq ; lève _HttpError avec le détail de l'erreur."""
    req = urllib.request.Request(
        GROQ_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "Accept": "text/event-stream" if payload.get("stream") else "application/json",
                 "User-Agent": USER_AGENT})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        code, message = "", ""
        try:
            err = json.loads(e.read().decode("utf-8", "replace")).get("error", {})
            code, message = str(err.get("code") or err.get("type") or ""), str(err.get("message") or "")
        except Exception:
            pass
        raise _HttpError(e.code, code, message or e.reason)


def _stream_groq(model: str, system: str, messages: list[dict],
                 on_text: Callable[[str], None] | None) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}] + messages,
        "temperature": 0.4,
        "max_completion_tokens": 4000,
        "stream": True,
    }
    text = ""
    with groq_request(payload, _api_key()) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if chunk.get("error"):
                raise _HttpError(500, "stream_error", str(chunk["error"]))
            for choice in chunk.get("choices", []):
                piece = (choice.get("delta") or {}).get("content") or ""
                if piece:
                    text += piece
                    if on_text:
                        on_text(text)
    return text.strip()


def _ask_groq(system: str, messages: list[dict],
              on_text: Callable[[str], None] | None) -> str | None:
    wanted = groq_model()
    candidates = [wanted] + [m for m in FALLBACK_MODELS if m != wanted]
    last: _HttpError | None = None
    for model in candidates:
        try:
            answer = _stream_groq(model, system, messages, on_text)
            if answer:
                return answer
        except _HttpError as e:
            log_error(f"groq ({model})", e)
            last = e
            # Modèle retiré ou inconnu : on passe au suivant
            if e.status == 404 or "decommission" in e.code or "model" in e.code:
                continue
            _raise_groq(e)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log_error("groq (réseau)", e)
            if "timed out" in str(e).lower():
                raise AssistantError(
                    "Groq n'a pas répondu à temps (connexion Internet lente ?). "
                    "Reposez la question dans un instant.")
            return None   # pas d'Internet : Ollama puis analyse locale
    if last is not None:
        raise AssistantError(
            f"Aucun modèle Groq disponible (dernière erreur : {last.message}). "
            "Retirez la ligne GROQ_MODEL du fichier .env, ou choisissez un modèle "
            "listé sur console.groq.com/docs/models.")
    return None


def _raise_groq(e: "_HttpError"):
    if e.status == 401:
        raise AssistantError(
            "La clé Groq est refusée. Vérifiez GROQ_API_KEY dans le fichier .env "
            "(elle commence par gsk_, sans espace ni guillemets), puis relancez FactureIA.")
    if e.status == 403:
        raise AssistantError(
            "Groq refuse l'accès (403). Si vous utilisez un VPN ou un proxy, "
            f"désactivez-le et réessayez. Détail : {e.message}")
    if e.status == 429:
        raise AssistantError(
            "Limite d'utilisation gratuite de Groq atteinte pour le moment. "
            "Patientez une minute, puis reposez la question.")
    if e.status == 413:
        raise AssistantError(
            "La demande est trop longue pour la formule gratuite de Groq. "
            "Posez une question plus courte.")
    if e.status >= 500:
        raise AssistantError("Le service Groq est momentanément indisponible. Réessayez plus tard.")
    raise AssistantError(f"Groq a refusé la demande ({e.status}) : {e.message}")


def _ask_ollama(system: str, messages: list[dict],
                on_text: Callable[[str], None] | None) -> str | None:
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": system}] + messages,
        "stream": True,
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=payload,
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    text = ""
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            for line in resp:
                if not line.strip():
                    continue
                data = json.loads(line.decode("utf-8"))
                text += data.get("message", {}).get("content", "")
                if on_text and text:
                    on_text(text)
                if data.get("done"):
                    break
    except urllib.error.HTTPError as e:
        log_error("ollama", e)
        if e.code == 404:
            raise AssistantError(
                f"Ollama est lancé mais le modèle « {OLLAMA_MODEL} » n'est pas installé. "
                f"Ouvrez un terminal et tapez : ollama pull {OLLAMA_MODEL}")
        return None
    except (urllib.error.URLError, OSError, ValueError) as e:
        log_error("ollama", e)
        return text.strip() or None
    return text.strip() or None
