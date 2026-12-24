"""Traduction des préférences en texte libre vers un JSON vérifiable (F5, A3).

- schema.py               : schéma JSON STRICT de la sortie + validateur (sans dépendance).
- prompt.py               : consignes et exemples (few-shot) envoyés au LLM.
- fournisseurs.py         : Ollama (vrai LLM local), Règles (baseline NON-LLM), Factice (tests).
- traducteur.py           : appel du fournisseur, validation, rejet propre, conversion vers modele.Preference.
- evaluation_traduction.py: évaluation reproductible sur data/gold/preferences_gold.json.

Règle de sécurité : une sortie invalide, ambiguë ou peu sûre est REJETÉE.
Elle n'est jamais « réparée » ni transformée arbitrairement en contrainte.
"""
