# Checklist humaine : tests réels à faire avant utilisation en soirée

Décision du 2 décembre 2026 (voir `CLAUDE.md`, section « Méthode de travail ») : les jalons ne sont plus démontrés un par un en navigateur réel avant fusion. Chaque jalon est fusionné dans `main` dès que ses tests automatiques sont au vert, pour garder le dépôt GitHub à jour en permanence. En contrepartie, **ce fichier accumule tout ce qui reste à vérifier à la main**, jalon après jalon. Une fois tous les jalons fonctionnels terminés (actuellement jusqu'au jalon 6 inclus), cette checklist est exécutée en une seule passe, avec Arnaud, avant toute utilisation en soirée réelle.

**Priorité à une application fonctionnelle.** Cette checklist ne couvre que le fonctionnement : est-ce que ça marche, pas est-ce que c'est beau ou agréable à utiliser. Les points d'ergonomie et d'esthétique déjà identifiés sont listés à part, en bas de ce fichier, pour une passe dédiée après validation complète de la partie fonctionnelle.

**Règle d'alimentation de ce fichier** : à chaque session, avant de fusionner un jalon ou un bloc, ajouter à la section correspondante tout ce que les tests automatiques ne peuvent pas garantir (rendu visuel, matériel réel, navigateur, téléphone, réseau du bar). Cocher une case seulement après l'avoir vérifié en vrai, pas après l'avoir supposé correct parce que les tests passent.

## Prérequis commun à beaucoup de points ci-dessous

- [ ] Importer au moins quatre ou cinq titres réels et distincts dans la bibliothèque avec l'agent local (`tools/local_worker.py`) depuis le PC Windows (CUDA), pour pouvoir tester doublons, limite par chanteur, enchaînement entre titres différents et synchronisation réelle des paroles. Jamais fait avec de vraies chansons à ce jour (seule `tools/make_demo_track.py` a servi).

## Jalon 1 : pipeline d'import

- [ ] Mesurer les temps réels par étape du pipeline sur une chanson type, sur le PC Windows avec CUDA (`tools/measure_import.py`), et les consigner. Les seules mesures connues (jalon 2) ont été faites en swap permanent sur le serveur de dev, donc non représentatives.
- [ ] Vérifier qu'un import complet (téléchargement, normalisation, séparation, paroles) donne un résultat correct à l'écoute (voix bien retirée, instrumental propre) sur au moins deux chansons de genres différents.

## Jalon 2 : demandes et worker local

- [ ] Vérifier le comportement réel d'un `kill -9` sur `tools/local_worker.py` pendant un traitement : la demande doit repasser en `pending` après le délai de verrou (5 minutes), sans double traitement. Couvert par les tests de `requeue_expired_jobs`, jamais vu en situation réelle.
- [ ] Ouvrir `/admin` dans un navigateur et vérifier les sections Demandes et Agents : liste à jour, bouton « Copier la commande », étape et temps écoulé affichés pendant un traitement en cours.

## Jalon 3 : bibliothèque, recherche et lecture

- [ ] Mesurer la qualité réelle du réglage bêta de tonalité et vitesse (`audio_effects_enabled`) : écart de fréquence perçu à plus ou moins quelques demi-tons, présence de craquements (sous-alimentation du worklet), coût processeur sur le PC du kiosque. Jamais mesuré en détail ; seul le fonctionnement de bout en bout a été validé par Arnaud.
- [x] Recherche, lecture, paroles sur trois lignes, fond animé, volume de la voix : démontré en réel par Arnaud, deux bugs trouvés et corrigés (page blanche hors contexte sécurisé, absence de son au premier geste).

## Jalon 4, blocs A à D : soirée, file, chanteurs, télécommande

- [x] Ouverture et clôture de soirée, ajout à la file, actions de l'animateur, reprise depuis le début : démontré en réel par Arnaud, un bug trouvé et corrigé (l'écran ignorait les sauts de position).

## Jalon 4, blocs E à G : enchaînement automatique, bandeau, écran d'attente

