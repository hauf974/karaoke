# Projet : application de karaoké LTN (karaoke.ltn.re)

Application web de karaoké pour le bar LTN. Elle remplace un fournisseur externe peu fiable par une bibliothèque locale, construite au fil des soirées à partir de vidéos YouTube. Le cahier des charges complet est dans `CAHIER_DES_CHARGES.md`, à la racine du dépôt. Ce fichier-ci donne les règles de travail.

## Règles impératives

1. **Avant tout travail, vérifier l'accès au dépôt GitHub** (voir la section suivante). Si la vérification échoue, s'arrêter et prévenir Arnaud.
2. **Aucun secret dans le dépôt**, ni dans l'historique git, ni dans ce fichier (voir la section Secrets).
3. **Lire `CAHIER_DES_CHARGES.md` au début de chaque session.** Ne jamais s'écarter de ses décisions sans le demander à Arnaud.
4. **Diagnostic d'abord, changements chirurgicaux.** Pas de réécriture large quand une modification ciblée suffit.
5. **Ne jamais toucher au serveur de production ni aux autres applications** sans demande explicite d'Arnaud. Le développement se fait sur le serveur de dev.

## Dépôt GitHub

- URL : https://github.com/hauf974/karaoke
- Propriétaire : hauf974
- Le dépôt est la seule source de vérité du code. Aucun autre dépôt ne doit être créé.

## Vérification de l'accès au dépôt (obligatoire, à chaque début de session)

Exécuter ces vérifications dans l'ordre, avant de lire ou d'écrire du code :

```bash
git rev-parse --is-inside-work-tree      # on est bien dans un clone
git remote -v                            # origin doit pointer vers hauf974/karaoke
git ls-remote --heads origin             # accès en lecture
git fetch origin                         # récupération des dernières modifications
gh repo view hauf974/karaoke --json viewerPermission   # si gh est installé : WRITE ou ADMIN attendu
git status                               # état de l'arbre de travail
```

Vérifier aussi que `CAHIER_DES_CHARGES.md` existe à la racine. S'il manque, le dire à Arnaud et attendre.

Quand le dépôt local contient au moins un commit, tester l'accès en écriture sans rien publier :

```bash
git push --dry-run origin HEAD
```

Si le dépôt distant est vide, l'accès en écriture est vérifié au premier push, qui contient uniquement `CLAUDE.md`, `CAHIER_DES_CHARGES.md`, `.gitignore` et `.env.example`.

**Si une vérification échoue :**
- S'arrêter immédiatement et ne rien développer.
- Indiquer à Arnaud la commande qui a échoué et la nature de l'erreur, sans recopier de jeton ni de clé.
- Ne pas contourner : pas de jeton dans l'URL du remote, pas de nouveau dépôt, pas de copie du code ailleurs.
- Ne pas demander à Arnaud de coller un secret dans la conversation. L'authentification se configure sur le serveur de dev, en dehors du dépôt (clé SSH, `gh auth login` ou gestionnaire d'identifiants git).

## Secrets

- **Aucun secret dans le dépôt** : ni mot de passe, ni jeton, ni clé, ni identifiant, ni contenu de `.env`, que ce soit dans le code, les tests, la documentation, les exemples, les logs ou l'historique git.
- Les identifiants de `/admin` et `/remote`, les jetons Telegram, les paramètres de messagerie et tout autre secret sont lus depuis des variables d'environnement, définies dans un fichier `.env` **jamais commité**.
- Fournir un fichier `.env.example` ne contenant que des noms de variables et des valeurs fictives (par exemple `CHANGE_ME`).
- Créer `.gitignore` dès le jalon 0, avec au minimum : `.env`, `*.env`, la bibliothèque audio, la base SQLite et ses fichiers WAL, les clés (`*.pem`, `*.key`), `__pycache__/`, `node_modules/`, les dossiers de build et de logs.
- Au jalon 0, installer un contrôle de détection de secrets avant commit (par exemple un hook pre-commit avec gitleaks). Avant chaque commit, relire `git diff --cached`.
- Ne jamais lire, copier ni afficher les clés SSH ou les jetons GitHub d'Arnaud. Ne jamais afficher le contenu de `.env` dans la conversation.
- Si un secret a été commité par erreur : s'arrêter, prévenir Arnaud, considérer le secret comme compromis (il doit être changé). Ne pas réécrire l'historique ni forcer un push sans son accord explicite.

