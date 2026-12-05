# Cahier des charges : application de karaoké LTN (version finale)

État : cadrage terminé le 30 novembre 2026, révisé le 1er décembre 2026 puis le 5 décembre 2026 (ergonomie de l'écran et de la télécommande, mémoire des soirées). Ce document est destiné à être transmis tel quel à Claude Code.

## 1. Contexte et objectif

Arnaud souhaite une application web de karaoké pour son établissement (LTN). Elle repose sur des vidéos YouTube téléchargées au fil des soirées pour constituer une bibliothèque locale. Objectif : supprimer la dépendance à un fournisseur situé en métropole, dont les serveurs saturent régulièrement, dont la gestion de file d'attente fonctionne mal et dont l'application subit des problèmes de lag.

## 2. Utilisateurs et modes de fonctionnement

**Animateur** : pilote tout depuis une télécommande web (route /remote), inspirée de la télécommande de Karafun. La télécommande est disponible dans tous les modes.

**Administrateur** : règle les options, gère la bibliothèque, les annonces, et traite les demandes de chansons depuis un PC plus puissant que le serveur (route /admin).

**Client (mode autonome uniquement)** : scanne un QR code affiché à l'écran, s'enregistre, ajoute des chansons. Il ne voit pas la file d'attente.

**Mode animateur** : l'animateur cherche un titre, l'ajoute, choisit le chanteur dans la liste des prénoms déjà utilisés dans la soirée, avec création à la volée d'un nouveau nom. Il peut supprimer une chanson, réordonner la file, etc.

**Mode autonome supervisé** : tout fonctionne sans intervention, la file étant triée automatiquement. L'animateur peut intervenir à tout moment (supprimer la chanson de quelqu'un parti, passer à la suivante, activer le guide vocal). Le but est de demander le moins de travail possible au personnel.

## 3. Règles de la file d'attente

- Règle par défaut : priorité absolue aux personnes n'ayant encore jamais chanté dans la soirée, quel que soit leur moment d'arrivée.
- Ensuite, rotation équitable entre ceux qui ont déjà chanté : passe en premier celui qui a chanté le moins de chansons, et à égalité celui qui attend depuis le plus longtemps.
- L'équité se mesure au nombre de chansons, sans tenir compte de leur durée.
- L'algorithme de tri est un réglage de l'administration, pour pouvoir en tester d'autres.
- Limite de chansons en attente par chanteur : réglable, 3 par défaut. Elle porte sur la file d'attente à un instant donné, pas sur la soirée. Message affiché au client : « Vous avez déjà trois chansons en attente ! ».
- Une chanson n'entre dans la file que lorsque son traitement est terminé.

