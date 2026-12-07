# Checklist humaine

Tout ce que les tests automatiques (y compris Playwright) ne peuvent pas garantir : matériel réel, vrai téléphone, son, réseau du bar. On ne coche une case qu'après l'avoir vérifiée en vrai. Chaque sprint ajoute ici ses propres points (voir `BACKLOG.md`, définition de « terminé »).

Ordre de passage décidé par Arnaud le 5 décembre 2026 : partie A (après le jalon 7), puis partie B, puis partie C en dernier.

## Fait

- [x] Importer quatre ou cinq titres réels et distincts avec l'agent local depuis le PC Windows (CUDA).
- [x] Recherche, lecture, paroles sur trois lignes, fond animé, volume de la voix (jalon 3, deux bugs trouvés et corrigés).
- [x] Ouverture et clôture de soirée, ajout à la file, actions de l'animateur, reprise depuis le début (jalon 4, un bug trouvé et corrigé).

Abandonné : mesure des temps d'import par étape. L'import est fait sur le PC CUDA, hors du périmètre de l'application.

## A. Ergonomie (jalon 7, après les sprints 1 à 4)

Écran de chant (`/screen`) :

- [ ] Sur l'écran réel du bar (à travers le multiplexeur HDMI), aucune ligne de paroles n'est coupée, y compris sur une chanson aux lignes longues.
- [ ] Sur le navigateur du PC du kiosque, la taille des lignes longues est bien calibrée (seuils réglés pour une police à environ 0,62 em par caractère) et les retours à la ligne sont équilibrés (`text-wrap: balance`).
- [ ] Une ligne en cours sur deux ou trois rangées se colore rangée par rangée, dans l'ordre de lecture, et reste lisible de loin.
- [ ] Le message « Connexion perdue » apparaît sous le bandeau d'annonces, en haut et au centre.

Paroles de l'écran de chant, iso avec la fenêtre Lecture (sprint 5), sur l'écran réel du bar :

- [ ] Sur un titre qui a un minutage au mot (`words.json` arrivé avec le paquet), chaque mot se colore au moment où il commence à être chanté, sans retard ni avance gênants, et reste coloré jusqu'à la ligne suivante.
- [ ] Sur un titre sans minutage au mot, la ligne se remplit de gauche à droite à un rythme plausible pour la chanson (environ une demi-seconde par mot), puis reste colorée jusqu'à la ligne suivante.
- [ ] Pendant un long passage instrumental, la ligne de silence affiche « ♪ ♪ ♪ », puis le décompte « ● ● ● » apparaît trois secondes avant la reprise et se réduit d'un point par seconde ; il est lisible de loin et ne chevauche ni les paroles, ni le QR code, ni le bandeau.
- [ ] La ligne en cours apparaît en fondu à chaque changement de ligne, sans à-coup, et reste lisible de loin.
- [ ] Le décalage des paroles réglé depuis la télécommande déplace aussi les mots colorés, pas seulement les lignes.
- [ ] Le comportement est bien celui de la fenêtre Lecture de l'application de bureau (même titre, même instant : mêmes mots colorés, même décompte).

Télécommande (`/remote`) sur le téléphone de l'animateur :

