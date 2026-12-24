"""Génère docs/resultats_experimentaux.md À PARTIR des fichiers de résultats (protocole §6).

    python -m planif.rapport_resultats --nlp <exp_nlp.json> --perturbation <exp_pert.json> \
        --traduction <eval_qwen.json> [<eval_regles.json> ...]

Aucun chiffre n'est saisi à la main : tout vient des fichiers passés en argument,
dont le nom et l'empreinte SHA-256 sont recopiés dans le document.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from planif.evaluation import empreinte_sha256
from planif.modele import lire_json
from planif.pipeline import RACINE
from planif.synthese import agreger, fmt


def _provenance(chemins: list[Path]) -> list[str]:
    out = ["| Fichier | SHA-256 (12 premiers caractères) | Commit | Modifs non commitées |", "|---|---|---|---|"]
    for c in chemins:
        d = lire_json(c)
        try:
            nom = Path(c).resolve().relative_to(RACINE).as_posix()
        except ValueError:          # fichier hors du projet (ex. tests) : chemin tel quel
            nom = str(c)
        out.append(f"| `{nom}` | "
                   f"`{empreinte_sha256(c)[:12]}` | `{d.get('commit')}` | {d.get('modifications_non_commitees')} |")
    return out


def section_traduction(chemins: list[Path]) -> list[str]:
    cles = ["taux_A3_global", "traductions_exactes", "exactitude_type", "exactitude_cible", "exactitude_durete",
            "precision_contraintes_dures", "rappel_contraintes_dures", "faux_rejets", "taux_rejet_ambigues",
            "taux_json_valide"]
    traces = [lire_json(c) for c in chemins]
    entete = "| Métrique | " + " | ".join(
        f"{t['parametres'].get('modele')} ({'LLM' if t['est_llm'] else 'NON-LLM'}, {t['nb_phrases']} phrases)"
        for t in traces) + " |"
    out = ["## 1. Traduction des préférences (A3)", "",
           "La baseline à règles n'est **pas** un LLM ; son score est optimiste (même auteur que les annotations).", "",
           entete, "|---|" + "---|" * len(traces)]
    for k in cles:
        out.append(f"| {k} | " + " | ".join("n/a" if t["metriques"][k] is None else f"{t['metriques'][k]:.1%}"
                                            for t in traces) + " |")
    out.append("| temps moyen / phrase (s) | " + " | ".join(str(t.get("temps_moyen_par_phrase_s", "n/a"))
                                                       for t in traces) + " |")
    return out


def section_nlp(res: dict) -> list[str]:
    lignes = res["lignes"]
    out = ["## 2. CP-SAT contre Contract Net, préférences de référence contre traduites (A2)", "",
           f"Traducteur : **{res['fournisseur']}**. Graines : {res['parametres']['graines']}. "
           f"Validité et satisfaction mesurées contre la **référence**. Moyenne ± écart-type sur les graines ; "
           "Z seulement sur les plannings valides (entre parenthèses : mesures / total).", "",
           "| Taille | Phrases | Méthode | Préférences | n | Valides | Souples satisfaites | Dures respectées | "
           "Z | Temps (s) | Messages | Acceptées / rejetées | Statut CP-SAT |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in res["synthese"]:
        membres = [l for l in lignes if all(l[k] == g[k] for k in ("taille", "jeu_phrases", "methode",
                                                                   "source_preferences"))]
        dures = f"{sum(l['preferences_dures_respectees'] for l in membres)}/" \
                f"{sum(l['preferences_dures_total'] for l in membres)}"
        statuts = Counter(l["statut_solveur"] for l in membres if l["statut_solveur"])
        acc = "—" if g["source_preferences"] == "reference" else \
            f"{fmt(g['phrases_acceptees'], decimales=1)} / {fmt(g['phrases_rejetees'], decimales=1)}"
        out.append(f"| {g['taille']} | {g['jeu_phrases']} | {g['methode']} | {g['source_preferences']} | {g['n']} | "
                   f"{fmt(g['valide'])} | {fmt(g['taux_preferences_souples'], pourcent=True)} | {dures} | "
                   f"{fmt(g['score_Z'], decimales=1)} | {fmt(g['temps_s'], decimales=3)} | "
                   f"{fmt(g['messages'], decimales=0)} | {acc} | "
                   f"{', '.join(f'{k} ×{v}' for k, v in sorted(statuts.items())) or '—'} |")
    invalides = [l for l in lignes if not l["valide"]]
    out += ["", f"Plannings non valides : **{len(invalides)}** sur {len(lignes)}."]
    for l in invalides:
        out.append(f"- {l['taille']} / graine {l['graine']} / {l['jeu_phrases']} / {l['methode']} / "
                   f"{l['source_preferences']} : {l['violations_dures']} violation(s) dure(s), "
                   f"statut {l['statut_solveur'] or '—'} (trace `{l['run_id']}`)")
    meme = all(len({l["instance_sha256"] for l in lignes if (l["taille"], l["graine"], l["jeu_phrases"]) == k}) == 1
               for k in {(l["taille"], l["graine"], l["jeu_phrases"]) for l in lignes})
    out += ["", f"Contrôle : pour chaque (taille, graine, jeu), les 4 cas utilisent la même instance : "
                f"**{'oui' if meme else 'NON'}**."]
    return out


def section_perturbation(res: dict) -> list[str]:
    lignes = res["lignes"]
    ok = [l for l in lignes if l["statut_experience"] == "ok"]
    out = ["## 3. Robustesse : perturbation et replanification (A4)", "",
           f"Graines : {res['parametres']['graines']} ; un enseignant perd une journée entière (H-11) ; "
           f"μ = {res['parametres']['poids_stabilite']}. CP-SAT : replanification complète avec pénalité de "
           "stabilité. Contract Net : réparation locale, ou renégociation complète stabilisée en repli. "
           "Déplacements et Z : plannings valides après perturbation seulement ; temps et messages : tous les cas.", "",
           "| Taille | Méthode | n | Instance perturbée réalisable | Valides après | Déplacées | "
           "dont non touchées | Temps de replanification (s) | Messages de replanification | Z initial | Z après |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    # Déplacements : seulement pour un planning valide après perturbation (sinon il n'y a pas de
    # planning complet à comparer). Temps et messages : tous les cas (prouver l'impossibilité coûte aussi).
    ok = [{**l, **({} if l["valide_apres"] else {"nb_deplacees": None, "nb_deplacees_hors_impactees": None})}
          for l in ok]
    synth = agreger(ok, ["taille", "methode"], ["instance_perturbee_realisable", "valide_apres", "nb_deplacees",
                                                 "nb_deplacees_hors_impactees", "temps_replanification_s",
                                                 "messages_replanification", "score_Z_initial", "score_Z_apres"])
    for g in synth:
        out.append(f"| {g['taille']} | {g['methode']} | {g['n']} | {fmt(g['instance_perturbee_realisable'])} | "
                   f"{fmt(g['valide_apres'])} | {fmt(g['nb_deplacees'], decimales=1)} | "
                   f"{fmt(g['nb_deplacees_hors_impactees'], decimales=1)} | "
                   f"{fmt(g['temps_replanification_s'], decimales=3)} | "
                   f"{fmt(g['messages_replanification'], decimales=0)} | {fmt(g['score_Z_initial'], decimales=1)} | "
                   f"{fmt(g['score_Z_apres'], decimales=1)} |")
    modes = Counter((l["methode"], l["mode_replanification"]) for l in ok)
    out += ["", "Modes de replanification utilisés :"]
    out += [f"- {m} : `{mode}` ×{n}" for (m, mode), n in sorted(modes.items())]
    echecs = [l for l in lignes if l["statut_experience"] != "ok"]
    irrealisables = sorted({(l["taille"], l["graine"], l["enseignant"], l["jour"]) for l in ok
                            if l["instance_perturbee_realisable"] is False})
    out += ["", f"Scénarios en échec (planning initial non valide) : {len(echecs) // 2}."]
    out += [f"- {l['taille']} / graine {l['graine']} : {l['cause_echec']}" for l in echecs if l["methode"] == "cpsat"]
    out += ["", f"Perturbations rendant l'instance irréalisable (prouvé par CP-SAT) : {len(irrealisables)}."]
    out += [f"- {t} / graine {g} : {e} indisponible le {j}" for t, g, e, j in irrealisables]
    return out


def generer(nlp: Path, perturbation: Path, traductions: list[Path], sortie: Path) -> Path:
    res_nlp, res_pert = lire_json(nlp), lire_json(perturbation)
    texte = ["# Résultats expérimentaux", "",
             "Document **généré** par `python -m planif.rapport_resultats` à partir des fichiers listés en "
             "fin de document. Ne pas modifier les chiffres à la main.", ""]
    texte += [
        "**Points de lecture** (valables quels que soient les chiffres) :",
        "- Un statut CP-SAT `FEASIBLE` signifie « optimalité non prouvée » : l'écart avec Contract Net n'est "
        "alors pas un écart à l'optimum.",
        "- En mode `texte`, le solveur optimise avec les forces **traduites**, mais la satisfaction et Z sont "
        "mesurés avec la **référence**. Un taux supérieur à celui du mode `reference` ne signifie donc pas une "
        "meilleure traduction : les poids ne sont pas les mêmes.",
        "- Un planning `texte` non valide signifie qu'une contrainte dure de la référence a été **manquée par "
        "la traduction** (le planificateur ne pouvait pas la connaître).",
        "- Une graine par ligne de base, 3 graines : les écarts-types sont indicatifs, pas des intervalles de confiance.",
        ""]
    texte += section_traduction(traductions) + [""] + section_nlp(res_nlp) + [""] + section_perturbation(res_pert)
    texte += ["", "## 4. Provenance", ""] + _provenance([nlp, perturbation, *traductions]) + [""]
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text("\n".join(texte), encoding="utf-8", newline="\n")
    return sortie


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Génère le document de résultats à partir des fichiers JSON.")
    ap.add_argument("--nlp", required=True, type=Path)
    ap.add_argument("--perturbation", required=True, type=Path)
    ap.add_argument("--traduction", required=True, nargs="+", type=Path)
    ap.add_argument("--sortie", type=Path, default=RACINE / "docs" / "resultats_experimentaux.md")
    a = ap.parse_args(argv)
    print(f"Écrit : {generer(a.nlp, a.perturbation, a.traduction, a.sortie)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
