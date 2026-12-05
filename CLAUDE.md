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

## Documents du projet (une seule source par sujet)

| Fichier | Contenu | Qui le modifie |
|---|---|---|
| `CAHIER_DES_CHARGES.md` | Besoin fonctionnel : **quoi** et **pourquoi** | Seulement après accord d'Arnaud |
| `BACKLOG.md` | Travail à faire, sprint en cours, définition de « terminé » | Le product owner (Claude), à chaque sprint |
| `CHECKLIST_HUMAINE.md` | Vérifications manuelles en navigateur ou sur matériel réel | Ajout à chaque sprint, cochage par Arnaud |
| `docs/DECISIONS.md` | Journal des décisions techniques, jalon par jalon | Ajout à chaque décision non évidente |
| `CLAUDE.md` (ce fichier) | Règles de travail et commandes | Rarement |

Pas d'information en double : un fait vit dans un seul de ces fichiers, les autres y renvoient.

## Résumé technique

- Backend Python (FastAPI, WebSockets), SQLite en mode WAL, front TypeScript (React, Vite), Docker Compose.
- Imports traités par l'agent `tools/local_worker.py` sur le PC d'administration (Windows, CUDA) ; le conteneur worker du serveur est désactivé par défaut.
- Serveur de production modeste (i5 6e génération, 8 Go) : rien de lourd n'y tourne en soirée. Aucun outil installé hors des conteneurs.

## Méthode de travail (Scrum allégé)

- **Rôles** : Arnaud est le client final, il tranche les questions fonctionnelles. Claude est product owner et scrum master : il tient `BACKLOG.md`, découpe les sprints, tranche les questions techniques et délègue le développement à des sous-agents (développement, revue de code, recette Playwright).
- **Sprint** : un incrément cohérent, sur sa propre branche (`sprint-N-sujet`), fusionné dans `main` et poussé dès que la définition de « terminé » de `BACKLOG.md` est remplie. Autorisation permanente de fusionner et pousser (décision du 2 décembre 2026), sans démonstration préalable en navigateur.
- **Code** : minimaliste, commenté là où le pourquoi n'est pas évident, patrons de conception seulement quand ils simplifient. Chaque fonction et chaque unité de code a son test unitaire.
- **Rendu** : vérifié automatiquement par Playwright dans un conteneur, sans rien installer sur le serveur de dev ni sortir du répertoire de travail.
- **Priorités (décision d'Arnaud du 5 décembre 2026)** : l'ergonomie de l'écran et de la télécommande passe avant la checklist humaine, puis la checklist (mode animateur), puis le mode autonome en dernier.
- Commits en français, courts, un par étape cohérente. Jamais de `git push --force`, de `git reset --hard` sur du travail non sauvegardé ni de réécriture d'historique sans demande explicite. Pas de déploiement en production sans demande explicite d'Arnaud.
- En fin de sprint : mettre à jour `BACKLOG.md`, `CHECKLIST_HUMAINE.md` et, si besoin, `docs/DECISIONS.md`.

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

# Recette visuelle Playwright (sprint 1), entièrement dans des conteneurs :
# projet compose `karaoke-e2e` isolé (réseau propre, aucun port publié, base
# et bibliothèque éphémères, mots de passe fictifs), supprimé en fin de course.
# Arguments transmis à `playwright test` (par exemple `-g 1024x768`).
# Captures : e2e/artifacts/screenshots/ ; rapport : e2e/artifacts/report/.
./e2e/run.sh
```

Si `karaoke-web` ou `karaoke-worker` n'existent pas encore localement, les construire d'abord avec `docker compose build` (ou `docker build --target web -t karaoke-web .` / `docker build -t karaoke-worker ./worker` selon le Dockerfile concerné).

## Langue et typographie

- Textes visibles par les utilisateurs, documentation et messages de commit : en français irréprochable, avec tous les accents.
- Ne jamais utiliser de tiret semi-cadratin, ni dans les textes de l'interface, ni dans la documentation, ni dans les commentaires.
- Noms de variables, de fonctions et de fichiers : en anglais.

