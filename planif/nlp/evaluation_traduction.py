"""Évaluation reproductible du traducteur sur le jeu annoté (A3).

    python -m planif.nlp.evaluation_traduction --fournisseur regles
    python -m planif.nlp.evaluation_traduction --fournisseur ollama --modele qwen2.5:3b

Comparaison par le SENS (guide d'annotation §5) : une préférence = (type,
dureté, ensemble des créneaux (jour, index) visés sur la semaine). La force et
l'extrait sont ignorés.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from planif.evaluation import empreinte_sha256, info_git, nouveau_run_id, versions
from planif.modele import ecrire_json, lire_json
from planif.nlp.fournisseurs import FournisseurOllama, FournisseurRegles
from planif.nlp.prompt import VERSION_PROMPT
from planif.nlp.schema import creneaux_semaine, valider_preference_item
from planif.nlp.traducteur import SEUIL_CONFIANCE, Traducteur

RACINE = Path(__file__).resolve().parents[2]
CHEMIN_GOLD = RACINE / "data" / "gold" / "preferences_gold.json"
MOTIFS_FORMAT = ("json_invalide", "schema_invalide")


def valider_gold(gold: dict) -> list[str]:
    """Cohérence du jeu annoté lui-même."""
    erreurs, phrases = [], gold["phrases"]
    ids = [g["id"] for g in phrases]
    textes = [g["phrase"].strip().lower() for g in phrases]
    if len(set(ids)) != len(ids):
        erreurs.append("identifiants en double")
    if len(set(textes)) != len(textes):
        erreurs.append("phrases en double")
    for g in phrases:
        if g["traduisible"] and not g["preferences"]:
            erreurs.append(f"{g['id']} : traduisible sans préférence")
        if not g["traduisible"] and (g["preferences"] or not g.get("raison")):
            erreurs.append(f"{g['id']} : non traduisible avec préférences ou sans raison")
        for p in g["preferences"]:
            erreurs.extend(valider_preference_item(p, exiger_extrait=False, prefixe=f"{g['id']} : "))
    return erreurs


def _signature(p: dict) -> tuple:
    return (p["type"], p["dure"], tuple(sorted(creneaux_semaine(p))))


def _types(prefs):
    return sorted(p["type"] for p in prefs)


def evaluer(traducteur: Traducteur, gold: dict) -> dict:
    details, compte = [], Counter()
    par_categorie = defaultdict(lambda: [0, 0])     # [corrects, total]
    dures_predites = dures_justes = dures_attendues = dures_trouvees = 0

    for g in gold["phrases"]:
        r = traducteur.traduire(g["phrase"])
        predites = r.traduction["preferences"] if r.acceptee else []
        attendues = g["preferences"]
        format_ok = r.motif not in MOTIFS_FORMAT
        compte["json_valide"] += format_ok
        ligne = {"id": g["id"], "categorie": g["categorie"], "phrase": g["phrase"],
                 "attendu_traduisible": g["traduisible"], "statut": r.statut, "motif": r.motif,
                 "details": r.details, "duree_s": r.duree_s,
                 "sortie": r.traduction, "brut": None if format_ok else r.brut}
        if g["traduisible"]:
            compte["traduisibles"] += 1
            sig_p = sorted(map(_signature, predites))
            sig_a = sorted(map(_signature, attendues))
            ligne["type_ok"] = r.acceptee and _types(predites) == _types(attendues)
            ligne["cible_ok"] = r.acceptee and sorted((s[0], s[2]) for s in sig_p) == \
                sorted((s[0], s[2]) for s in sig_a)
            ligne["durete_ok"] = r.acceptee and sorted((p["type"], p["dure"]) for p in predites) == \
                sorted((p["type"], p["dure"]) for p in attendues)
            ligne["exacte"] = r.acceptee and sig_p == sig_a
            compte["faux_rejets"] += not r.acceptee
            for cle in ("type_ok", "cible_ok", "durete_ok", "exacte"):
                compte[cle] += ligne[cle]
            # Précision / rappel des contraintes DURES (les plus risquées)
            sig_a_set = set(sig_a)
            for p in predites:
                if p["dure"]:
                    dures_predites += 1
                    dures_justes += _signature(p) in sig_a_set
            for p in attendues:
                if p["dure"]:
                    dures_attendues += 1
                    dures_trouvees += _signature(p) in set(sig_p)
            correct = ligne["exacte"]
        else:
            compte["ambigues"] += 1
            ligne["rejet_ok"] = not r.acceptee
            compte["ambigues_rejetees"] += ligne["rejet_ok"]
            correct = ligne["rejet_ok"]
        ligne["correct_A3"] = correct
        par_categorie[g["categorie"]][0] += correct
        par_categorie[g["categorie"]][1] += 1
        details.append(ligne)

    n, nt, na = len(gold["phrases"]), compte["traduisibles"], compte["ambigues"]

    def taux(a, b):
        return round(a / b, 4) if b else None
    return {
        "nb_phrases": n, "nb_traduisibles": nt, "nb_ambigues": na,
        "metriques": {
            "taux_json_valide": taux(compte["json_valide"], n),
            "exactitude_type": taux(compte["type_ok"], nt),
            "exactitude_cible": taux(compte["cible_ok"], nt),
            "exactitude_durete": taux(compte["durete_ok"], nt),
            "precision_contraintes_dures": taux(dures_justes, dures_predites),
            "rappel_contraintes_dures": taux(dures_trouvees, dures_attendues),
            "traductions_exactes": taux(compte["exacte"], nt),
            "faux_rejets": taux(compte["faux_rejets"], nt),
            "taux_rejet_ambigues": taux(compte["ambigues_rejetees"], na),
            "taux_A3_global": taux(sum(d["correct_A3"] for d in details), n),
        },
        "comptes": {"dures_predites": dures_predites, "dures_justes": dures_justes,
                    "dures_attendues": dures_attendues, "dures_trouvees": dures_trouvees,
                    **dict(compte)},
        "par_categorie": {c: {"corrects": v[0], "total": v[1], "taux": taux(*v)}
                          for c, v in sorted(par_categorie.items())},
        "details": details,
    }


def executer(fournisseur, chemin_gold: Path = CHEMIN_GOLD, seuil: float = SEUIL_CONFIANCE,
             dossier_runs: Path | None = RACINE / "runs", afficher: bool = True,
             ids: list[str] | None = None) -> dict:
    """ids : sous-ensemble de phrases à évaluer (None = toutes). Le jeu COMPLET est validé."""
    gold = lire_json(chemin_gold)
    erreurs = valider_gold(gold)
    if erreurs:
        raise ValueError("Jeu annoté invalide :\n" + "\n".join(erreurs))
    if ids:
        inconnus = set(ids) - {g["id"] for g in gold["phrases"]}
        if inconnus:
            raise ValueError(f"Identifiants inconnus : {sorted(inconnus)}")
        gold = {**gold, "phrases": [g for g in gold["phrases"] if g["id"] in set(ids)]}
    resultat = evaluer(Traducteur(fournisseur, seuil), gold)
    run_id = nouveau_run_id(f"traduction_{fournisseur.nom}", "gold")
    trace = {
        "type": "evaluation_traduction",
        "run_id": run_id,
        "date": datetime.now().isoformat(timespec="microseconds"),
        **info_git(), "versions": versions(),
        "fournisseur": fournisseur.nom, "est_llm": fournisseur.est_llm,
        "parametres": {**fournisseur.parametres(), "seuil_confiance": seuil,
                       "version_prompt": getattr(fournisseur, "version_prompt", VERSION_PROMPT)
                                         if fournisseur.est_llm else None},
        "jeu": {"fichier": str(Path(chemin_gold).name), "sha256": empreinte_sha256(chemin_gold),
                "version": gold.get("version"), "sous_ensemble": sorted(ids) if ids else None},
        "temps_moyen_par_phrase_s": round(sum(d["duree_s"] for d in resultat["details"])
                                          / max(1, len(resultat["details"])), 3),
        **resultat,
    }
    if dossier_runs is not None:
        ecrire_json(Path(dossier_runs) / f"{run_id}.json", trace, ecraser=False)
        trace["chemin"] = str(Path(dossier_runs) / f"{run_id}.json")
    if afficher:
        afficher_resume(trace)
    return trace


def afficher_resume(t: dict) -> None:
    nature = "LLM" if t["est_llm"] else "NON-LLM (baseline à règles : ne mesure pas A3)"
    print(f"\n=== Évaluation de la traduction : {t['fournisseur']} [{nature}] ===")
    print(f"Jeu : {t['nb_phrases']} phrases ({t['nb_traduisibles']} traduisibles, {t['nb_ambigues']} ambiguës), "
          f"sha256 {t['jeu']['sha256'][:12]}..., temps moyen {t['temps_moyen_par_phrase_s']} s/phrase")
    print(f"Paramètres : {t['parametres']}")
    for cle, val in t["metriques"].items():
        print(f"  {cle:<30} {'n/a' if val is None else f'{val:.1%}'}")
    print("Par catégorie :")
    for c, v in t["par_categorie"].items():
        print(f"  {c:<28} {v['corrects']}/{v['total']}")
    erreurs = [d for d in t["details"] if not d["correct_A3"]]
    print(f"Phrases incorrectes : {', '.join(d['id'] for d in erreurs) or 'aucune'}")
    if t.get("chemin"):
        print(f"Trace : {t['chemin']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Évaluation du traducteur de préférences (A3).")
    ap.add_argument("--fournisseur", choices=["regles", "ollama"], default="regles")
    ap.add_argument("--modele", default="qwen2.5:3b", help="modèle Ollama")
    ap.add_argument("--hote", default="http://localhost:11434", help="adresse du serveur Ollama")
    ap.add_argument("--seuil", type=float, default=SEUIL_CONFIANCE, help="confiance minimale")
    ap.add_argument("--ids", nargs="+", default=None, help="sous-ensemble de phrases (ex. G01 G07)")
    ap.add_argument("--dossier", default=str(RACINE / "runs"), help="dossier des résultats (jamais écrasés)")
    a = ap.parse_args(argv)
    if a.fournisseur == "ollama":
        f = FournisseurOllama(a.modele, a.hote)
        if not f.disponible():
            print(f"Ollama indisponible sur {a.hote}, ou modèle « {a.modele} » non installé. "
                  "Aucun résultat n'est produit.", file=sys.stderr)
            return 2
    else:
        f = FournisseurRegles()
    executer(f, seuil=a.seuil, dossier_runs=Path(a.dossier), ids=a.ids)
    return 0


if __name__ == "__main__":
    sys.exit(main())
