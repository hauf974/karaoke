# Jalon 4 : soirée, file et télécommande

Document d'amorçage pour une session Claude Code sans contexte. Il ne contient ni plan ni blocs à livrer : ces décisions sont à prendre avec Arnaud au début de la session.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code** (section « Vérification de l'accès au dépôt »). La section « Jalon en cours » y résume les jalons 0 à 3 et liste les décisions structurantes prises jusqu'ici.
2. **`CAHIER_DES_CHARGES.md`**, et en particulier les sections 2 (utilisateurs et modes), 3 (règles de la file d'attente), 7 (affichage à l'écran, bandeau et écran d'attente), 8 (contrôles pendant la chanson), 9 (administration) et 11 (données et persistance, cycle de vie d'une soirée). Le jalon 4 est défini en section 14, point 5 : ouverture et clôture de soirée, chanteurs, algorithme de file, mode animateur, boutons de la télécommande, signalement, écran d'attente, bandeau d'annonces, heure de fin.

## État du dépôt à la fin du jalon 3

- `main` contient les jalons 0, 1 et 2 fusionnés.
- Le jalon 3 (bibliothèque, recherche et lecture) est sur la branche `jalon-3-lecture`, **pas encore fusionné**. Vérifier avec `git branch --show-current` et `git log main..jalon-3-lecture --oneline` avant de créer la branche du jalon 4 : elle doit descendre de `jalon-3-lecture` si la fusion n'a pas encore eu lieu, de `main` sinon. Demander à Arnaud si ce n'est pas clair.
- Pas de branche en cours pour le jalon 4. La créer depuis la bonne base (voir ci-dessus) sous le nom `jalon-4-soiree`.
- Un commit par étape cohérente, messages en français, sans tiret semi-cadratin.
- Dernière suite de tests connue au vert sur `jalon-3-lecture` : 197 web, 58 worker (1 test lent désélectionné), 34 tools, 46 front (vitest). Commandes exactes dans `CLAUDE.md`.

## Ce que le code apporte déjà au jalon 4

