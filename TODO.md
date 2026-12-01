# Jalon 2 : demandes de chansons et worker local assisté

Document de travail pour une session Claude Code. Il contient tout le contexte, les décisions prises avec Arnaud, les blocs à livrer, les critères d'acceptation et la vérification finale. Lire ce fichier en entier avant d'écrire la moindre ligne de code.

## Pour commencer la session

1. **Lire `CLAUDE.md` à la racine** : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. Exécuter les vérifications d'accès au dépôt avant tout code.
2. **Lire `CAHIER_DES_CHARGES.md`**, et en particulier les sections 5, 6, 9, 10, 11 et 12 (le flux de demandes et le traitement local assisté y sont décrits en détail). Ne jamais s'écarter de ses décisions sans demander à Arnaud.
3. **Lire ce fichier en entier.**
4. Cette branche est `jalon-2-demandes`. Elle a déjà été préparée, elle descend de `jalon-1-pipeline` et contient les mises à jour du cahier des charges. Vérifier avec `git branch --show-current`. Ne pas partir de `main` : le code du pipeline du jalon 1 n'y est pas encore fusionné.
5. En fin de session, mettre à jour la section « Jalon en cours » de `CLAUDE.md` (sans secret).

## Contexte

L'application de karaoké LTN remplace un fournisseur externe peu fiable par une bibliothèque locale, construite au fil des soirées à partir de vidéos YouTube.

