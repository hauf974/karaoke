# Jalon 1 — Pipeline d'import de chansons

Document de travail pour une session Claude Code. Il est le seul contrat d'exécution du jalon 1 : il contient le contexte, les décisions déjà prises avec Arnaud, les blocs à livrer, les critères d'acceptation et la vérification finale.

## Pour commencer la session

1. **Lire `CLAUDE.md` à la racine** : règles impératives, vérifications obligatoires d'accès au dépôt GitHub, règles de secrets, méthode de travail, langue et typographie. Exécuter les vérifications d'accès au dépôt avant tout code.
2. **Lire `CAHIER_DES_CHARGES.md`** (notamment les sections 6, 10, 11 et 14), ne jamais s'écarter de ses décisions sans demander.
3. **Lire ce fichier en entier avant de commencer à coder.**
4. Branche de travail : `jalon-1-pipeline`, créée depuis `main` si `jalon-0-socle` a été fusionné, sinon depuis `jalon-0-socle`. Vérifier avec `git branch -a` avant la création.
5. En fin de session, mettre à jour la section « Jalon en cours » de `CLAUDE.md` (sans secret).

## Contexte

Le socle du jalon 0 est en place : `docker compose up` démarre la pile, `/api/health` répond, `/admin` et `/remote` sont protégés par un mot de passe bcrypt stocké dans `app.env`, le conteneur `worker` est un squelette inactif.

Le jalon 1 remplace ce squelette par un **pipeline d'import de chansons**. Il transforme une référence YouTube (URL ou couple artiste + titre) en une chanson diffusable : audio normalisé, voix et instrumental séparés, paroles synchronisées, le tout rangé dans une bibliothèque sur disque et référencé en base.

Il doit aussi permettre de **déporter le traitement sur un PC plus puissant** (section 6 du cahier) : paramètre d'administration, route d'upload d'un bundle prêt à ranger, CLI client dans le même dépôt.

Issue : `docker compose up` lance un worker fonctionnel, la section Import de l'administration permet de créer un job et de voir son avancement, la démonstration réussit sur une chanson Creative Commons d'environ 3 minutes.

## Décisions déjà prises avec Arnaud (ne pas re-poser ces questions)

- **ORM** : SQLAlchemy 2. Toutes les tables à venir (imports, tracks, settings, puis chanteurs, soirées, annonces aux jalons suivants) s'appuieront sur un `Base` commun. Pas d'Alembic au jalon 1 : `Base.metadata.create_all()` au démarrage suffit, l'outillage de migration arrive au jalon 5.
- **Séparation voix / instrumental** : Demucs, modèle `mdx_extra_q` (quantisé). Environ 1 à 2 Go de RAM, 5 à 10 minutes pour une chanson de 4 minutes sur l'i5. On bascule plus tard vers `htdemucs` si la qualité ne suffit pas.
- **Lieu de traitement** : prévu dès ce jalon. Paramètre `processing_location` (`server` par défaut, `local`), route `POST /api/admin/library/upload`, CLI `tools/local_import.py`.
- **Paroles** : LRCLIB uniquement. Si absentes, la track entre en statut `lyrics_missing`, pas d'erreur bloquante. L'alignement de paroles brutes est hors périmètre tant que LRCLIB couvre suffisamment.
- **Format audio de sortie** : opus 96 kbps pour voix et instrumental.

## Branche et méthode

- Branche : `jalon-1-pipeline`.
- **Un commit par bloc** listé plus bas, messages en français, sans tiret semi-cadratin.
- Hook pre-commit gitleaks exécuté à chaque commit (`.git/hooks/pre-commit` à conserver). `app.env`, la bibliothèque, la base et ses fichiers WAL restent ignorés.
- Jamais de `git push --force`, de `git reset --hard` sur du travail non sauvegardé, de réécriture d'historique. Pas de déploiement en prod. Pas de modification des mots de passe stockés.
- **Avant chaque commit**, relire `git diff --cached`. Vérifier qu'aucun secret, aucun chemin de fichier d'une autre machine, aucun fichier binaire volumineux n'y figure.
- Pas de dépôt tiers, pas de service tiers : seul GitHub `hauf974/karaoke` est le remote autorisé.

## Arborescence ajoutée ou modifiée

