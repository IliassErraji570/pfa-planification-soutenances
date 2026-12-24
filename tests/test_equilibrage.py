"""Équilibrage entre les jours : terme facultatif, même logique pour CP-SAT et Contract Net (application v2).
β = 0 (défaut) : comportement historique inchangé. Le score Z du vérificateur n'est pas modifié."""

import pytest

from planif import demo, operations as ops
from planif.generateur import generer
from planif.sma.coordinateur import Coordinateur, negocier
from planif.solveur_cpsat import resoudre
from planif.temps import V2_30MIN


def ecart(inst, planning):
    return ops.repartition_par_jour(inst, planning)["ecart_total"]


def test_beta_nul_identique_au_comportement_historique():
    for taille in ("petite", "moyenne"):
        inst, prefs = generer(taille, 42, V2_30MIN)
        a = resoudre(inst, prefs, limite_deterministe=5, graine=42)
        b = resoudre(inst, prefs, limite_deterministe=5, graine=42, poids_equilibrage=0)
        assert a["affectations"] == b["affectations"] and "poids_equilibrage" not in b["mesures"]
        c, d = negocier(inst, prefs), negocier(inst, prefs, poids_equilibrage=0)
        assert c["affectations"] == d["affectations"] and c["mesures"]["messages"] == d["mesures"]["messages"]


def test_cpsat_equilibre_et_reste_valide():
    inst, prefs = generer("moyenne", 42, V2_30MIN)
    sans = demo.planifier(inst, prefs, "cpsat", graine=42, limite_deterministe=30)
    avec = demo.planifier(inst, prefs, "cpsat", graine=42, limite_deterministe=30, poids_equilibrage=5)
    assert avec["verification"]["valide"] and avec["planning"]["mesures"]["poids_equilibrage"] == 5
    assert ecart(inst, avec["planning"]) < ecart(inst, sans["planning"])
    assert ops.repartition_par_jour(inst, avec["planning"])["par_jour"] == {"J1": 10, "J2": 10, "J3": 10}


def test_contract_net_variation_reelle_de_la_penalite():
    inst, prefs = generer("grande", 42, V2_30MIN)                            # cible 12 par jour
    c = Coordinateur(inst, prefs, poids_equilibrage=5)
    t_j1 = next(x.id for x in inst.creneaux if x.jour == "J1")
    c.charge_jour = {"J1": 3}
    assert c._cout_equilibrage(t_j1) == -5                                   # en dessous de la cible : rapproche
    c.charge_jour = {"J1": 12}
    assert c._cout_equilibrage(t_j1) == 5                                    # au-dessus : éloigne
    sans = negocier(inst, prefs)
    avec = negocier(inst, prefs, poids_equilibrage=5)
    assert ecart(inst, avec) < ecart(inst, sans)


def test_contraintes_dures_toujours_prioritaires():
    for m in ("cpsat", "contract_net"):
        for taille in ("petite", "moyenne", "grande"):
            inst, prefs = generer(taille, 123, V2_30MIN)
            r = demo.planifier(inst, prefs, m, graine=123, limite_deterministe=5, poids_equilibrage=5)
            assert r["verification"]["valide"], (m, taille)
            assert not r["verification"]["violations_par_code"]


def test_repartition_par_jour_et_texte_affiche():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    from ui.composants import texte_repartition
    inst, prefs = generer("moyenne", 42, V2_30MIN)
    planning = {"affectations": [{"soutenance": s.id, "creneau": "J1-C1", "salle": "R1"} for s in inst.soutenances[:12]]
                + [{"soutenance": s.id, "creneau": "J2-C1", "salle": "R1"} for s in inst.soutenances[12:30]]}
    r = ops.repartition_par_jour(inst, planning)
    assert r["par_jour"] == {"J1": 12, "J2": 18, "J3": 0} and (r["cible_basse"], r["cible_haute"]) == (10, 10)
    assert r["ecarts"] == {"J1": 2, "J2": 8, "J3": 10} and r["ecart_total"] == 20
    texte = texte_repartition(inst, planning)
    assert "cible 10" in texte and "Lundi 12 (+2)" in texte and "Mercredi 0 (−10)" in texte


# ---------- Câblage dans l'application v2 (même β pour les deux méthodes, partout) ----------

def test_valeur_validee_pour_l_application_v2_seulement():
    """β = 5 validé le 11/12/2026 pour l'application v2 ; les solveurs (donc les expériences v1) restent à 0."""
    import inspect
    from planif import pipeline
    assert ops.POIDS_EQUILIBRAGE == 5
    for f in (resoudre, negocier, demo.planifier, Coordinateur.__init__):
        assert inspect.signature(f).parameters["poids_equilibrage"].default == 0
    assert "poids_equilibrage" not in inspect.getsource(pipeline)


@pytest.mark.parametrize("beta", [0, 5])
def test_application_meme_beta_generation_replanification_assistant(beta, tmp_path, monkeypatch):
    """Indépendant de la valeur : le poids courant est transmis à l'identique partout (β = 0 compris)."""
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    monkeypatch.setattr(ops, "POIDS_EQUILIBRAGE", beta)
    from planif import variantes
    recu = lambda planning: planning["mesures"].get("poids_equilibrage", 0)          # noqa: E731
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)      # génération
    assert e["parametres"]["poids_equilibrage"] == beta
    p_cp, p_cn = (ops.charger_planning(e["plannings"][m]) for m in ("cpsat", "contract_net"))
    assert recu(p_cp["planning"]) == recu(p_cn["planning"]) == beta
    assert p_cp["verification"]["valide"] and p_cn["verification"]["valide"]
    choix = next(p for p in ops.perturbations_possibles(p_cp, inst) if p["touchees"] > 0)
    rep = ops.replanifier(p_cp["id"], choix["enseignant"], choix["jour"], limite_deterministe=5)   # replanification
    assert rep["parametres"]["poids_equilibrage"] == beta
    r_cp, r_cn = (ops.charger_planning(rep["plannings"][m])["planning"] for m in ("cpsat", "contract_net"))
    assert recu(r_cp) == recu(r_cn) == beta
    vus = []                                                                           # assistant
    reel = demo.planifier
    monkeypatch.setattr(demo, "planifier", lambda *a, **k: (vus.append((a[2], k["poids_equilibrage"])),
                                                            reel(*a, **k))[1])
    variantes.tester("moyenne", 42, [], limite_deterministe=5)
    assert sorted(vus) == [("contract_net", beta), ("cpsat", beta)]


def test_beta_fait_partie_de_la_signature(monkeypatch):
    inst, gen = generer("petite", 42, V2_30MIN)
    avec = ops.signature_generation("petite", 42, gen, 5, [])
    monkeypatch.setattr(ops, "POIDS_EQUILIBRAGE", 0)
    sans = ops.signature_generation("petite", 42, gen, 5, [])
    assert avec != sans                                   # β fait partie des paramètres d'une génération