Les jalons 0 (socle) et 1 (pipeline d'import) sont livrés :

- Jalon 0 : docker compose, backend FastAPI, base SQLite WAL, front React, /admin et /remote protégés par mot de passe bcrypt. Fusionné dans `main`.
- Jalon 1 : conteneur worker avec le pipeline complet (yt-dlp, loudnorm, Demucs mdx_extra_q, LRCLIB), routes d'administration (`/api/admin/imports`, `/api/admin/library`, `/api/admin/settings`), section Import du front, CLI `tools/local_import.py` qui envoie un bundle unique au serveur. Livré sur la branche `jalon-1-pipeline`, pas encore fusionné dans `main`. La branche actuelle (`jalon-2-demandes`) en descend, donc tout ce code est déjà présent ici.

**Décision structurante prise à la fin du jalon 1** : le pipeline exige environ 2,2 Go de RAM au pic, ce que le serveur de prod (8 Go, environ 5 Go libres en soirée) ne peut pas garantir. Hypothèse retenue : **l'import automatique ne tournera pas sur le serveur de prod**. Les demandes sont stockées côté serveur, le traitement a lieu sur le PC utilisé pour ouvrir /admin, et un agent local (nouveau, `tools/local_worker.py`) renvoie les fichiers finis au serveur.

Issue du jalon 2 : `docker compose up` démarre le web (le worker du serveur reste au repos par défaut). L'administrateur crée des demandes depuis `/admin` ; depuis le même PC, il lance `tools/local_worker.py` dans un terminal ; les chansons arrivent une par une dans la bibliothèque sans intervention supplémentaire.

## Décisions déjà prises avec Arnaud (ne pas re-poser ces questions)

- **Stockage des demandes** : extension de la table existante `import_jobs`. On y ajoute les colonnes de gestion des agents et le canal d'origine. L'ancien modèle `ImportJob` reste, on ne renomme pas le fichier Python pour ne pas casser le worker du jalon 1.
- **Agents locaux** : identifiés par un UUID généré par l'agent lui-même, stocké dans une nouvelle table `local_agents`. Un agent envoie un heartbeat toutes les 10 secondes. Sans heartbeat pendant 5 minutes, il est considéré hors ligne et la demande qu'il traitait repasse en `pending`.
- **Authentification de l'agent** : il se connecte avec le mot de passe d'administration, en réutilisant la session cookie existante (`POST /api/admin/login` puis tout le reste avec le cookie).
- **Worker du serveur** : désactivé par défaut. Le paramètre d'administration `processing_location` passe à `local` par défaut. Le service `worker` du compose part dans un profil Docker Compose explicite, à ne démarrer que sur demande.
- **Canal d'origine** : enum `channel` dans `import_jobs` avec `admin`, `animator`, `client`, `batch`. Au jalon 2, on n'instancie que `admin` (les routes `/remote` et le mode autonome arrivent plus tard).
- **Pas de WebSocket pour la page Demandes** : polling toutes les 5 secondes, cohérent avec le jalon 1.
- **Le bundle envoyé reste celui du jalon 1** (vocal.opus, instrumental.opus, metadata.json, lyrics.lrc optionnel). On ajoute dans la route d'upload un paramètre optionnel `job_id` qui permet à l'agent de lier la piste à la demande qu'il traitait.
- **Pas d'Alembic** : les nouvelles colonnes et la nouvelle table sont créées au démarrage par `Base.metadata.create_all()`. La base de dev et la base de prod n'ayant pas encore été ouvertes avec des données réelles, un `ALTER TABLE ADD COLUMN` manuel suffit pour les anciennes bases éventuelles. Le code d'initialisation applique ces `ALTER` à la main dans une petite fonction `apply_schema_migrations(engine)`, idempotente, qui lit les colonnes existantes via `inspect()` et ajoute les manquantes.

## Branche et méthode

- Branche : `jalon-2-demandes` (déjà créée, descendante de `jalon-1-pipeline`).
- **Un commit par bloc** listé plus bas, messages en français, sans tiret semi-cadratin.
- Hook pre-commit gitleaks exécuté à chaque commit. `app.env`, la bibliothèque, la base et ses fichiers WAL restent ignorés.
- Jamais de `git push --force`, de `git reset --hard` sur du travail non sauvegardé, de réécriture d'historique. Pas de déploiement en prod. Pas de modification des mots de passe stockés.
- **Avant chaque commit**, relire `git diff --cached`. Vérifier qu'aucun secret, aucun chemin de fichier d'une autre machine, aucun fichier binaire volumineux n'y figure.
- Pas de dépôt tiers, pas de service tiers : seul GitHub `hauf974/karaoke` est le remote autorisé.
- Tests Python : exécutés dans les conteneurs via `docker compose run --rm --no-deps -T web pytest -q` et `... worker pytest -q`. Ne jamais tenter d'installer les paquets sur l'hôte.
- Ne jamais passer un vrai import YouTube en test automatique (bande passante, instabilité, 403 YouTube possibles).

## Arborescence ajoutée ou modifiée

```
docker-compose.yml                       (profil docker pour le worker serveur)
backend/
├── app/
│   ├── db.py                            (ajout : apply_schema_migrations)
│   ├── models/
│   │   ├── imports.py                   (ajout de colonnes channel, agent, lock)
│   │   └── agents.py                    (nouveau : LocalAgent)
│   └── routes/
│       ├── admin_imports.py             (ajout du canal au payload de création)
│       ├── admin_library.py             (upload accepte un job_id)
│       └── admin_agents.py              (nouveau : enregistrement, heartbeat, claim)
worker/
└── worker/loop.py                       (lit processing_location, reste au repos par défaut)
tools/
├── local_worker.py                      (nouveau : boucle agent)
└── test_local_worker.py                 (nouveau : tests unitaires de la boucle)
frontend/
└── src/routes/
    ├── RequestsSection.tsx              (remplace ImportSection : demandes et actions)
    └── AgentsSection.tsx                (nouveau : liste agents, bouton copier commande)
```

## Blocs de travail

Un commit par bloc, dans cet ordre. Cocher la case à la fin de ce document au fil de l'avancement.

### Bloc A : modèle de données (demandes et agents)

- Dans `backend/app/models/imports.py`, ajouter au modèle `ImportJob` :
  - `channel` : enum string avec les valeurs `admin`, `animator`, `client`, `batch`. Valeur par défaut `admin`. Indexée.
  - `assigned_agent_id` : string (UUID), nullable, index. Référence libre, pas de ForeignKey formelle (l'agent peut disparaître sans casser la demande).
  - `locked_until` : UTCDateTime, nullable, index. Date d'expiration de l'assignation.
  - `attempts` : int, défaut 0.
- Nouveau fichier `backend/app/models/agents.py` avec une classe `LocalAgent` :
  - `id` (string, PK) : UUID fourni par l'agent.
  - `name` (string) : hostname ou libellé choisi par l'agent.
  - `first_seen`, `last_seen` (UTCDateTime).
- Exposer `LocalAgent` dans `backend/app/models/__init__.py`.
- Dans `backend/app/db.py`, ajouter `apply_schema_migrations(engine)` : lire les colonnes de `import_jobs` avec `sqlalchemy.inspect`, exécuter les `ALTER TABLE ... ADD COLUMN ...` manquants. Appeler cette fonction depuis le lifespan FastAPI, après `initialise_schema(engine)`.
- **Tests pytest (backend)** : création d'un `ImportJob` avec canal par défaut, écriture et relecture d'un `LocalAgent`, idempotence de `apply_schema_migrations` sur une base déjà à jour.

**Critère d'acceptation.** `docker compose up` crée la table `local_agents` et les nouvelles colonnes. La suite `docker compose run --rm --no-deps -T web pytest -q` passe. Commit : « Jalon 2 bloc A : modèle de demandes avec canal et agents locaux ».

### Bloc B : routes d'enregistrement et de heartbeat des agents

- Nouveau fichier `backend/app/routes/admin_agents.py`, derrière `require_admin` :
  - `POST /api/admin/local-agents/register` : body `{id: str, name: str}`. Crée ou met à jour l'agent, pose `last_seen=now`.
  - `PUT /api/admin/local-agents/{id}/heartbeat` : met à jour `last_seen`. Retourne 404 si l'agent n'est pas enregistré.
  - `POST /api/admin/local-agents/{id}/unregister` : supprime l'agent. Libère toute demande qui lui était assignée (`assigned_agent_id=NULL`, `locked_until=NULL`, `status='pending'`).
  - `GET /api/admin/local-agents` : liste, avec un champ calculé `online` : vrai si `last_seen` remonte à moins de `AGENT_OFFLINE_SECONDS` (constante, 300 s). Trier par `last_seen DESC`.
- Monter ce routeur dans `backend/app/main.py`.
- **Tests pytest (backend)** : enregistrement, heartbeat, désenregistrement, libération des demandes à la désinscription, détection en ligne et hors ligne (monkeypatch de `datetime.now`).

**Critère d'acceptation.** Un agent peut se signaler, envoyer un heartbeat, se désinscrire. La suite backend passe. Commit : « Jalon 2 bloc B : enregistrement et heartbeat des agents locaux ».

### Bloc C : prise et complétion de demandes par un agent

- Dans `backend/app/routes/admin_agents.py`, ajouter :
  - `POST /api/admin/local-agents/{id}/claim-next` : `UPDATE ... RETURNING` atomique qui prend la plus ancienne demande en `pending`, lui pose `status='running'`, `assigned_agent_id=id`, `locked_until=now + 10 minutes`, `attempts=attempts+1`, et met à jour `last_seen`. Retourne la demande au format JSON, ou `204 No Content` si rien à prendre. L'agent doit être enregistré (sinon 404).
  - `PUT /api/admin/local-agents/{id}/jobs/{job_id}/renew-lock` : rafraîchit `locked_until` à `now + 10 minutes` et `last_seen` à now. L'agent envoie cet appel à chaque début d'étape pour tenir la demande.
  - `PUT /api/admin/local-agents/{id}/jobs/{job_id}/fail` : body `{error_message: str}`. Passe la demande en `error`, nettoie `assigned_agent_id` et `locked_until`.
- Dans `backend/app/routes/admin_library.py`, étendre `POST /api/admin/library/upload` :
  - Nouveau champ de formulaire optionnel `job_id` (string, numérique). Si présent, le job correspondant doit exister : à la fin de l'upload, passer son statut à `done` (ou `lyrics_missing` si le bundle n'a pas de `lyrics.lrc`), lui attribuer `track_id`, nettoyer `assigned_agent_id` et `locked_until`.
- Nouvelle fonction de maintenance (simple, appelée par un `asyncio.create_task` lancé dans le lifespan) : toutes les 60 secondes, parcourir les demandes `running` avec `locked_until` dans le passé et les repasser en `pending`, `assigned_agent_id=NULL`, `locked_until=NULL`. Rendre la cadence et le délai configurables par constantes. La tâche doit s'annuler proprement à l'arrêt de l'app.
- **Tests pytest (backend)** :
  - Prise atomique : avec deux `claim-next` en séquence, seule une demande est renvoyée.
  - `claim-next` sur file vide renvoie 204.
  - `renew-lock` repousse l'expiration.
  - `fail` passe la demande en `error`.
  - Upload avec `job_id` lie la piste à la demande et la ferme (vérifier `assigned_agent_id=NULL`).
  - Upload sans `job_id` : comportement identique au jalon 1.
  - La fonction de maintenance remet une demande expirée en `pending` (appelée directement dans le test, sans boucle).

**Critère d'acceptation.** Un agent peut prendre une demande, la tenir, l'uploader, la fermer, ou la faire échouer. Une demande oubliée revient en file. Commit : « Jalon 2 bloc C : prise, tenue et clôture des demandes par un agent ».

### Bloc D : désactivation par défaut du worker serveur

- Dans `backend/app/routes/admin_settings.py`, changer la valeur par défaut de `processing_location` à `local`.
- Dans `docker-compose.yml`, ajouter au service `worker` un profil `server-processing` (via la clé `profiles: ["server-processing"]`). Documenter dans un bref bloc commentaire au-dessus : « `docker compose up` ne démarre pas le worker. Pour l'activer : `docker compose --profile server-processing up`. »
- Vérifier que `worker/worker/loop.py` lit toujours `processing_location` à chaque tick : la boucle reste correcte, c'est déjà le cas du jalon 1.
- Mettre à jour le test existant qui vérifie la valeur par défaut du setting (dans `backend/tests/test_admin_routes.py`) : la valeur par défaut est désormais `local`.
- **Tests pytest (worker)** : conserver tous les tests du jalon 1 au vert.

**Critère d'acceptation.** `docker compose up` ne démarre que `web`. `docker compose ps` ne liste pas le worker. Les suites `web` et `worker` restent au vert. Commit : « Jalon 2 bloc D : désactivation par défaut du worker du serveur ».

### Bloc E : agent local `tools/local_worker.py`

- Nouveau fichier `tools/local_worker.py`, basé sur la structure de `tools/local_import.py` (déjà présent dans le dépôt, à étudier). Points clés :
  - CLI : `tools/local_worker.py --server https://... [--name LIBELLÉ] [--poll-seconds N]`. Lit `ADMIN_PASSWORD` dans l'environnement, jamais en argument.
  - Au démarrage : POST `/api/admin/login`, génère un UUID aléatoire, POST `/api/admin/local-agents/register` avec `name = hostname + suffixe court`.
  - Boucle : POST `claim-next`. Si 204, dormir `poll_seconds` (défaut 5 s). Sinon, exécuter le pipeline (import du module `worker.pipeline.orchestrator` existant). Appeler `renew-lock` au début de chaque étape (download, normalize, separate, lyrics).
  - Upload : POST `/api/admin/library/upload` avec le bundle (code du jalon 1, à factoriser depuis `tools/local_import.py` dans un module partagé si nécessaire) et le champ `job_id`.
  - Heartbeat : thread parallèle qui envoie `heartbeat` toutes les 10 s.
  - Arrêt propre sur SIGINT et SIGTERM : désenregistrement, join des threads.
  - Erreur sur une demande : appel à `fail` avec le message d'erreur, puis retour dans la boucle (pas d'arrêt).
