"""
Diagnostic de l'envoi des e-mails de FactureIA.

Lancement : double-clic sur diagnostic_email.bat
       ou : python -m core.diagnostic_email   (depuis le dossier de FactureIA)

Teste, étape par étape : les réglages enregistrés, le nom de l'ordinateur,
la résolution DNS, l'ouverture des ports 587 et 465, le chiffrement TLS,
l'identification, puis (si vous le souhaitez) l'envoi d'un e-mail de test
à votre propre adresse.

Le mot de passe n'est JAMAIS affiché : les lignes d'identification du
journal SMTP sont masquées. Vous pouvez copier toute la sortie sans risque.
"""
from __future__ import annotations

import os
import smtplib
import socket
import ssl
import sys
import time

OK, KO, INFO = "[ OK ]", "[ERREUR]", "[ info ]"


def line(tag: str, msg: str) -> None:
    print(f"  {tag} {msg}", flush=True)


class _MaskedMixin:
    """Journal SMTP détaillé, sans jamais montrer l'identification."""
    hide = False

    def _print_debug(self, *args):
        text = " ".join(str(a) for a in args)
        if self.hide and text.startswith("send:"):
            text = "send: [identification masquée]"
        if "AUTH" in text.upper() and text.startswith("send:"):
            text = "send: [identification masquée]"
        print("      " + text.strip()[:200], flush=True)


class MaskedSMTP(_MaskedMixin, smtplib.SMTP):
    pass


class MaskedSMTP_SSL(_MaskedMixin, smtplib.SMTP_SSL):
    pass


def _try(host: str, port: int, user: str, password: str, ehlo_name: str | None,
         send_to: str | None = None) -> bool:
    print(f"\n  --- Essai port {port} ({'SSL direct' if port == 465 else 'STARTTLS'}), "
          f"nom annoncé : {ehlo_name or '(nom de l ordinateur)'} ---", flush=True)
    ctx = ssl.create_default_context()
    server = None
    stage = "connexion"
    try:
        t = time.time()
        if port == 465:
            server = MaskedSMTP_SSL(host, port, timeout=30, context=ctx,
                                    local_hostname=ehlo_name)
        else:
            server = MaskedSMTP(host, port, timeout=30, local_hostname=ehlo_name)
        server.set_debuglevel(1)
        line(OK, f"Connexion ouverte en {time.time() - t:.1f} s")
        stage = "EHLO"
        server.ehlo()
        if port != 465:
            stage = "chiffrement (STARTTLS)"
            server.starttls(context=ctx)
            server.ehlo()
        line(OK, "Connexion chiffrée")
        stage = "identification"
        server.hide = True
        from utils.email_sender import login_once
        login_once(server, user, password)
        server.hide = False
        line(OK, "Identification acceptée")
        if send_to:
            stage = "envoi"
            from email.message import EmailMessage
            m = EmailMessage()
            m["From"] = user
            m["To"] = send_to
            m["Subject"] = "Test FactureIA"
            m.set_content("E-mail de test envoyé par le diagnostic de FactureIA.")
            server.send_message(m)
            line(OK, f"E-mail de test envoyé à {send_to}")
        server.quit()
        return True
    except smtplib.SMTPAuthenticationError as e:
        line(KO, f"Mot de passe refusé par Gmail ({e.smtp_code}) : mot de passe d'application "
                 "incorrect, ou créé avec une autre adresse que l'adresse d'envoi.")
        if server is not None:
            try:
                server.close()
            except Exception:
                pass
        return "auth"
    except Exception as e:
        line(KO, f"Échec à l'étape « {stage} » : {type(e).__name__} : {e}")
    if server is not None:
        try:
            server.close()
        except Exception:
            pass
    return False


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault("FACTUREIA_ROOT", root)
    sys.path.insert(0, root)
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(root, ".env"))
    except Exception:
        pass

    print("\n  Diagnostic de l'envoi des e-mails FactureIA")
    print("  ------------------------------------------\n")
    print(f"  Python {sys.version.split()[0]}, OpenSSL {ssl.OPENSSL_VERSION}")

    # 1. Réglages
    from utils.email_sender import smtp_config, EHLO_NAME
    from core.secrets_store import stored_in_vault
    c = smtp_config()
    pwd = c["password"]
    line(INFO, f"Serveur : {c['host']!r}   port : {c['port']}")
    line(INFO, f"Adresse d'envoi : {c['user']!r}")
    src = "coffre-fort Windows" if stored_in_vault("SMTP_PASSWORD") else "fichier .env"
    line(INFO, f"Mot de passe : {len(pwd)} caractères, lu dans : {src}"
         if pwd else "Mot de passe : ABSENT")
    if not (c["host"] and c["user"] and pwd):
        line(KO, "Réglages incomplets : ouvrez FactureIA > Envoi des e-mails.")
        return 1
    from utils.email_sender import gmail_password_problem
    problem = gmail_password_problem(c["host"], pwd)
    if problem:
        line(KO, problem)

    # 2. Nom de l'ordinateur (envoyé au serveur)
    fqdn = socket.getfqdn()
    ascii_ok = fqdn.isascii() and " " not in fqdn
    line(OK if ascii_ok else KO, f"Nom de l'ordinateur : {fqdn!r}"
         + ("" if ascii_ok else "  (accents ou espaces : Gmail peut refuser)"))

    # 3. DNS
    try:
        ips = sorted({a[4][0] for a in socket.getaddrinfo(c["host"], None)})
        line(OK, f"{c['host']} -> {', '.join(ips[:4])}")
    except Exception as e:
        line(KO, f"Adresse du serveur introuvable : {e}")
        return 1

    # 4. Ports
    for p in (587, 465):
        try:
            t = time.time()
            with socket.create_connection((c["host"], p), timeout=10) as s:
                s.settimeout(5)
                banner = b""
                if p == 587:
                    try:
                        banner = s.recv(200)
                    except Exception:
                        pass
            line(OK, f"Port {p} ouvert ({time.time() - t:.1f} s)"
                 + (f" : {banner.decode(errors='replace').strip()[:80]}" if banner else ""))
        except Exception as e:
            line(KO, f"Port {p} bloqué : {type(e).__name__} : {e}")

    # 5. Essais complets
    ok = False
    auth_refused = False
    for port in (587, 465):
        r = _try(c["host"], port, c["user"], pwd, EHLO_NAME)
        if r == "auth":
            auth_refused = True
            break
        if r:
            ok = True
            break

    print()
    if ok:
        line(OK, "La connexion fonctionne.")
        rep = input(f"\n  Envoyer un e-mail de test à {c['user']} ? (o/n) ").strip().lower()
        if rep in ("o", "oui", "y"):
            _try(c["host"], port, c["user"], pwd, EHLO_NAME, send_to=c["user"])
    elif auth_refused:
        line(KO, "Le réseau et le chiffrement fonctionnent : seul le mot de passe "
                 "est refusé. Créez un nouveau mot de passe d'application et "
                 "collez-le dans FactureIA > Envoi des e-mails.")
    else:
        line(KO, "Aucune tentative n'a abouti.")
    print("\n  Copiez tout le texte de cette fenêtre (clic droit > Sélectionner tout,"
          "\n  puis Entrée) et envoyez-le. Le mot de passe n'y figure pas.\n")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Annulé.")
        sys.exit(1)
