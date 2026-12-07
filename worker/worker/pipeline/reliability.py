class ReliabilityCheckFailed(Exception):
    """Aucune version conforme à la demande (section 5) : la demande part « à vérifier ».

    Les critères (artiste et titre, durée de 2 à 8 minutes, variante live, remix
    ou reprise seulement si demandée) sont appliqués par `version_choice.evaluate`
    à chaque candidat, avant tout téléchargement. Levée par l'orchestrateur ;
    l'agent local et la boucle du serveur la traduisent en statut `to_check`.
    """