Jamais démontré en navigateur réel (bibliothèque à un seul titre au moment de l'écriture du code, règle anti-doublon empêchant un deuxième titre).

- [ ] Enchaînement automatique entre deux chansons différentes, sans toucher à la télécommande.
- [ ] Le bouton « Chanson suivante » démarre lui-même la lecture (pas seulement le chargement).
- [ ] « Arrêt à la fin de la chanson en cours » : la chanson va jusqu'au bout, l'écran se met en pause, rien n'est consommé dans la file.
- [ ] Changement de titre quasi instantané grâce au préchargement (pas de blanc ni de chargement visible à l'œil).
- [ ] Bandeau d'annonces : rotation des annonces actives pendant la chanson, bascule sur « À suivre : [prénom] avec [titre] » dans les dernières secondes (réglage `next_singer_lead_seconds`).
- [ ] Écran d'attente entre deux chansons : décompte visible, démarrage automatique à la fin du décompte.
- [ ] Réglages `banner_enabled` et `waiting_screen_enabled` à `false` : bandeau absent, enchaînement direct sans écran d'attente.

## Jalon 5 : mode autonome

Jamais démontré en navigateur réel ni avec un vrai téléphone.

- [ ] Activer `autonomous_mode` dans `/admin`, ouvrir une soirée : le QR code apparaît en bas à gauche de `/screen`, sans gêner les paroles. Le désactiver : il disparaît.
- [ ] Scanner le QR code avec un vrai téléphone (pas un émulateur) : la page `/join` s'ouvre, le code de session est pris automatiquement depuis le lien.
- [ ] S'inscrire avec un prénom, chercher un titre, l'ajouter : il apparaît dans la file de `/remote` avec le bon chanteur.
- [ ] Ajouter quatre titres au même chanteur depuis le téléphone : le quatrième est refusé avec « Vous avez déjà trois chansons en attente ! ».
- [ ] Deux téléphones différents inscrits avec le même prénom : deux chanteurs distincts, rotation équitable correcte dans `/remote` (jamais testé avec de vrais appareils, seulement en test automatisé avec deux sessions HTTP simulées).
- [ ] Chercher un titre absent depuis le téléphone : demande créée, message « prochainement disponible », demande visible dans `/admin` sous le canal « client ». La soumettre une deuxième fois : une seule demande (fusion).
- [ ] Régler une heure de fin déjà dépassée : le téléphone est bloqué avec « Dernière chanson passée, merci ! », l'animateur peut toujours forcer un ajout depuis `/remote`.
- [ ] Clôturer la soirée : le téléphone retombe sur « Aucune soirée en cours ». Rouvrir une soirée : le téléphone doit se réinscrire.
- [ ] Lien `/join` ouvert sans code (favori, adresse tapée à la main) : message d'erreur clair, pas de formulaire d'inscription.

## Jalon 6 : administration et finitions (partie fonctionnelle)

Jamais démontré en navigateur réel, ni avec un vrai agent de traitement sur une vidéo refusée.

- [ ] Section Bibliothèque de `/admin` : la liste des pistes s'affiche, éditer l'artiste ou le titre d'une piste fonctionne, supprimer une piste la retire de la liste et de la file de la soirée ouverte si elle n'y est pas active.
- [ ] Supprimer une piste encore active dans la file de la soirée ouverte : refusé avec un message clair ; la retirer de la file d'abord, puis la suppression doit passer.
- [ ] Remplacer une version ratée (bouton « Remplacer », envoi d'un bundle `.zip`) : les nouveaux fichiers audio sont bien ceux joués ensuite, l'identifiant de piste ne change pas (vérifier qu'une entrée de file existante vers cette piste reste valide).
- [ ] Éditer les paroles d'une piste en LRC brut depuis `/admin`, enregistrer, puis vérifier sur `/screen` que les nouvelles paroles s'affichent correctement synchronisées.
- [ ] Page Demandes : filtrer par statut et par canal, vérifier que la liste affichée correspond bien au filtre.
- [ ] Demander un titre dont la vidéo trouvée ne correspond manifestement pas (test réel, pas automatisé) : la demande doit passer en « à vérifier », pas en erreur, sans avoir lancé Demucs (vérifier dans les journaux de l'agent que l'étape de séparation n'a pas démarré).
- [ ] Depuis une demande « à vérifier », cliquer « Relancer » : le traitement reprend et va jusqu'au bout cette fois (contournement du contrôle de fiabilité).
- [ ] Bloquer une demande en attente, vérifier qu'aucun agent ne la prend ; la débloquer, vérifier qu'elle est reprise normalement.
- [ ] Retirer une demande : elle disparaît définitivement de la liste.
- [ ] Lot de demandes hors soirée : coller plusieurs lignes (mélange d'adresses et de « Artiste - Titre ») dans la zone de texte, vérifier que toutes les demandes créées apparaissent sous le canal « Lot ».
- [ ] Canal d'alerte : configurer un vrai jeton Telegram ou un vrai compte SMTP dans `.env` du serveur de dev, activer le canal correspondant dans `/admin`, puis provoquer une demande en erreur ou l'absence d'agent connecté avec des demandes en attente : vérifier qu'un message arrive réellement (Telegram ou boîte mail). Jamais testé avec un vrai envoi réseau, seulement avec un expéditeur simulé dans les tests automatiques.
- [ ] Vérifier qu'une deuxième demande en erreur n'envoie pas une deuxième alerte en boucle (une seule alerte par demande), et que l'alerte « aucun agent connecté » ne se répète pas plus d'une fois toutes les trente minutes.
- [ ] Sauvegarde et restauration : une sauvegarde produite par les scripts existants du serveur permet de restaurer la bibliothèque et la base. Aucun code de ce dépôt n'intervient ici, seule une vérification opérationnelle sur le serveur.
- [ ] Soirée test à blanc, circuit complet (PC du kiosque, multiplexeur HDMI, son, télécommande sur le Wi-Fi local), sans public.
- [ ] Options de clôture de soirée (section 11) : aucune option nouvelle n'a été ajoutée au-delà de la clôture manuelle et automatique à douze heures, déjà couvertes au jalon 4. À revoir avec Arnaud s'il souhaite quelque chose de plus précis ici.

---

## Pour plus tard : ergonomie et esthétique (après validation complète de la checklist ci-dessus)

Ne pas travailler ces points avant que tout ce qui précède soit vérifié et validé par Arnaud.

- Ergonomie de la télécommande jugée mauvaise par Arnaud (constat fait au jalon 4). À reprendre entièrement dans une passe dédiée.
- Mise en forme soignée de la page d'administration (actuellement minimale, plusieurs sections sans style particulier).
- Qualité visuelle de l'interface client (`/join`) : actuellement construite sur les mêmes styles bruts que le reste, jamais revue pour le confort mobile au-delà des bases (cibles tactiles, largeur).
- Tout ajustement esthétique de l'écran (`/screen`) au-delà de ce qui est déjà spécifié dans le cahier des charges (fond animé, contour des paroles).
