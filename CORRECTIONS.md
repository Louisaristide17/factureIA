# FactureIA Desktop : récapitulatif des corrections

## Version 1.4.1 (3 décembre 2026) : installation

- Nouveau `construire_exe.bat` : fabrique l'exe en un double-clic et prépare `livraison\FactureIA_exe.zip` (sans clé ni données). `main.spec` passe en mode dossier (démarrage rapide, sans décompression à chaque lancement) et n'embarque plus les modules Qt inutiles (WebEngine, 3D, QML…). Compilation testée sous Linux : l'exe démarre, lit un PDF, crée le rapport et ouvre toutes les fenêtres.
- Envoi des e-mails : cause réelle de « Connection unexpectedly closed » trouvée grâce au diagnostic. Gmail refusait le mot de passe (535), smtplib réessayait une 2e méthode et Gmail coupait la connexion, ce qui masquait l'erreur. L'identification se fait maintenant en un seul essai, le refus s'affiche en clair. Le mot de passe est nettoyé (espaces, caractères invisibles) et un mot de passe Gmail qui ne fait pas 16 lettres est refusé à l'enregistrement.
- Envoi des e-mails : le nom annoncé au serveur (EHLO) est maintenant fixe (`factureia.localdomain`). Python envoyait le nom de l'ordinateur, qui peut contenir des accents ou des espaces sous Windows, et Gmail coupait alors la connexion.
- Nouveau `diagnostic_email.bat` (`core/diagnostic_email.py`) : teste réglages, nom de l'ordinateur, DNS, ports 587/465, TLS et identification (journal SMTP détaillé, identification masquée), puis propose un e-mail de test.
- Envoi des e-mails : si le serveur coupe la connexion (« Connection unexpectedly closed »), FactureIA réessaie sur l'autre port (587 ↔ 465), retient celui qui marche, explique la cause probable (antivirus, réseau) et note le détail dans `assistant.log`. La fenêtre d'envoi affiche l'adresse et le port utilisés.
- Nouveau `reinitialiser_admin.bat` (`core/reset_admin.py`) : choisit un compte, lui donne un nouveau mot de passe et le rôle administrateur.
- `installer.bat` échouait (« metadata-generation-failed » sur scikit-learn) : les versions épinglées n'avaient pas de paquet précompilé pour les Python récents, pip tentait de les compiler.
- `requirements.txt` : numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, matplotlib 3.11.2, PyQt6 6.12.0, PyInstaller 6.22.3. Paquets précompilés Windows vérifiés pour Python 3.12, 3.13, 3.14 et 3.15.
- `installer.bat` : choisit Python 3.13 en priorité, refuse toute compilation (`--only-binary`), recrée un `.venv` trop ancien, affiche la version de Python utilisée.
- Streamlit (interface web facultative) déplacé dans `requirements-web.txt` : il n'est plus installé par défaut.
- Export CSV : protection contre les formules adaptée à pandas 3.

## Version 1.4 (3 décembre 2026) : sécurité et envoi des e-mails

Suite de l'audit `AUDIT_SECURITE.md`.

