# Jalon 5 : mode autonome

Document d'amorçage pour une session Claude Code sans contexte. Pas de plan détaillé pour ce jalon : les décisions fines (voir « Ce qui reste à trancher » plus bas) se prennent avec Arnaud au début de la session, comme pour les jalons précédents.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code.** La section « Jalon en cours » résume l'état du projet.
2. **`CAHIER_DES_CHARGES.md`**, en particulier les sections 2 (modes de fonctionnement), 3 (règles de la file, déjà codées au jalon 4), 4 (identification des clients en mode autonome), 5 (bibliothèque et recherche, demande créée par un client), 6 (demandes et pipeline, canal `client` déjà prévu depuis le jalon 2) et 9 (réglage du mode animateur ou autonome). Le jalon 5 est défini en section 14, point 6.

## Point en suspens avant de commencer

**Le jalon 4 n'est pas entièrement fusionné dans `main`.** Les blocs E (enchaînement automatique, préchargement), F (bandeau d'annonces, écran d'attente) et G (tests de bout en bout) sont codés et testés sur la branche `jalon-4-soiree-suite`, poussée sur `origin`, mais leur démonstration en navigateur réel n'a pas eu lieu (la bibliothèque ne contenait qu'une seule piste de test au moment de leur écriture). Demander à Arnaud où ça en est : s'il a pu tester entre-temps (le PC Windows traite maintenant les demandes avec CUDA, donc importer de vrais titres est redevenu simple), proposer la fusion avant de commencer le jalon 5 ; sinon, le signaler et laisser Arnaud décider de l'ordre.

## État du dépôt au début de cette session

- `main` contient les jalons 0 à 3, les blocs A à D du jalon 4 (soirée, chanteurs, file, télécommande), et le correctif de séparation sur carte graphique (CUDA) pour l'agent local.
- Branche `jalon-4-soiree-suite` toujours ouverte (voir « Point en suspens » ci-dessus).
- Pas de branche pour le jalon 5 : la créer depuis `main` une fois le point ci-dessus clarifié, par exemple `jalon-5-autonome`.
- Dernière suite de tests connue au vert sur `main` : 258 web, 65 worker (après le correctif CUDA, qui ajoute les tests de `select_device`), 34 tools, 50 front avec vitest. Commandes exactes dans `CLAUDE.md`, section « Commandes de test ».
- Décision du 2 décembre 2026 : le PC Windows d'Arnaud (RTX 3060, PyTorch CUDA) reste la machine qui traite les demandes de chansons, y compris les premiers imports de test. L'automatisation du traitement au niveau serveur reste hors sujet pour l'instant.

## Ce que le code apporte déjà

- **Soirée et file** (jalon 4, blocs A à D, dans `main`) : `Evening` avec `session_code` généré à l'ouverture, `Singer` par soirée, `QueueEntry` avec son algorithme de tri équitable, limite par chanteur, refus des doublons (`backend/app/queue.py`). C'est directement ce que le mode autonome doit réutiliser pour l'inscription et l'ajout côté client.
- **Canal des demandes** : `ImportJob.channel` connaît déjà la valeur `client` depuis le jalon 2 (`SongRequestChannel`), pensé justement pour ce jalon. Les demandes côté client passent par la même file de traitement que les demandes animateur.
- **Recherche de bibliothèque** : `GET /api/library/tracks`, accent-insensible, déjà utilisée par la télécommande (`LibrarySearch.tsx`). Le cahier des charges (section 5) demande le même composant pour l'interface client.
- **Authentification** : `Role = Literal["admin", "remote"]` (`backend/app/auth.py`), sessions par mot de passe. Le mode autonome a besoin d'un troisième mécanisme, par cookie d'appareil et non par mot de passe (section 4) : probablement pas un `Role` au sens actuel, plutôt une identification propre au client, à ne pas mélanger avec `require_admin`/`require_remote`.
- **Réglage de mode** : évoqué mais jamais créé (section 9, décision du jalon 4) : aucun bouton animateur/autonome dans l'administration aujourd'hui.

## Ce qui n'existe pas encore

- **QR code** : rien ne le génère ni ne l'affiche. Il doit encoder l'adresse de l'interface client avec le `session_code` de la soirée ouverte (section 4), affiché en bas à gauche de `/screen` uniquement en mode autonome (section 7, déjà prévu dans le CSS de l'écran pour ne pas gêner les paroles, mais pas implémenté).
- **Interface client** : aucune route, aucune page. Saisie du nom une fois, cookie de session lié à la soirée (pas à l'adresse MAC), recherche puis ajout d'un titre (section 5), création d'une demande si le titre est absent avec message « prochainement disponible » (sans délai annoncé).
- **Identification par cookie d'appareil** : à distinguer d'un compte ou d'un mot de passe. La rotation de la file se fait sur cet identifiant (section 4), pas sur le nom saisi (deux clients peuvent avoir le même prénom).
- **Limite par chanteur côté client** : message explicite (« Vous avez déjà trois chansons en attente ! », section 3), déjà implémenté côté serveur (`QueueLimitError`), reste à relier à l'interface client avec le bon message.
- **Blocage après l'heure de fin** : `can_still_accept` existe déjà (`backend/app/evening_service.py`, jalon 4) et distingue déjà animateur et client dans son usage prévu ; reste à le câbler côté route client avec le message « Dernière chanson passée, merci ! ».
- **Réglage du mode** (animateur ou autonome) dans l'administration : à créer, décision explicitement repoussée au jalon 5 par Arnaud pendant le jalon 4.

## Ce qui reste à trancher avec Arnaud en début de session

- Forme exacte du cookie d'appareil (durée de vie, renouvellement, ce qui se passe si le client change de téléphone en cours de soirée).
- Ce que voit exactement le client en mode autonome (pas la file, dit le cahier des charges en section 2 ; mais voit-il au moins sa propre position, ses demandes en cours ?).
- Que devient l'interface client quand aucune soirée n'est ouverte, ou quand le mode est animateur (le QR code n'existe pas dans ce cas).
- Comportement si le même appareil scanne le QR code de deux soirées différentes (code de session différent).

## Points d'attention hérités

- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Toujours reporté à une passe de finition (jalon 6 ou session dédiée) : ne pas construire l'interface client en copiant les défauts connus de la télécommande.
- Aucun secret nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.
- Prévoir une démonstration en navigateur réel par Arnaud dès que l'interface client existe (comme pour `/screen` aux jalons 3 et 4) : Claude n'a pas de navigateur pour la tester avant.

Fin du document.
