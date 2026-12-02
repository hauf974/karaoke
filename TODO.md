# Suite du projet : checklist humaine, puis ergonomie et esthétique

Document d'amorçage pour une session Claude Code sans contexte.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code.**
2. **`CAHIER_DES_CHARGES.md`**, section 14 : tous les jalons fonctionnels (0 à 6) sont maintenant fusionnés dans `main`.
3. **`CHECKLIST_HUMAINE.md`** : document pilote à partir de maintenant. Il accumule tout ce qui n'a jamais été vérifié en navigateur réel depuis le jalon 1.

## État du dépôt au début de cette session

- `main` contient les jalons 0 à 6 complets, fusionnés et poussés sur `origin`.
- Dernière suite de tests connue au vert sur `main` : 390 web, 88 worker, 35 tools, 94 front. Commandes exactes dans `CLAUDE.md`, section « Commandes de test ».
- **Tous les jalons fonctionnels prévus par le cahier des charges (section 14) sont écrits.** Aucun n'a été démontré en navigateur réel depuis le jalon 3 (blocs A à D du jalon 4 exceptés). `CHECKLIST_HUMAINE.md` liste précisément quoi vérifier, jalon par jalon.

## Ce qu'il reste à faire, dans l'ordre

1. **Exécuter `CHECKLIST_HUMAINE.md` en une seule passe, avec Arnaud.** C'est la priorité absolue avant toute autre tâche : importer de vrais titres, basculer le serveur de dev sur `main`, et parcourir la checklist section par section (jalons 1 à 6). Corriger ce qu'elle révèle au fil de l'eau, comme pour les démonstrations précédentes (jalon 3, jalon 4 blocs A à D) : c'est systématiquement le passage en navigateur réel qui a trouvé les bugs jusqu'ici, jamais les tests automatiques seuls.
2. **Ne pas commencer de passe d'ergonomie ou d'esthétique avant que cette checklist soit entièrement cochée et validée par Arnaud** (décision du 2 décembre 2026, voir `CLAUDE.md` et le bas de `CHECKLIST_HUMAINE.md`).
3. Une fois la checklist validée : passe d'ergonomie et d'esthétique, dont la liste est déjà amorcée en bas de `CHECKLIST_HUMAINE.md` (télécommande, mise en forme de l'administration, interface client, écran). Redemander à Arnaud s'il veut tout traiter d'un coup ou par petites sessions.
4. Si la checklist révèle un écart de comportement avec le cahier des charges (pas seulement un bug d'implémentation), le signaler à Arnaud avant de corriger : certains points (par exemple les options de clôture de soirée, section 11, jamais précisées) demandent sa décision.

## Points d'attention hérités

- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Toujours reporté, voir point 2 ci-dessus.
- Aucun secret nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.
- Méthode de fusion : elle reste la même pour toute correction trouvée pendant la checklist (fusionner et pousser dès que les tests automatiques du correctif sont au vert, sans attendre une nouvelle démonstration complète).

Fin du document.