```
docker-compose.yml            (plafonds mémoire et CPU du worker, volume library partagé)
backend/
├── pyproject.toml            (ajout : sqlalchemy>=2.0)
├── app/
│   ├── db.py                 (migré vers SQLAlchemy 2 avec PRAGMA WAL)
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py           (DeclarativeBase)
│   │   ├── imports.py        (ImportJob)
│   │   ├── tracks.py         (Track)
│   │   └── settings.py       (KeyValue)
│   └── routes/
│       ├── admin_imports.py
│       ├── admin_library.py
│       └── admin_settings.py
worker/
├── Dockerfile                (ajout de ffmpeg et des dépendances python)
├── pyproject.toml            (yt-dlp, demucs, torch cpu, requests, sqlalchemy)
├── entrypoint.py             (boucle principale)
└── worker/
    ├── __init__.py
    ├── config.py
    ├── db.py                 (réutilise les modèles du backend)
    ├── loop.py
    └── pipeline/
        ├── __init__.py
        ├── types.py          (dataclasses PipelineInput, PipelineResult)
        ├── download.py       (yt-dlp)
        ├── normalize.py      (ffmpeg loudnorm two-pass)
        ├── separate.py       (demucs mdx_extra_q)
        ├── lyrics.py         (LRCLIB)
        └── orchestrator.py
tools/
├── measure_import.py         (mesure des temps par étape)
└── local_import.py           (CLI pour PC plus puissant)
frontend/
└── src/routes/admin/         (début de la section Import)
```

**Partage des modèles entre backend et worker.** Les modèles SQLAlchemy vivent dans `backend/app/models/` et sont accessibles au worker par un `COPY backend/app/models /worker/shared/models` dans `worker/Dockerfile`, ou en les extrayant en petit paquet installable si c'est plus propre. Prendre la décision au bloc A, documenter en commentaire.

## Blocs de travail

Un commit par bloc, dans cet ordre. Taguer chaque bloc comme terminé en cochant la case à la fin de ce document au fil de l'avancement.

### Bloc A — Base SQLAlchemy 2, modèles communs

- Ajouter `sqlalchemy>=2.0` à `backend/pyproject.toml`.
- Créer `backend/app/models/` avec `Base` (DeclarativeBase), `ImportJob`, `Track`, `KeyValue`.
  - `ImportJob` : `id`, `youtube_url` (nullable), `artist` (nullable), `title` (nullable), `status` (enum : `pending`, `running`, `done`, `error`, `lyrics_missing`), `error_message`, `created_at`, `updated_at`, `track_id` (FK vers `tracks.id`, nullable).
  - `Track` : `id`, `artist`, `title`, `duration_seconds`, `vocal_path`, `instrumental_path`, `lyrics_path` (nullable), `status` (enum : `ready`, `lyrics_missing`, `to_check`), `source` (enum : `server_pipeline`, `local_bundle`), `created_at`.
  - `KeyValue` : `key` (PK, string), `value` (text).