## Résumé du projet

- **Modes** : animateur (pilotage complet par la télécommande `/remote`) et autonome supervisé (QR code, clients qui ajoutent des titres, file triée automatiquement). L'administration est sur `/admin`.
- **Pipeline d'import** : yt-dlp, normalisation à moins 12 LUFS, séparation voix et instrumental (Demucs), paroles, synchronisation. Un paramètre d'administration choisit le lieu de traitement : serveur, ou import local depuis un PC plus puissant avec envoi vers le serveur.
- **Affichage** : paroles sur trois lignes avec contour, fond animé coloré, aucune image de clip, bandeau d'annonces en texte, QR code en mode autonome.
- **Technologie** : backend Python avec FastAPI et WebSockets, SQLite en mode WAL, front TypeScript avec React et Vite, conteneur worker séparé pour les imports, Docker Compose.
- **Serveur de production** : processeur i5 de 6e génération, 8 Go de RAM, environ 20 % de CPU utilisés en soirée, environ 5 Go libres. Les traitements lourds sont plafonnés, exécutés un par un, à priorité basse.
- **Intégration** : même organisation que les autres applications du serveur (Docker Compose, reverse proxy habituel), sauvegardée par les scripts existants. Aucun outil installé en local sur le serveur, tout est dans les conteneurs.

## Méthode de travail

- Le développement suit les jalons 0 à 5 de la section 14 du cahier des charges. **Un jalon par session.** Annoncer le jalon en cours au début de la session.
- Une branche par jalon (par exemple `jalon-1-pipeline`). Fusion dans la branche par défaut uniquement après validation d'Arnaud.
- Des tests automatiques pour chaque jalon, une démonstration à la fin, un commit par étape cohérente. Messages de commit en français, courts et précis.
- Jamais de `git push --force`, de `git reset --hard` sur du travail non sauvegardé ni de réécriture d'historique sans demande explicite.
- Pas de déploiement en production sans demande explicite d'Arnaud, et toujours après un diagnostic de l'état du serveur.
- En fin de session, mettre à jour la section « Jalon en cours » ci-dessous (sans aucun secret).

## Langue et typographie

- Textes visibles par les utilisateurs, documentation et messages de commit : en français irréprochable, avec tous les accents.
- Ne jamais utiliser de tiret semi-cadratin, ni dans les textes de l'interface, ni dans la documentation, ni dans les commentaires.
- Noms de variables, de fonctions et de fichiers : en anglais.

## Jalon en cours