| Fichier | Changement |
|---|---|
| `requirements.txt` | pdfplumber 0.11.11 (pdfminer.six 20260107), Pillow 13.0.0, scikit-learn 1.5.2, python-dotenv 1.2.4, PyInstaller 6.19.0 ; ajout de `keyring` |
| `core/extractor.py` | Fichiers refusés s'ils dépassent 20 Mo ou si leur contenu n'est pas un vrai PDF/PNG/JPEG ; limite de taille des images |
| `core/passwords.py` (nouveau) | Hachage scrypt salé ; les anciens hashes SHA-256 sont acceptés puis convertis à la connexion ; 8 caractères minimum avec lettres et chiffres |
| `core/db_manager.py` | Connexion ralentie après 5 échecs ; changement de mot de passe obligatoire si le compte utilise `admin123` ou un autre mot de passe connu ; inscription réservée au premier compte (qui devient admin), puis à l'administrateur |
| `core/database.py` | Plus de compte `admin/admin123` créé par défaut |
| `core/paths.py` (nouveau) | Données dans `%LOCALAPPDATA%\FactureIA\data` ; l'ancien `data\` est recopié au premier lancement. L'exe ouvrait la base dans son dossier temporaire et la perdait à chaque fermeture |
| `main.spec` | `data/` n'est plus embarqué dans l'exe (il contenait le hash admin) ; UPX désactivé ; imports du coffre-fort Windows |
| `gui/login_window.py`, `gui/register_window.py` | Plus de bouton « Créer un compte » ; au premier lancement, création du compte administrateur |
| `gui/admin_dialogs.py` (nouveau) | Fenêtres « Mot de passe » et « Comptes utilisateurs » (création, activation/désactivation) |
| `gui/main_window.py` | Rubrique COMPTE dans la barre de gauche ; export CSV protégé contre l'injection de formules Excel ; noms de dossiers d'archive nettoyés |
| `utils/email_sender.py`, `core/secrets_store.py` (nouveau) | Fenêtre « Envoi des e-mails » avec bouton Tester ; mot de passe dans le Gestionnaire d'identification Windows ; port 465 (SSL) pris en charge ; messages d'erreur clairs |
| `.streamlit/config.toml` | L'interface web n'écoute plus que sur ce poste (`127.0.0.1`) |
| `gui/report_viewer.py`, `core/llm_assistant.py` | Plus de traceback affiché à l'écran ; journal `assistant.log` limité à 1 Mo |
| `.env.example`, `installer.bat`, `INSTALLATION.md` | Plus de mot de passe dans `.env` ; étapes pour le compte admin et l'envoi Gmail |

## ⚠️ À faire tout de suite (sécurité)

1. **Révoquez vos deux mots de passe d'application Gmail** sur https://myaccount.google.com/apppasswords.
   Un mot de passe figurait dans `.env` et un **autre** dans `.env.example`. Le fichier d'exemple est fait pour être partagé, et `main.spec` embarquait `.env` dans `FactureIA.exe` : toute personne ayant reçu l'exe ou les fichiers peut envoyer des e-mails avec votre compte.
2. Créez un nouveau mot de passe d'application et mettez-le **uniquement** dans votre `.env` local, à côté de `main.py` (ou de `FactureIA.exe`).
3. Changez `APP_PASSWORD` (`factureia2024` a circulé).
4. Supprimez `factureIA.spec`. Il crée le même `FactureIA.exe` que `main.spec`, mais sans aucune dépendance : s'il est lancé, il écrase le bon exe par un exe qui plante.

Le fichier `.env` n'est pas fourni corrigé, volontairement : il contient vos secrets. Son contenu était correct à part ça.

## Fichier par fichier