- Réécrire `backend/app/db.py` autour de `create_engine` et `sessionmaker`. Activer WAL via un listener sur `Engine.connect()` (`PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, `PRAGMA foreign_keys=ON;`).
- Lifespan FastAPI : créer l'engine, appeler `Base.metadata.create_all(engine)`, fermer à l'arrêt.
- Tests pytest : création en mémoire (`sqlite:///:memory:`), insertion et lecture de chaque table, lecture des `PRAGMA` sur une base fichier pour vérifier WAL.

**Critère d'acceptation.** `docker compose up` crée les trois tables. Les tests pytest du backend passent. Commit : « Jalon 1 bloc A : socle SQLAlchemy 2 et modèles (imports, tracks, settings) ».

### Bloc B — Routes d'administration (coquilles reliées à la DB)

- `backend/app/routes/admin_imports.py` :
  - `POST /api/admin/imports` : body `{youtube_url?, artist?, title?}`, au moins un parmi `youtube_url` ou le couple `(artist, title)`. Crée un `ImportJob` en `pending`.
  - `GET /api/admin/imports` : liste, tri par `created_at DESC`, pagination simple si utile.
  - `GET /api/admin/imports/{id}` : détail.
- `backend/app/routes/admin_library.py` :
  - `GET /api/admin/library` : liste des tracks.
  - `POST /api/admin/library/upload` : encore une coquille (501 ou stub minimal), implémenté au bloc H.
- `backend/app/routes/admin_settings.py` :
  - `GET /api/admin/settings` : renvoie `{processing_location}` (défaut `server`).
  - `PUT /api/admin/settings` : met à jour les valeurs envoyées, validation sur le domaine (`server` ou `local`).
- Toutes ces routes derrière `require_admin`.
- Tests pytest : création et listage de jobs, cloisonnement admin vs remote, lecture et écriture du setting, validation du domaine.

**Critère d'acceptation.** Routes utilisables via cookie admin, tests au vert, worker encore inactif. Commit : « Jalon 1 bloc B : routes admin pour imports, library et settings ».

### Bloc C — Boucle du worker avec sondage DB

- Réécrire `worker/entrypoint.py` pour déléguer à `worker.loop.run()`.
- `worker/worker/loop.py` :
  - Lit `processing_location` via `KeyValue`. Si `local`, log et `sleep(30)` en boucle.
  - Sinon, transaction `BEGIN IMMEDIATE`, sélection du `ImportJob` au statut `pending` le plus ancien, passage en `running`, commit.
  - Exécute pour l'instant un **pipeline bouchonné** (`fake_pipeline` qui dort 2 s et renvoie un faux `Track`).
  - À la fin : statut `done` avec `track_id`, sinon `error` avec `error_message`.
  - Toute exception non gérée → `error`.
- Préfixer le `CMD` du Dockerfile par `nice -n 19 ionice -c 3`.
- `worker/pyproject.toml` ajouté, `worker/Dockerfile` installe `sqlalchemy`. Installer les dépendances d'exécution strictement nécessaires au bloc, pas plus.
- Tests pytest du worker : transition `pending → running → done` et `pending → running → error` sur exception, respect du mode `local`.

**Critère d'acceptation.** Un job créé via l'API passe par les trois états dans la DB, `docker compose logs worker` montre la boucle. Commit : « Jalon 1 bloc C : boucle worker avec sondage DB et pipeline bouchonné ».

### Bloc D — Téléchargement yt-dlp et normalisation ffmpeg

- Dans `worker/Dockerfile` : `apt-get install -y ffmpeg`, `pip install yt-dlp`.
- `worker/worker/pipeline/download.py` :
  - Accepte `(url)` ou `(artist, title)`. Pour la query, utiliser `ytsearch1:` via yt-dlp.
  - Télécharge l'audio au meilleur débit disponible en `.m4a` ou `.webm`, puis convertit en wav 16 bits 44,1 kHz via ffmpeg.
  - Récupère `uploader`, `title` et `duration` de la vidéo pour les logs.
- `worker/worker/pipeline/normalize.py` :
  - ffmpeg loudnorm two-pass (mesure puis application) vers `-12 LUFS`.
  - Sortie wav normalisé dans le même dossier temp.
- Branchement temporaire dans la boucle pour exécuter download + normalize à la place du pipeline bouchonné (mais ne pas encore séparer ni chercher les paroles ; le bloc reste cohérent même à moitié câblé).
- Tests pytest :
  - `download` mocké, ne pas appeler YouTube depuis la CI.
  - `normalize` sur un wav de synthèse (tone 1 kHz, 5 s, généré par ffmpeg dans le test), vérification du LUFS mesuré par `ffmpeg -af ebur128` après passage, tolérance ±0,5 LUFS.

**Critère d'acceptation.** Un job sur une chanson Creative Commons courte produit un wav normalisé dans le dossier temp. Commit : « Jalon 1 bloc D : téléchargement yt-dlp et normalisation loudnorm ».

### Bloc E — Séparation voix et instrumental (Demucs)

- Dans `worker/Dockerfile` : `pip install torch --index-url https://download.pytorch.org/whl/cpu` puis `pip install demucs`. Au build, précharger le modèle :
  ```
  RUN python -c "from demucs.pretrained import get_model; get_model('mdx_extra_q')"
  ```
  pour éviter un téléchargement lors du premier job.
- `worker/worker/pipeline/separate.py` :
  - Charge le modèle `mdx_extra_q` (en cache).
  - Récupère deux stems : `vocals` et somme des autres (`drums + bass + other = no_vocals`, à faire manuellement).
  - Encode chaque stem en opus 96 kbps via ffmpeg (`-c:a libopus -b:a 96k -vbr on`).
- Branchement dans la boucle : après normalize, lancer separate.
- Les wav intermédiaires sont supprimés à la fin pour économiser le disque.
- Tests pytest :
  - Marquer les tests longs avec `@pytest.mark.slow`.
  - Test rapide sur un wav très court (< 10 s de bruit blanc stéréo) pour valider le pipe. Ne pas vérifier la qualité, seulement la présence de deux fichiers de sortie et leur durée approximative.
- Log : durée de la séparation par piste, à exploiter au bloc G pour les mesures.

**Critère d'acceptation.** Après un import, `vocal.opus` et `instrumental.opus` sont présents dans la bibliothèque, lisibles par un lecteur standard. Commit : « Jalon 1 bloc E : séparation Demucs mdx_extra_q et export opus ».

### Bloc F — Paroles via LRCLIB

- `worker/worker/pipeline/lyrics.py` :
  - `GET https://lrclib.net/api/get` avec `artist_name`, `track_name`, `duration` (tolérance ±2 s si besoin).
  - Si `syncedLyrics` dans la réponse, écrire `lyrics.lrc`, statut `ready`.
  - Si seulement `plainLyrics`, écrire `lyrics.txt`, statut `lyrics_missing`.
  - Si 404 ou pas de contenu, statut `lyrics_missing` (pas d'exception, pas d'erreur bloquante).
- Dépendance : `requests`. Pas besoin de bibliothèque LRCLIB tierce.
- Tests pytest avec `pytest-httpserver` (ou `respx`) : trois cas (synced, plain seul, 404).

**Critère d'acceptation.** Import d'un classique très connu produit `lyrics.lrc`. Import d'un titre volontairement obscur passe en `lyrics_missing` sans faire planter la boucle. Commit : « Jalon 1 bloc F : paroles synchronisées via LRCLIB ».

### Bloc G — Orchestration, mesure et démo

- `worker/worker/pipeline/orchestrator.py` : `run(input)` qui enchaîne `download → normalize → separate → lyrics`, dossier temp par job (`/tmp/import-<id>/`), nettoyage à la fin, mise à jour de `Track` (chemins vers les fichiers opus et lrc, durée réelle, statut) et de `ImportJob` (statut final, `track_id`).
- Front : première ébauche de la section « Import » dans `/admin`.
  - Formulaire : URL seule, OU artiste + titre, au moins l'un des deux.
  - Liste des jobs récents : colonne date, référence (URL ou artiste/titre), statut, lien vers la track si `done`.
  - Rafraîchissement par polling toutes les 5 secondes, pas de WebSocket.
- `tools/measure_import.py` : CLI qui crée un job via l'API admin (lecture du mot de passe admin dans `ADMIN_PASSWORD` du shell, jamais stocké), attend la fin, écrit un rapport Markdown avec les temps par étape (lus dans les logs structurés de la boucle) et le pic mémoire approximatif (lecture de `/proc/<pid>/status` par `psutil`, à défaut estimation `ps`).
- **Démonstration manuelle** : lancer `tools/measure_import.py` sur une chanson Creative Commons de 2 à 3 minutes. Consigner les temps dans le commit ou dans `CLAUDE.md` section « Jalon en cours ».

**Critère d'acceptation.** Démo end-to-end réussie, rapport consigné, section Import utilisable depuis `/admin`. Commit : « Jalon 1 bloc G : orchestration, mesure et section Import de l'administration ».

### Bloc H — Lieu de traitement et import local

- Setting `processing_location` déjà exposé au bloc B. Le worker (bloc C) est déjà sensible à la valeur.
- Backend `admin_library.py`, route `POST /api/admin/library/upload` :
  - `multipart/form-data` avec un unique fichier `bundle` (zip). Contenu attendu : `vocal.opus`, `instrumental.opus`, `lyrics.lrc` (optionnel), `metadata.json`.
  - `metadata.json` : `{artist, title, duration_seconds, source: "local_bundle"}`.
  - Vérifier la structure du zip, extraire vers `library/<slug-artiste>/<slug-titre>/` (slug ASCII sans espace), exécuter `ffprobe` pour recouper la durée, insérer un `Track` avec `source=local_bundle`, `status=ready` ou `lyrics_missing` selon la présence de `lyrics.lrc`.
- `tools/local_import.py` : CLI Python (`pyproject.toml` optionnel, sinon script autonome) à installer dans un venv sur un PC plus puissant.
  - Même pipeline que le worker (import via `worker.pipeline.orchestrator`).
  - À la fin, produit le bundle zip et le POST vers `/api/admin/library/upload` avec le mot de passe admin lu dans la variable d'environnement `ADMIN_PASSWORD`.
  - Documenter les prérequis système (ffmpeg, python 3.12, torch cpu) dans un bloc de commentaires en tête.
- Tests pytest : upload d'un bundle valide, d'un bundle au zip corrompu, d'un bundle au `metadata.json` incomplet.

**Critère d'acceptation.** Bascule de `processing_location` sur `local` → le worker du serveur reste en veille. Un bundle produit par `tools/local_import.py` est accepté et apparaît dans la bibliothèque. Commit : « Jalon 1 bloc H : lieu de traitement et import local ».

## Dépendances à ajouter

Backend (`backend/pyproject.toml`) :
- `sqlalchemy>=2.0`
- `python-multipart` (déjà là, pour l'upload)

Worker (`worker/pyproject.toml`) :
- `sqlalchemy>=2.0`
- `yt-dlp`
- `demucs`
- `torch` (version CPU, via `--index-url https://download.pytorch.org/whl/cpu` dans le Dockerfile)
- `requests`
- `pydantic-settings`
- `pytest`, `pytest-httpserver` (dev)

Système dans `worker/Dockerfile` :
- `ffmpeg`
- Build tools temporaires si `demucs` en a besoin (`build-essential`), à supprimer avec un stage intermédiaire pour garder l'image légère.

CLI local (`tools/pyproject.toml` ou `tools/requirements.txt`) :
- Mêmes dépendances que le worker, plus `requests`.

## Plafonds de ressources

Dans `docker-compose.yml`, service `worker` :
- `cpus: "1.0"`.
- `memory: 3g`.
- `cpu_shares: 256` (priorité basse si plusieurs conteneurs se disputent le CPU).
- `nice -n 19 ionice -c 3` dans le `CMD` du Dockerfile (déjà noté au bloc C).

Dans le service `web`, laisser les ressources par défaut.

## Vérification de fin de jalon

1. `docker compose build` passe. Image worker plus volumineuse (torch + demucs + modèle préchargé).
2. `docker compose up -d` démarre `web` et `worker`. `docker compose logs -f worker` montre la boucle qui sonde la DB.
3. Depuis `/admin`, section Import : créer un job sur une chanson Creative Commons réelle. Voir pending → running → done.
4. Dans la bibliothèque sur disque, présence de `vocal.opus`, `instrumental.opus`, `lyrics.lrc` (ou `lyrics.txt` si `lyrics_missing`), référencés dans `tracks`.
5. `docker compose run --rm web pytest` et `docker compose run --rm worker pytest` au vert.
6. `python tools/measure_import.py <url>` produit un rapport des temps par étape. Rapport consigné dans le commit du bloc G ou dans CLAUDE.md.
7. Bascule `processing_location` sur `local` : le worker reste au repos. Import d'un bundle via `tools/local_import.py`, apparition dans la bibliothèque.

## Hors périmètre du jalon 1 (ne pas déborder)

- Interface complète de l'administration (viendra au jalon 5).
- Lecture en soirée, file d'attente, écran plein écran, télécommande fonctionnelle (jalons 2 et 3).
- Édition manuelle des paroles pour les tracks `lyrics_missing` (jalon 5).
- Alertes par mail ou Telegram (jalon 5).
- Alembic et migrations formelles (jalon 5).
- Alignement automatique de paroles brutes (hors périmètre tant que LRCLIB couvre).
- WebSockets pour l'avancement temps réel (polling suffit au cahier).

## Suivi

- [x] Bloc A — Base SQLAlchemy 2, modèles communs
- [x] Bloc B — Routes d'administration (coquilles reliées à la DB)
- [x] Bloc C — Boucle du worker avec sondage DB
- [ ] Bloc D — Téléchargement yt-dlp et normalisation ffmpeg
- [ ] Bloc E — Séparation voix et instrumental (Demucs)
- [ ] Bloc F — Paroles via LRCLIB
- [ ] Bloc G — Orchestration, mesure et démo
- [ ] Bloc H — Lieu de traitement et import local
- [ ] `CLAUDE.md` section « Jalon en cours » mise à jour
- [ ] Rapport de mesure consigné

Fin du document.
