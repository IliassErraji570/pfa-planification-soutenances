"""Branchement de la traduction sur le pipeline (texte libre -> Preference -> planificateurs).

Deux jeux de phrases possibles pour une instance :
- "generateur" : les phrases produites par le générateur (modèles fixes) ; la
  référence est alors la traduction attendue produite par le générateur (H-13) ;
- "gold"       : chaque enseignant reçoit une phrase du jeu annoté
  data/gold/preferences_gold.json (lu, jamais modifié) ; la référence est
  l'annotation manuelle de cette phrase. Formulations bien plus variées.
"""

from __future__ import annotations

import random
from pathlib import Path

from planif.generateur import MARGE
from planif.modele import Instance, Preference, creneaux_interdits, lire_json
from planif.nlp.fournisseurs import FournisseurIndisponible, FournisseurOllama, FournisseurRegles
from planif.nlp.traducteur import (SEUIL_CONFIANCE, JourHorsInstance, ResultatTraduction, Traducteur,
                                   traduire_instance, vers_preferences)

CHEMIN_GOLD = Path(__file__).resolve().parents[2] / "data" / "gold" / "preferences_gold.json"
SOURCE_GOLD = "annotations_gold (référence manuelle)"


def fabriquer_fournisseur(nom: str, modele: str | None = None, hote: str | None = None):
    """'regles' (baseline NON-LLM) ou 'ollama' (vrai LLM). Ollama absent -> FournisseurIndisponible."""
    if nom == "regles":
        return FournisseurRegles()
    if nom == "ollama":
        f = FournisseurOllama(**{k: v for k, v in (("modele", modele), ("hote", hote)) if v})
        if not f.disponible():
            raise FournisseurIndisponible(f"Ollama indisponible sur {f.hote} ou modèle {f.modele} non installé.")
        return f
    raise ValueError(f"Fournisseur inconnu : {nom}")


def etiquette(fournisseur) -> str:
    """Libellé affiché et tracé : impossible de confondre baseline et LLM."""
    if fournisseur.est_llm:
        return f"{fournisseur.nom}:{fournisseur.modele} (LLM)"
    return f"{fournisseur.nom} (baseline NON-LLM)"


def slug(fournisseur) -> str:
    """Fragment de nom de fichier sûr (ex. ollama_llama3.2-3b)."""
    base = fournisseur.nom if not fournisseur.est_llm else f"{fournisseur.nom}_{fournisseur.modele}"
    return "".join(c if c.isalnum() or c in "._-" else "-" for c in base)


def preferences_depuis_texte(inst: Instance, fournisseur,
                             seuil: float = SEUIL_CONFIANCE) -> tuple[list[Preference], dict]:
    """Traduit toutes les phrases des enseignants. Les phrases rejetées ne donnent AUCUNE préférence."""
    prefs, rejets = traduire_instance(inst, Traducteur(fournisseur, seuil))
    acceptees = {}
    for p in prefs:
        acceptees.setdefault((p.enseignant, p.texte_source), []).append(p.id)
    nb_phrases = sum(len(e.preferences_texte) for e in inst.enseignants)
    rapport = {
        "fournisseur": etiquette(fournisseur), "est_llm": fournisseur.est_llm,
        "parametres_fournisseur": fournisseur.parametres(), "seuil_confiance": seuil,
        "nb_phrases": nb_phrases, "nb_acceptees": len(acceptees), "nb_rejetees": len(rejets),
        "nb_preferences": len(prefs),
        "acceptees": [{"enseignant": e, "phrase": ph, "preferences": ids} for (e, ph), ids in acceptees.items()],
        "rejetees": rejets,
    }
    assert rapport["nb_acceptees"] + rapport["nb_rejetees"] == nb_phrases
    return prefs, rapport


def appliquer_phrases_gold(inst: Instance, graine: int,
                           chemin_gold: Path = CHEMIN_GOLD) -> tuple[Instance, list[Preference]]:
    """Remplace les phrases des enseignants par des phrases annotées (une par enseignant).

    Seules les phrases dont TOUS les jours annotés existent dans l'instance sont
    éligibles (ex. pas de « vendredi » en taille petite). Les phrases ambiguës
    sont éligibles : leur référence est « aucune préférence ». Une phrase à
    contrainte dure trop restrictive pour un enseignant (règle de marge H-7) est
    passée et attribuée à un autre. Le jeu annoté lui-même n'est jamais modifié.
    Renvoie (instance modifiée, préférences de référence issues des annotations).
    """
    gold = lire_json(chemin_gold)
    jours = {j["libelle"] for j in inst.jours}
    eligibles = [g for g in gold["phrases"]
                 if all(set(p["jours"]) <= jours for p in g["preferences"])]
    ordre = eligibles[:]
    random.Random(graine).shuffle(ordre)

    def reference_de(g, ens, prochain_id):
        if not g["traduisible"]:
            return []
        traduction = {"traduisible": True, "confiance": 1.0, "raison_rejet": "",
                      "preferences": [{**p, "extrait": g["phrase"]} for p in g["preferences"]]}
        try:
            return vers_preferences(ResultatTraduction(g["phrase"], "acceptee", traduction=traduction),
                                    ens.id, inst, prochain_id=prochain_id)
        except JourHorsInstance:      # impossible ici (filtré), gardé par sécurité
            return None

    reference: list[Preference] = []
    restantes, ecartees = list(ordre), 0
    for ens in inst.enseignants:
        charge = len(inst.soutenances_de(ens.id))
        for g in list(restantes) + ordre:          # puis réutilisation si toutes ont servi
            prefs = reference_de(g, ens, len(reference) + 1)
            if prefs is None:
                continue
            # Même règle de marge que le générateur pour les indisponibilités (H-7) :
            # une contrainte dure ne doit pas laisser moins de charge + MARGE créneaux.
            libres = len(inst.creneaux) - len(creneaux_interdits(ens.id, inst, prefs))
            if any(p.dure for p in prefs) and libres < charge + MARGE:
                ecartees += 1
                continue
            break
        ens.preferences_texte = [g["phrase"]]
        reference += prefs
        if g in restantes:
            restantes.remove(g)
    inst.meta["jeu_phrases"] = {"source": "gold", "fichier": chemin_gold.name, "version": gold.get("version"),
                                "graine": graine, "nb_eligibles": len(eligibles),
                                "essais_ecartes_marge_H7": ecartees}
    return inst, reference