* Déplacement manuel : une chanson déplacée par l'animateur reste exactement où il l'a mise. Le tri automatique ne déplace que cette chanson et ne réévalue pas le reste de la file (cas typique : faire passer plus tôt quelqu'un qui doit partir).
* Tri automatique à l'ajout : option de l'administration, activée par défaut. Activée, chaque nouvelle chanson prend sa place selon l'algorithme de tri. Désactivée, elle s'ajoute en fin de file.
* Bouton « Trier automatiquement » (télécommande) : annule tous les déplacements manuels et retrie toute la file selon l'algorithme. Un message discret propose « Annuler » pendant quelques secondes.
* « Attendre » (chanson en cours) : la chanson en cours repasse juste après la suivante ; l'animateur peut ensuite la descendre plus bas.
* Chanteur absent à son tour : deux boutons dans la télécommande, reporter (la chanson repart plus loin dans la rotation) ou supprimer.
* Doublons : un titre déjà chanté dans la soirée, ou déjà en attente dans la file, est refusé, quel que soit le chanteur. La liste des titres passés est conservée pendant la soirée et effacée à la clôture.
* Une chanson a un seul chanteur inscrit. Les duos et groupes s'arrangent entre eux (deux micros disponibles), sans gestion de groupe dans l'application.
* Heure de fin : une heure de fin de soirée est réglable. L'application calcule en continu, d'après la durée réelle des chansons restantes et le temps d'attente entre deux chansons, si elle peut encore accepter une demande. Passé ce seuil, les clients en mode autonome sont bloqués avec un message du type « Dernière chanson passée, merci ! ». L'animateur peut forcer l'ajout d'autant de chansons qu'il veut, avec à chaque fois l'avertissement « Attention, la file d'attente dépasse l'heure de fin prévue ». La règle d'équité reste basée sur le nombre de chansons.

## 4. Identification des clients (mode autonome)

- Le QR code intègre directement le code de session de la soirée, pour empêcher les inscriptions à distance.
- Le client saisit un nom une seule fois. Il est identifié par un cookie de session lié à la soirée (et non par l'adresse MAC, inaccessible depuis une page web et randomisée par les téléphones récents).
- La rotation de la file se fait sur cet identifiant, ce qui empêche de chanter plus souvent en changeant légèrement de nom.
- Pas de modération sur les noms.
- Limite connue : si le client vide son navigateur ou change de téléphone, il doit se réinscrire.

* Deux clients peuvent avoir le même nom : aucun suffixe automatique, la rotation se fait sur l'identifiant d'appareil et non sur le nom.
* Un client qui perd son cookie ou change de téléphone se réinscrit comme un nouveau chanteur. La fusion de deux chanteurs n'est pas gérée dans la première version, à réévaluer à l'usage.

## 5. Bibliothèque et recherche

- Champ de recherche unique, dynamique, sur artiste et titre, comme dans Karafun. Le même composant sert dans la télécommande et dans l'interface client.
- Recherche sur plusieurs mots, insensible à la casse et aux accents : chaque mot saisi doit être trouvé dans le titre ou l'artiste. Ordre des résultats : d'abord les chansons dont le titre et l'artiste se partagent les mots (« cabrel mourir » donne « Je l'aime à mourir » de Francis Cabrel en premier), puis celles dont le titre contient tous les mots, puis celles dont l'artiste les contient ; à égalité, les plus chantées d'abord.
- Champ vide : le classement « Les plus chantées » (voir section 11) au lieu de toute la bibliothèque.
- En bas des résultats, dans cet ordre : un bouton « Faire une demande d'ajout » (deux champs, Artiste et Titre, et un bouton Envoyer), puis un bouton « Élargir la recherche aux paroles », qui lance une recherche séparée dans le texte des paroles et affiche ses résultats dans une section « Dans les paroles ». Cette recherche n'est jamais lancée automatiquement.
- Tags : chaque chanson peut porter plusieurs tags libres (français, années 80, rap, rock, « Best of LTN »…). Seul le stockage est prévu pour l'instant ; l'interface de filtrage par tag viendra plus tard.
- Par défaut, seuls les titres de la bibliothèque locale sont affichés. En bas de liste, une proposition d'ajouter le titre s'il est absent.
- Animateur : l'ajout crée une **demande** (voir section 6). Le titre n'apparaît dans la bibliothèque qu'une fois le traitement effectué sur un PC d'administration.
- Client en mode autonome : saisie de l'artiste et du titre exact. Dans tous les cas, la saisie du client crée une demande en attente. Le client reçoit un message volontairement vague de type « prochainement disponible », sans délai annoncé.

* Critère de fiabilité à appliquer lors du traitement d'une demande, trois conditions cumulées : le titre de la vidéo contient l'artiste et le titre demandés, la durée est comprise entre 2 et 8 minutes, et la vidéo n'est ni un live, ni une reprise, ni un remix. Ces versions ne sont traitées que si le client les a demandées explicitement dans sa saisie (par exemple en ajoutant « live » ou « remix » au titre). Si le critère n'est pas rempli, la demande passe en statut « à vérifier » dans l'administration.

- Doublons de bibliothèque : un titre est reconnu par artiste et titre normalisés. S'il existe déjà, la version en bibliothèque est proposée et aucune seconde copie n'est importée. Seul l'administrateur peut remplacer une version ratée.
- Doublons de demandes : une demande portant sur un artiste et un titre déjà présents comme demande en cours est fusionnée automatiquement et ne crée pas de doublon.

## 6. Demandes et pipeline d'import

### 6.1. Principe retenu

Le pipeline d'import (yt-dlp, Demucs, LRCLIB) demande environ 2,2 Go de mémoire au pic sur une chanson de 3 minutes. Le serveur de production ne garantit pas cette marge en soirée. **Mode de fonctionnement retenu** :

- Toutes les demandes de chansons (animateur ou client) sont enregistrées sur le serveur dans une file de demandes persistante.
- Le traitement effectif (téléchargement, normalisation, séparation voix et instrumental, paroles) s'exécute sur le PC utilisé pour ouvrir /admin, dont la puissance et la mémoire sont largement supérieures à celles du serveur.
- Une fois le traitement terminé, les fichiers produits (voix, instrumental, paroles synchronisées, métadonnées) sont renvoyés au serveur, qui les ajoute à la bibliothèque.
- Le serveur garde la capacité d'exécuter le pipeline, mais c'est une option explicite, désactivée par défaut, à réserver aux tests ou à une amélioration future du serveur.

### 6.2. Étapes du pipeline

1. Recherche et téléchargement via yt-dlp.
2. Normalisation systématique du volume à moins 12 LUFS.
3. Séparation de la voix et de l'instrumental (Demucs, modèle mdx_extra_q). La précision n'a pas besoin d'être parfaite. Les chœurs sont ignorés.
4. Récupération des paroles synchronisées sur LRCLIB.
5. Synchronisation éventuelle, si des paroles brutes sont disponibles (hors périmètre initial, ajouté plus tard).

Si les paroles synchronisées sont absentes, la chanson passe en statut « paroles manquantes » dans l'administration : audio OK, mais pas de karaoké tant que l'administrateur n'a pas corrigé. L'objectif reste 90 % de réussite automatique.

### 6.3. Flux de traitement local assisté

1. Une demande arrive dans la file, portée par un animateur (depuis /remote) ou un client (depuis l'interface autonome).
2. L'administrateur ouvre /admin depuis un PC plus puissant que le serveur (son portable, un poste de bureau). La page « Demandes » liste les demandes en attente.
3. Un agent de traitement local, `tools/local_worker.py`, s'exécute sur ce même PC. L'administrateur le lance depuis un terminal, avec le mot de passe admin fourni par variable d'environnement. L'agent se connecte au serveur, se signale comme actif, et prend les demandes en attente une par une.
4. Le serveur suit l'état : nombre d'agents locaux connectés, demande en cours chez chaque agent, temps écoulé par étape.
5. Quand un agent termine une demande, il envoie le bundle (voix.opus, instrumental.opus, paroles éventuelles, métadonnées) au serveur, qui crée l'entrée en bibliothèque et marque la demande comme traitée.
6. Si l'agent se déconnecte pendant le traitement d'une demande, le serveur remet la demande en attente au bout d'un délai fixé (par exemple cinq minutes sans signe de vie de l'agent).

La page « Demandes » fournit à l'administrateur, pour chaque demande, le statut, l'avancement (étape en cours, temps écoulé), le canal (animateur ou client), et la possibilité de la retirer, la relancer ou la bloquer. Elle fournit aussi un bouton « Copier la commande » qui prépare la commande shell exacte à coller dans le terminal du PC pour démarrer `local_worker.py`.

### 6.4. Délais et notifications

- Délai de traitement : aucun engagement. Le traitement s'enchaîne au mieux des agents locaux connectés. En l'absence d'agent, la file s'allonge sans erreur.
- Aucune notification en temps réel n'est envoyée au chanteur ni à l'animateur : la chanson apparaît dans la bibliothèque et dans la file de la soirée quand elle est prête.
- Un canal d'alerte configurable (mail ou Telegram) prévient l'administrateur quand une demande échoue, quand des demandes sont en vérification, ou quand aucune demande ne progresse (aucun agent connecté).

## 7. Affichage à l'écran

- Aucune image de clip : karaoké classique, à la façon de Karafun et Caraphone, pour garder la maîtrise des images diffusées.
- Fond animé esthétique, paroles qui se colorent au fil du chant.
- QR code en bas à gauche, sans gêner les paroles, affiché uniquement en mode autonome.
- Bandeau en haut de l'écran de chant (`/screen` uniquement, aucune autre page n'a de bandeau), activable ou désactivable : pendant la chanson, il fait défiler une série d'annonces gérées depuis l'administration. Sur les 30 dernières secondes, il annonce systématiquement le chanteur suivant.
- File vide : fond animé avec le message « Plus de chansons en attente ». Le bandeau reste indépendant.
- Entre deux chansons : au choix dans l'administration, enchaînement quasi direct ou écran d'attente annonçant le chanteur et son titre, avec décompte réglable (5 secondes par défaut).

