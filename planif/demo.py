"""Fonctions de démonstration pour l'interface (sans dépendance à Streamlit).

Ce module n'ajoute AUCUNE logique de planification : il appelle les modules
existants (CP-SAT, Contract Net, vérificateur, fournisseurs de traduction) et met leurs sorties
en forme pour l'affichage.

Utilisé par l'application : planification + vérification d'une méthode (planifier, indicateurs),
choix du fournisseur de traduction, lecture des résultats historiques. Rien n'est écrit.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from planif.modele import Instance, Preference, lire_json
from planif.nlp.fournisseurs import FournisseurIndisponible, FournisseurRegles
from planif.nlp.integration import fabriquer_fournisseur
from planif.sma.coordinateur import negocier
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier

RACINE = Path(__file__).resolve().parent.parent
MODELE_LLM = "qwen2.5:3b"


# ---------------------------------------------------------------------------
# Fournisseurs
# ---------------------------------------------------------------------------
def obtenir_fournisseur(choix: str):
    """('ollama' | 'regles') -> (fournisseur ou None, message). Jamais de faux LLM."""
    if choix == "regles":
        return FournisseurRegles(), "Baseline à règles (NON-LLM) utilisée."
    try:
        return fabriquer_fournisseur("ollama", MODELE_LLM), f"LLM local {MODELE_LLM} disponible via Ollama."
    except FournisseurIndisponible:
        return None, (f"Ollama ne répond pas ou le modèle {MODELE_LLM} n'est pas installé. "
                      "Lancez Ollama, ou choisissez la baseline à règles (non-LLM).")


# ---------------------------------------------------------------------------
# Planification
# ---------------------------------------------------------------------------
def planifier(inst: Instance, prefs: list[Preference], methode: str, graine: int = 42,
              limite_deterministe: float = 30.0, poids_equilibrage: int = 0) -> dict:
    """Résout avec la méthode choisie puis vérifie avec le vérificateur indépendant.
    poids_equilibrage : même valeur pour les deux méthodes (0 = désactivé, comportement historique)."""
    if methode == "cpsat":
        planning = resoudre(inst, prefs, limite_deterministe=limite_deterministe, graine=graine,
                            poids_equilibrage=poids_equilibrage)
    elif methode == "contract_net":
        planning = negocier(inst, prefs, poids_equilibrage=poids_equilibrage)
    else:
        raise ValueError(f"Méthode inconnue : {methode}")
    rapport = verifier(asdict(inst), {"preferences": [asdict(p) for p in prefs]}, planning)
    return {"planning": planning, "verification": rapport}


def indicateurs(resultat: dict) -> dict:
    """Indicateurs d'affichage. Satisfaction et Z n'ont de sens que pour un planning VALIDE
    (comme dans les expériences) : sinon ils valent None (« n/a » à l'écran)."""
    v, m = resultat["verification"], resultat["planning"]["mesures"]
    return {
        "valide": v["valide"], "placees": v["nb_placees"], "total": v["nb_soutenances"],
        "violations_dures": v["nb_violations_dures"], "violations_par_code": v["violations_par_code"],
        "taux_souples": v["preferences_souples"]["taux"] if v["valide"] else None,
        "souples_satisfaites": v["preferences_souples"]["satisfaites"],
        "souples_total": v["preferences_souples"]["total"], "dures": v["preferences_dures"],
        "score_Z": v["score_Z"] if v["valide"] else None, "temps_s": m["temps_s"],
        "messages": m.get("messages"), "messages_par_performatif": m.get("messages_par_performatif"),
        "statut_solveur": m.get("statut_solveur"), "optimalite_prouvee": m.get("optimalite_prouvee"),
        "tours": m.get("tours"), "non_planifiees": resultat["planning"]["non_planifiees"],
    }


# ---------------------------------------------------------------------------
# Chargement des résultats expérimentaux (lecture seule)
# ---------------------------------------------------------------------------
def _plus_recent(dossier: Path, motif: str, filtre) -> tuple[dict | None, str | None]:
    for chemin in sorted(dossier.glob(motif), reverse=True):     # noms horodatés : tri = chronologie
        try:
            d = lire_json(chemin)
        except (OSError, ValueError):
            continue
        if filtre(d):
            return d, chemin.name
    return None, None


def charger_resultats(racine: Path = RACINE) -> dict:
    """Derniers fichiers de résultats réels. Valeur None si un fichier manque."""
    e, r = racine / "results" / "experiences", racine / "runs"
    nlp, f_nlp = _plus_recent(e, "*experience_nlp*.json", lambda d: d.get("est_llm") is True)
    pert, f_pert = _plus_recent(e, "*experience_perturbation*.json", lambda d: True)
    llm, f_llm = _plus_recent(e, "*traduction_ollama*.json",
                              lambda d: d.get("nb_phrases", 0) >= 50 and d["parametres"].get("modele") == MODELE_LLM)
    regles, f_regles = _plus_recent(r, "*traduction_regles*.json", lambda d: d.get("nb_phrases", 0) >= 50)
    try:
        gold = lire_json(racine / "data" / "gold" / "preferences_gold.json")
    except OSError:
        gold = None
    return {"nlp": nlp, "perturbation": pert, "traduction_llm": llm, "traduction_regles": regles, "gold": gold,
            "fichiers": {"nlp": f_nlp, "perturbation": f_pert, "traduction_llm": f_llm,
                         "traduction_regles": f_regles}}
