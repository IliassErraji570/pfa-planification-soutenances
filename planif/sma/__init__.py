"""Squelette du système multi-agents Contract Net (F4), en Python pur (R-2).

- messages.py    : performatifs FIPA, message, bus synchrone avec compteur (F7).
- agents.py      : agents salles et agents enseignants (agenda, réservation temporaire).
- coordinateur.py: manager Contract Net (appels d'offres, attribution, tours).

LIMITES ASSUMÉES DU SQUELETTE :
- exécution séquentielle et synchrone (pas de vrai parallélisme ni de réseau) ;
- un FAILURE ne survient donc pas naturellement : il est testé par injection ;
- la « réparation » entre deux tours est simple : on recommence la négociation
  en traitant d'abord les soutenances qui ont échoué (heuristique « squeaky wheel ») ;
- la replanification après perturbation (F8) n'est pas encore implémentée.
"""
