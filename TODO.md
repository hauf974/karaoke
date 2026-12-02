# Jalons 4 (suite) et 5 : démonstration réelle et fusion

Document d'amorçage pour une session Claude Code sans contexte. Le jalon 4 (blocs E à G) et le jalon 5 (mode autonome) sont tous les deux **codés et testés, mais aucun des deux n'a été démontré en navigateur réel ni fusionné dans `main`.** Le jalon 5 a été construit par-dessus le jalon 4 non fusionné (décision d'Arnaud, voir plus bas) : les deux se démontrent et se fusionnent ensemble.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code.** La section « Jalon en cours » résume l'état des jalons 4 et 5, en particulier « Décisions prises pendant les blocs E, F et G du jalon 4 » et « Décisions prises pendant le jalon 5 ».
2. **`CAHIER_DES_CHARGES.md`**, sections 2, 3, 4, 5, 7, 8, 9 et 12 si une décision doit être revisitée.

## État du dépôt au début de cette session

- `main` contenait les jalons 0 à 3 et les blocs A à D du jalon 4 seulement.
- Branche `origin/jalon-4-soiree-suite` : blocs E, F et G du jalon 4 (bandeau d'annonces, écran d'attente, enchaînement automatique), codés et testés, jamais démontrés en navigateur (bibliothèque à un seul titre de test au moment de leur écriture).
- Décision d'Arnaud en début de session : **planifier le jalon 5 tout de suite**, sans attendre la démonstration ni la fusion du jalon 4. La branche `jalon-5-autonome` a donc été créée depuis `origin/jalon-4-soiree-suite`, pas depuis `main`, pour éviter des conflits certains sur `ScreenPage.tsx`, `styles.css`, `admin_settings.py` et `api.ts`.
- Conséquence : `jalon-5-autonome` contient maintenant les blocs A à G du jalon 4 **et** le jalon 5. Tests au vert sur cette branche : 317 web, 65 worker, 34 tools, 87 front (vitest). Commandes exactes dans `CLAUDE.md`, section « Commandes de test ».

## Ce qu'il reste à faire, dans l'ordre

1. **Importer quelques titres réels** avec l'agent local (`tools/local_worker.py`) depuis `/admin` (PC Windows, CUDA), pour avoir au moins trois ou quatre chansons distinctes en bibliothèque. Sans ça, ni l'enchaînement entre deux titres différents (jalon 4), ni la limite par chanteur, ni les doublons, ni la rotation équitable entre deux clients (jalon 5) ne peuvent être éprouvés avec de vraies chansons.
2. **Démonstration réelle par Arnaud sur `http://192.168.1.100:8080`**, après avoir basculé le serveur de dev sur la branche `jalon-5-autonome` (`git fetch origin && git checkout jalon-5-autonome`, puis reconstruire et redémarrer les conteneurs). Vérifier dans l'ordre :
   - **Jalon 4 (blocs E à G)**, jamais vu en navigateur :
     - l'enchaînement automatique entre deux chansons différentes, sans toucher à la télécommande ;
     - le bouton « Chanson suivante » qui démarre lui-même la lecture ;
     - « arrêt à la fin de la chanson en cours » : la chanson va jusqu'au bout, l'écran se met en pause, rien n'est consommé dans la file ;
     - le changement de titre quasi instantané (préchargement) ;
     - le bandeau d'annonces (en créer deux ou trois dans `/admin`) qui défile pendant la chanson et bascule sur « À suivre : [prénom] avec [titre] » dans les dernières secondes ;
     - l'écran d'attente entre deux chansons, avec son décompte, puis démarrage automatique ;
     - les réglages `banner_enabled` et `waiting_screen_enabled` à `false` (plus rien en haut / enchaînement direct).
   - **Jalon 5 (mode autonome)**, jamais vu en navigateur, avec un vrai téléphone sur le même réseau que le serveur de dev :
     - activer `autonomous_mode` dans /admin, ouvrir une soirée depuis /remote : le QR code apparaît en bas à gauche de `/screen` ; le désactiver : il disparaît ;
     - scanner le QR code avec un téléphone, s'inscrire avec un prénom, chercher un titre, l'ajouter : il doit apparaître dans la file de `/remote` avec le bon chanteur ;
     - ajouter quatre titres au même chanteur : le quatrième doit être refusé avec « Vous avez déjà trois chansons en attente ! » ;
     - un deuxième téléphone avec le même prénom que le premier : deux chanteurs distincts, rotation équitable correcte dans `/remote` (jamais testé avec de vrais appareils, seulement avec `TestClient`) ;
     - chercher un titre absent : demande créée, message « prochainement disponible », demande visible dans /admin sous le canal « client » ; la soumettre une deuxième fois : une seule demande (fusion) ;
     - régler une heure de fin déjà dépassée : le téléphone est bloqué avec « Dernière chanson passée, merci ! », l'animateur peut toujours forcer un ajout depuis /remote ;
     - clôturer la soirée : le téléphone retombe sur « Aucune soirée en cours » ; en rouvrir une autre : réinscription demandée.
3. **Corriger ce que la démonstration révèle.** Comme pour les jalons précédents, c'est le passage en navigateur réel qui a trouvé les bugs jusqu'ici (jalon 3, bloc D ; jalon 4, blocs A à D) : ne pas supposer que les suites automatiques suffisent, en particulier pour le jalon 5 qui n'a jamais ouvert `/join` dans un vrai navigateur.
4. **Mettre à jour `CLAUDE.md`** avec le résultat de la démonstration (bugs trouvés et corrigés, ou confirmation que tout fonctionne), pour les deux jalons.
5. **Proposer la fusion dans `main`** une fois la démonstration validée par Arnaud. Pas de fusion sans cette validation explicite (règle du dépôt).
6. Après la fusion, jalon 6 (administration et finitions) : sections de l'administration, demandes à vérifier, édition des paroles, gestion des annonces, alertes par mail ou Telegram, lots de demandes, options de clôture, sauvegarde et restauration testées, soirée test à blanc. Voir aussi les points « Non vérifié » consignés dans `CLAUDE.md` à la fin de la section jalon 5.

## Ce qui reste à trancher avec Arnaud à la prochaine session

- Rien d'ouvert sur le périmètre du jalon 5 lui-même (toutes les questions posées en début de session précédente ont eu une réponse, consignée dans `CLAUDE.md`). Les seules inconnues restantes relèvent de la démonstration réelle (point 2 ci-dessus), pas de décisions de conception.

## Points d'attention hérités

- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Pas un blocage : à garder en tête pour une passe de finition (jalon 6 ou session dédiée). Ne pas construire l'interface client (`/join`) en copiant ses défauts connus.
- Micro-coupure réseau : l'écran reste autonome une fois une piste chargée ; l'appel `advance` automatique tolère un échec (réessai après délai, jamais de blocage de la lecture en cours).
- Simplification assumée au jalon 5 : `ImportJob.requested_by_device_id` n'est pas rattaché à une soirée. Une demande client encore en attente reste visible par son auteur après la clôture de la soirée, contrairement à la file qui est bien scindée par soirée. À revisiter si ça surprend à l'usage.
- Aucun secret nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.

Fin du document.
