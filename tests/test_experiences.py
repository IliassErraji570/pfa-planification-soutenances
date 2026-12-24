"""Agrégation des résultats, expérience de perturbation multi-graines, rapport généré."""

import csv
from pathlib import Path

from planif import experience_nlp
from planif.experience_perturbation import executer_experience
from planif.nlp.evaluation_traduction import executer as evaluer_traduction
from planif.nlp.fournisseurs import FournisseurRegles
from planif.rapport_resultats import generer
from planif.synthese import agreger, fmt


def test_agreger_exclut_les_absents_sans_les_remplacer_par_zero():
    lignes = [{"g": "a", "x": 1.0, "ok": True}, {"g": "a", "x": 3.0, "ok": False},
              {"g": "a", "x": None, "ok": True}, {"g": "b", "x": 5, "ok": True}]
    s = {r["g"]: r for r in agreger(lignes, ["g"], ["x", "ok"])}
    assert s["a"]["n"] == 3
    assert s["a"]["x"]["moyenne"] == 2.0 and s["a"]["x"]["n_absents"] == 1
    assert s["a"]["ok"] == {"vrais": 2, "n": 3}
    assert s["b"]["x"]["ecart_type"] is None                   # une seule mesure
    assert fmt(s["a"]["x"]) == "2.00 ± 1.41 (2/3)" and fmt(s["a"]["ok"]) == "2/3"


def test_experience_perturbation_conserve_le_cas_irrealisable(tmp_path):
    """petite_seed42 : la perturbation rend l'instance irréalisable ; la ligne est gardée et marquée."""
    r = executer_experience(["petite"], [42, 123], racine=tmp_path, afficher=False)
    lignes = r["lignes"]
    assert len(lignes) == 4 and {l["methode"] for l in lignes} == {"cpsat", "contract_net"}
    s42 = [l for l in lignes if l["graine"] == 42]
    assert all(l["instance_perturbee_realisable"] is False and l["valide_apres"] is False for l in s42)
    assert all(l["score_Z_apres"] is None for l in s42)        # pas de score pour un planning non valide
    for l in lignes:
        assert l["affectations_sur_indisponibilite"] == 0
        assert l["valide_initial"] is True
    # Les deux méthodes d'une même graine partent de la même instance.
    for g in (42, 123):
        assert len({l["instance_sha256"] for l in lignes if l["graine"] == g}) == 1
    with open(r["chemins"][1], encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 4
    assert {(x["taille"], x["methode"]) for x in r["synthese"]} == {("petite", "cpsat"), ("petite", "contract_net")}
    # Pas de « déplacements » comptés pour un planning invalide dans le rapport.
    nlp = experience_nlp.executer_experience(["petite"], [42], ["generateur"], FournisseurRegles(),
                                             racine=tmp_path, afficher=False)
    trad = evaluer_traduction(FournisseurRegles(), dossier_runs=tmp_path / "runs", afficher=False)
    doc = generer(Path(nlp["chemins"][0]), Path(r["chemins"][0]), [Path(trad["chemin"])], tmp_path / "res.md")
    texte = doc.read_text(encoding="utf-8")
    for titre in ("## 1. Traduction", "## 2. CP-SAT contre Contract Net", "## 3. Robustesse", "## 4. Provenance"):
        assert titre in texte
    assert "NON-LLM" in texte and "même instance : **oui**" in texte
    assert "Perturbations rendant l'instance irréalisable (prouvé par CP-SAT) : 1." in texte