| Fichier | Erreur | Correction |
|---|---|---|
| `.env.example` | Vrai mot de passe Gmail et vraie adresse | Valeurs fictives (`xxxxxxxxxxxxxxxx`, `votre.adresse@gmail.com`) |
| `main.py` | `load_dotenv()` sans chemin : le `.env` n'est pas trouvé quand l'exe est lancé par double-clic | `load_dotenv(ROOT_DIR/.env)` |
| `main.py` | Bloc `if __name__ != "__main__": pass` qui ne fait rien | Supprimé |
| `main.py` | Si `utils.ollama_setup` plante, l'app reste ouverte sans aucune fenêtre | try/except : on passe directement au login |
| `main.spec` | `.env` embarqué dans l'exe | Retiré |
| `main.spec` | `gui/`, `core/`, `utils/` copiés en *datas* (code source en clair dans l'exe) | Retirés, déclarés en `hiddenimports` |
| `main.spec` | `unittest` exclu alors que numpy/scikit-learn l'utilisent | Plus exclu |
| `main.spec` | `python_dotenv` n'est pas un module (avertissement) | Retiré |
| `main.spec` | UPX compresse les DLL Qt (plantages fréquents) | DLL Qt exclues d'UPX |
| `requirements.txt` | torch, transformers, faiss, sentence-transformers installés (~2 Go) mais exclus de l'exe | Retirés (commande en commentaire si besoin) |
| `requirements.txt` | `streamlit` et `pyinstaller` manquants | Ajoutés |
| `streamlit_app.py` | Message « nous vous redirigeons vers acrobat.adobe.com » et style « Adobe Acrobat » | Supprimés : l'app ne doit pas se faire passer pour un autre produit. Couleurs propres à FactureIA (vert) |
| `streamlit_app.py` | Fausse barre de progression 20→90 % (2 s d'attente inutile) | Remplacée par un spinner pendant l'analyse réelle |
| `streamlit_app.py` | Champs extraits insérés en HTML sans échappement (un `<` dans une facture cassait l'affichage) | `html.escape` sur toutes les valeurs |
| `streamlit_app.py` | `float(taux)` plantait sur `"18%"` ou `"18,0"` | Fonction `taux_pct` tolérante |
| `streamlit_app.py` | Anomalies renvoyées sous forme de dict affichées en brut | Libellé + détail lisibles |
| `streamlit_app.py` | « Nouvelle analyse » réanalysait aussitôt le même fichier | La zone de dépôt est vidée |
| `streamlit_app.py` | Client toujours « – » | Affiche `client` / `client_nom` s'il est extrait |
| `_fix_data.py` | Fournisseur inconnu remplacé par « AMK GROUP SARL » codé en dur | Nom laissé tel quel + message « à corriger à la main » |
| `_fix_data.py` | Le regex pouvait prendre « FACTURE » ou deux lignes collées comme fournisseur | Mots exclus, une seule ligne |
| `_fix_data.py` | **Toutes** les anomalies TVA marquées résolues, même non corrigées | Seulement celles des factures où HT + TVA = TTC |
| `_fix_data.py` | Taux 0.18 traité comme 0.18 % | Accepte 18 ou 0.18 |
| `_fix_data.py` | `import re` dans la boucle, pas de simulation | Import en tête, option `--dry-run` |
| `_cleanup.py` | Supprime des factures sans prévenir, rate celles à NULL | Liste d'abord, demande confirmation (`--yes` pour forcer), gère NULL |
| `_check.py` / `_cleanup.py` | Plantage si un montant est NULL | Affiche 0 |
| `_reset_for_build.py` | Recrée admin/**admin123** alors que `.env` dit **factureia2024** | Lit `APP_USERNAME` / `APP_PASSWORD` du `.env` (ou les demande) |
| `_reset_for_build.py` | Efface tout sans confirmation ; plante si une table manque | Confirmation, tables absentes ignorées |
| `_test_extract.py` | Chemin de facture codé en dur, `sys.path '.'` | Fichier passé en argument |

## Points non corrigés (fichiers non fournis)

- Les mots de passe sont hachés en **SHA-256 sans sel**. Pour l'améliorer, il faut modifier `core/database.py` et la fenêtre de login en même temps (je n'ai pas ces fichiers). J'ai gardé le même format pour que la connexion continue de marcher.
- `4GBEC9.pdf` est un billet de train allemand (TVA 19 % et 7 %, en euros). C'est un bon test pour vérifier que l'extracteur ne force pas 18 % et FCFA.

## Vérifications faites

- Tous les `.py` compilent.
- `streamlit_app.py` testé avec un faux résultat : HTML échappé, TVA 18 % calculée (18 000 FCFA sur 100 000 HT), anomalies lisibles.
- `_fix_data.py`, `_check.py`, `_cleanup.py`, `_reset_for_build.py` testés sur une base SQLite d'essai. Exemple : HT 20 032 026 (une date lue comme montant) devient 100 000, TVA −5 devient 18 000, « NCC : 123 » devient « KONAN SERVICES SARL ».
- Interface PyQt6 testée avec une base d'essai (24 factures fictives) : captures dans `captures/desktop_*.png`. Non testé : la compilation de l'exe.

## Utilisation

```
pip install -r requirements.txt
python _fix_data.py --dry-run      # voir les corrections sans rien écrire
python _fix_data.py
python _reset_for_build.py         # avant compilation
pyinstaller main.spec
streamlit run streamlit_app.py     # interface web
```

## Refonte de l'interface web (streamlit_app.py)

- Interface entièrement redessinée, sans emojis : palette de marque en dégradé #EC089E → #EF0F49, police Inter, chiffres en JetBrains Mono alignés.
- Barre supérieure avec logo vectoriel, page d'accueil en 3 étapes, en-tête de facture (numéro, fournisseur, dates, statut), bandeau des montants HT / TVA / TTC.
- Contrôle automatique HT + TVA = TTC, cartes Émetteur et Facture, points à vérifier, tableau des lignes, texte extrait repliable.
- Export CSV (séparateur `;`, s'ouvre directement dans Excel en français) et JSON.
- Zone de dépôt traduite en français ; barre de chargement sans faux pourcentage.
- `.streamlit/config.toml` : thème des boutons et composants natifs assorti. Gardez le dossier `.streamlit/` à côté de `streamlit_app.py`.
- Captures : `captures/web_vide.png` et `captures/web_resultat.png` (données fictives).

## Refonte de l'application de bureau (PyQt6)

Couleur de marque : dégradé **#EC089E → #EF0F49**, utilisé pour les boutons principaux, le logo, l'élément actif du menu, la carte « Total TTC » et les graphiques.

Remplacez vos dossiers `gui/`, `core/` et `utils/` ainsi que `main.py` et `main.spec` par ceux-ci.

- **Nouveaux fichiers** :
  - `gui/theme.py` : couleurs, police et feuille de style communes. Pour changer une couleur, c'est le seul fichier à modifier.
  - `gui/icons.py` : icônes vectorielles qui remplacent tous les emojis.
  - `gui/widgets.py` : composants réutilisables (cartes, boutons, badges, champs, graphiques).
  - `gui/fonts/` : police Inter (licence libre OFL, fournie).
- **Connexion et inscription** : un écran en deux parties, avec un panneau de marque à gauche et le formulaire à droite. L'inscription s'ouvre dans la même fenêtre.
- **Écran de démarrage** : carte blanche avec le logo, l'étape en cours et une barre de progression.
- **Fenêtre principale** :
  - Menu latéral sombre.
  - Pages Factures, Tableau de bord, Rapports, Assistant et Fournisseurs reconstruites.
  - Indicateurs clés en cartes et statuts en pastilles (« Conforme », « TVA à vérifier »).
  - Les graphiques s'adaptent à la largeur de la fenêtre : plus de barre de défilement horizontale.
- **Graphiques** (`core/aggregator.py`) :
  - Format plus compact et police Inter.
  - Montants abrégés (2,6 M) et mois en français (« Nov. 26 »).
  - Titres retirés de l'image, puisque la carte affiche déjà le titre.
- **Assistant** :
  - Les bulles de réponse affichent le gras correctement (avant, on voyait `**24**`).
  - Plus aucun emoji dans les réponses.
- **E-mail et PDF** : aux couleurs de la marque.

### Bugs corrigés au passage

- « Se souvenir de moi » enregistrait le mot de passe, simplement encodé en base64 et donc lisible par n'importe qui. Désormais, seul l'identifiant est mémorisé, et un ancien fichier est nettoyé automatiquement.
- Inscription : les touches Entrée étaient reconnectées à chaque redimensionnement de la fenêtre, ce qui envoyait le formulaire plusieurs fois.
- Rapports : le rapport était généré deux fois à chaque clic.
- `utils/database.py` était tronqué (il ne pouvait pas s'exécuter) et n'était utilisé nulle part. Il a été retiré ; supprimez-le aussi chez vous.
- `main.spec` inclut maintenant la police et les nouveaux modules (`gui.theme`, `gui.icons`, `gui.widgets`, `PyQt6.QtSvg`).

## Version 1.1 : nouvelle page de connexion et assistant Claude

### Page de connexion et d'inscription (`gui/auth_layout.py`)

- Nouvelle disposition :
  - fond sombre éclairé par le dégradé de la marque ;
  - au centre, une carte avec le formulaire à gauche et un aperçu du logiciel à droite (indicateur, graphique, factures contrôlées) ;
  - en fenêtre étroite, seule la carte du formulaire reste affichée.
- Captures : `captures/desktop_02_login.png`, `desktop_02b_login_etroit.png` et `desktop_03_register.png`.

### Assistant (`core/llm_assistant.py`)

- **Qui répond :**
  - Claude, si `ANTHROPIC_API_KEY` est renseignée dans `.env` ;
  - sinon Ollama, s'il est installé ;
  - sinon l'analyse locale, comme avant.
- **Ce que l'assistant reçoit :** à chaque question, un résumé chiffré de vos factures (totaux par devise, fournisseurs, mois, anomalies, dernières factures). Ces chiffres sont calculés par le logiciel, donc l'assistant ne les invente pas.
- **Mémoire :** l'assistant garde la mémoire des derniers échanges de la conversation.
- **Consignes réécrites :** ton de contrôleur de gestion, réponse directe puis explication et recommandation, montants au format ivoirien, jamais deux devises mélangées.
- **Affichage :**
  - la réponse s'écrit au fur et à mesure ;
  - les listes et le gras sont affichés correctement ;
  - le cadre « État » indique quel moteur répond.
- **Messages d'erreur clairs** pour une clé refusée, un crédit épuisé ou une absence d'Internet. Sans Internet, l'assistant bascule tout seul sur l'analyse locale.
- **Sécurité de la clé :** elle est lue dans `.env` et n'est jamais écrite dans le code ni dans l'exe.

### Installation

- Nouveaux fichiers `installer.bat`, `lancer.bat` et `INSTALLATION.md` (pas à pas).
- `requirements.txt` ajoute `anthropic`.
- `main.spec` inclut les nouveaux modules.

### Non testé

- Une vraie réponse de Claude : il faut votre clé. Le refus d'une clé invalide a bien été vérifié.
- Le fichier .bat sur Windows.


## Version 1.1.1 : l'assistant ne reste plus muet

Causes corrigées :

- **Réponse perdue ou application bloquée.**
  - Appuyer sur Entrée pendant qu'une réponse s'écrivait lançait une deuxième requête et détruisait la première en cours de route. Même problème pour le message d'accueil, qui était lancé deux fois à l'ouverture.
  - Désormais, chaque requête va jusqu'au bout, et une seule question est traitée à la fois.
- **Attente très longue sans message.**
  - Avant : jusqu'à 90 s × 3 tentatives pour Claude, puis 120 s pour Ollama.
  - Maintenant : 60 s et une seule nouvelle tentative. Ollama n'est sollicité que s'il est réellement lancé.
- **Erreurs silencieuses.** Toute erreur s'affiche maintenant dans la conversation avec sa cause : clé refusée, crédit épuisé, modèle introuvable, bibliothèque manquante, Internet coupé, modèle Ollama absent. Elle est aussi notée dans `data/assistant.log`.
- **Repli refusé par le compte.** Si l'option de repli automatique est refusée pour ce compte, l'assistant réessaie avec une requête simple.
- **Étape affichée sous la conversation**, par exemple « Connexion à Claude… ».

Nouveau : `diagnostic_assistant.bat` (`core/diagnostic.py`) vérifie toute la chaîne et envoie une question de test.


## Version 1.2 : l'assistant passe sur Groq

- **Fournisseur :** l'assistant utilise désormais **Groq** à la place d'Anthropic. Vous créez une clé gratuite sur console.groq.com et vous la collez dans `.env`, sur la ligne `GROQ_API_KEY=`.
- **Modèle :** par défaut `openai/gpt-oss-120b`. Si ce modèle n'est plus proposé par Groq, l'assistant essaie automatiquement `llama-3.3-70b-versatile`, puis des modèles plus légers. Vous pouvez imposer un modèle avec la ligne `GROQ_MODEL=` dans `.env`.
- **Aucune bibliothèque à installer :** Groq est appelé directement. La bibliothèque `anthropic` est retirée de `requirements.txt` et de `main.spec`.
- **Inchangé :** la réponse s'écrit au fur et à mesure. En cas de souci, le message d'erreur reste clair : clé refusée, limite gratuite atteinte, pas d'Internet. Sans clé ni Internet, l'assistant bascule sur Ollama puis sur l'analyse locale.
- **Diagnostic :** `diagnostic_assistant.bat` vérifie maintenant la clé Groq et envoie une question de test à Groq.

**Non testé avec le vrai service Groq**, car je n'ai pas de clé et mon environnement ne peut pas joindre api.groq.com. Le fonctionnement a été vérifié avec un serveur de test qui imite Groq : réponse en direct, clé refusée et changement automatique de modèle.


## Version 1.2.1 : la clé Groq s'ajoute depuis l'application

- **Bouton dans l'Assistant :** dans le cadre « État », le bouton **Ajouter ma clé Groq** ouvre une petite fenêtre. On colle la clé, on enregistre, et c'est actif tout de suite, sans redémarrer. La clé est vérifiée (elle doit commencer par `gsk_`) et nettoyée des espaces ou guillemets collés par erreur.
- **`.env` complété automatiquement :** au démarrage, les réglages ajoutés dans `.env.example` lors d'une mise à jour, comme `GROQ_API_KEY`, sont ajoutés au `.env` existant. Vos valeurs actuelles, comme le SMTP, ne sont jamais modifiées ni dupliquées. Un fichier nommé par erreur `.env.txt` est renommé en `.env`.
- **`configurer_groq.bat` :** même chose en ligne de commande, suivi d'un diagnostic.


## Version 1.3 : traitement des factures en moins de 5 secondes

Mesures sur des factures PDF d'exemple, avec 300 factures déjà en base :

| | Avant | Maintenant |
|---|---|---|
| Lecture d'une facture PDF | moins de 0,1 s | moins de 0,1 s |
| Lecture d'une photo de facture (4000 px) | environ 2,7 s (lue deux fois) | environ 0,7 s |
| Mise à jour du tableau après l'import | environ 10 s | environ 0,2 s |
| Import de 5 factures, affichage compris | environ 13 s | environ 1,6 s |

Ce qui ralentissait, et ce qui a changé :

- **Tableau « Factures enregistrées » (`gui/main_window.py`, `gui/widgets.py`).** Qt recalculait la largeur de toutes les colonnes à chaque cellule ajoutée. Plus vous aviez de factures, plus c'était long. Les tableaux sont maintenant remplis d'un seul bloc, puis les colonnes sont ajustées une seule fois.
- **Modèle de reconnaissance de noms (`core/extractor.py`).** À chaque import, l'application chargeait un modèle `transformers` (10 à 60 s, et un téléchargement d'environ 450 Mo la première fois). Il n'est plus chargé : le fournisseur est trouvé par les règles existantes. Pour le réactiver, ajoutez `FACTUREIA_NER=1` dans `.env`.
- **Fichier lu deux fois.** La vérification « est-ce une facture ? » puis l'extraction relisaient chacune le PDF ou l'image. Le texte est maintenant lu une seule fois.
- **Photos de factures.** Elles sont passées en niveaux de gris, redressées et réduites à 2000 px avant la lecture OCR. La lecture est limitée à 12 secondes par image.
- **PDF longs.** Seules les 15 premières pages sont lues, et la recherche du bloc FOURNISSEUR se fait sur la première page.
- **Détection d'anomalies (`core/anomaly_detector.py`).** Toute la base n'est plus relue après chaque facture enregistrée.
- **Durée affichée.** Pendant l'import, la barre d'état indique par exemple « facture_12.pdf traitée en 0,4 s ».


## Version 1.3.1 : calendrier des périodes plus lisible

Le calendrier qui s'ouvre depuis les champs de date (filtres « Toutes les dates » et « Période » des rapports) a été redessiné (`gui/widgets.py`, classe `PeriodCalendar`) :

- **Cases plus grandes** : chiffres de 14 px sur un calendrier de 372 × 368 px, au lieu de la petite grille par défaut.
- **Jour choisi** : case pleine aux couleurs de FactureIA, chiffre blanc en gras.
- **Aujourd'hui** : case entourée de rose.
- **Jours des mois voisins** : en gris clair, pour ne pas les confondre avec le mois affiché.
- **En français** : la semaine commence le lundi, les jours et les mois sont écrits en français, et le week-end n'est plus en rouge.
- **Navigation** : flèches nettes pour changer de mois ; le mois et l'année sont en gras.
- **Boutons en bas** : « Aujourd'hui » revient à la date du jour. Sur les filtres, « Toutes les dates » retire le filtre.
- **Ouverture** : un filtre sur « Toutes les dates » ouvre le calendrier sur le mois en cours, et non plus sur janvier 1900.

Aperçu : `captures/desktop_12_calendrier.png`.


## Version 1.3.2 : page Assistant épurée

- **Cadre « État » retiré** de la page Assistant : l'utilisateur ne voit plus le nom du modèle (`openai/gpt-oss-120b`) ni le bouton « Ajouter / Changer de clé Groq ».
- **Boutons « Questions » et « Extraction » retirés** en haut à droite. L'Assistant sert uniquement aux questions ; l'extraction se fait depuis la page Factures.
- **Messages d'attente neutres** : « Rédaction de la réponse » remplace « Connexion à Groq ».
- **La clé Groq se configure par l'administrateur** avec `configurer_groq.bat`, ou directement dans `.env`. `diagnostic_assistant.bat` reste disponible pour vérifier que tout fonctionne.

Aperçu : `captures/desktop_13_assistant.png`.


## Version 1.4 : nouvelle page de chargement

`gui/splash_screen.py` est entièrement refait. L'animation dure 2,8 s, à peu près comme l'ancien écran, et est dessinée par le code, sans image :

1. Sur un fond sombre avec un halo rose, le carré du logo apparaît en grandissant.
2. La feuille de la facture monte dans le carré, puis ses trois lignes se tracent l'une après l'autre.
3. Le logo glisse vers la gauche et le nom **Facture IA** s'écrit lettre par lettre (« IA » aux couleurs de la marque).
4. Le sous-titre apparaît. Une fine barre se remplit pendant toute l'animation, puis la fenêtre s'efface en fondu.

Le reste du démarrage ne change pas : la base de données est préparée pendant l'animation, puis la page de connexion s'ouvre.

Aperçu : `captures/desktop_14_chargement_etapes.png`, qui montre six étapes de l'animation.


## Version 1.4.1 : la connexion suit directement l'écran de démarrage

Avant, un moment vide apparaissait entre la fin de l'animation et la page de connexion, pour deux raisons :

- **Vérification d'Ollama.** Elle lançait la commande `ollama list`, qui peut prendre plusieurs secondes, et seulement après la fermeture de l'écran de démarrage. Elle tourne maintenant en arrière-plan dès le lancement, pendant l'animation.
- **Page de connexion construite trop tard.** Elle n'était construite qu'une fois l'écran de démarrage fermé. Elle est maintenant préparée pendant l'animation, dès que le nom « Facture IA » est écrit.

Le passage se fait maintenant en fondu : la page de connexion s'affiche sous l'écran de démarrage, qui s'efface par-dessus. Résultat mesuré : la connexion est visible à 2,7 s, et l'écran de démarrage a disparu à 3,0 s, sans aucun creux.

Autre changement : l'installation d'Ollama n'est plus proposée au démarrage quand une clé Groq est configurée, car l'assistant n'en a alors pas besoin.


## Version 1.4.2 : le tableau de bord s'ouvre sans fenêtre vide ni invite de commandes

- **Fenêtre d'invite de commandes (`utils/ollama_setup.py`).** La vérification d'Ollama lançait la commande `ollama list` sans masquer sa fenêtre. Windows ouvrait donc une fenêtre noire d'invite de commandes. Toutes les commandes Ollama (`list`, `serve`, `pull`) sont maintenant lancées de façon invisible.
- **Écran vide entre la connexion et le tableau de bord (`main.py`, `gui/login_window.py`).** Avant, la page de connexion se fermait, puis le tableau de bord était construit, ce qui laissait plusieurs secondes de vide. Maintenant :
  - le tableau de bord est construit pendant la vérification du mot de passe ;
  - il s'affiche, puis la page de connexion se ferme. Les deux fenêtres se relaient directement.
- Même ordre après une déconnexion puis une reconnexion (`gui/main_window.py`).

Pour éviter toute fenêtre de commandes, lancez FactureIA avec `lancer.bat` ou `FactureIA.exe`, et non avec `python main.py`.
