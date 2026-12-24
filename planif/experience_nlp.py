"""Expérience reproductible : préférences de RÉFÉRENCE contre préférences TRADUITES du texte.

    python -m planif.experience_nlp --tailles petite moyenne grande --graines 42 --fournisseur regles

Pour chaque (taille, graine, jeu de phrases), 4 cas sur la MÊME instance :
  CP-SAT + référence, Contract Net + référence, CP-SAT + texte traduit, Contract Net + texte traduit.
La validité et la satisfaction sont toujours mesurées contre la RÉFÉRENCE.
Résultats : results/experiences/<run_id>.json et .csv (jamais écrasés) ; chaque
exécution garde aussi ses traces habituelles dans runs/.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from datetime import datetime
from pathlib import Path

from planif.evaluation import info_git, nouveau_run_id, versions
from planif.generateur import TAILLES
from planif.modele import ecrire_json
from planif.nlp.fournisseurs import FournisseurIndisponible
from planif.nlp.integration import etiquette, fabriquer_fournisseur
from planif.pipeline import RACINE, executer
from planif.solveur_cpsat import LIMITE_DETERMINISTE
from planif.synthese import agreger

COLONNES = ["taille", "graine", "jeu_phrases", "methode", "source_preferences", "fournisseur", "est_llm",
            "phrases", "phrases_acceptees", "phrases_rejetees", "preferences_utilisees",
            "preferences_reference", "valide", "violations_dures", "taux_preferences_souples",
            "preferences_dures", "preferences_dures_respectees", "preferences_dures_total",
            "score_Z", "temps_s", "messages", "statut_solveur", "instance_sha256", "run_id"]
MESURES = ["valide", "violations_dures", "taux_preferences_souples", "preferences_dures_respectees",
           "preferences_dures_total", "score_Z", "temps_s", "messages", "phrases_acceptees",
           "phrases_rejetees", "preferences_utilisees", "preferences_reference"]


class InstancesDifferentes(RuntimeError):
    """Deux cas censés être comparés n'ont pas utilisé la même instance."""


def lignes_de(sortie: dict, taille: str, graine: int) -> list[dict]:
    nlp, lignes = sortie["nlp"], []
    for methode, r in sortie["approches"].items():
        v, m = r["verification_reference"], r["planning"]["mesures"]
        lignes.append({
            "taille": taille, "graine": graine, "jeu_phrases": nlp["jeu_phrases"], "methode": methode,
            "source_preferences": nlp["source_preferences"],
            "fournisseur": nlp["fournisseur"] or "—", "est_llm": nlp["est_llm"],
            "phrases": nlp["nb_phrases"], "phrases_acceptees": nlp["nb_phrases_acceptees"],
            "phrases_rejetees": nlp["nb_phrases_rejetees"],
            "preferences_utilisees": nlp["nb_preferences_utilisees"],
            "preferences_reference": nlp["nb_preferences_reference"],
            "valide": v["valide"], "violations_dures": v["nb_violations_dures"],
            "taux_preferences_souples": v["preferences_souples"]["taux"],
            "preferences_dures": f"{v['preferences_dures']['respectees']}/{v['preferences_dures']['total']}",
            "preferences_dures_respectees": v["preferences_dures"]["respectees"],
            "preferences_dures_total": v["preferences_dures"]["total"],
            "score_Z": v["score_Z"] if v["valide"] else None,       # non significatif si non valide
            "temps_s": m["temps_s"], "messages": m.get("messages"), "statut_solveur": m.get("statut_solveur"),
            "instance_sha256": sortie["empreintes"]["instance_sha256"], "run_id": r["run_id"]})
    return lignes


def verifier_meme_instance(*sorties: dict) -> None:
    empreintes = {s["empreintes"]["instance_sha256"] for s in sorties}
    if len(empreintes) != 1:
        raise InstancesDifferentes(f"Comparaison refusée : {len(empreintes)} instances différentes.")