- Nouveau fichier `tools/test_local_worker.py` : tests unitaires avec un faux serveur HTTP (le mini `HTTPServer` de la stdlib suffit, pas de dépendance nouvelle). Couverture :
  - Enregistrement puis heartbeat.
  - Sans demande, l'agent dort.
  - Avec une demande, l'agent appelle le pipeline mocké, renouvelle le verrou, uploade.
  - Sur erreur du pipeline, l'agent appelle `fail` et repart dans la boucle.
  - Sur SIGINT, l'agent se désenregistre.
- Mettre à jour `tools/requirements.txt` si besoin (ne pas ajouter de dépendance inutile : `requests` suffit en plus de ce que `local_import.py` installait déjà).

**Critère d'acceptation.** `python -m unittest discover -s tools` passe. Un essai manuel décrit dans la vérification finale fonctionne. Commit : « Jalon 2 bloc E : agent local de traitement des demandes ».

### Bloc F : sections « Demandes » et « Agents » dans /admin

- Dans `frontend/src/api.ts`, ajouter les types `LocalAgent`, `SongRequestChannel`, et les appels : `listAgents`, `createImport` enrichi d'un champ `channel` optionnel (défaut `admin`), et conserver `listImports` (elle sert toujours).
- Nouveau fichier `frontend/src/routes/RequestsSection.tsx` :
  - Formulaire d'ajout (URL seule, OU artiste + titre), même ergonomie que la section Import du jalon 1.
  - Liste des demandes récentes : date, référence, canal, statut, agent en charge si connu.
  - Rafraîchissement toutes les 5 secondes.
