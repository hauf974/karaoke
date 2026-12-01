# Jalon 4 (suite) : enchaînement automatique, bandeau et écran d'attente

Document d'amorçage pour une session Claude Code sans contexte. Les blocs A à D du jalon 4 sont déjà fusionnés dans `main` : ce document couvre uniquement la suite (blocs E, F, G). Il ne contient pas de plan détaillé pour ces blocs : les décisions fines restent à prendre avec Arnaud au début de la session, comme pour le reste du jalon.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code** (section « Vérification de l'accès au dépôt »). La section « Jalon en cours » résume l'état du jalon 4 et liste les décisions prises jusqu'ici, en particulier la section « Décisions prises pendant le jalon 4 ».
2. **`CAHIER_DES_CHARGES.md`**, en particulier les sections 3 (règles de la file), 7 (affichage à l'écran, bandeau et écran d'attente), 8 (contrôles pendant la chanson), 9 (administration) et 12 (micro-coupure réseau, préchargement). Le jalon 4 est défini en section 14, point 5.

## État du dépôt au début de cette session

- `main` contient les blocs A à D du jalon 4 (modèles soirée/chanteurs/file, algorithme de tri, ouverture et clôture de soirée, heure de fin, routes `/api/remote/evening` et `/api/remote/queue`, télécommande câblée).
- Pas de branche en cours pour la suite. La créer depuis `main`, par exemple `jalon-4-soiree-suite` (la branche `jalon-4-soiree` d'origine est déjà fusionnée, ne pas la réutiliser pour ne pas mélanger deux fusions).
- Dernière suite de tests connue au vert sur `main` : 258 web, 58 worker, 34 tools, 50 front (vitest). Commandes exactes dans `CLAUDE.md`.
- Un bug a été trouvé par Arnaud en testant les blocs A à D dans un vrai navigateur et corrigé en cours de session : le bouton « Reprendre depuis le début » ne faisait rien à l'écran (`PlayerEngine.seek()` existait mais `/screen` ne l'appelait jamais). **Pour cette suite : prévoir à nouveau une démonstration en navigateur réel par Arnaud dès que `/screen` est touché (blocs E et F), ne pas se fier uniquement aux suites automatiques.**
- Testé par Arnaud uniquement avec la piste de démonstration (`tools/make_demo_track.py`) : les doublons, la limite par chanteur et la synchronisation des paroles n'ont pas encore été éprouvés avec de vraies chansons. Importer quelques titres réels avant la démonstration finale (bloc G) donnerait un test plus parlant.
- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Ce n'est pas le sujet de cette suite (pas de refonte visuelle improvisée) mais à garder en tête : ne pas construire les blocs E et F comme si l'agencement actuel était figé, une passe de finition viendra plus tard (jalon 6 ou session dédiée).

## Ce que le code apporte déjà

- **Soirée** : `Evening` (code de session, statut, heure de fin, drapeau `stop_after_current`), ouverture et clôture manuelles, clôture automatique à douze heures, reprise au redémarrage (chanson `playing` repassée en tête de file). Routes `/api/remote/evening` (GET, `/open`, `/close`, `/end-time`, `/stop-after-current`).
- **File d'attente** : `QueueEntry` et son algorithme de tri équitable (`backend/app/queue.py`), limite par chanteur, refus des doublons, mise en attente et reprise, report, déplacement manuel épinglé. Routes `/api/remote/queue` et `/api/remote/singers`. `POST /api/remote/queue/advance` marque la chanson en cours comme chantée, choisit la suivante et pilote `PlaybackHub` depuis le serveur (utilisé aujourd'hui uniquement par le bouton manuel « Chanson suivante » de la télécommande).
- **Télécommande** : panneau de soirée, formulaire d'ajout à la file avec sélection du chanteur, liste de la file avec les actions de l'animateur.
- **Réglages admin** : `queue_sort_algorithm`, `queue_limit_per_singer` (défaut 3), `inter_song_wait_seconds` (défaut 5).
- **Écran** (hérité du jalon 3, inchangé sauf le correctif de reprise) : paroles sur trois lignes, fond animé, file vide affichée avec le message « Plus de chansons en attente », pas de bandeau ni d'écran d'attente.

## Ce qui n'existe pas encore

- **Bloc E, enchaînement automatique** : rien ne déclenche `POST /api/remote/queue/advance` quand une chanson se termine naturellement. L'écran connaît sa position (boucle d'affichage des paroles dans `ScreenPage.tsx`) mais ne signale jamais la fin de piste. Ce déclenchement doit respecter `stop_after_current` (contrairement au bouton manuel, qui l'ignore toujours, voir `advance_evening(..., respect_stop_flag=...)` déjà prêt côté serveur). Préchargement du titre suivant non branché : `TrackBytesCache.ensure` existe (jalon 3) mais rien n'appelle `evictExcept` avec la piste suivante pour éviter une coupure au changement de titre.
- **Bloc F, bandeau d'annonces et écran d'attente** : aucune table `Announcement`, aucune route, rien à l'écran. Décision prise en début de jalon : un CRUD minimal (texte, actif, dates de début et de fin) suffit pour ce jalon, la mise en forme soignée de la page d'administration reste au jalon 6. Rythme attendu (réglable) : chaque annonce 10 secondes, pause de 20 secondes, remplacée par « À suivre : [prénom] avec [titre] » sur les 30 dernières secondes de la chanson. Écran d'attente entre deux chansons avec décompte réglable (5 secondes par défaut, déjà la valeur de `inter_song_wait_seconds`) ou enchaînement quasi direct, au choix dans l'administration.
- **Bloc G, tests de bout en bout et démonstration** : scénario complet simulé (ouverture, plusieurs chanteurs, égalités, déplacement manuel, report, suppression, signalement, bandeau, écran d'attente, clôture, redémarrage avec reprise), puis démonstration réelle par Arnaud.

## Comment commencer la session

1. Exécuter les vérifications d'accès au dépôt listées dans `CLAUDE.md`.
2. Relire la section « Jalon en cours » de `CLAUDE.md`, en particulier « Décisions prises pendant le jalon 4 » et le correctif de reprise depuis le début.
3. Proposer à Arnaud un plan détaillé pour les blocs E, F et G restants, avec critères d'acceptation et démonstration finale.
4. **Attendre la validation d'Arnaud sur ce plan** avant d'écrire du code.
5. Créer la branche depuis `main` et livrer les blocs un par un, avec tests automatiques.
6. Prévoir un point de vérification en navigateur réel dès que `/screen` est modifié (blocs E et F), avant d'empiler davantage dessus.
7. En fin de session, mettre à jour la section « Jalon en cours » de `CLAUDE.md` (sans secret) et proposer la fusion dans `main`.

## Points d'attention hérités

- **Micro-coupure réseau** : l'écran reste autonome une fois une piste chargée. Le déclenchement de `advance` depuis l'écran (bloc E) ne doit pas dépendre d'un aller-retour WebSocket synchrone pour continuer à jouer ; une perte de connexion pendant l'appel ne doit pas bloquer la lecture en cours.
- **Mémoire du PC du kiosque** : le fond animé est réglé pour rester léger (`transform` uniquement, jamais de repeinture plein écran). Le bandeau d'annonces (bloc F) doit suivre la même règle.
- **Aucun secret nulle part.** Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.

Fin du document.
