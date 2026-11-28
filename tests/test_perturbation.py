"""Perturbation et replanification (F8, A4) pour les deux approches."""

from dataclasses import asdict

import pytest

from planif.evaluation import empreinte_sha256, lire_trace
from planif.generateur import generer
from planif.perturbation import (appliquer_perturbation, choisir_perturbation, mesurer_deplacements,
                                 soutenances_impactees)
from planif.scenario_perturbation import executer_scenario
from planif.sma.coordinateur import negocier, replanifier
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier
from tests.conftest import construire_instance, en_json


def sur_indisponibilite(planning, inst, pert):
    jury = {s.id: s.jury for s in inst.soutenances}
    return [a for a in planning["affectations"]
            if a["creneau"] in pert["creneaux"] and pert["enseignant"] in jury[a["soutenance"]]]


# ---------- Mini-instances écrites à la main (1 salle) ----------
def mini(avec_creneau_libre: bool):
    """S1 (A,B) le J1 ; A devient indisponible le J1.
    Sans créneau libre, S1 ne peut aller au J2 que si S2 ou S3 lui laisse la place."""
    soutenances = [("S1", "A", ["A", "B"]), ("S2", "C", ["C", "D"])]
    initial = [{"soutenance": "S1", "creneau": "J1-C1", "salle": "R1"},
               {"soutenance": "S2", "creneau": "J2-C1", "salle": "R1"}]
    if not avec_creneau_libre:
        soutenances.append(("S3", "C", ["C", "E"]))
        initial.append({"soutenance": "S3", "creneau": "J2-C2", "salle": "R1"})
    inst = construire_instance(soutenances, {e: [] for e in "ABCDE"},
                               [("J1-C1", "J1", "matin"), ("J2-C1", "J2", "matin"), ("J2-C2", "J2", "matin")])
    planning = {"statut": "complet", "affectations": initial}
    pert = {"enseignant": "A", "jour": "J1", "creneaux": ["J1-C1"], "graine": 0}
    return inst, planning, pert


def test_planning_initial_devient_invalide_apres_perturbation():
    inst, planning, pert = mini(avec_creneau_libre=True)
    assert verifier(*en_json(inst, []), planning)["valide"]
    inst_p = appliquer_perturbation(inst, pert)
    r = verifier(*en_json(inst_p, []), planning)
    assert not r["valide"] and r["violations_par_code"].get("CD6")


def test_appliquer_ne_modifie_pas_l_instance_d_origine():
    inst, _, pert = mini(avec_creneau_libre=True)
    avant = asdict(inst)
    inst_p = appliquer_perturbation(inst, pert)
    assert asdict(inst) == avant
    assert "J1-C1" in next(e for e in inst_p.enseignants if e.id == "A").indisponibilites
    assert inst_p.meta["perturbation"]["enseignant"] == "A"


@pytest.mark.parametrize("approche", ["cpsat", "contract_net"])
def test_reparation_minimale_quand_un_creneau_est_libre(approche):
    inst, planning, pert = mini(avec_creneau_libre=True)
    inst_p = appliquer_perturbation(inst, pert)
    if approche == "cpsat":
        nouveau = resoudre(inst_p, [], planning_reference=planning)
    else:
        nouveau = replanifier(inst_p, [], planning, pert)
        assert nouveau["mesures"]["mode_replanification"] == "reparation_locale"
        assert nouveau["mesures"]["messages"] > 0
    assert verifier(*en_json(inst_p, []), nouveau)["valide"]
    d = mesurer_deplacements(planning, nouveau, ["S1"])
    assert d["deplacees"] == ["S1"] and d["nb_deplacees_hors_impactees"] == 0
    assert not sur_indisponibilite(nouveau, inst_p, pert)


@pytest.mark.parametrize("approche", ["cpsat", "contract_net"])
def test_deplacement_d_une_autre_soutenance_si_necessaire(approche):
    """Aucun créneau libre : il faut déplacer exactement une soutenance non touchée."""
    inst, planning, pert = mini(avec_creneau_libre=False)
    inst_p = appliquer_perturbation(inst, pert)
    if approche == "cpsat":
        nouveau = resoudre(inst_p, [], planning_reference=planning)
        assert nouveau["mesures"]["stabilite"]["mode"] == "replanification_complete_avec_penalite_de_stabilite"
    else:
        nouveau = replanifier(inst_p, [], planning, pert)
        assert nouveau["mesures"]["mode_replanification"].startswith("replanification_complete_stabilisee")
        assert nouveau["mesures"]["echecs_reparation_locale"] == ["S1"]
    assert verifier(*en_json(inst_p, []), nouveau)["valide"]
    d = mesurer_deplacements(planning, nouveau, ["S1"])
    assert d["nb_deplacees"] == 2 and "S1" in d["deplacees"]
    assert not sur_indisponibilite(nouveau, inst_p, pert)


