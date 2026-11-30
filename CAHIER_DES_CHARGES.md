# Cahier des charges : application de karaoké LTN (version finale)

État : cadrage terminé le 30 novembre 2026. Ce document est destiné à être transmis tel quel à Claude Code.

## 1. Contexte et objectif

Arnaud souhaite une application web de karaoké pour son établissement (LTN). Elle repose sur des vidéos YouTube téléchargées au fil des soirées pour constituer une bibliothèque locale. Objectif : supprimer la dépendance à un fournisseur situé en métropole, dont les serveurs saturent régulièrement, dont la gestion de file d'attente fonctionne mal et dont l'application subit des problèmes de lag.

## 2. Utilisateurs et modes de fonctionnement

**Animateur** : pilote tout depuis une télécommande web (route /remote), inspirée de la télécommande de Karafun. La télécommande est disponible dans tous les modes.

**Administrateur** : règle les options et gère la bibliothèque, les imports et les annonces (route /admin).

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
- Par défaut, seuls les titres de la bibliothèque locale sont affichés. En bas de liste, une proposition d'ajouter le titre s'il est absent.
- Animateur : l'ajout lance directement l'import.
- Client en mode autonome : saisie de l'artiste et du titre exact. Si la recherche yt-dlp est jugée suffisamment fiable, le téléchargement démarre automatiquement. Sinon, la demande passe en vérification et le titre sera disponible à la prochaine soirée. Remarque technique : yt-dlp ne fournit pas de score de pertinence natif, d'où le critère de fiabilité maison défini ci-dessous.

* Critère de fiabilité pour l'import automatique côté client, trois conditions cumulées : le titre de la vidéo contient l'artiste et le titre demandés, la durée est comprise entre 2 et 8 minutes, et la vidéo n'est ni un live, ni une reprise, ni un remix. Ces versions ne sont traitées que si le client les a demandées explicitement dans sa saisie (par exemple en ajoutant « live » ou « remix » au titre).
* Le client reçoit un message volontairement vague de type « prochainement disponible », sans délai annoncé.

- Doublons de bibliothèque : un titre est reconnu par artiste et titre normalisés. S'il existe déjà, la version en bibliothèque est proposée et aucune seconde copie n'est importée. Seul l'administrateur peut remplacer une version ratée.

## 6. Pipeline d'import d'une chanson

1. Recherche et téléchargement via yt-dlp.
2. Normalisation systématique du volume à moins 12 LUFS.
3. Séparation de la voix et de l'instrumental (outil de type Demucs). La précision n'a pas besoin d'être parfaite. Les chœurs sont ignorés.
4. Récupération des paroles sur une source externe (Paroles.net ou équivalent).
5. Synchronisation des paroles sur la musique pour un rendu karaoké fluide.

L'import fonctionne en tâche de fond. Il peut être lancé en direct pendant la soirée, ou préparé en lots (batchs) depuis l'administration, hors soirée. Aucune notification en temps réel n'est envoyée au chanteur ni à l'animateur : la chanson apparaît dans la file quand elle est prête.

