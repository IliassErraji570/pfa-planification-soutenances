"""Intégration RÉELLE avec Ollama. Ignorée automatiquement si le service ou le modèle est absent.

Modèle : variable d'environnement PLANIF_OLLAMA_MODELE (défaut qwen2.5:3b, modèle retenu).
Lancer seulement ces tests : python -m pytest -m ollama -v
"""

import os

import pytest

from planif.nlp.evaluation_traduction import executer
from planif.nlp.fournisseurs import FournisseurOllama
from planif.nlp.traducteur import Traducteur

MODELE = os.environ.get("PLANIF_OLLAMA_MODELE", "qwen2.5:3b")
FOURNISSEUR = FournisseurOllama(MODELE)

pytestmark = [
    pytest.mark.ollama,
    pytest.mark.skipif(not FOURNISSEUR.disponible(),
                       reason=f"Ollama indisponible ou modèle {MODELE} non installé"),
]


def test_ollama_sortie_conforme_au_schema():
    r = Traducteur(FOURNISSEUR).traduire("Pas le vendredi après-midi, s'il vous plaît.")
    # Le schéma est imposé par Ollama ; une sortie hors schéma serait rejetée, jamais acceptée.
    assert r.motif not in ("json_invalide", "fournisseur_indisponible"), r.details


def test_ollama_phrase_simple():
    r = Traducteur(FOURNISSEUR).traduire("Pas le vendredi après-midi, s'il vous plaît.")
    assert r.acceptee, r.details
    p = r.traduction["preferences"][0]
    assert p["type"] == "eviter" and p["jours"] == ["vendredi"]


def test_ollama_phrase_ambigue_rejetee():
    assert not Traducteur(FOURNISSEUR).traduire("Je suis assez flexible.").acceptee


def test_ollama_evaluation_complete(tmp_path):
    """Mesure réelle d'A3 ; aucun seuil imposé : on enregistre et on affiche."""
    t = executer(FOURNISSEUR, dossier_runs=tmp_path, afficher=True)
    assert t["est_llm"] and t["nb_phrases"] >= 50