def test_choix_de_perturbation_reproductible_et_pertinent():
    inst, prefs = generer("petite", 1)
    plannings = {"cpsat": resoudre(inst, prefs, graine=1), "contract_net": negocier(inst, prefs)}
    p1 = choisir_perturbation(inst, plannings, 7)
    assert p1 == choisir_perturbation(inst, plannings, 7)
    # L'enseignant siège bien ce jour-là dans les deux plannings initiaux.
    for pl in plannings.values():
        assert soutenances_impactees(inst, pl, p1)


def test_cpsat_sans_reference_inchange():
    inst, prefs = generer("petite", 42)
    assert resoudre(inst, prefs, graine=42)["mesures"]["stabilite"] is None


# ---------- Scénario complet ----------
@pytest.fixture(scope="module")
def scenario_moyenne(tmp_path_factory):
    racine = tmp_path_factory.mktemp("scenario")
    return racine, executer_scenario("moyenne", 42, racine=racine, afficher=False)


def test_scenario_deux_approches_valides(scenario_moyenne):
    racine, s = scenario_moyenne
    pert = s["perturbation"]
    trace_apres = lire_trace(s["apres"]["cpsat"]["trace"])
    assert trace_apres["instance"].endswith(f"_pert_{pert['enseignant']}_{pert['jour']}")
    for approche in ("cpsat", "contract_net"):
        r = s["apres"][approche]
        rp = r["planning"]["mesures"]["replanification"]
        assert r["verification"]["valide"], r["verification"]["violations_dures"]
        assert rp["affectations_sur_indisponibilite"] == 0
        assert set(rp["impactees"]) <= set(rp["deplacees"])      # les touchées ont toutes bougé


def test_scenario_traces_initiales_et_apres(scenario_moyenne):
    racine, s = scenario_moyenne
    for approche in ("cpsat", "contract_net"):
        t0 = lire_trace(s["initial"]["approches"][approche]["trace"])
        t1 = lire_trace(s["apres"][approche]["trace"])
        assert t0["phase"] == "initial" and t1["phase"] == "apres_perturbation"
        assert t1["trace_initiale"] == t0["run_id"]
        assert t1["empreintes"]["instance_source_sha256"] == t0["empreintes"]["instance_sha256"]
        assert t1["empreintes"]["instance_sha256"] == empreinte_sha256(racine / t1["empreintes"]["instance_fichier"])
        assert t1["empreintes"]["preferences_sha256"] == t0["empreintes"]["preferences_sha256"]
        assert t1["parametres"]["perturbation"]["enseignant"] == s["perturbation"]["enseignant"]
        assert "replanification" in t1["resultats"]


def test_scenario_reproductible(scenario_moyenne, tmp_path):
    _, s1 = scenario_moyenne
    s2 = executer_scenario("moyenne", 42, racine=tmp_path, afficher=False)
    assert s1["perturbation"] == s2["perturbation"]
    for approche in ("cpsat", "contract_net"):
        assert s1["apres"][approche]["planning"]["affectations"] == s2["apres"][approche]["planning"]["affectations"]


def test_scenario_irrealisable_signale_honnetement(tmp_path):
    """petite_seed42 : E07 perd le J2 et doit tout faire le J1 ; CP-SAT prouve l'impossibilité."""
    s = executer_scenario("petite", 42, racine=tmp_path, afficher=False)
    c = s["apres"]["cpsat"]
    assert c["planning"]["mesures"]["statut_solveur"] == "INFEASIBLE"
    for approche in ("cpsat", "contract_net"):
        r = s["apres"][approche]
        assert not r["verification"]["valide"] and r["planning"]["statut"] == "incomplet"
        assert r["planning"]["mesures"]["replanification"]["affectations_sur_indisponibilite"] == 0
