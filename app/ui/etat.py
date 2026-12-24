"""État partagé entre les pages : instance courante, sélection d'exécution, fournisseur NLP.

Règle : tout ce qui doit survivre à un rechargement est relu sur disque (planif.operations) ;
st.session_state ne garde que des choix d'affichage (instance courante, sélection).
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
for chemin in (RACINE, RACINE / "app"):
    if str(chemin) not in sys.path:
        sys.path.insert(0, str(chemin))

import streamlit as st  # noqa: E402

from planif import demo, operations  # noqa: E402

TAILLES_ORDRE = ["petite", "moyenne", "grande"]


@st.cache_data(show_spinner=False)
def instance(taille: str, graine: int, date_debut=None):
    """Générateur existant (déterministe) : (instance, préférences de référence). Avec date_debut : session
    datée (noms de jours réels)."""
    return operations.instance(taille, graine, date_debut)


@st.cache_resource(ttl=30, show_spinner=False)
def fournisseur_llm():
    """(fournisseur Ollama qwen2.5:3b ou None, message). Revérifié toutes les 30 s."""
    return demo.obtenir_fournisseur("ollama")


def instance_courante() -> tuple[str, int]:
    if "instance_courante" not in st.session_state:
        derniere = next(iter(operations.lister_executions("generation")), None)
        st.session_state.instance_courante = ((derniere["taille"], derniere["graine"]) if derniere
                                              else ("moyenne", 42))
    return st.session_state.instance_courante