- [ ] La page ne défile jamais, la barre d'onglets reste visible, y compris quand le clavier virtuel est ouvert.
- [ ] Sur iPhone (Safari) : barre d'onglets et feuilles d'ajout avec le clavier ouvert (Safari ignore le réglage de redimensionnement, le clavier passe par-dessus), marge sous la barre sur un iPhone à barre d'accueil.
- [ ] Pas de zoom au double appui ni au toucher d'un champ, pas de rebond de la page sous iOS.
- [ ] Le défilement au doigt dans un onglet est fluide et sa position est conservée en changeant d'onglet.
- [ ] `/join` sur téléphone : pas de saut ni de contenu masqué sous la barre d'accueil quand le clavier s'ouvre (la balise viewport est commune à toutes les pages).
- [ ] Le glisser-déposer des tuiles est fiable au doigt.
- [ ] Sur iPhone (Safari) et Android (Chrome) : saisir une tuile par sa poignée ne fait pas défiler la liste, et le défilement automatique près des bords n'est ni trop lent ni trop rapide.
- [ ] Wi-Fi coupé ou téléphone mis en veille : le bandeau « Connexion perdue » apparaît, puis disparaît à la reconnexion (jusqu'à 10 secondes) avec l'état à jour.
- [ ] Deux téléphones animateurs : un changement fait sur l'un apparaît sur l'autre en 15 secondes au plus ; un glisser sur une file périmée affiche « La file a changé entre-temps » sans désordre.
- [ ] Le champ d'heure de fin s'affiche sur 24 heures avec la langue du téléphone, et la mention « demain » apparaît pour une heure de fin après minuit.
- [ ] Noms de chanteurs longs et longue liste de prénoms dans la feuille : lisibles et utilisables.
- [ ] Le curseur de volume de la voix est facile à manipuler et revient à 0 à chaque nouvelle chanson.
- [ ] Début, Lecture/Pause, Suivant et Attendre ont l'effet attendu sur l'écran du bar.
- [ ] « Trier automatiquement » puis « Annuler » rétablit l'ordre précédent.
- [ ] « Les plus chantées » reflète les chansons réellement passées lors des soirées précédentes.

## B. Mode animateur (avant toute soirée réelle)

Enchaînement et écran (jalon 4, blocs E à G) :

- [ ] Enchaînement automatique entre deux chansons différentes, sans toucher à la télécommande.
- [ ] Le bouton « Suivant » démarre lui-même la lecture (pas seulement le chargement).
- [ ] « Arrêt à la fin de la chanson en cours » : la chanson va jusqu'au bout, l'écran se met en pause, rien n'est consommé dans la file.
- [ ] Changement de titre quasi instantané grâce au préchargement.
- [ ] Bandeau d'annonces : rotation pendant la chanson, puis « À suivre : [prénom] avec [titre] » dans les dernières secondes.
- [ ] Écran d'attente entre deux chansons : décompte visible, démarrage à la fin du décompte.
- [ ] Réglages `banner_enabled` et `waiting_screen_enabled` à `false` : bandeau absent, enchaînement direct.

Import et demandes (jalons 1, 2 et 6) :

- [ ] À l'écoute, un import complet donne une voix bien retirée et un instrumental propre, sur au moins deux genres différents.
- [ ] `kill -9` de l'agent local pendant un traitement : la demande repasse en attente après 5 minutes, sans double traitement.
- [ ] `/admin`, sections Demandes et Agents : liste à jour, « Copier la commande », étape et temps écoulé pendant un traitement.
- [ ] Une vidéo manifestement mauvaise passe en « à vérifier » sans lancer Demucs (journaux de l'agent) ; « Relancer » la traite jusqu'au bout.
- [ ] Filtrer les demandes par statut et canal ; bloquer, débloquer, retirer une demande.
- [ ] Lot de demandes (adresses et « Artiste - Titre » mélangés) : toutes apparaissent sous le canal « Lot ».
- [ ] Alerte réelle reçue (Telegram ou mail) pour une demande en erreur et pour l'absence d'agent ; pas de répétition en boucle (une par demande, une toutes les trente minutes pour l'absence d'agent).

Bibliothèque (jalon 6) :

- [ ] Éditer l'artiste ou le titre d'une piste ; supprimer une piste inactive ; suppression refusée pour une piste active dans la file, acceptée après l'avoir retirée.
- [ ] Remplacer une version ratée par un bundle `.zip` : les nouveaux fichiers sont joués, l'entrée de file existante reste valide.
- [ ] Éditer les paroles en LRC brut, puis les voir correctement synchronisées sur `/screen`.

Audio (jalon 3) :

- [ ] Réglage bêta de tonalité et vitesse : justesse à quelques demi-tons, absence de craquements, coût processeur sur le PC du kiosque.

Exploitation :

- [ ] Sauvegarde et restauration de la bibliothèque et de la base par les scripts existants du serveur.
- [ ] Soirée test à blanc, circuit complet (PC du kiosque, multiplexeur HDMI, son, télécommande sur le Wi-Fi local), sans public.
- [ ] Options de clôture de soirée : à préciser avec Arnaud au-delà de la clôture manuelle et automatique à douze heures.

## C. Mode autonome (en dernier)

- [ ] Activer `autonomous_mode`, ouvrir une soirée : le QR code apparaît en bas à gauche de `/screen` sans gêner les paroles ; il disparaît si on désactive le mode.
- [ ] Scanner le QR code avec un vrai téléphone : `/join` s'ouvre avec le code de session pris dans le lien.
- [ ] S'inscrire, chercher un titre, l'ajouter : il apparaît dans la file de `/remote` avec le bon chanteur.
- [ ] Quatrième titre du même chanteur refusé avec « Vous avez déjà trois chansons en attente ! ».
- [ ] Deux téléphones avec le même prénom : deux chanteurs distincts, rotation correcte.
- [ ] Titre absent : demande créée, message « prochainement disponible », canal « client » dans `/admin` ; une seconde soumission est fusionnée.
- [ ] Heure de fin dépassée : téléphone bloqué avec « Dernière chanson passée, merci ! », l'animateur peut toujours forcer un ajout.
- [ ] Clôture : le téléphone affiche « Aucune soirée en cours » ; après réouverture, il doit se réinscrire.
- [ ] `/join` sans code : message d'erreur clair, pas de formulaire.