def executer_experience(tailles, graines, jeux, fournisseur, racine: Path = RACINE, afficher: bool = True,
                        limite_deterministe: float = LIMITE_DETERMINISTE, max_tours: int = 5) -> dict:
    lignes = []
    for taille in tailles:
        for graine in graines:
            for jeu in jeux:
                commun = dict(max_tours=max_tours, racine=racine, afficher=False,
                              limite_deterministe=limite_deterministe, jeu_phrases=jeu)
                ref = executer(taille, graine, ["cpsat", "contract_net"], preferences="reference", **commun)
                txt = executer(taille, graine, ["cpsat", "contract_net"], preferences="texte",
                               fournisseur=fournisseur, **commun)
                verifier_meme_instance(ref, txt)
                lignes += lignes_de(ref, taille, graine) + lignes_de(txt, taille, graine)

    run_id = nouveau_run_id(f"experience_nlp_{fournisseur.nom}", "-".join(tailles))
    dossier = Path(racine) / "results" / "experiences"
    resultat = {
        "type": "experience_nlp", "run_id": run_id,
        "date": datetime.now().isoformat(timespec="microseconds"), **info_git(), "versions": versions(),
        "fournisseur": etiquette(fournisseur), "est_llm": fournisseur.est_llm,
        "avertissement": (None if fournisseur.est_llm else
                          "Baseline à règles NON-LLM : ces résultats ne sont pas des résultats LLM."),
        "parametres": {"tailles": list(tailles), "graines": list(graines), "jeux_phrases": list(jeux),
                       "limite_deterministe": limite_deterministe, "max_tours": max_tours,
                       **fournisseur.parametres()},
        "lignes": lignes,
        "synthese": agreger(lignes, ["taille", "jeu_phrases", "methode", "source_preferences"], MESURES),
    }
    ecrire_json(dossier / f"{run_id}.json", resultat, ecraser=False)
    tampon = io.StringIO()
    w = csv.DictWriter(tampon, fieldnames=COLONNES, lineterminator="\n")
    w.writeheader()
    w.writerows(lignes)
    with open(dossier / f"{run_id}.csv", "x", encoding="utf-8", newline="") as f:
        f.write(tampon.getvalue())
    resultat["chemins"] = [str(dossier / f"{run_id}.json"), str(dossier / f"{run_id}.csv")]
    if afficher:
        afficher_tableau(resultat)
    return resultat


def afficher_tableau(res: dict) -> None:
    print(f"\n=== Expérience NLP : {res['fournisseur']} ===")
    if res["avertissement"]:
        print(f"ATTENTION : {res['avertissement']}")
    print(f"{'taille':<8}{'jeu':<11}{'méthode':<13}{'préf.':<10}{'acc/rej':<8}{'valide':<7}"
          f"{'souples':<8}{'dures':<7}{'Z':<6}{'temps(s)':<10}{'msgs':<7}{'statut'}")
    for l in res["lignes"]:
        acc = "—" if l["phrases"] is None else f"{l['phrases_acceptees']}/{l['phrases_rejetees']}"
        taux = "n/a" if l["taux_preferences_souples"] is None else f"{l['taux_preferences_souples']:.0%}"
        print(f"{l['taille']:<8}{l['jeu_phrases']:<11}{l['methode']:<13}{l['source_preferences']:<10}{acc:<8}"
              f"{'oui' if l['valide'] else 'NON':<7}{taux:<8}{l['preferences_dures']:<7}"
              f"{'n/a' if l['score_Z'] is None else l['score_Z']:<6}{l['temps_s']:<10}"
              f"{'—' if l['messages'] is None else l['messages']:<7}{l['statut_solveur'] or '—'}")
    for c in res.get("chemins", []):
        print(f"Résultats : {c}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Comparaison préférences de référence / traduites.")
    ap.add_argument("--tailles", nargs="+", choices=list(TAILLES), default=list(TAILLES))
    ap.add_argument("--graines", nargs="+", type=int, default=[42])
    ap.add_argument("--jeux", nargs="+", choices=["generateur", "gold"], default=["generateur", "gold"])
    ap.add_argument("--fournisseur", choices=["regles", "ollama"], default="regles")
    ap.add_argument("--modele", default=None, help="modèle Ollama (défaut qwen2.5:3b)")
    ap.add_argument("--limite-deterministe", type=float, default=LIMITE_DETERMINISTE)
    ap.add_argument("--max-tours", type=int, default=5)
    a = ap.parse_args(argv)
    try:
        f = fabriquer_fournisseur(a.fournisseur, a.modele)
    except FournisseurIndisponible as err:
        print(f"{err} Aucun résultat n'est produit.", file=sys.stderr)
        return 2
    executer_experience(a.tailles, a.graines, a.jeux, f, limite_deterministe=a.limite_deterministe,
                        max_tours=a.max_tours)
    return 0


if __name__ == "__main__":
    sys.exit(main())