- Jalon 0 (socle) : fusionné dans `main`.
- Jalon 1 (pipeline d'import) : fusionné dans `main`. Tests au vert (83 web, 55 worker), plus les tests des outils. La démo de bout en bout n'a pas pu être validée sur le serveur de dev (3,8 Go de RAM : Demucs y swappe, pic mesuré environ 2,2 Go dans le conteneur). Une mesure complète sur une machine plus puissante reste à consigner avec `tools/measure_import.py`.
- Jalon 2 (demandes et worker local assisté) : fusionné dans `main`. Tests au vert (135 web, 59 worker, 26 tools). Modèle `ImportJob` étendu (canal, agent, verrou, tentatives), table `local_agents`, routes `/api/admin/local-agents` (enregistrement, heartbeat 10 s, prise atomique, verrou 10 min, hors ligne à 5 min), upload avec `job_id`, tâche de maintenance toutes les 60 s, `processing_location` à `local` par défaut, service `worker` du compose dans le profil `server-processing`, agent `tools/local_worker.py`, sections Demandes et Agents dans /admin. Le crochet `on_step` de l'orchestrateur sert à renouveler le verrou à chaque étape.
- Démonstration du bloc G (3 demandes artiste + titre, Kevin MacLeod, agent dans un conteneur limité à 3 Go sur le serveur de dev de 3,8 Go, qui hébergeait aussi le web) : les trois pistes sont arrivées en bibliothèque, toutes en `lyrics_missing` (LRCLIB ne connaît pas ces titres). Temps par étape : téléchargement 5 à 12 s, normalisation 13 à 19 s, paroles 2 à 5 s, séparation Demucs 2 899 s, 3 744 s et 7 694 s (swap permanent, voir le jalon 1). Pic mémoire de l'agent : environ 2,4 Go. Ces temps de séparation ne sont pas représentatifs : la démonstration sur un PC d'administration avec au moins 4 Go libres reste à faire pour mesurer le temps nominal. Les signes de vie ont subi des délais d'attente à cause du swap, sans conséquence (le verrou est tenu par `renew-lock`). Arrêt par SIGTERM : l'agent termine l'étape, se désenregistre, la liste des agents est vide.
- Non vérifié en réel : le `kill -9` de l'agent (la remise en file à 5 minutes est couverte par les tests de `requeue_expired_jobs`). Interface `/admin` jamais ouverte dans un navigateur par Claude : seul le build Vite a été vérifié.
- Jalon 3 (bibliothèque, recherche et lecture) : à préparer. Voir `TODO.md` à la racine pour la relance, et la section 14.4 du cahier des charges pour le périmètre.

### Décisions prises pendant le jalon 1

- Séparation : Demucs 4.1 charge `mdx_extra_q` depuis Hugging Face (cache `/opt/hf` dans l'image, mode hors ligne à l'exécution). Le modèle quantisé exige `diffq`.
- Prise d'une tâche par le worker : un seul `UPDATE ... RETURNING` atomique, au lieu de `BEGIN IMMEDIATE`. Au démarrage, les jobs `running` repassent en `pending`.
- Un import dont les paroles sont absentes ou non synchronisées donne un job et une piste en statut `lyrics_missing` (pas une erreur).
- Dates : stockées en UTC et toujours restituées avec fuseau (type `UTCDateTime`).
- Envoi de bundle : `ffprobe` est installé dans l'image web pour valider codec et durée. Un titre déjà présent est refusé (409), le remplacement revient à l'administrateur (jalon 5).
- Mesure : `tools/measure_import.py` échantillonne la mémoire avec `docker stats` (pas de lecture de `/proc`).
- Un 403 YouTube transitoire a été vu une fois, sans nouvelle tentative automatique.
- Les paroles brutes (`lyrics.txt`) ne sont pas envoyées par `tools/local_import.py`.

### Décisions prises pendant le jalon 2

- L'agent local se signale au serveur avec un UUID qu'il génère lui-même, pas une clé d'API, et s'authentifie avec le mot de passe d'administration (session cookie). Heartbeat toutes les 10 secondes. Hors ligne au bout de 5 minutes sans signe de vie.
- Un verrou par demande (`locked_until`, 10 minutes de vie), rafraîchi à chaque étape par `renew-lock`. Une tâche de maintenance toutes les 60 s remet en `pending` les demandes dont le verrou a expiré ou dont l'agent est hors ligne.
- `processing_location` passe à `local` par défaut. Le service `worker` du compose part dans le profil `server-processing` : `docker compose up` ne le démarre pas, `docker compose --profile server-processing up` oui.
- `POST /api/admin/library/upload` accepte un champ de formulaire optionnel `job_id` qui rattache le bundle à la demande qu'un agent traitait.
- Migrations : pas d'Alembic. `apply_schema_migrations(engine)` tourne au lifespan, lit les colonnes avec `inspect()` et ajoute les manquantes (`ALTER TABLE ADD COLUMN`). Idempotent.
- Tests des outils (`tools/`) : exécutés dans le conteneur `worker`, avec `PYTHONPATH=/repo/backend:/repo/worker` et le dépôt monté en lecture seule.

### Décision structurante prise le 1er décembre 2026

Hypothèse de pire cas retenue pour la suite : **l'import automatique ne fonctionnera pas sur le serveur de prod**. Les demandes de chansons sont stockées sur le serveur et traitées par un agent local `tools/local_worker.py` qui tourne sur le PC utilisé pour ouvrir /admin. Le conteneur worker du serveur reste présent mais désactivé par défaut. Voir la section 6 du cahier des charges.

### Décisions prises pendant le jalon 0

qui s'écartent du cahier des charges

- Section 10 du cahier des charges : identifiant + mot de passe pour `/admin` et `/remote`. Décidé à l'implémentation de simplifier en **mot de passe seul**, pour que la télécommande d'animateur et l'administration se connectent en une étape. Les variables `ADMIN_USER` et `REMOTE_USER` ont disparu, seules `ADMIN_PASSWORD_HASH` et `REMOTE_PASSWORD_HASH` subsistent.