Si les paroles sont absentes ou la synchronisation ratée, la chanson n'est jamais diffusée telle quelle. Elle apparaît dans la section Import de l'administration, classée par statut (à vérifier, audio OK mais paroles manquantes, synchronisation à corriger). L'administrateur peut éditer les paroles à la main ou chercher d'autres sources (API iTunes, site de l'artiste). Objectif du pipeline automatique : plus de 90 % de réussite.

Un canal d'alerte configurable (mail ou Telegram) prévient l'administrateur qu'il y a des imports à valider ou des erreurs à traiter.

- Sources de paroles : d'abord des paroles déjà synchronisées (base ouverte de type LRCLIB), puis des paroles brutes (Paroles.net, iTunes), alignées automatiquement sur la piste voix isolée. Faisabilité de chaque source à vérifier à la conception.
- Délai de traitement : aucune limite de durée. Le traitement s'exécute au mieux des capacités de la machine, en tâche de fond à priorité basse, sans délai annoncé au client.

* Lieu de traitement : un paramètre de l'administration choisit où s'exécute le pipeline d'import. Par défaut, le traitement a lieu sur le serveur de production. Si les essais montrent que le processeur i5 ne tient pas, on désactive ce traitement serveur. L'import se fait alors en local, depuis l'interface d'administration ouverte sur un PC plus puissant : le pipeline complet y est exécuté, puis les fichiers finis (pistes voix et instrumental, paroles synchronisées, métadonnées) sont envoyés vers le serveur, qui les ajoute à la bibliothèque. Ce mécanisme d'envoi doit être conçu dès le jalon 1.

## 7. Affichage à l'écran

- Aucune image de clip : karaoké classique, à la façon de Karafun et Caraphone, pour garder la maîtrise des images diffusées.
- Fond animé esthétique, paroles qui se colorent au fil du chant.
- QR code en bas à gauche, sans gêner les paroles, affiché uniquement en mode autonome.
- Bandeau en haut, activable ou désactivable : pendant la chanson, il fait défiler une série d'annonces gérées depuis l'administration. Sur les 30 dernières secondes, il annonce systématiquement le chanteur suivant.
- File vide : fond animé avec le message « Plus de chansons en attente ». Le bandeau reste indépendant.
- Entre deux chansons : au choix dans l'administration, enchaînement quasi direct ou écran d'attente annonçant le chanteur et son titre, avec décompte réglable (5 secondes par défaut).

* Style général : ni logo ni couleurs LTN. Univers coloré et festif, avec un fond en dégradé animé lent et lumineux (pas sombre), léger pour le PC du kiosque qui alimente sept ou huit écrans.
* Paroles : trois lignes visibles (précédente, en cours, suivante), avec remplissage progressif ligne par ligne, choix retenu pour la fiabilité de la synchronisation automatique. Contour épais autour des lettres, façon sous-titres, en plus de la couleur de remplissage, pour la lisibilité à distance sur fond clair.
* Télécommande et interface client : pensées d'abord pour le mobile, thème libre.

- Annonces du bandeau : texte uniquement, dans le style des bandeaux des chaînes d'information en continu. Chaque annonce fait environ 120 caractères au maximum et peut être activée ou désactivée individuellement.
- Rythme : les annonces défilent en boucle pendant la chanson, chacune affichée 10 secondes avec une pause de 20 secondes entre deux annonces. Ces durées sont réglables.
- Planification : chaque annonce peut avoir une date de début et de fin, et tourne en permanence sinon.
- Annonce du chanteur suivant : sur les 30 dernières secondes (durée réglable), elle remplace les annonces, avec le texte « À suivre : \[prénom\] avec \[titre\] ».

## 8. Contrôles pendant la chanson (télécommande)

- Pause, mise en attente, arrêt à la fin de la chanson en cours, passage à la suivante.
- Volume de la voix originale réglable de 0 à 100 % (de l'instrumental pur au guide vocal).
- Tonalité par demi-ton sur plus ou moins 10 demi-tons.
- Vitesse par pas de 5 %.

* Signaler une chanson défectueuse (voix mal retirée, paroles décalées) : un bouton « Signaler » retire le titre de la file et le range dans la section « À vérifier » de l'administration.

## 9. Administration

Sections distinctes, jamais tout sur une seule page (organisation proposée à affiner : soirée en cours, bibliothèque, import et traitements, demandes en vérification, annonces et bandeau, réglages généraux). Contenu validé :

- Réglage de l'algorithme de file, de la limite par chanteur, du mode (animateur ou autonome), du temps d'attente entre chansons.
- Gestion de la bibliothèque : suppression, correction des métadonnées.
- Édition manuelle des paroles et de leur synchronisation.
- File des demandes en vérification : validation ou rejet.
- Préparation de lots d'imports hors soirée.
- Gestion des annonces du bandeau.
- Configuration du canal d'alerte (mail ou Telegram).

* Paramètre « lieu de traitement » : traitement sur le serveur ou import local depuis un PC plus puissant (voir la section 6).

## 10. Accès et sécurité

- Route /admin et route /remote, chacune avec un identifiant et un mot de passe fixes définis dans le fichier d'environnement (.env).
- Une seule session de karaoké active à la fois. Pas de multi-comptes ni de droits fins.
- Code de soirée intégré au QR code pour le mode autonome.

## 11. Données et persistance

- Aucune conservation entre soirées : chanteurs, compteurs et file repartent de zéro à chaque nouvelle soirée.
- Persistent : la bibliothèque, les réglages, les annonces et les demandes en vérification.

* Cycle de vie d'une soirée : l'animateur ouvre la soirée depuis la télécommande, ce qui génère le code de session et, en mode autonome, le QR code. Clôture manuelle par bouton, ou clôture automatique au bout de 12 heures maximum (le karaoké ne démarre jamais après 20 h et l'établissement ferme à 2 h). Des options de clôture sont réglables dans l'administration, à préciser.

## 12. Infrastructure

- Application web dockerisée sur le serveur de production, sans aucun outil installé en local, accessible par exemple sur karaoke.ltn.re.
- Même circuit que LTN Out : affichage en plein écran sur le PC du kiosque, multiplexeur HDMI vers sept ou huit écrans, son commun.
- Télécommande de l'animateur sur le Wi-Fi local, donc des liens solides. Aucune connexion WebSocket pour les clients autres que la télécommande.
- Ressources du serveur : processeur i5 de 6e génération, 8 Go de RAM, environ 20 % de CPU utilisés en soirée et environ 5 Go libres. Les traitements lourds (séparation voix et instrumental en particulier) doivent être plafonnés, mis en file un par un, avec une priorité basse. Absence de carte graphique : temps de traitement plus longs, voir le paramètre « lieu de traitement » en section 6.

* Plantage ou redémarrage du serveur en soirée : l'état de la soirée (file, chanteurs, titres déjà chantés) est enregistré à chaque changement. Au redémarrage, tout est restauré et la chanson interrompue repasse en tête de file.
* Micro-coupure réseau entre le PC du kiosque et le serveur : le navigateur précharge la chanson en cours en entier, puis la suivante, pour qu'une coupure ne l'interrompe pas. L'écran se reconnecte ensuite automatiquement.
* Télécommande déconnectée : reconnexion automatique avec affichage de l'état courant. Les actions faites pendant la coupure ne sont pas rejouées. Un bandeau « Connexion perdue » s'affiche sur la télécommande.

- Technologie (choix laissé à Claude, sans préférence d'Arnaud) : backend Python avec FastAPI et WebSockets, base SQLite en mode WAL, front web en TypeScript (React avec Vite). Choix guidé par la fiabilité du développement et par l'écosystème Python des outils d'import (yt-dlp, séparation de voix, alignement des paroles).
- Architecture : un conteneur web (API, WebSockets, écran, télécommande, interface client, administration) et un conteneur worker dédié aux imports, qui exécute un seul traitement à la fois, à priorité basse, avec plafonds de CPU et de mémoire définis dans Docker.
- Audio : deux pistes par titre (voix et instrumental) dans un format compressé. Le navigateur du kiosque applique en temps réel le volume de la voix, la tonalité et la vitesse. Rien n'est recalculé côté serveur.
- Volumétrie : jusqu'à 40 à 50 Go disponibles pour l'application (bibliothèque, base, fichiers temporaires), sans contrainte de volume au-delà.
- Intégration au serveur de prod : même organisation que les autres applications (Docker Compose, reverse proxy habituel, karaoke.ltn.re). La bibliothèque et la base doivent être couvertes automatiquement par les scripts de sauvegarde existants, et la restauration doit fonctionner selon la même procédure que celle testée récemment sur les autres applications.

## 13. Hors périmètre

- Droits d'auteur : rien n'est intégré dans l'application. La conformité (SACEM) est gérée par Arnaud.
- Gestion des chœurs.
- Prise en compte de la durée des chansons dans l'équité.
- Statistiques et historique entre soirées.
- Modération des noms.

## 14. Jalons de développement

Le développement se fait en jalons ordonnés, un par session de Claude Code. Chaque jalon se termine par des tests automatiques et une démonstration avant de passer au suivant. L'application n'est utilisée en soirée qu'une fois tous les jalons terminés.

1. Jalon 0, socle : dépôt, Docker Compose, backend FastAPI, base SQLite, front React, authentification de /admin et /remote, déploiement sur karaoke.ltn.re en suivant l'organisation des autres applications du serveur.
2. Jalon 1, pipeline d'import, à tester en premier et seul : yt-dlp, normalisation à moins 12 LUFS, séparation voix et instrumental, paroles, synchronisation, conteneur worker avec plafonds de ressources, mesure des temps de traitement sur l'i5, paramètre du lieu de traitement et envoi depuis un PC local si nécessaire.
3. Jalon 2, bibliothèque, recherche et lecture : recherche unique, écran plein écran, paroles sur trois lignes avec contour, fond animé, réglages audio en temps réel (voix, tonalité, vitesse), préchargement des pistes.
4. Jalon 3, soirée, file et télécommande : ouverture et clôture, chanteurs, algorithme de file, mode animateur, boutons de la télécommande, signalement, écran d'attente, bandeau d'annonces, heure de fin.
5. Jalon 4, mode autonome : QR code avec code de session, cookie d'appareil, limite par chanteur, refus des doublons, demandes en vérification, message « prochainement disponible ».
6. Jalon 5, administration et finitions : sections de l'administration, imports à vérifier, édition des paroles, gestion des annonces, alertes par mail ou Telegram, imports par lots, options de clôture, sauvegarde et restauration testées, soirée test à blanc.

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