- **Bibliothèque et recherche** : `GET /api/library/tracks` (recherche accent-insensible, multi-termes), `GET /api/library/tracks/{id}`, fichiers audio et paroles servis sous `/api/library/tracks/{id}/audio/{vocal|instrumental}` et `/lyrics`, décalage de synchronisation par piste (`PUT .../lyrics-offset`). Tout derrière `require_any_role` (admin ou télécommande).
- **État de lecture partagé** : `PlaybackHub` (`backend/app/playback.py`), WebSocket `/api/playback/ws`, commandes `load`, `play`, `pause`, `seek`, `settings` (volume de la voix, demi-tons, vitesse), `progress`, `stop`. **En mémoire, non persisté.**
- **Écran** : route `/screen`, protégée par le mot de passe de la télécommande, paroles sur trois lignes avec contour et remplissage progressif, fond animé léger, bouton « Démarrer la soirée » pour la politique de lecture automatique.
- **Télécommande** : recherche (`LibrarySearch`, pensé pour être réutilisé par l'interface client du jalon 5), réglages (`PlaybackControls`), connexion WebSocket avec reconnexion automatique (`usePlayback`).
- **Moteur audio du navigateur** : `PlayerEngine` (préchargement, mixage voix et instrumental, pause par fondu puis suspension du contexte, synchronisme des deux pistes). Étage de tonalité et de vitesse en bêta, désactivé par défaut (réglage d'administration `audio_effects_enabled`).
- Session de `/admin` et `/remote` : 30 jours.

## Ce qui n'existe pas encore

- Soirée : ouverture, clôture (manuelle ou à 12 heures), code de session.
- Chanteurs : identification côté animateur (liste des prénoms de la soirée, création à la volée). Le cookie d'appareil du mode autonome est hors périmètre, il arrive au jalon 5.
- File d'attente : aucune table, aucun algorithme de tri, aucune limite par chanteur.
- Boutons de la télécommande au-delà de lecture et pause : report, suppression, signalement (section 8).
- Écran d'attente entre deux chansons, bandeau d'annonces (section 7). L'écran `/screen` du jalon 3 affiche directement les paroles ou le message de file vide, sans ces deux éléments.
- Heure de fin de soirée et son calcul en continu.
- Persistance de l'état de lecture : `PlaybackHub` est en mémoire. La reprise après un redémarrage du serveur (section 12 : « la chanson interrompue repasse en tête de file ») demande de persister la soirée et la file, pas seulement l'état de lecture instantané.

## Comment commencer la session

1. Exécuter les vérifications d'accès au dépôt listées dans `CLAUDE.md`.
2. Lire `CAHIER_DES_CHARGES.md` en entier, puis relire les sections listées plus haut.
3. Relire la section « Jalon en cours » et les listes « Décisions prises pendant le jalon » de `CLAUDE.md`, en particulier celles du jalon 3 (état de lecture non persisté, réglage bêta de tonalité et de vitesse, décalage des paroles).
4. Demander à Arnaud si le jalon 3 a été fusionné dans `main` entre les deux sessions, et le résultat de sa démonstration (section « Démonstration du jalon 3, à faire par Arnaud » de `CLAUDE.md`), en particulier sa décision sur le réglage bêta.
5. Proposer à Arnaud un plan détaillé du jalon 4 : liste des blocs (un par commit), critères d'acceptation par bloc, démonstration finale, en reprenant la méthode des `TODO.md` des jalons précédents (consultables dans l'historique git des branches `jalon-1-pipeline`, `jalon-2-demandes`, `jalon-3-lecture`).
6. **Attendre la validation d'Arnaud sur ce plan** avant d'écrire du code.
7. Créer la branche `jalon-4-soiree` et livrer les blocs un par un, avec tests automatiques.
8. En fin de session, mettre à jour la section « Jalon en cours » de `CLAUDE.md` (sans secret) et proposer la fusion dans `main`.

## Points d'attention hérités des jalons précédents

- **État de lecture non persisté** : le jalon 3 a délibérément laissé `PlaybackHub` en mémoire. Le jalon 4 est le bon moment pour décider comment la soirée (file, chanteurs, piste en cours) survit à un redémarrage, et si `PlaybackHub` doit être remplacé ou simplement complété.
- **Étage de tonalité bêta** : désactivé par défaut. Si la démonstration d'Arnaud (section dédiée de `CLAUDE.md`) a montré un résultat décevant, ne pas chercher à l'améliorer dans ce jalon sans qu'il le demande explicitement : c'est une fonctionnalité annexe, pas indispensable.
- **Deux pistes Opus à mixer dans le navigateur**, déjà en place (`PlayerEngine`). Le jalon 4 n'a pas besoin d'y toucher, sauf si la file d'attente doit déclencher un enchaînement automatique entre deux titres (préchargement du suivant, actuellement non branché : `TrackBytesCache.ensure` existe mais rien n'appelle encore `evictExcept` avec la piste suivante).
- **Pas de WebSocket pour les clients**, seulement pour la télécommande et l'écran (déjà le cas). Le mode autonome du jalon 5 n'en aura pas non plus.
- **Micro-coupure réseau** : l'écran reste autonome une fois une piste chargée (ne dépend du WebSocket que pour recevoir des commandes), déjà le cas depuis le jalon 3. Vérifier que l'ajout de la file n'introduit pas une dépendance cachée au WebSocket pour la lecture en cours.
- **Mémoire du serveur de prod et du PC du kiosque** : voir les jalons 1 à 3. Le fond animé est déjà réglé pour rester léger ; l'ajout d'un bandeau d'annonces doit suivre la même règle (`transform` uniquement, jamais de repeinture plein écran).
- **Aucun secret nulle part.** Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.

Fin du document.
