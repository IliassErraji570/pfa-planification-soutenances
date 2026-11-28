"""Le vérificateur doit détecter chaque planning volontairement incorrect."""

import copy

import pytest

from planif.evaluation import ecart_relatif
from planif.generateur import generer
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier
from tests.conftest import construire_instance, en_json, pref


@pytest.fixture(scope="module")
def cas_valide():
    inst, prefs = generer("petite", 42)
    planning = resoudre(inst, prefs, graine=42)
    inst_j, pref_j = en_json(inst, prefs)
    assert verifier(inst_j, pref_j, planning)["valide"]
    return inst_j, pref_j, planning


def casser(cas, modification):
    inst_j, pref_j, planning = cas
    p = copy.deepcopy(planning)
    modification(p, inst_j)
    return verifier(inst_j, pref_j, p)


def test_cd1_soutenance_dupliquee(cas_valide):
    r = casser(cas_valide, lambda p, i: p["affectations"].append(dict(p["affectations"][0])))
    assert not r["valide"] and "CD1" in r["violations_par_code"]


def test_planning_incomplet_jamais_valide(cas_valide):
    def retirer(p, i):
        p["affectations"].pop()
        p["statut"] = "incomplet"
    r = casser(cas_valide, retirer)
    assert not r["valide"] and not r["complet"]
    assert r["nb_violations_dures"] == 0          # aucune violation, mais incomplet => non valide


def test_planning_declare_complet_mais_incomplet(cas_valide):
    r = casser(cas_valide, lambda p, i: p["affectations"].pop())
    assert "DECLARATION" in r["violations_par_code"]


def test_cd2_conflit_de_salle(cas_valide):
    def meme_salle(p, i):
        a, b = p["affectations"][0], p["affectations"][1]
        b["creneau"], b["salle"] = a["creneau"], a["salle"]
    r = casser(cas_valide, meme_salle)
    assert "CD2" in r["violations_par_code"]


def test_cd3_conflit_enseignant(cas_valide):
    def conflit(p, i):
        jury = {s["id"]: set(s["jury"]) for s in i["soutenances"]}
        afs = p["affectations"]
        a, b = next((x, y) for x in afs for y in afs if x is not y and jury[x["soutenance"]] & jury[y["soutenance"]])
        b["creneau"] = a["creneau"]
        b["salle"] = next(r["id"] for r in i["salles"] if r["id"] != a["salle"])
    r = casser(cas_valide, conflit)
    assert "CD3" in r["violations_par_code"]


def test_cd4_jury_modifie(cas_valide):
    r = casser(cas_valide, lambda p, i: p["affectations"][0].update(jury=p["affectations"][0]["jury"][:2]))
    assert "CD4" in r["violations_par_code"]


def test_cd5_encadrant_absent(cas_valide):
    def sans_encadrant(p, i):
        a = p["affectations"][0]
        enc = next(s["encadrant"] for s in i["soutenances"] if s["id"] == a["soutenance"])
        autre = next(e["id"] for e in i["enseignants"] if e["id"] not in a["jury"])
        a["jury"] = [autre if m == enc else m for m in a["jury"]]
    r = casser(cas_valide, sans_encadrant)
    assert "CD5" in r["violations_par_code"]


def test_reference_inconnue(cas_valide):
    r = casser(cas_valide, lambda p, i: p["affectations"][0].update(salle="R99"))
    assert "REF" in r["violations_par_code"] and not r["valide"]


def test_cd6_et_cd7_detectes(mini_deux_creneaux):
    mini_deux_creneaux.enseignants[0].indisponibilites = ["J1-C1"]
    prefs = [pref("P1", "B", "eviter", dure=True, periodes=["matin"], texte="Absent le matin")]
    planning = {"statut": "complet",
                "affectations": [{"soutenance": "S1", "creneau": "J1-C1", "salle": "R1"}]}
    r = verifier(*en_json(mini_deux_creneaux, prefs), planning)
    assert r["violations_par_code"] == {"CD6": 1, "CD7": 1}
    assert r["preferences_dures"] == {"total": 1, "respectees": 0}


def test_preferences_souples_et_score(mini_deux_creneaux):
    prefs = [pref("P1", "A", "eviter", periodes=["matin"], force="forte"),
             pref("P2", "B", "souhaiter", periodes=["matin"], force="faible")]
    planning = {"statut": "complet",
                "affectations": [{"soutenance": "S1", "creneau": "J1-C1", "salle": "R1"}]}
    r = verifier(*en_json(mini_deux_creneaux, prefs), planning)
    assert r["valide"]
    assert r["preferences_souples"]["satisfaites"] == 1 and r["preferences_souples"]["taux"] == 0.5
    assert r["score_Z"] == 10                     # P1 violée (forte = 10), regroupement à la borne


def test_borne_regroupement_tient_compte_des_indisponibilites():
    # A : 2 soutenances, mais un seul créneau libre par jour => borne = 2 jours (pas ceil(2/2) = 1).
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "A", ["A", "C"])],
                               {"A": ["J1-C2", "J2-C2"], "B": [], "C": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi"),
                                ("J2-C1", "J2", "matin"), ("J2-C2", "J2", "apres-midi")])
    planning = {"statut": "complet", "affectations": [
        {"soutenance": "S1", "creneau": "J1-C1", "salle": "R1"},
        {"soutenance": "S2", "creneau": "J2-C1", "salle": "R1"}]}
    r = verifier(*en_json(inst, []), planning)
    a = next(g for g in r["regroupement"]["detail"] if g["enseignant"] == "A")
    assert a["borne_inferieure"] == 2 and a["ecart_a_la_borne"] == 0


def test_ecart_relatif_reference_nulle():
    e = ecart_relatif(5, 0, "OPTIMAL")
    assert e["ecart_relatif"] is None and e["ecart_absolu"] == 5
    assert "optimalité non prouvée" in ecart_relatif(12, 10, "FEASIBLE")["nature"]
    assert ecart_relatif(12, 10, "OPTIMAL")["ecart_relatif"] == 0.2
