# Backlog produit

Tenu par le product owner (Claude). Arnaud, client final, tranche les questions fonctionnelles ; les questions techniques sont tranchées ici et consignées dans `docs/DECISIONS.md`. Le besoin détaillé est dans `CAHIER_DES_CHARGES.md` : ce fichier ne le répète pas, il le découpe.

## Définition de « terminé » (valable pour chaque sprint)

1. Chaque fonction et chaque unité de code nouvelle ou modifiée a son test unitaire (pytest côté Python, vitest côté front).
2. Toutes les suites sont au vert : web, worker, tools, front, et recette Playwright dès qu'elle existe (commandes dans `CLAUDE.md`).
3. Toute interface modifiée est vérifiée par Playwright dans un conteneur (captures relues par le product owner).
4. Revue de code par un sous-agent dédié, sans remarque bloquante restante.
5. Code minimaliste, commenté là où le pourquoi n'est pas évident, sans duplication ni code mort.
6. Textes visibles en français avec accents, aucun tiret semi-cadratin, aucun secret.
7. `CHECKLIST_HUMAINE.md` complétée de ce que les tests automatiques ne peuvent pas garantir, `docs/DECISIONS.md` complété si besoin.
8. Branche fusionnée dans `main`, `main` poussé sur `origin`.

## Sprint en cours

**Sprint 5** : écran de chant iso avec la fenêtre Lecture de l'application de bureau (comportement des paroles). La passe humaine par Arnaud (`CHECKLIST_HUMAINE.md`, partie A puis partie B) vient ensuite, en sprint 6.

## Sprints planifiés (jalon 7 : ergonomie et mémoire)

### Sprint 0 : organisation du suivi (terminé)

- Documents de suivi réorganisés : une source par sujet (voir le tableau de `CLAUDE.md`). `TODO.md` et le document d'instructions sur l'ergonomie fondus dans le cahier des charges et ce backlog.

### Sprint 1 : recette visuelle et écran de chant (terminé)

Recette lancée par `./e2e/run.sh`. Cause et choix techniques : `docs/DECISIONS.md`, section « Sprint 1 ».


- **1.1 Socle Playwright.** Étape Docker dédiée, hors build par défaut, qui démarre l'application avec une base de test et des pistes factices, et lance les scénarios Playwright. Captures enregistrées dans un dossier ignoré par git.
- **1.2 Paroles jamais coupées.** Diagnostic de la cause, puis placement du bloc vers 40 % de la hauteur, police bornée selon la hauteur, retour à la ligne et réduction des lignes longues, aucune superposition avec le bandeau du haut ni le QR code (cahier, section 7).
  - Acceptation : scénario Playwright en 1920x1080, 1366x768, 1280x720 et 1024x768, avec des lignes très longues : chaque ligne est entièrement dans la fenêtre et hors des zones du bandeau et du QR code.

### Sprint 2 : backend de la mémoire, de la recherche et de la file (terminé)

Contrats des nouvelles routes et choix techniques : `docs/DECISIONS.md`, section « Sprint 2 ».


- **2.1 Mémoire des soirées.** Historique des chansons lancées (soirée, horodatage, piste, prénom), conservé entre soirées ; une relance depuis le début ne compte pas. Compteur de passages par piste dérivé de cet historique.
- **2.2 Tags.** Relation plusieurs à plusieurs entre pistes et tags, affectation possible par script. Pas d'interface.
- **2.3 Recherche classée.** Plusieurs mots, insensible aux accents et à la casse, ordre de la section 5 du cahier, départage par nombre de passages. Route « les plus chantées ».
  - Acceptation : « cabrel mourir » donne « Je l'aime à mourir » en premier ; « mourir » donne d'abord les titres puis les artistes.
- **2.4 Recherche dans les paroles.** Route séparée, index plein texte sur les paroles sans balises de minutage ni accents, tenu à jour à l'import, au remplacement et à l'édition des paroles.
- **2.5 File.** Action « Attendre » sur la chanson en cours ; action « Trier automatiquement » qui retire tous les épinglages, avec annulation possible ; réglage `queue_auto_sort_on_add` (activé par défaut, ajout en fin de file sinon) ; volume de la voix remis à 0 à chaque nouvelle chanson.

### Sprint 3 : télécommande, coquille et onglet Recherche (terminé)

