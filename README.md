# FactureIA


FactureIA est une application de bureau pour Windows qui simplifie la gestion des factures grâce à l'intelligence artificielle. Elle lit vos factures PDF, en extrait automatiquement les informations clés (fournisseur, montants, dates), détecte les anomalies et vous présente un tableau de bord clair. Un assistant IA intégré répond à vos questions sur vos dépenses, en français.

Projet réalisé dans le cadre de la formation **Simplon, promo 2026**.

![Écran des factures](captures/inter1.png)

## Fonctionnalités

- **Import de factures** PDF, JPG ou PNG, plusieurs à la fois. Le texte est lu (OCR pour les images) et les champs sont extraits : fournisseur, date, montants HT, TVA et TTC.
- **Contrôles automatiques** : HT + TVA = TTC, taux de TVA, doublons, montants anormaux (détection d'anomalies avec scikit-learn).
- **Classement** par dossiers, recherche et filtres par date, devise et dossier, export CSV.
- **Tableau de bord et rapports** mensuels en PDF, envoyés au comptable par e-mail.
- **Assistant IA** qui répond aux questions sur les factures (Groq, Ollama en local, ou analyse locale sans Internet).
- **Comptes utilisateurs** : un administrateur, des utilisateurs créés par lui, mots de passe hachés (scrypt).
- **Interface web** facultative avec Streamlit.

| Tableau de bord | Assistant |
|---|---|
| ![Tableau de bord](captures/inter2.png) | ![Assistant](captures/inter3.png) |

## Technologies

Python 3.12 à 3.15, PyQt6, pandas, scikit-learn, matplotlib, pdfplumber, Pillow, pytesseract, ReportLab, keyring, PyInstaller, Streamlit (facultatif). Base de données SQLite.

## Organisation du code

```
main.py              Point d'entrée de l'application de bureau
gui/                 Fenêtres et composants PyQt6 (thème, connexion, fenêtre principale)
core/                Extraction, base de données, anomalies, assistant IA, sécurité
utils/               Envoi d'e-mails, rapports PDF, installation d'Ollama
streamlit_app.py     Interface web facultative
main.spec            Configuration PyInstaller pour fabriquer FactureIA.exe
*.bat                Scripts Windows : installer, lancer, fabriquer l'exe, diagnostics
```

## Installation (Windows)

1. Installez **Python 3.13** depuis https://www.python.org/downloads/ en cochant **Add python.exe to PATH**.
2. Pour lire les factures scannées, installez **Tesseract OCR** (https://github.com/UB-Mannheim/tesseract/wiki).
3. Téléchargez le projet (bouton **Code**, puis **Download ZIP**) et décompressez-le.
4. Double-cliquez sur `installer.bat`, puis sur `lancer.bat`.

Au premier lancement, l'application demande de créer le compte administrateur.

Le guide complet, pas à pas, est dans [INSTALLATION.md](INSTALLATION.md).

En ligne de commande :

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Interface web : `pip install -r requirements-web.txt` puis `streamlit run streamlit_app.py`.

## Configuration

Copiez `.env.example` en `.env`. Le fichier `.env` reste sur votre poste : il est exclu du dépôt par le `.gitignore`.

| Réglage | Où | Comment |
|---|---|---|
| Clé de l'assistant IA (Groq) | `.env`, variable `GROQ_API_KEY` | Clé gratuite sur https://console.groq.com, ou `configurer_groq.bat` |
| Envoi des rapports par e-mail | Dans l'application, compte administrateur, **Envoi des e-mails** | Le mot de passe est rangé dans le Gestionnaire d'identification Windows, jamais dans un fichier |

Sans clé Groq, l'application fonctionne : l'assistant utilise Ollama s'il est installé, sinon une analyse locale.

Les données (base, factures importées, rapports) sont dans `%LOCALAPPDATA%\FactureIA\data`, en dehors du dossier du projet.

## Fabriquer l'exécutable

Après `installer.bat`, double-cliquez sur `construire_exe.bat`. L'exe est créé dans `dist\FactureIA\FactureIA.exe` et un zip prêt à distribuer dans `livraison\FactureIA_exe.zip` (sans clé ni données).

## Sécurité

L'audit de sécurité et les corrections appliquées sont décrits dans [AUDIT_SECURITE.md](AUDIT_SECURITE.md) et [CORRECTIONS.md](CORRECTIONS.md).

## Licences

La police Inter est distribuée sous licence SIL Open Font License ([gui/fonts/LICENCE-Inter.txt](gui/fonts/LICENCE-Inter.txt)).
