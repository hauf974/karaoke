# Jalon 6 : administration et finitions (partie fonctionnelle)

Document d'amorçage pour une session Claude Code sans contexte.

## Lecture obligatoire avant toute action

1. **`CLAUDE.md`** à la racine : règles impératives, vérifications d'accès au dépôt GitHub, secrets, méthode, langue et typographie. **Exécuter les vérifications d'accès au dépôt avant tout code.** Section « Méthode de travail » : depuis le 2 décembre 2026, chaque jalon ou bloc se fusionne dans `main` et se pousse dès que ses tests automatiques sont au vert, **sans attendre de démonstration en navigateur**. Les démonstrations réelles sont groupées dans `CHECKLIST_HUMAINE.md`, exécutées en une seule passe une fois l'application fonctionnellement complète.
2. **`CAHIER_DES_CHARGES.md`**, sections 5 (critère de fiabilité), 6.4 (alertes), 9 (administration), 11 (persistance, options de clôture) et 14, point 7 (définition du jalon 6).
3. **`CHECKLIST_HUMAINE.md`** : accumule tout ce qui reste à vérifier à la main, jalon après jalon. Ajouter les points du jalon 6 au fil de l'avancement, pas seulement à la fin.

## État du dépôt au début de cette session

- `main` contient les jalons 0 à 5 complets (y compris les blocs E à G du jalon 4 et tout le jalon 5), fusionnés et poussés sur `origin` le 2 décembre 2026.
- Branche `jalon-6-admin-finitions` créée depuis `main` pour ce jalon.
- Dernière suite de tests connue au vert sur `main` : 317 web, 65 worker, 34 tools, 87 front. Commandes exactes dans `CLAUDE.md`, section « Commandes de test ».
- Un plan détaillé du jalon 6 a été discuté et approuvé avec Arnaud en fin de session précédente (voir « Décisions » ci-dessous). S'il n'est pas retrouvable dans l'historique de conversation, relire ce document suffit pour redémarrer.

## Décisions déjà prises avec Arnaud pour ce jalon

- **Contrôle de fiabilité** (section 5) appliqué juste après le téléchargement de la vidéo, avant normalisation et séparation (pour ne pas payer le coût CPU/GPU de Demucs sur une vidéo probablement mauvaise). Règles : l'artiste et le titre demandés doivent apparaître dans le titre de la vidéo (comparaison repliée, sans accent) ; durée entre 2 et 8 minutes ; si le titre contient « live », « remix », « cover » ou « reprise », ce mot doit aussi figurer dans la demande (artiste ou titre tapé), sinon la demande passe en statut « à vérifier » (nouvelle valeur `ImportStatus.TO_CHECK`). Un import fait directement par URL (vidéo choisie explicitement) ignore ce contrôle.
- Actions sur une demande d'import (page « Demandes » de l'administration, pas la file de chansons de la soirée) : **« retirer » supprime définitivement, « bloquer » met en pause** (nouvelle valeur `ImportStatus.BLOCKED`, aucun agent ne la reprend, récupérable plus tard). « Relancer » une demande « à vérifier » la force à repasser par le pipeline complet (`ImportJob.bypass_reliability_check = True`).
- **Canal d'alerte : mail et Telegram disponibles, un seul actif à la fois** (réglage d'administration `alert_channel`). Les secrets (jetons, mot de passe SMTP) viennent de `.env`, jamais d'un réglage stocké en base, conformément à la règle déjà écrite dans `CLAUDE.md`.
- **Édition manuelle des paroles : zone de texte unique au format LRC brut**, validée avant écriture sur disque.
- Suppression d'une piste refusée si elle est dans la file active de la soirée ouverte. Remplacement d'une version ratée conserve l'identifiant de piste (jamais de suppression puis recréation, pour ne pas casser une référence de file). Correction de métadonnées : ne renomme pas le dossier sur disque (identifiant interne, sans conséquence).
- Lots de demandes hors soirée : `POST /admin/imports/batch`, canal `batch` (déjà prévu depuis le jalon 2, jamais utilisé). Front minimal : une zone de texte, une entrée par ligne.
- Options de clôture de soirée (section 11, « à préciser ») : rien de nouveau au-delà de la clôture manuelle et automatique à 12 heures déjà codées, sauf si Arnaud a une idée précise en tête — à lui redemander si ce point n'a pas été tranché davantage depuis.
- Sauvegarde/restauration et soirée test à blanc : aucun code à écrire, uniquement des cases à vérifier dans `CHECKLIST_HUMAINE.md` (la sauvegarde est gérée par les scripts existants du serveur, hors dépôt).

## Découpage en blocs

Pas d'ordre strictement imposé ; chaque bloc se fusionne dans `main` dès ses tests automatiques au vert.

- **Bloc A** — Gestion de la bibliothèque admin : suppression, correction de métadonnées, remplacement d'une version ratée (`backend/app/routes/admin_library.py`, front `LibrarySection.tsx`).
- **Bloc B** — Édition manuelle des paroles : `serialize_lrc` (inverse de `parse_lrc`), route d'écriture, champ de texte dans l'administration.
- **Bloc C** — Demandes : filtrage par statut/canal, actions relancer/bloquer/débloquer/retirer, nouvelles valeurs `ImportStatus.TO_CHECK` et `ImportStatus.BLOCKED`.
- **Bloc D** — Contrôle de fiabilité dans le pipeline (worker) : fonction `check_reliability`, intégration dans `orchestrator.py` juste après le téléchargement, propagation du drapeau de contournement depuis `tools/local_worker.py`.
- **Bloc E** — Lots de demandes hors soirée : route `batch`, zone de texte front avec parseur pur testable.
- **Bloc F** — Canal d'alerte : réglages d'environnement (`backend/app/config.py`, `.env.example`), `backend/app/alerts.py`, déclenchement dans `backend/app/maintenance.py` (job en erreur ou à vérifier, absence d'agent connecté).
- **Bloc G** — Documentation : tenir `CLAUDE.md` et `CHECKLIST_HUMAINE.md` à jour à chaque bloc, pas seulement à la fin. Réécrire ce `TODO.md` pour la suite une fois le jalon 6 entièrement fusionné (il n'y a pas de jalon 7 défini dans le cahier des charges : `CHECKLIST_HUMAINE.md` devient alors le document pilote).

Détail complet de chaque bloc (fichiers précis, fonctions à réutiliser) : voir le plan approuvé en fin de session précédente, résumé ci-dessus si le plan lui-même n'est pas accessible.

## Points d'attention hérités

- Arnaud juge l'ergonomie actuelle de la télécommande mauvaise. Toujours reporté : aucune passe d'ergonomie ou d'esthétique avant la validation complète de `CHECKLIST_HUMAINE.md` (décision du 2 décembre 2026).
- Aucun secret nulle part. Toujours relire `git diff --cached` avant commit. Le hook pre-commit gitleaks est en place.
- La bibliothèque réelle reste quasi vide (voir `CHECKLIST_HUMAINE.md`, « Prérequis commun ») : importer plusieurs titres réels avec l'agent local dès que possible, pour pouvoir éprouver les nouvelles fonctions (contrôle de fiabilité en particulier) avec de vraies demandes.

Fin du document.