* Style général : ni logo ni couleurs LTN. Univers coloré et festif, avec un fond en dégradé animé lent et lumineux (pas sombre), léger pour le PC du kiosque qui alimente sept ou huit écrans.
* Paroles : trois lignes visibles (précédente, en cours, suivante), avec remplissage progressif ligne par ligne, choix retenu pour la fiabilité de la synchronisation automatique. Contour épais autour des lettres, façon sous-titres, en plus de la couleur de remplissage, pour la lisibilité à distance sur fond clair.
* Placement des paroles : bloc centré verticalement légèrement au-dessus du centre (vers 40 % de la hauteur), taille de police proportionnelle à la hauteur de l'écran avec un minimum et un maximum, retour à la ligne propre et réduction de taille pour les lignes longues. Aucune ligne n'est jamais coupée, ni ne passe sous le bandeau du haut ou le QR code, en 1920x1080, 1366x768, 1280x720 comme en 4:3.
* Télécommande et interface client : pensées d'abord pour le mobile, thème libre.

- Annonces du bandeau : texte uniquement, dans le style des bandeaux des chaînes d'information en continu. Chaque annonce fait environ 120 caractères au maximum et peut être activée ou désactivée individuellement.
- Rythme : les annonces défilent en boucle pendant la chanson, chacune affichée 10 secondes avec une pause de 20 secondes entre deux annonces. Ces durées sont réglables.
- Planification : chaque annonce peut avoir une date de début et de fin, et tourne en permanence sinon.
- Annonce du chanteur suivant : sur les 30 dernières secondes (durée réglable), elle remplace les annonces, avec le texte « À suivre : \[prénom\] avec \[titre\] ».

