# Installer FactureIA (Windows)

Comptez une dizaine de minutes la première fois.

## 1. Préparer le dossier

1. Faites un clic droit sur `FactureIA.zip`, puis choisissez **Extraire tout**. Choisissez un dossier simple, par exemple `C:\FactureIA`.
2. Si vous aviez une ancienne version, copiez son dossier `data\` dans le nouveau dossier avant le premier lancement. FactureIA le reprend automatiquement (voir « Où sont mes données ? »).

## 2. Installer Python (une seule fois)

1. Téléchargez **Python 3.13** sur https://www.python.org/downloads/ (les versions 3.12 à 3.15 fonctionnent aussi).
2. Pendant l'installation, cochez **Add python.exe to PATH**, puis cliquez sur **Install Now**.

## 3. Créer la clé Groq de l'assistant (gratuit, recommandé)

C'est elle qui permet à l'assistant de rédiger de vraies réponses.

1. Allez sur https://console.groq.com et créez un compte. Vous pouvez vous connecter avec Google. Aucune carte bancaire n'est demandée.
2. Dans le menu de gauche, cliquez sur **API Keys**, puis sur **Create API Key**. Donnez-lui un nom, par exemple « FactureIA ».
3. Copiez la clé tout de suite : elle commence par `gsk_` et ne sera plus affichée ensuite.

Sans clé, l'application fonctionne quand même : l'assistant donne alors des réponses calculées, plus courtes.

## 4. Installer l'application

Double-cliquez sur **`installer.bat`**.

- Il installe tout ce qu'il faut.
- Il crée aussi le fichier `.env`. Vous n'avez rien à y écrire : la clé Groq s'ajoute avec `configurer_groq.bat` (étape 5) et l'adresse d'envoi des e-mails se règle dans l'application (étape 7).

## 5. Lancer FactureIA

Double-cliquez sur **`lancer.bat`**.

**Ajouter la clé Groq :** double-cliquez sur **`configurer_groq.bat`** dans le dossier de FactureIA, collez la clé (clic droit dans la fenêtre) et appuyez sur Entrée. Relancez ensuite FactureIA. Les utilisateurs de l'application ne voient ni la clé ni le nom du modèle.

## 6. Premier lancement : le compte administrateur

Au tout premier lancement, FactureIA affiche **« Compte administrateur »**. Choisissez un identifiant et un mot de passe d'au moins 8 caractères, avec des lettres et des chiffres. Notez-le : il n'existe plus de compte `admin` par défaut.

- Les autres personnes n'ont plus de bouton « Créer un compte ». L'administrateur crée leurs comptes dans **Comptes utilisateurs** (barre de gauche).
- Si vous reprenez une ancienne base où le compte `admin` a encore le mot de passe `admin123`, FactureIA vous demande d'en choisir un nouveau à la connexion.
- Chacun peut changer son mot de passe avec **Mot de passe** (barre de gauche).

**Mot de passe administrateur oublié ?** Double-cliquez sur **`reinitialiser_admin.bat`** dans le dossier de FactureIA. La fenêtre affiche la liste des comptes : appuyez sur Entrée pour garder le compte proposé, ou tapez son numéro. Tapez ensuite deux fois un nouveau mot de passe (rien ne s'affiche pendant la saisie, c'est normal). Ce compte devient administrateur.

## 7. Envoyer les rapports par e-mail

Réglage à faire une fois, avec le compte administrateur.

**Créer un mot de passe d'application Gmail** (votre mot de passe Gmail habituel ne fonctionnera pas) :

1. Connectez-vous au compte Gmail qui enverra les rapports. Un compte dédié, par exemple `compta.votreentreprise@gmail.com`, est préférable à votre boîte principale.
2. Activez la **validation en 2 étapes** : https://myaccount.google.com/signinoptions/two-step-verification
3. Ouvrez https://myaccount.google.com/apppasswords, tapez un nom (« FactureIA ») et cliquez sur **Créer**.
4. Google affiche 16 lettres : copiez-les.

**Dans FactureIA :**

1. Barre de gauche : cliquez sur **Envoi des e-mails**.
2. Messagerie : **Gmail** (le serveur `smtp.gmail.com` et le port `587` se remplissent seuls).
3. Adresse e-mail d'envoi : l'adresse Gmail de l'étape 1.
4. Mot de passe d'application : collez les 16 lettres (les espaces sont acceptés).
5. Cliquez sur **Tester**. Si « Connexion réussie » s'affiche, cliquez sur **Enregistrer**.

Ensuite, dans **Rapports**, le bouton **Envoyer au comptable** envoie le PDF du mois.

Le mot de passe est rangé dans le **Gestionnaire d'identification de Windows**, protégé par votre session Windows. Il n'est écrit ni dans `.env`, ni dans la base, ni dans l'exe. Pour le retirer : Panneau de configuration, **Gestionnaire d'identification**, **Informations d'identification Windows**, entrée **FactureIA**.

Outlook / Hotmail et Orange CI sont aussi proposés dans la liste. Pour une autre messagerie, choisissez **Autre** et indiquez le serveur et le port donnés par votre fournisseur.

## Où sont mes données ?

Depuis la version 1.4, vos factures, la base et les rapports sont dans votre profil Windows :

```
%LOCALAPPDATA%\FactureIA\data
```

(collez ce chemin dans la barre d'adresse de l'Explorateur). Ce dossier n'est accessible qu'à votre compte Windows et n'est pas touché quand vous remplacez FactureIA par une nouvelle version. Au premier lancement de la 1.4, l'ancien dossier `data\` situé à côté de l'application y est recopié automatiquement. L'original n'est pas effacé : supprimez-le vous-même une fois que tout est vérifié.

Pour sauvegarder vos données, copiez ce dossier.

## En cas de problème

**L'assistant ne répond pas ?** Double-cliquez sur **`diagnostic_assistant.bat`**. Il vérifie le fichier `.env`, la clé, la bibliothèque et Internet, puis envoie une question de test à Groq. Il indique ensuite précisément ce qui bloque. Si le problème persiste, envoyez une capture de cette fenêtre.


| Message | Solution |
|---|---|
| « Aucun fichier .env » | Windows a peut-être nommé le fichier `.env.txt`. Renommez-le en `.env` (dans l'Explorateur, menu **Affichage**, cochez **Extensions de noms de fichiers**). |
| « Identifiant ou mot de passe refusé par le serveur » (e-mail) | Pour Gmail, utilisez le mot de passe d'application (16 lettres), pas le mot de passe du compte. Vérifiez que la validation en 2 étapes est active. |
| « Le serveur a coupé la connexion » / « Connection unexpectedly closed » | Le plus souvent, un antivirus (Avast, AVG, Kaspersky, ESET…) bloque l'envoi. Désactivez quelques minutes sa protection « e-mail » (ou « analyse des e-mails sortants »), puis cliquez sur **Tester** dans **Envoi des e-mails**. Vous pouvez aussi essayer avec le partage de connexion de votre téléphone pour vérifier si c'est le réseau. FactureIA essaie automatiquement les ports 587 et 465. |
| L'envoi échoue toujours | Double-cliquez sur **`diagnostic_email.bat`** : il teste chaque étape (réseau, chiffrement, identification) et peut envoyer un e-mail de test. Copiez tout le texte de la fenêtre et envoyez-le : le mot de passe n'y apparaît pas. |
| « Impossible de joindre le serveur d'envoi » | Vérifiez Internet, puis le serveur et le port (587 en général). Un pare-feu d'entreprise peut bloquer l'envoi. |
| « Coffre-fort Windows indisponible » | Relancez `installer.bat` : il installe la bibliothèque `keyring`. |
| « metadata-generation-failed » ou « L'installation a échoué » | Supprimez le dossier `.venv` dans le dossier de FactureIA, puis relancez `installer.bat`. Si l'erreur revient, installez Python 3.13 et recommencez. |
| « Python est introuvable » | Réinstallez Python en cochant **Add python.exe to PATH**. |
| « La clé Groq est refusée » | Vérifiez la clé dans `.env` (elle commence par `gsk_`, sans espace ni guillemet), puis relancez. |
| « Limite d'utilisation gratuite » | La formule gratuite de Groq limite le nombre de questions par minute et par jour. Patientez un peu. |
| L'assistant donne des réponses courtes | La clé est absente ou il n'y a pas d'Internet : l'analyse locale prend le relais. |

## Créer le fichier FactureIA.exe (facultatif)

1. Faites d'abord les étapes 1 à 4 (`installer.bat` doit avoir réussi).
2. Double-cliquez sur **`construire_exe.bat`** et attendez 5 à 10 minutes, sans fermer la fenêtre.
3. À la fin, le dossier `dist\FactureIA` s'ouvre : double-cliquez sur **`FactureIA.exe`**. Vous pouvez créer un raccourci sur le Bureau (clic droit, **Envoyer vers**, **Bureau**).
4. Pour installer FactureIA sur un autre PC, donnez le fichier **`livraison\FactureIA_exe.zip`**. Il ne contient ni votre clé Groq, ni vos factures, ni vos comptes. Le fichier `LISEZMOI.txt` qu'il contient explique l'installation.

L'exe utilise les mêmes données que la version lancée avec `lancer.bat` (`%LOCALAPPDATA%\FactureIA\data`). `FactureIA.exe` doit rester dans son dossier, à côté du dossier `_internal`.

**Important :** ne partagez jamais le fichier `.env`, car il contient votre clé Groq.