- Nouveau fichier `frontend/src/routes/AgentsSection.tsx` :
  - Liste des agents : nom, statut (en ligne, hors ligne), dernier heartbeat relatif (« il y a 12 s »).
  - Bouton « Copier la commande » qui place dans le presse-papier la commande exacte à coller dans un terminal pour démarrer un agent : `ADMIN_PASSWORD=... python tools/local_worker.py --server <origine actuelle du navigateur>`.
  - Rafraîchissement toutes les 10 secondes.
- Dans `frontend/src/routes/SpacePage.tsx`, remplacer l'appel à `ImportSection` par un composant qui empile `RequestsSection` puis `AgentsSection`, uniquement pour l'espace admin.
- Supprimer `frontend/src/routes/ImportSection.tsx` quand plus personne ne l'importe (préférer la suppression propre).
- Les styles existants (`import-section`, `status-...` dans `styles.css`) sont réutilisés et étendus sans refonte globale.

**Critère d'acceptation.** `/admin` montre les deux sections, le build Vite passe sans erreur TypeScript (`docker compose build web`), le survol manuel décrit à la vérification finale montre la liste des demandes qui évolue. Commit : « Jalon 2 bloc F : sections Demandes et Agents dans l'administration ».

### Bloc G : démonstration et consignation

- Depuis le PC utilisé pour développer (sans toucher au serveur de prod) :
  1. `docker compose up -d` (seul le web démarre).
  2. Ouvrir `/admin`, créer trois demandes (une par URL Creative Commons courte, deux par artiste + titre).
  3. Dans un terminal : `ADMIN_PASSWORD=... python tools/local_worker.py --server http://localhost:8080`.
  4. Observer dans `/admin` : l'agent apparaît en ligne, les trois demandes passent de `pending` à `running` puis `done` ou `lyrics_missing`, trois pistes arrivent dans la bibliothèque.
  5. `Ctrl+C` sur l'agent : il disparaît proprement de la liste des agents.