Choix techniques : `docs/DECISIONS.md`, section « Sprint 3 ». Ajouté en cours de sprint : route `POST /api/remote/requests` (demande d'ajout de l'animateur, qui n'existait pas) et « Les plus chantées » sur `/join` quand le champ est vide.


- **3.1 Coquille.** Page unique en `100dvh`, sans défilement de la page, barre d'onglets en bas (loupe, triangle, roue crantée), défilement interne par onglet, état conservé entre onglets, saisie à 16 px minimum.
- **3.2 Onglet Recherche.** Les plus chantées par défaut (route `most-played`, jamais `tracks?q=` à vide ; prévoir le cas d'une liste vide tant que rien n'a été chanté), lignes sur deux lignes, feuille d'ajout (chanteur et « Ajouter »), feuille de demande d'ajout (Artiste, Titre, Envoyer), bouton « Élargir la recherche aux paroles » et section « Dans les paroles ». La recherche titre et artiste se relance à chaque lettre tapée (avec un court délai anti-rafale) ; celle dans les paroles ne démarre qu'au bouton, puis se relance elle aussi à chaque lettre tant que la section reste ouverte (validé par Arnaud le 5 décembre 2026).
  - Acceptation : Playwright en 360x640 et 390x844, aucune barre de défilement de page, barre d'onglets toujours visible, ordre des résultats vérifié.

### Sprint 4 : onglets Lecture et Options (terminé)

Choix techniques : `docs/DECISIONS.md`, section « Sprint 4 ». Ajouté en cours de sprint : réordonnancement atomique (`PUT /api/remote/queue/order`, refusé si la file affichée est périmée), modification du chanteur d'une entrée, temps restant rétabli, heure de fin saisie en heure seule avec mention « demain ».


- **4.1 Carte « En cours ».** Titre, artiste, chanteur, curseur de volume de la voix large, boutons Début, Lecture/Pause, Suivant, Attendre.
- **4.2 File.** Tuiles (titre, artiste, chanteur), glisser-déposer au doigt avec poignée, défilement automatique près des bords, feuille d'options par tuile, plus aucun bouton monter ou descendre, « Trier automatiquement » fixé en bas avec « Annuler ».
- **4.3 Onglet Options.** Soirée, heure de fin, arrêt à la fin de la chanson, réglages d'animation, emplacement réservé aux bandeaux.
- **4.4 Connexion perdue.** Bandeau « Connexion perdue » sur la télécommande (cahier, section 12), absent jusqu'ici, avec reconnexion automatique et affichage de l'état courant.
- **4.5 Administration.** Interrupteur « Tri automatique à l'ajout » dans /admin.
  - Acceptation : Playwright mobile, glisser-déposer au toucher émulé, « Trier automatiquement » toujours visible.

### Sprint 5 : écran iso avec la Lecture

Décision d'Arnaud : on reprend le comportement des paroles de la fenêtre Lecture, pas son aspect. Règles relevées, écarts volontaires et choix techniques : `docs/DECISIONS.md`, section « Sprint 5 ».

- **5.1 Minutage au mot servi.** `GET /api/library/tracks/{id}/lyrics` joint `words` à chaque ligne quand un `words.json` valable (empreinte et lignes concordantes) accompagne le `lyrics.lrc`, sinon rien, sans erreur.
- **5.2 Mots colorés au début de leur prononciation.** Un mot se colore d'un coup quand il commence et reste coloré jusqu'à la ligne suivante.
- **5.3 Remplissage de ligne à l'estime.** Sans minutage au mot : 0,5 s par mot (au moins 1,2 s, au plus l'écart avec la ligne suivante).
- **5.4 Silence et décompte.** Ligne vide affichée « ♪ ♪ ♪ » ; décompte « ● ● ● » pendant les 3 dernières secondes d'un passage instrumental d'au moins 4 s ; fondu à chaque nouvelle ligne.
  - Acceptation : tests unitaires de chaque seuil (vitest et pytest), recette Playwright `screen-mots.spec.ts` en 1920x1080, 1366x768, 1280x720 et 1024x768 (mots colorés, remplissage, silence, décompte), recette du sprint 1 toujours verte (paroles jamais tronquées, trois lignes, zone du bandeau et du QR code libre).
- **Reste à faire hors de ce sprint.** Le paquet d'envoi (`bundle.py`, worker) doit transporter `words.json` jusqu'à la bibliothèque : tant que ce n'est pas fait, seul le remplissage de ligne s'affiche en production.

### Sprint 6 : passe humaine

Arnaud parcourt `CHECKLIST_HUMAINE.md`, partie A puis partie B. Les bugs trouvés deviennent des éléments de backlog prioritaires.

## Plus tard (non planifié)

- Dette technique : deux entrées épinglées à la même position ont un ordre indéterminé entre elles. Le glisser-déposer renormalise désormais les rangs, mais « Attendre », la reprise après redémarrage et l'annulation du tri peuvent encore en produire.
- La file n'est pas diffusée en temps réel : avec plusieurs appareils, un changement fait ailleurs apparaît en 15 secondes au plus.

- Mode autonome : vérifications de la partie C de la checklist, puis ergonomie de `/join`.
- Refonte de la page d'administration et paramétrage des bandeaux.
- Interface des tags et catégories (aide au choix d'une chanson), dont « Best of LTN ».
- Bilan périodique des soirées pour les réseaux sociaux (format à définir avec Arnaud).
- Tonalité et vitesse dans la carte « En cours » quand le réglage bêta sera jugé fiable.
- Options de clôture de soirée (cahier, section 11), à préciser avec Arnaud.
