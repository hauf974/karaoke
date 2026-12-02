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

- Le développement suit les jalons 0 à 6 de la section 14 du cahier des charges. **Un jalon par session.** Annoncer le jalon en cours au début de la session.
- Une branche par jalon (par exemple `jalon-1-pipeline`).
- **Décision du 2 décembre 2026, changement de méthode : fusionner et pousser systématiquement.** Dès qu'un jalon (ou un bloc cohérent à l'intérieur d'un jalon) a ses tests automatiques au vert, le fusionner dans `main` et pousser `main` sur `origin` sans attendre de démonstration en navigateur ni de validation d'Arnaud au préalable. Objectif : garder le dépôt GitHub à jour en permanence, pour ne jamais perdre de travail si le serveur de dev plante. Cette autorisation est permanente pour ce projet, elle ne se redemande pas à chaque jalon.
  - Les démonstrations réelles en navigateur sont **regroupées en une seule passe**, après que tous les jalons fonctionnels sont terminés (actuellement jusqu'au jalon 6 inclus), au moyen d'une checklist unique : voir `CHECKLIST_HUMAINE.md` à la racine du dépôt. Chaque jalon ajoute ses propres points à vérifier à ce fichier au lieu de bloquer sur une démonstration immédiate.
  - Priorité à une application **fonctionnelle** d'abord : tant que `CHECKLIST_HUMAINE.md` n'est pas entièrement validée par Arnaud, ne pas se détourner vers des tâches d'ergonomie ou d'esthétique qui ne seraient pas déjà prévues ailleurs dans le cahier des charges. Ces aspects (ergonomie de la télécommande, mise en forme de l'administration, etc.) sont traités dans une passe dédiée, après validation complète de la checklist.
  - Ça ne change rien à l'impératif de tests automatiques au vert avant de fusionner, ni à l'écriture d'un commit par étape cohérente, ni à la règle « jamais de secret, jamais de force push ».
- Des tests automatiques pour chaque jalon, un commit par étape cohérente. Messages de commit en français, courts et précis.
- Jamais de `git push --force`, de `git reset --hard` sur du travail non sauvegardé ni de réécriture d'historique sans demande explicite.
- Pas de déploiement en production sans demande explicite d'Arnaud, et toujours après un diagnostic de l'état du serveur.
- En fin de session, mettre à jour la section « Jalon en cours » ci-dessous (sans aucun secret) et `CHECKLIST_HUMAINE.md`.

## Commandes de test

Reconstituées et validées avec Arnaud pendant le jalon 4 (suite). Toujours lancées depuis la racine du dépôt.

```bash
# Backend (pytest dans l'image web)
docker build --target web -t karaoke-web-test .
docker run --rm karaoke-web-test python -m pytest -q

# Front (vitest, étape Docker dédiée hors chemin de build par défaut)
docker build --target frontend-test .

# Worker (pytest dans l'image worker, hors tests lents)
docker run --rm karaoke-worker python -m pytest -q -m "not slow"

# Outils (tools/), dépôt monté en lecture seule
# -w /repo est indispensable : le répertoire de travail par défaut de
# l'image worker est /worker, qui contient son propre paquet `app` ; sans
# ce réglage, `import app` résout vers ce paquet au lieu de celui du dépôt
# monté, et les tests échouent à la collecte (ModuleNotFoundError).
docker run --rm -w /repo -v "$(pwd)":/repo:ro \
  -e PYTHONPATH=/repo/backend:/repo/worker karaoke-worker \
  python -m pytest -q tools
```

Si `karaoke-web` ou `karaoke-worker` n'existent pas encore localement, les construire d'abord avec `docker compose build` (ou `docker build --target web -t karaoke-web .` / `docker build -t karaoke-worker ./worker` selon le Dockerfile concerné).

## Commandes de test

Reconstituées et validées avec Arnaud pendant le jalon 4 (suite). Toujours lancées depuis la racine du dépôt.

```bash
# Backend (pytest dans l'image web)
docker build --target web -t karaoke-web-test .
docker run --rm karaoke-web-test python -m pytest -q

# Front (vitest, étape Docker dédiée hors chemin de build par défaut)
docker build --target frontend-test .

# Worker (pytest dans l'image worker, hors tests lents)
docker run --rm karaoke-worker python -m pytest -q -m "not slow"

# Outils (tools/), dépôt monté en lecture seule
# -w /repo est indispensable : le répertoire de travail par défaut de
# l'image worker est /worker, qui contient son propre paquet `app` ; sans
# ce réglage, `import app` résout vers ce paquet au lieu de celui du dépôt
# monté, et les tests échouent à la collecte (ModuleNotFoundError).
docker run --rm -w /repo -v "$(pwd)":/repo:ro \
  -e PYTHONPATH=/repo/backend:/repo/worker karaoke-worker \
  python -m pytest -q tools
```

Si `karaoke-web` ou `karaoke-worker` n'existent pas encore localement, les construire d'abord avec `docker compose build` (ou `docker build --target web -t karaoke-web .` / `docker build -t karaoke-worker ./worker` selon le Dockerfile concerné).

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
- Séparation sur carte graphique (CUDA) pour l'agent local, PC Windows d'Arnaud : voir « Décision structurante prise le 2 décembre 2026 » plus bas.
- Jalon 3 (bibliothèque, recherche et lecture) : **fusionné dans `main`**. Tests au vert (197 web, 58 worker, 34 tools, 46 front avec vitest). Recherche accent-insensible (`GET /api/library/tracks`), service des pistes audio et des paroles synchronisées avec requêtes `Range`, état de lecture partagé par WebSocket (`/api/playback/ws`), écran `/screen` avec paroles sur trois lignes et fond animé, télécommande enrichie (recherche, titre en cours, temps restant, reprise depuis le début, volume de la voix, décalage des paroles), et un étage de tonalité et de vitesse en bêta (`@soundtouchjs/audio-worklet`), désactivé par défaut.
- Démonstration réelle faite par Arnaud sur `http://192.168.1.100:8080` avec `tools/make_demo_track.py` (piste « Démo LTN / Gamme ascendante »). Deux bugs réels trouvés et corrigés en cours de démonstration, Claude n'ayant pas de navigateur pour les détecter avant :
  - Page entièrement blanche sur **toutes** les routes, pas seulement `/screen` : `@soundtouchjs/audio-worklet` était importé en haut de `engine.ts` (chargé dès le premier rendu), et `SoundTouchNode extends AudioWorkletNode` lève `ReferenceError: AudioWorkletNode is not defined` hors contexte sécurisé (HTTP sur une adresse autre que `localhost`, le cas du serveur de dev). Corrigé par un import de type seul plus un `import()` dynamique dans `enableEffects`, déclenché uniquement si le réglage bêta est actif. Vite isole désormais ce module dans un chunk séparé.
  - Aucun son sur l'écran bien que les paroles défilaient : le contexte audio démarre déjà « running » dès sa création (geste utilisateur), donc `ctx.currentTime` avançait avant le premier `play()`, et la position affichée suivait cette horloge sans qu'aucune source existe. Corrigé en suspendant le contexte immédiatement après sa création (`play()` le réveille déjà).
- Décision confirmée avec Arnaud après un premier avis contraire : `/screen` reste protégé par le mot de passe de la télécommande (session de 30 jours). Sa gêne initiale venait de la connexion elle-même, pas d'un désaccord sur le principe ; voir la question posée et sa réponse dans la conversation. Bouton renommé « Activer le son de cet écran » : il doit rester physiquement sur l'écran du kiosque, la politique de lecture automatique du navigateur exigeant que le geste de déblocage ait lieu sur le document qui produit le son.
- Non vérifié : le critère chiffré du bloc H (mesure précise de la fréquence à plus ou moins quelques demi-tons, compteurs de sous-alimentation du worklet, coût processeur). La démonstration d'Arnaud a validé le fonctionnement de bout en bout, pas la qualité du réglage bêta en détail.
- Jalon 4 (soirée, file et télécommande) : **blocs A à G fusionnés dans `main`**. Tests au vert (289 web, 58 worker, 34 tools, 72 front avec vitest). Modèles `Evening`, `Singer`, `QueueEntry`, `Announcement` (section 11), algorithme de tri équitable avec priorité aux chanteurs jamais passés (`backend/app/queue.py`), ouverture et clôture de soirée avec code de session, heure de fin réglable et son calcul continu, clôture automatique à douze heures, reprise au redémarrage. Routes `/api/remote/evening`, `/api/remote/queue` (ajout, retrait, mise en attente et reprise, report, déplacement manuel épinglé, signalement d'une piste défectueuse, `advance` manuel et automatique, prédiction `queue/next`), `/api/remote/display-settings` et `/api/remote/announcements` (lecture seule, rôle télécommande), `/api/admin/announcements` (CRUD). Télécommande câblée sur la soirée et la file. Écran avec enchaînement automatique à la fin naturelle d'une chanson, préchargement du titre suivant, bandeau d'annonces et écran d'attente entre deux chansons.
- Démonstration réelle des blocs A à D faite par Arnaud sur `http://192.168.1.100:8080`. Un bug trouvé en testant la branche et corrigé en cours de session : le bouton « Reprendre depuis le début » (et plus largement tout chargement de titre) mettait à jour `position_seconds` côté serveur, mais `/screen` ne réagissait jamais à ce changement (`PlayerEngine.seek()` existait déjà depuis le jalon 3, mais rien ne l'appelait) ; le moteur audio continuait de jouer là où il était, et le rapport de position de l'écran écrasait l'affichage de la télécommande une seconde plus tard. Corrigé par un effet qui compare `position_seconds` à la position réelle du moteur et appelle `seek()` au-delà d'un petit écart.
- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Pas un blocage pour le jalon 4 (reporté à une passe de finition, jalon 6 ou une session dédiée) : à garder en tête, ne pas construire les jalons suivants comme si l'interface actuelle était définitive.
- **Démonstration réelle des blocs E, F et G non faite**, décision explicite d'Arnaud (2026-12-01) : la bibliothèque ne contient que la piste de test `tools/make_demo_track.py`, et la règle anti-doublon empêche d'ajouter une seconde chanson différente pour tester un vrai enchaînement entre deux titres. Fusionné dans `main` malgré cela (décision du 2 décembre 2026, voir « Méthode de travail ») : la vérification réelle en navigateur est désormais groupée dans `CHECKLIST_HUMAINE.md`, elle ne conditionne plus la fusion.
- Commandes de test absentes de ce fichier malgré leur mention dans le cahier des charges : reconstituées et consignées dans la section « Commandes de test » ci-dessus pendant cette session.
- Jalon 5 (mode autonome) : **fusionné dans `main`** (codé sur la branche `jalon-5-autonome`, créée depuis `jalon-4-soiree-suite` car le jalon 4 n'était pas encore fusionné au début de cette session ; les deux jalons sont donc arrivés dans `main` ensemble). Pas de démonstration réelle en navigateur (voir `CHECKLIST_HUMAINE.md`, qui ne conditionne plus la fusion depuis le 2 décembre 2026). Tests au vert (317 web, 65 worker, 34 tools, 87 front avec vitest). `Singer.device_id` (section 4), fonctions `find_singer_by_device`/`register_client_singer` (`backend/app/queue.py`), réglage `autonomous_mode` (section 9), routes `/api/client/*` (`state`, `join`, `tracks`, `queue`, `requests`, `mine`), QR code sur `/screen` (`qrcode.react`, chargé par `import()` dynamique), page `/join` sans mot de passe (`frontend/src/routes/JoinPage.tsx`). Voir les décisions détaillées ci-dessous.
- Corrigé au passage (bogue latent, pas introduit par le jalon 5) : `get_or_create_singer` levait `MultipleResultsFound` dès que deux chanteurs portaient le même prénom dans la même soirée, un cas rendu possible par le mode autonome (section 4, deux clients peuvent partager un prénom) mais pas exclusif à lui. Filtre désormais sur `device_id IS NULL` pour ne jamais confondre un chanteur animateur avec celui d'un client.
- Non vérifié : tout, en l'absence de navigateur. En particulier le QR code n'a jamais été scanné avec un vrai téléphone, et la page `/join` n'a jamais été ouverte. Détail des points à vérifier : `CHECKLIST_HUMAINE.md`, section « Jalon 5 ».
- Jalon 6 (administration et finitions, partie fonctionnelle) : **fusionné dans `main`**. Tests au vert (390 web, 88 worker, 35 tools, 94 front avec vitest). Sept blocs : gestion de la bibliothèque admin (suppression, correction de métadonnées, remplacement d'une version ratée, `backend/app/routes/admin_library.py`, front `LibrarySection.tsx`), édition manuelle des paroles en LRC brut, demandes avec filtrage par statut et canal et actions relancer/bloquer/débloquer/retirer, contrôle de fiabilité de la section 5 dans le pipeline worker (nouveau statut `ImportStatus.TO_CHECK`), lots de demandes hors soirée (`POST /admin/imports/batch`, canal `batch`), canal d'alerte mail ou Telegram (`backend/app/alerts.py`, déclenché depuis `backend/app/maintenance.py`).
- Non vérifié : tout, en l'absence de navigateur et de vrai agent de traitement réel. En particulier : aucune vidéo refusée par le contrôle de fiabilité n'a été observée en situation réelle (seulement en test automatisé), aucune alerte mail ou Telegram n'a été réellement reçue, l'édition de paroles en LRC brut n'a jamais été essayée depuis `/admin` dans un navigateur. Détail : `CHECKLIST_HUMAINE.md`, section « Jalon 6 ».

### Décisions prises pendant le jalon 4

- Statuts de `QueueEntry` : `waiting`, `on_hold`, `playing`, `done`, `removed`. « Mise en attente » (section 8) est une action sur une entrée précise de la file (chanteur momentanément indisponible), distincte de « reporter » (chanteur absent à son tour, repart plus loin dans la rotation mais reste éligible) et de « arrêt à la fin de la chanson en cours », qui n'est pas un statut de file mais un drapeau (`Evening.stop_after_current`) : la chanson en cours va jusqu'au bout, puis l'enchaînement automatique ne charge pas la suivante. Décisions clarifiées avec Arnaud en début de session après une question de planification.
- Algorithme de tri (`build_order` dans `backend/app/queue.py`) : trier par `(nombre de chansons déjà chantées, ancienneté d'attente)` suffit à donner la priorité absolue aux chanteurs jamais passés (leur compteur à zéro est toujours le plus petit), sans tier séparé. Les entrées épinglées manuellement (déplacement de l'animateur) sont réinsérées à leur position exacte dans le résultat trié des autres entrées, jamais réévaluées.
- Limite de chansons en attente par chanteur : compte les statuts `waiting` et `on_hold` (pas `playing`, qui n'est plus « en attente »). Doublon refusé si le titre est `waiting`, `on_hold`, `playing` ou `done` dans la soirée ; à nouveau permis après un `removed`.
- Reprise après redémarrage (section 12) : toute entrée `playing` repasse en `waiting`, épinglée en tête de file (`manual_position = 0`), sans tenter de restaurer la position exacte de lecture.
- Réglages admin ajoutés : `queue_sort_algorithm` (un seul algorithme implémenté, réglable pour en tester d'autres plus tard), `queue_limit_per_singer` (défaut 3), `inter_song_wait_seconds` (défaut 5, sert à la fois au calcul de l'heure de fin et de décompte par défaut de l'écran d'attente du bloc F, les deux notions se recouvrant).
- Bandeau d'annonces (section 7) : CRUD minimal prévu dès le jalon 4 (bloc F, pas encore fait), la mise en forme soignée de la page d'administration restant au jalon 6. Décidé avec Arnaud en début de session.
- Réglage de mode animateur/autonome (section 9) : pas créé au jalon 4, attend le jalon 5 où le mode autonome existera réellement. Décidé avec Arnaud en début de session.
- `PlaybackHub.apply_command` accepte désormais un `sender` optionnel (`None` pour une commande émise côté serveur, le bloc `advance` de la file, pas depuis une connexion de télécommande).

### Décisions prises pendant les blocs E, F et G du jalon 4

- Démarrage automatique dans les deux cas (bouton manuel ou fin naturelle détectée par l'écran) : `advance_evening` envoie désormais `LoadCommand` puis `PlayCommand`. Corrige au passage le bouton manuel, qui chargeait la piste sans la jouer.
- Arrêt différé (`stop_after_current`) : pause sur place, pas une fin de chanson. Rien n'est consommé dans la file (l'entrée reste `playing`), le serveur envoie `PauseCommand`, le drapeau n'est pas remis à zéro. L'animateur reprend la main quand il veut.
- Protection contre le double déclenchement de `advance` (écran et bouton, ou deux écrans) : `AdvancePayload.expected_entry_id` optionnel, 409 s'il ne correspond pas à l'entrée actuellement `playing`. L'écran retient cette valeur depuis sa propre prédiction (`GET /api/remote/queue/next`) de la piste précédente.
- Détection de fin de piste côté écran uniquement (le serveur n'a aucune notion de « fin naturelle ») : comparaison position/durée du moteur audio, logique pure dans `frontend/src/player/endOfTrack.ts`, un seul appel `advance` en vol à la fois avec réessai après délai pour tolérer une micro-coupure réseau (section 12) sans jamais interrompre la lecture en cours.
- Préchargement du titre suivant : `TrackBytesCache.ensure`/`evictExcept` (existaient depuis le jalon 3, jamais appelées hors tests) désormais pilotées par un effet de l'écran, rafraîchi au changement de piste et toutes les 15 secondes.
- Écran d'attente (bloc F) : le chargement d'une piste neuve est scindé en deux étapes, décodage puis démarrage effectif. Le démarrage n'est différé (écran d'attente avec décompte) que lors d'une transition entre deux chansons qui jouaient déjà sur ce moteur (`engine.isPlaying` au moment du décodage) ; le tout premier chargement d'une connexion démarre par les effets existants (lecture, reprise de position), sans écran d'attente. Pendant la fenêtre d'attente, un drapeau (`awaitingStartRef`) fait taire la détection de fin de piste et l'effet de reprise de position, qui raisonneraient sinon sur la position de l'ancienne piste comparée à la durée de la nouvelle.
- Bandeau d'annonces : logique de sélection du texte isolée en fonction pure (`frontend/src/screen/banner.ts`), testable sans navigateur. Réglage `banner_enabled` agit comme interrupteur général : désactivé, ni la rotation des annonces ni l'annonce « À suivre » ne s'affichent. Table `Announcement` créée par `Base.metadata.create_all` (pas de migration à écrire pour une table neuve, seulement pour des colonnes ajoutées à une table existante).
- Réglages d'affichage exposés à l'écran (rôle télécommande) via deux routes dédiées (`/api/remote/display-settings`, `/api/remote/announcements`) plutôt que `/api/admin/settings` (réservé au rôle admin) : l'écran n'a pas et ne doit pas avoir le mot de passe d'administration.
- Démonstration des blocs E, F et G non faite en navigateur réel : voir plus haut, décision explicite d'Arnaud faute de second titre dans la bibliothèque.
- Commande de test des outils (`tools/`) : `-w /repo` est indispensable dans `docker run`, sans quoi le répertoire de travail par défaut de l'image worker (`/worker`, qui contient son propre paquet `app`) prend le pas sur le dépôt monté, et `import app` résout vers le mauvais paquet (`ModuleNotFoundError` à la collecte). Trouvé en reconstituant les commandes de test cette session, consigné dans la section « Commandes de test ».

### Décisions prises pendant le jalon 5

- Cookie d'appareil lié à la soirée seule (section 4) : pas de cookie maison, deux clés (`device_id`, posé à la première visite) dans la session signée déjà utilisée par `/admin` et `/remote` (`SessionMiddleware`, `backend/app/routes/client.py`). L'identité de rotation est le couple `(evening_id, device_id)` sur `Singer`, pas le `device_id` seul : à l'ouverture d'une nouvelle soirée, aucune ligne ne correspond, donc réinscription automatique, sans action particulière sur le cookie lui-même (qui peut rester posé dans le navigateur).
- Pas de nouveau `Role` : le client n'authentifie aucune route protégée par `require_any_role` ou `require_remote`. Les six routes `/api/client/*` ont leur propre dépendance locale (`require_client`), qui vérifie dans l'ordre le mode autonome, la soirée ouverte, puis l'inscription de l'appareil (codes d'erreur `not_autonomous`, `no_evening`, `not_registered`, dans cet ordre de priorité).
- Erreurs client rendues en `{"detail": {"code": "...", ...}}` plutôt qu'en texte brut (`wrong_code`, `queue_limit` avec sa limite, `duplicate_track`, `evening_full`, `track_exists` avec l'identifiant de piste) : le front choisit le texte exact du cahier des charges (`frontend/src/client/messages.ts`) sans dépendre d'un message d'exception serveur. `ApiError` (`frontend/src/api.ts`) expose désormais un `detail` structuré en plus du texte brut, sans casser les usages existants qui ne lisaient que `status`.
- Fusion des demandes en doublon (section 5, jamais faite avant ce jalon) : comparaison par artiste et titre repliés (`fold`, déjà utilisé pour la recherche), sur toute demande `pending` ou `running`, tous canaux confondus. Si le titre existe déjà en bibliothèque, la demande est refusée (409 `track_exists`) plutôt que de créer un import inutile.
- `ImportJob.requested_by_device_id` (nouvelle colonne, migration dans `_SCHEMA_MIGRATIONS`) : sert uniquement à « mes demandes en cours » (`GET /api/client/mine`). Simplification assumée : ce champ n'est pas rattaché à une soirée. Une demande encore en attente reste donc visible par son auteur après la clôture de la soirée et la réouverture d'une nouvelle, contrairement à la file d'attente qui, elle, est bien scindée par soirée. Si une demande client est fusionnée dans celle d'un autre appareil déjà en attente, elle n'apparaît plus dans « mes demandes » de l'appareil fusionné (pas de suivi multi-auteur).
- `GET /api/client/state` ne renvoie jamais `session_code` : seule `GET /api/remote/display-settings` (rôle télécommande) l'expose, pour que l'écran construise l'adresse du QR code. C'est la seule barrière contre une inscription à distance (section 4) : il ne doit jamais fuiter par une route non authentifiée.
- QR code : généré côté front (`qrcode.react`, SVG, sans dépendance serveur) plutôt que côté serveur, pour ne pas avoir à maintenir un réglage d'adresse publique du serveur. L'adresse encodée vient de `window.location.origin` (`frontend/src/client/joinUrl.ts`), donc correcte quel que soit le nom de domaine ou le port utilisés pour ouvrir `/screen`. Chargé par un `import()` dynamique (`ScreenPage.tsx`) pour garder `qrcode.react` hors du bundle de `/admin` et `/remote`, qui n'en ont pas besoin.
- Page `/join` jamais enveloppée dans `LoginGate` : l'identité du client n'est pas une session animateur ou administrateur, et le code de session vient du lien scanné (`?code=`), pas d'une saisie manuelle. Un lien sans ce paramètre affiche un message d'erreur plutôt qu'un champ de saisie du code, pour ne pas donner un moyen de contourner le QR code.
- `LibrarySearch` (jalon 3) reçoit une prop `search` optionnelle, par défaut `api.searchTracks` : la télécommande et `/join` partagent le même composant, la seconde excluant les pistes `to_check` via `search_library()`, extrait de `backend/app/routes/library.py` et réutilisé par `backend/app/routes/client.py`.

### Décisions prises pendant le jalon 6

- Contrôle de fiabilité (section 5) appliqué **juste après le téléchargement**, avant normalisation et séparation (`worker/worker/pipeline/orchestrator.py`, fonction `run`) : pas de coût CPU/GPU engagé sur une vidéo probablement mauvaise. Nouvelle fonction pure `check_reliability` (`worker/worker/pipeline/reliability.py`), qui réutilise `fold()` déjà présent dans les modèles partagés. Trois critères cumulés (artiste et titre repliés présents dans le titre de la vidéo, durée entre 120 et 480 secondes, mots clés `live`/`remix`/`cover`/`reprise` autorisés seulement s'ils figurent aussi dans la demande). Les mots clés sont retirés de la demande avant la comparaison de correspondance (`_without_version_keywords`), sinon « La Vie en rose live » ne correspondrait jamais à « Édith Piaf - La Vie en rose (Live) ». Un import par URL explicite (`pipeline_input.youtube_url` renseigné) ignore totalement ce contrôle : la vidéo a été choisie à la main.
- Échec du contrôle : nouveau statut `ImportStatus.TO_CHECK`, nouvelle route agent `PUT /admin/local-agents/{agent_id}/jobs/{job_id}/to-check` (symétrique de `/fail`), nouvelle exception `ReliabilityCheckFailed` propagée depuis `orchestrator.run()` et interceptée dans `tools/local_worker.py` avant le gestionnaire d'erreur générique. Aucun fichier séparé, aucune `Track` créée.
- « Relancer » une demande à vérifier pose `ImportJob.bypass_reliability_check = True` (nouvelle colonne) avant de la remettre en `pending` : c'est le sens de « l'administrateur a vérifié lui-même ». Propagé jusqu'au worker via le JSON de la demande réclamée (`ImportRead.bypass_reliability_check`, lu par `tools/local_worker.py`).
- Actions sur une demande d'import (section 9) : « retirer » (`DELETE`) supprime définitivement ; « bloquer » (nouveau statut `ImportStatus.BLOCKED`) la met en pause, récupérable par « débloquer ». Décision prise avec Arnaud en début de session après une question de clarification (ces actions concernent la page Demandes de l'administration, pas la file de chansons de la soirée qui a ses propres actions depuis le jalon 4).
- Canal d'alerte (section 6.4) : mail et Telegram disponibles, un seul actif à la fois via le réglage d'administration `alert_channel`. Les secrets (jeton Telegram, paramètres SMTP) sont lus depuis l'environnement (`backend/app/config.py`), jamais stockés en base, conformément à la règle déjà écrite dans ce fichier. Aucune dépendance Python ajoutée : `smtplib` et `urllib.request` de la bibliothèque standard suffisent (`backend/app/alerts.py`). Déclenchement dans la boucle déjà existante de `backend/app/maintenance.py` (toutes les 60 secondes) : une demande en erreur ou à vérifier déclenche une alerte une seule fois (`ImportJob.alerted`, nouvelle colonne) ; l'absence d'agent en ligne alors que des demandes attendent déclenche une alerte limitée à une fois toutes les trente minutes (horodatage dans `KeyValue`).
- Suppression d'une piste : les entrées de file (soirées passées, ou déjà chantées/retirées dans la soirée en cours) sont supprimées avec la piste plutôt que de bloquer sur la contrainte de clé étrangère (pas de conservation entre soirées, section 11) ; en revanche une entrée **active** (`waiting`, `on_hold`, `playing`) dans la soirée **ouverte** refuse la suppression (409).
- Remplacement d'une version ratée (`POST /admin/library/tracks/{id}/replace`) : conserve l'identifiant de piste existant, écrit directement dans le dossier déjà utilisé par la piste (jamais recalculé depuis le nom actuel, qui peut avoir été corrigé depuis l'import). Refuse un bundle dont l'artiste ou le titre (repliés) ne correspond pas à la piste ciblée. Ne remplace les paroles que si le nouveau bundle en apporte ; un bundle sans paroles ne détruit jamais des paroles déjà présentes.
- Édition manuelle des paroles : zone de texte unique au format LRC brut, décision prise avec Arnaud en début de session. Validée avec `parse_lrc` (déjà existant) avant écriture ; aucune fonction de sérialisation séparée n'a été nécessaire puisque le texte est écrit tel quel, pas reconstruit depuis des lignes structurées.
- Lots de demandes hors soirée : `POST /admin/imports/batch`, canal `batch` forcé pour toutes les entrées quel que soit le canal indiqué par élément (simplification assumée : un lot est toujours un lot). Front : une zone de texte, une entrée par ligne, parseur pur `frontend/src/routes/batchImportParse.ts` (URL, ou « Artiste - Titre »).
- Aucune nouvelle route front qui exige `@testing-library/react` : toute la logique nouvellement testable côté front reste dans des modules purs (`batchImportParse.ts`), comme depuis le jalon 5.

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

### Décisions prises pendant le jalon 3

- WebSocket minimal pour l'état de lecture (`PlaybackHub`, `backend/app/playback.py`) : piste, lecture et pause, position, volume de la voix, demi-tons, vitesse. État **en mémoire, non persisté** : la soirée du jalon 4 apportera la persistance qui survit à un redémarrage. L'état complet est diffusé à chaque commande (pas de delta), pour que la reconnexion soit triviale.
- La tonalité et la vitesse n'ont pas d'équivalent natif en Web Audio sans traitement du signal : les deux réglages partagent un seul réglage d'administration bêta, `audio_effects_enabled` (désactivé par défaut). Le mode normal (volume de la voix, lecture, pause) ne dépend d'aucune dépendance externe.
- Étage de tonalité bêta : `@soundtouchjs/audio-worklet` (version épinglée 2.1.1, licence MPL-2.0), branché en permanence tant que le réglage est actif, sans contournement automatique en réglage neutre (simplification assumée, voir le commentaire en tête de `frontend/src/player/engine.ts`). Le processeur pré-bundlé est recopié dans `frontend/public/assets/` avant `dev` et avant `build` (`frontend/scripts/copy-worklet.mjs`), jamais commité : le backend ne sert en statique que `/assets`, et son catch-all SPA renverrait sinon du HTML au lieu du JavaScript.
- Décalage des paroles par piste (`lyrics_offset_ms` sur `Track`, colonne séparée de l'horodatage `[offset:]` propre au fichier `.lrc`) : les paroles de LRCLIB sont calées sur l'édition commerciale, pas sur le rip YouTube importé, un écart récurrent à corriger au cas par cas depuis la télécommande.
- Recherche accent-insensible : colonnes `artist_folded` et `title_folded` sur `Track`, tenues à jour par des validateurs SQLAlchemy (`@validates`). `apply_schema_migrations` est devenu générique par table (plus seulement `import_jobs`) et comble ces colonnes pour les pistes migrées depuis une base antérieure.
- Durée de la session de `/admin` et `/remote` portée de 24 heures à 30 jours : le PC du kiosque (`/screen`, protégé par le mot de passe de la télécommande) et la télécommande se connectent une fois et on les oublie.
- Fichiers audio et paroles servis sous `/api/library/tracks/{id}/audio/{vocal|instrumental}` et `/lyrics`, derrière `require_any_role` (admin ou télécommande) : la bibliothèque n'est donc pas accessible sans mot de passe, et les chemins disque ne sont jamais exposés hors de l'administration.
- Première dépendance de test front : `vitest`, dans une étape Docker dédiée (`docker build --target frontend-test`), hors du chemin de build par défaut pour qu'un test instable ne bloque pas un déploiement en soirée. `package-lock.json` désormais suivi, `npm ci` à la place de `npm install`.
- Simplification assumée : les lignes de paroles trop longues sont tronquées par ellipse plutôt que réduites dynamiquement à l'échelle. Le panneau de diagnostic (compteurs de sous-alimentation du worklet, position audio et position des paroles) envisagé dans le plan n'a pas été construit, faute de pouvoir le vérifier sans navigateur ; à ajouter si la qualité du bêta déçoit à l'usage.
- L'écran signale sa position à l'état partagé toutes les secondes (commande `progress`, prévue depuis le bloc D mais jamais câblée avant la démonstration réelle) : c'est ce qui permet à la télécommande d'afficher le titre en cours et le temps restant, reconstruits depuis l'état partagé plutôt qu'une sélection locale, donc corrects après un rechargement de page.

### Décision structurante prise le 1er décembre 2026

Hypothèse de pire cas retenue pour la suite : **l'import automatique ne fonctionnera pas sur le serveur de prod**. Les demandes de chansons sont stockées sur le serveur et traitées par un agent local `tools/local_worker.py` qui tourne sur le PC utilisé pour ouvrir /admin. Le conteneur worker du serveur reste présent mais désactivé par défaut. Voir la section 6 du cahier des charges.

### Décision structurante prise le 2 décembre 2026

Le PC d'administration d'Arnaud (Windows, NVIDIA RTX 3060) reste dans le circuit comme moyen de traiter les chansons soumises, y compris pour les premiers imports de test. `worker/pipeline/separate.py` fixait `device="cpu"` en dur dans l'appel à `apply_model` : même avec un PyTorch CUDA installé, la séparation Demucs restait sur le processeur sur ce PC. Corrigé par `select_device()` (cuda si disponible, sinon cpu, forçable par `KARAOKE_DEVICE`), fusionné dans `main`. Validé en réel par Arnaud : `device=cuda` dans les journaux, étape `separate` nettement plus courte. L'image du worker du serveur reste en PyTorch CPU, inchangée.

Automatiser le traitement au niveau serveur (reprendre le conteneur `worker`, aujourd'hui désactivé par défaut) est reporté : à revisiter plus tard selon les environnements disponibles (une VM de dev plus costaude que le serveur de dev actuel, le serveur de production). Pas de travail à engager sur ce point tant que la décision n'est pas prise.

### Décisions prises pendant le jalon 0

qui s'écartent du cahier des charges

- Section 10 du cahier des charges : identifiant + mot de passe pour `/admin` et `/remote`. Décidé à l'implémentation de simplifier en **mot de passe seul**, pour que la télécommande d'animateur et l'administration se connectent en une étape. Les variables `ADMIN_USER` et `REMOTE_USER` ont disparu, seules `ADMIN_PASSWORD_HASH` et `REMOTE_PASSWORD_HASH` subsistent.
