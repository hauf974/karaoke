# Jalon 4 : démonstration réelle et fusion

Document d'amorçage pour une session Claude Code sans contexte. Les blocs A à G du jalon 4 sont codés et testés sur la branche `jalon-4-soiree-suite`, poussée sur `origin`, mais **pas encore fusionnés dans `main`** : la démonstration réelle en navigateur reste à faire, et Arnaud doit valider la fusion.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code.** La section « Jalon en cours » résume l'état du jalon 4, en particulier « Décisions prises pendant les blocs E, F et G du jalon 4 ».
2. **`CAHIER_DES_CHARGES.md`**, sections 3, 7, 8, 9 et 12 si une décision de cette suite doit être revisitée.

## État du dépôt au début de cette session

- Branche `jalon-4-soiree-suite`, trois commits par-dessus `main` : bloc E (`a7ddc09`), bloc F (`f7f429c`), bloc G (`19b1240`). Poussée sur `origin`.
- Tests au vert : 289 web, 58 worker, 34 tools, 72 front (vitest). Commandes exactes dans `CLAUDE.md`, section « Commandes de test ».
- **Aucune démonstration réelle des blocs E, F et G.** Décision explicite d'Arnaud le 2026-12-01 : la bibliothèque ne contient que la piste de `tools/make_demo_track.py`, et la règle anti-doublon (section 3) empêche d'ajouter une seconde chanson différente pour tester un enchaînement entre deux titres. On a avancé en supposant que le code fonctionne (suites automatiques au vert), mais rien de tout cela n'a été vu dans un navigateur.

## Ce qu'il reste à faire, dans l'ordre

1. **Importer quelques titres réels** avec l'agent local (`tools/local_worker.py`) depuis `/admin`, pour avoir au moins deux ou trois chansons distinctes en bibliothèque. Sans ça, impossible de tester un enchaînement, une limite par chanteur ou un doublon avec de vraies chansons.
2. **Démonstration réelle par Arnaud sur `http://192.168.1.100:8080`**, après avoir basculé le serveur de dev sur la branche `jalon-4-soiree-suite` (`git fetch origin && git checkout jalon-4-soiree-suite`, puis reconstruire et redémarrer les conteneurs). Vérifier en particulier :
   - l'enchaînement automatique entre deux chansons différentes, sans toucher à la télécommande ;
   - le bouton « Chanson suivante » qui démarre maintenant lui-même la lecture ;
   - « arrêt à la fin de la chanson en cours » : la chanson va jusqu'au bout, l'écran se met en pause, rien n'est consommé dans la file ;
   - le changement de titre quasi instantané (préchargement) ;
   - le bandeau d'annonces (en créer deux ou trois dans `/admin`) qui défile pendant la chanson et bascule sur « À suivre : [prénom] avec [titre] » dans les dernières secondes ;
   - l'écran d'attente entre deux chansons, avec son décompte, puis démarrage automatique ;
   - les réglages `banner_enabled` et `waiting_screen_enabled` à `false` (plus rien en haut / enchaînement direct).
3. **Corriger ce que la démonstration révèle.** Comme pour les blocs précédents, c'est le passage en navigateur réel qui a trouvé les bugs jusqu'ici (jalon 3, bloc D) : ne pas supposer que les suites automatiques suffisent.
4. **Mettre à jour `CLAUDE.md`** avec le résultat de la démonstration (bugs trouvés et corrigés, ou confirmation que tout fonctionne).
5. **Proposer la fusion dans `main`** une fois la démonstration validée par Arnaud. Pas de fusion sans cette validation explicite (règle du dépôt).
6. Après la fusion, préparer le jalon 5 (mode autonome : QR code avec code de session, cookie d'appareil, limite par chanteur, refus des doublons côté client, lien avec la file de demandes du jalon 2, message « prochainement disponible »).

## Points d'attention hérités

- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Pas un blocage pour cette session : à garder en tête pour une passe de finition (jalon 6 ou session dédiée).
- Micro-coupure réseau : l'écran reste autonome une fois une piste chargée ; l'appel `advance` automatique tolère un échec (réessai après délai, jamais de blocage de la lecture en cours).
- Aucun secret nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.

Fin du document.