## 8. Télécommande (route /remote)

Pensée pour le téléphone de l'animateur : une seule page, sans défilement de la page elle-même, avec une barre de trois onglets fixée en bas, à portée du pouce. Seul le contenu de l'onglet actif défile. Changer d'onglet ne perd ni la saisie ni la position de défilement. Cibles tactiles d'au moins 48 px.

- **Recherche** (icône loupe) : champ de recherche et résultats décrits en section 5. Une chanson tient sur deux lignes (titre, puis artiste). Un appui ouvre une petite feuille en bas d'écran : nom du chanteur (choisi parmi ceux de la soirée ou nouveau) et bouton « Ajouter », avec les règles de la section 3.
- **Lecture** (icône triangle de lecture) : en haut, une carte « En cours » (titre, artiste, chanteur), un curseur de volume de la voix occupant une bonne partie de la largeur de la carte, et quatre boutons : Début (relance la chanson), Lecture/Pause, Suivant (passe à la chanson suivante et retire celle en cours de la file), Attendre (section 3). Dessous, la file : une tuile par chanson (titre, artiste, chanteur), réorganisée par glisser-déposer au doigt avec une poignée visible ; un appui sur une tuile ouvre ses options (modifier le chanteur, retirer, mettre en attente, reporter, signaler). Le bouton « Trier automatiquement » reste fixé juste au-dessus de la barre d'onglets.
- **Options** (icône roue crantée) : ouverture et clôture de la soirée, heure de fin, arrêt à la fin de la chanson en cours, et les autres réglages utiles pendant une soirée. Emplacement prévu pour les bandeaux (contenu plus tard). Les demandes d'ajout ne s'y traitent jamais : c'est le rôle de /admin sur PC.

Contrôles pendant la chanson :

