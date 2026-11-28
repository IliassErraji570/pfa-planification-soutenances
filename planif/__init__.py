"""Planification de soutenances : CP-SAT contre négociation Contract Net.

Modules :
- modele          : structures de données (instance, préférences), lecture / écriture JSON, validation.
- generateur      : génération déterministe d'instances fictives (3 tailles).
- coherence       : conditions nécessaires de réalisabilité d'une instance.
- solveur_cpsat   : solveur centralisé OR-Tools CP-SAT.
- verificateur    : vérificateur indépendant des plannings.
- sma/            : squelette du système multi-agents Contract Net.
- evaluation      : traces d'exécution et comparaison prudente des approches.
- pipeline        : script de bout en bout (python -m planif.pipeline).
"""

__version__ = "0.1.0"
