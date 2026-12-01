# Jalon 3 : bibliothèque, recherche et lecture

Document d'amorçage pour une session Claude Code sans contexte. Il ne contient ni plan ni blocs à livrer : ces décisions sont à prendre avec Arnaud au début de la session.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code** (section « Vérification de l'accès au dépôt »). La section « Jalon en cours » y résume les jalons 0, 1 et 2 et liste les décisions structurantes prises jusqu'ici.
2. **`CAHIER_DES_CHARGES.md`**, et en particulier les sections 5 (bibliothèque et recherche), 7 (affichage à l'écran), 8 (contrôles pendant la chanson), 11 (données et persistance) et 12 (infrastructure, préchargement). Le jalon 3 est défini en section 14, point 4 : recherche unique, écran plein écran, paroles sur trois lignes avec contour, fond animé, réglages audio en temps réel (voix, tonalité, vitesse), préchargement des pistes.

## État du dépôt à la fin du jalon 2

- `main` contient les jalons 0, 1 et 2 fusionnés.
- Pas de branche en cours. Créer `jalon-3-lecture` depuis `main` au début de la session (`git checkout -b jalon-3-lecture`).
- Un commit par étape cohérente, messages en français, sans tiret semi-cadratin.
- Dernière suite de tests connue au vert sur `main` : 135 (web), 59 (worker), 26 (outils). Les tests des outils s'exécutent dans le conteneur `worker` avec `PYTHONPATH=/repo/backend:/repo/worker` et le dépôt monté en lecture seule.

## Ce que le code apporte déjà au jalon 3

- Table `tracks` avec `artist`, `title`, `duration_seconds`, `vocal_path`, `instrumental_path`, `lyrics_path`, `status`, `source`. Deux statuts : `ready` et `lyrics_missing`.
- Route `GET /api/admin/library` qui liste les pistes triées par artiste puis titre.
- Fichiers audio Opus (voix et instrumental séparés) et paroles `.lrc` servies depuis `/library` (volume Docker).
- Front React/Vite avec sections `RequestsSection` et `AgentsSection` dans `/admin`. Rien côté lecteur ni télécommande.

## Ce qui n'existe pas encore

- Route publique de recherche dans la bibliothèque.
- Route et interface de télécommande `/remote` (au-delà du login).
- Écran de lecture plein écran.
- Préchargement des pistes.
- Réglages temps réel (volume voix, tonalité, vitesse).
- Soirée, chanteurs, file d'attente (c'est le jalon 4).

## Comment commencer la session

1. Exécuter les vérifications d'accès au dépôt listées dans `CLAUDE.md`.
2. Lire `CAHIER_DES_CHARGES.md` en entier, puis relire les sections 5, 7, 8, 11 et 12.
3. Relire la section « Jalon en cours » et les deux listes « Décisions prises pendant le jalon 1 / 2 » de `CLAUDE.md`.
4. Proposer à Arnaud un plan détaillé du jalon 3 : liste des blocs (un par commit), critères d'acceptation par bloc, démonstration finale, en reprenant la méthode des TODO.md des jalons 1 et 2 (consultables dans l'historique git des branches `jalon-1-pipeline` et `jalon-2-demandes`).
5. **Attendre la validation d'Arnaud sur ce plan** avant d'écrire du code.
6. Créer la branche `jalon-3-lecture` et livrer les blocs un par un, avec tests automatiques.
7. En fin de session, mettre à jour la section « Jalon en cours » de `CLAUDE.md` (sans secret) et proposer la fusion dans `main`.

## Points d'attention hérités des jalons précédents

- **Mémoire du serveur de prod** : 8 Go, environ 5 Go libres en soirée. Le PC du kiosque sert sept ou huit écrans, il faut une animation de fond légère (dégradé animé lent, pas de clip). Voir section 7 du cahier.
- **Préchargement** : le navigateur du kiosque doit précharger la chanson en cours en entier puis la suivante, pour résister aux micro-coupures réseau (section 12).
- **Paroles** : trois lignes visibles (précédente, en cours, suivante), remplissage progressif ligne par ligne, contour épais. La synchronisation vient de fichiers `.lrc` (horodatage par ligne, pas par mot). Le remplissage mot à mot n'est pas garanti par LRCLIB.
- **Pas de WebSocket pour les clients**, seulement pour la télécommande. Les décisions sur l'écran de lecture arrivent dans le jalon 4, mais les primitives (lecture, pause, volume voix, tonalité, vitesse) sont mises en place dans le jalon 3.
- **Deux pistes Opus** à mixer dans le navigateur (voix + instrumental). La tonalité et la vitesse se règlent côté navigateur, le serveur ne recalcule rien (section 12).
- **Aucun secret** nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.

Fin du document.