- Pause, mise en attente, arrêt à la fin de la chanson en cours, passage à la suivante.
- Volume de la voix originale réglable de 0 à 100 % (de l'instrumental pur au guide vocal), remis à 0 à chaque nouvelle chanson.
- Tonalité par demi-ton sur plus ou moins 10 demi-tons.
- Vitesse par pas de 5 %.

* Signaler une chanson défectueuse (voix mal retirée, paroles décalées) : un bouton « Signaler » retire le titre de la file et le range dans la section « À vérifier » de l'administration.

## 9. Administration

Sections distinctes, jamais tout sur une seule page (organisation proposée à affiner : soirée en cours, bibliothèque, demandes, agents de traitement local, demandes en vérification, annonces et bandeau, réglages généraux). Contenu validé :

- Réglage de l'algorithme de file, du tri automatique à l'ajout, de la limite par chanteur, du mode (animateur ou autonome), du temps d'attente entre chansons.
- Gestion de la bibliothèque : suppression, correction des métadonnées, remplacement d'une version ratée.
- Édition manuelle des paroles et de leur synchronisation.
- File des demandes : liste globale avec statut (en attente, en cours, à vérifier, erreur, traitée), filtrage par canal (animateur, client, test), actions (relancer, retirer, bloquer).
- Agents de traitement local : liste des agents connectés, dernier signe de vie, demande en cours, pic mémoire déclaré. Bouton « Copier la commande » qui fournit la ligne à coller dans un terminal pour démarrer un agent.
- Préparation de lots de demandes hors soirée.
- Gestion des annonces du bandeau.
- Configuration du canal d'alerte (mail ou Telegram).

* Paramètre « traitement sur le serveur » : désactivé par défaut. S'il est activé, le worker du serveur prend aussi des demandes dans la file, en concurrence avec les agents locaux. Même limite d'une demande à la fois, priorité basse (voir section 12).

## 10. Accès et sécurité

- Route /admin et route /remote, chacune protégée par un mot de passe fixe défini dans le fichier d'environnement (.env). Décision du jalon 0 : mot de passe seul, pas d'identifiant distinct.
- Une seule session de karaoké active à la fois. Pas de multi-comptes ni de droits fins.
- Code de soirée intégré au QR code pour le mode autonome.
- Les agents de traitement local se connectent avec le mot de passe admin. Ils tournent sur le réseau local ou via Internet : la liaison passe par HTTPS en production.

## 11. Données et persistance

- Chaque nouvelle soirée repart de zéro pour son fonctionnement : chanteurs, compteurs d'équité, file et liste des titres déjà chantés.
- **Mémoire des soirées** (décision du 5 décembre 2026) : chaque chanson lancée à l'écran est consignée dans un historique conservé d'une soirée à l'autre (soirée, date et heure, chanson, prénom du chanteur). Une chanson relancée depuis le début n'est pas comptée deux fois. Cet historique alimente « Les plus chantées », le départage des résultats de recherche, et servira plus tard à un bilan périodique (pour les réseaux sociaux) et à une catégorie « Best of LTN ».
- Persistent : la bibliothèque, ses tags, la mémoire des soirées, les réglages, les annonces, la file de demandes et leurs statuts (y compris les demandes à vérifier).

* Cycle de vie d'une soirée : l'animateur ouvre la soirée depuis la télécommande, ce qui génère le code de session et, en mode autonome, le QR code. Clôture manuelle par bouton, ou clôture automatique au bout de 12 heures maximum (le karaoké ne démarre jamais après 20 h et l'établissement ferme à 2 h). Des options de clôture sont réglables dans l'administration, à préciser.

## 12. Infrastructure

- Application web dockerisée sur le serveur de production, sans aucun outil installé en local, accessible par exemple sur karaoke.ltn.re.
- Même circuit que LTN Out : affichage en plein écran sur le PC du kiosque, multiplexeur HDMI vers sept ou huit écrans, son commun.
- Télécommande de l'animateur sur le Wi-Fi local, donc des liens solides. Aucune connexion WebSocket pour les clients autres que la télécommande.
- Ressources du serveur : processeur i5 de 6e génération, 8 Go de RAM, environ 20 % de CPU utilisés en soirée et environ 5 Go libres. Les traitements lourds (séparation voix et instrumental en particulier) ne tournent pas sur ce serveur dans le fonctionnement nominal (voir section 6). Le conteneur worker reste présent dans l'image mais n'est démarré que si l'administration active explicitement l'option « traitement sur le serveur ».

* Plantage ou redémarrage du serveur en soirée : l'état de la soirée (file, chanteurs, titres déjà chantés) est enregistré à chaque changement. Au redémarrage, tout est restauré et la chanson interrompue repasse en tête de file.
* Micro-coupure réseau entre le PC du kiosque et le serveur : le navigateur précharge la chanson en cours en entier, puis la suivante, pour qu'une coupure ne l'interrompe pas. L'écran se reconnecte ensuite automatiquement.
* Télécommande déconnectée : reconnexion automatique avec affichage de l'état courant. Les actions faites pendant la coupure ne sont pas rejouées. Un bandeau « Connexion perdue » s'affiche sur la télécommande.
* Agent de traitement local déconnecté : la demande en cours reprend après un délai de cinq minutes sans signe de vie. L'administrateur voit immédiatement l'agent passer hors ligne dans la page des agents.

- Technologie (choix laissé à Claude, sans préférence d'Arnaud) : backend Python avec FastAPI et WebSockets, base SQLite en mode WAL, front web en TypeScript (React avec Vite). Choix guidé par la fiabilité du développement et par l'écosystème Python des outils d'import (yt-dlp, séparation de voix, alignement des paroles).
- Architecture : un conteneur web (API, WebSockets, écran, télécommande, interface client, administration), un conteneur worker dédié au pipeline d'import (désactivé par défaut, prêt à servir si l'option serveur est activée), et un agent de traitement local `tools/local_worker.py` à installer sur les PC d'administration.
- Audio : deux pistes par titre (voix et instrumental) dans un format compressé. Le navigateur du kiosque applique en temps réel le volume de la voix, la tonalité et la vitesse. Rien n'est recalculé côté serveur.
- Volumétrie : jusqu'à 40 à 50 Go disponibles pour l'application (bibliothèque, base, fichiers temporaires), sans contrainte de volume au-delà.
- Intégration au serveur de prod : même organisation que les autres applications (Docker Compose, reverse proxy habituel, karaoke.ltn.re). La bibliothèque et la base doivent être couvertes automatiquement par les scripts de sauvegarde existants, et la restauration doit fonctionner selon la même procédure que celle testée récemment sur les autres applications.

## 13. Hors périmètre

- Droits d'auteur : rien n'est intégré dans l'application. La conformité (SACEM) est gérée par Arnaud.
- Gestion des chœurs.
- Prise en compte de la durée des chansons dans l'équité.
- Modération des noms.
- Alignement automatique de paroles brutes (ajouté plus tard si LRCLIB ne couvre pas assez).

## 14. Jalons de développement

Le développement se fait en jalons ordonnés, un par session de Claude Code. Chaque jalon se termine par des tests automatiques, puis une fusion dans la branche par défaut : la démonstration en navigateur réel n'est plus faite jalon par jalon, elle est regroupée en une seule passe une fois tous les jalons fonctionnels terminés (voir `CHECKLIST_HUMAINE.md` et `CLAUDE.md`, section « Méthode de travail »). L'application n'est utilisée en soirée qu'une fois tous les jalons terminés et cette checklist validée.

1. Jalon 0, socle : dépôt, Docker Compose, backend FastAPI, base SQLite, front React, authentification de /admin et /remote, déploiement sur karaoke.ltn.re en suivant l'organisation des autres applications du serveur. **Fait.**
2. Jalon 1, pipeline d'import : yt-dlp, normalisation à moins 12 LUFS, séparation voix et instrumental (Demucs mdx_extra_q), paroles synchronisées (LRCLIB), conteneur worker avec plafonds de ressources, section Import de l'administration, CLI `tools/local_import.py` qui envoie un bundle au serveur. **Code livré sur la branche jalon-1-pipeline. La démonstration de bout en bout sur le serveur de prod reste à faire ; elle ne conditionne pas la suite.**
3. Jalon 2, demandes et worker local : file de demandes persistante, prise en charge par un agent `tools/local_worker.py` qui tourne sur le PC d'administration, sections « Demandes » et « Agents » dans /admin, désactivation par défaut du traitement sur le serveur. Ce jalon rend l'application capable d'alimenter sa bibliothèque dans les conditions réelles du serveur de prod.
4. Jalon 3, bibliothèque, recherche et lecture : recherche unique, écran plein écran, paroles sur trois lignes avec contour, fond animé, réglages audio en temps réel (voix, tonalité, vitesse), préchargement des pistes.
5. Jalon 4, soirée, file et télécommande : ouverture et clôture, chanteurs, algorithme de file, mode animateur, boutons de la télécommande, signalement, écran d'attente, bandeau d'annonces, heure de fin.
6. Jalon 5, mode autonome : QR code avec code de session, cookie d'appareil, limite par chanteur, refus des doublons, lien direct avec la file de demandes du jalon 2, message « prochainement disponible ».
7. Jalon 6, administration et finitions : sections de l'administration, demandes à vérifier, édition des paroles, gestion des annonces, alertes par mail ou Telegram, lots de demandes, options de clôture, sauvegarde et restauration testées, soirée test à blanc. Décision du 2 décembre 2026 : la partie strictement fonctionnelle de ce jalon est développée normalement ; la mise en forme soignée (esthétique, ergonomie) est reportée après la validation complète de `CHECKLIST_HUMAINE.md`, au même titre que la passe de finition déjà prévue pour la télécommande.

8. Jalon 7, ergonomie et mémoire (décision du 5 décembre 2026, prioritaire sur la checklist humaine) : placement des paroles à l'écran, refonte de la télécommande en trois onglets, recherche classée et recherche dans les paroles, mémoire des soirées, tags, tri automatique à l'ajout en option. Découpé en sprints dans `BACKLOG.md`.
9. Plus tard : refonte de l'administration, paramétrage des bandeaux, interface des tags et catégories, bilan périodique des soirées.

## 15. Recommandations pour le développement avec Claude Code

- Où développer : dans Claude Code, avec ce cahier des charges exporté en Markdown à la racine du dépôt (par exemple CAHIER\_DES\_CHARGES.md) et un fichier CLAUDE.md court qui résume la technologie, les conventions, les commandes de test et le jalon en cours.
- Modèle : Sonnet 5.5, avec l'effort réglé sur medium (valeur par défaut). Sur un abonnement Pro, le modèle par défaut de Claude Code est Opus 5.5 : il faut donc choisir Sonnet explicitement avec /model sonnet pour économiser le quota.
- Planification : au début de chaque jalon, utiliser le mode plan avec l'alias opusplan, qui raisonne avec Opus pour planifier puis exécute avec Sonnet.
- Effort élevé, uniquement quand c'est utile : passer à high (commande /effort high) pour le jalon 1 (pipeline audio et synchronisation des paroles) et pour les bugs difficiles, puis revenir à medium. Éviter max, qui consomme beaucoup pour un gain limité.
- À éviter : les modèles Fable, dont l'usage peut être facturé en crédits d'utilisation au lieu du forfait. Refuser aussi toute proposition d'activer des crédits d'API.
- Abonnement à 20 euros : l'usage est limité par une fenêtre de cinq heures et par un plafond hebdomadaire, partagés avec les conversations Claude. Prévoir un jalon par session, étalé sur plusieurs jours, surveiller le quota avec /status, et vider le contexte avec /clear entre deux jalons.
- Méthode : demander à Claude Code de relire le cahier des charges au début de chaque session, d'écrire des tests automatiques pour chaque jalon, de valider chaque étape par un commit, et de ne jamais s'écarter des décisions du document sans te le demander.
- Serveur de production : tout changement sur le serveur est précédé d'un diagnostic, et le déploiement reste chirurgical, sans toucher aux autres applications.
- Avant la première vraie soirée : une soirée test à blanc, sans public, avec le circuit complet (PC du kiosque, multiplexeur HDMI, son, télécommande sur le Wi-Fi local).