- Consigner les temps observés (étapes du pipeline, temps total, pic mémoire d'après `docker stats` sur le processus de l'agent ou `ps -o rss`) dans la section « Jalon en cours » de `CLAUDE.md`. Ne pas consigner le mot de passe.
- Commit : « Jalon 2 bloc G : démonstration locale de bout en bout ».

## Dépendances à ajouter

Backend (`backend/pyproject.toml`) : rien de nouveau (SQLAlchemy et `python-multipart` déjà présents).

Agent local (`tools/requirements.txt`) : `requests` (déjà listé pour `local_import.py`). Si `tools/local_worker.py` a besoin d'un paquet autrement que pour la stdlib, l'ajouter ici en documentant pourquoi.

## Vérification de fin de jalon

1. `docker compose build` passe.
2. `docker compose up -d` démarre `web` uniquement. `docker compose ps` ne liste pas `worker`.
3. `docker compose run --rm --no-deps -T web pytest -q` et `docker compose run --rm --no-deps -T worker pytest -q` au vert.
4. `python -m unittest discover -s tools` au vert.
5. Trois demandes créées depuis `/admin`, traitées par `tools/local_worker.py`, visibles dans `/api/admin/library`.
6. Après `Ctrl+C` sur l'agent, il disparaît de `/api/admin/local-agents` dans les secondes qui suivent.
7. Un `kill -9` de l'agent laisse sa demande repasser en `pending` dans les cinq minutes qui suivent (test optionnel, consigner sans re-vérifier si le temps manque).

## Hors périmètre du jalon 2 (ne pas déborder)

- Route de demande pour `/remote` (jalon 4).
- Route de demande pour les clients du mode autonome (jalon 5).
- Édition manuelle des paroles (jalon 6).
- Alignement automatique de paroles brutes (hors périmètre tant que LRCLIB couvre).
- Lecture, écran plein écran, télécommande de soirée (jalons 3 et 4).
- Alertes mail ou Telegram (jalon 6).
- Alembic et migrations formelles (jalon 6).
- Multi-serveurs, multi-sessions : une seule soirée à la fois reste la règle.

## Suivi

- [x] Bloc A : modèle de demandes avec canal et agents locaux
- [x] Bloc B : enregistrement et heartbeat des agents locaux
- [x] Bloc C : prise, tenue et clôture des demandes par un agent
- [x] Bloc D : désactivation par défaut du worker du serveur
- [x] Bloc E : agent local de traitement des demandes
- [x] Bloc F : sections Demandes et Agents dans l'administration
- [x] Bloc G : démonstration locale de bout en bout
- [x] `CLAUDE.md` section « Jalon en cours » mise à jour
- [x] Temps d'exécution consignés

Fin du document.
