"""Dates de soutenance choisies librement (non consécutives, au plus 5 noms de jours distincts)."""

from datetime import date

import pytest

from planif import operations as ops
from planif.dates import dates_session, valider_dates_choisies

LUN, MAR, MER, JEU, VEN = (date(2027, 1, d) for d in (11, 12, 13, 14, 15))


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))


def test_validation_des_dates():
    assert valider_dates_choisies([VEN, LUN, MER]) == (LUN, MER, VEN)              # triées
    with pytest.raises(ValueError, match="week-end"):
        valider_dates_choisies([LUN, date(2027, 1, 16)])
    with pytest.raises(ValueError, match="deux fois"):
        valider_dates_choisies([LUN, LUN])
    with pytest.raises(ValueError, match="lundi"):
        valider_dates_choisies([LUN, date(2027, 1, 18)])                           # deux lundis
    with pytest.raises(ValueError, match="au moins"):
        valider_dates_choisies([])


def test_dates_non_consecutives_meme_tirage_que_la_taille():
    inst, gen = ops.instance("moyenne", 42, (LUN, MER, VEN))
    ref, gen_ref = ops.instance("moyenne", 42)
    assert [j["libelle"] for j in inst.jours] == ["lundi", "mercredi", "vendredi"]
    assert dates_session(inst, (LUN, MER, VEN)) == {"J1": "2027-01-11", "J2": "2027-01-13", "J3": "2027-01-15"}
    assert [s.jury for s in inst.soutenances] == [s.jury for s in ref.soutenances]
    assert [e.indisponibilites for e in inst.enseignants] == [e.indisponibilites for e in ref.enseignants]
    assert [p.cible for p in gen] == [p.cible for p in gen_ref]


def test_plus_de_dates_que_de_jours_generes():
    inst, _ = ops.instance("petite", 42, (MAR, JEU, VEN))                         # 2 jours générés + 1
    assert [j["libelle"] for j in inst.jours] == ["mardi", "jeudi", "vendredi"]
    assert len(inst.creneaux) == 36
    assert dates_session(inst, (MAR, JEU, VEN))["J3"] == "2027-01-15"


def test_moins_de_dates_retire_les_jours_et_leurs_contraintes():
    inst, gen = ops.instance("grande", 42, (LUN, MER, VEN))                       # 5 jours générés → 3
    assert [j["id"] for j in inst.jours] == ["J1", "J2", "J3"]
    gardes = {c.id for c in inst.creneaux}
    assert all(t in gardes for e in inst.enseignants for t in e.indisponibilites)
    assert all(set(p.cible.jours) <= {"J1", "J2", "J3"} and set(p.cible.creneaux) <= gardes for p in gen)


def test_generation_utilise_exactement_les_dates_choisies():
    ds = (LUN, MER, VEN)
    inst, gen = ops.instance("moyenne", 42, ds)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, date_debut=ds)
    assert e["calendrier"]["dates_choisies"] == ["2027-01-11", "2027-01-13", "2027-01-15"]
    assert ops.date_debut_de(e) == ds
    plan = ops.charger_planning(e["plannings"][ops.planning_propose(e)])
    assert {d["date"] for d in plan["soutenances"]} <= {"2027-01-11", "2027-01-13", "2027-01-15"}
    assert plan["verification"]["valide"]
    assert ops.verifier_reference(plan["id"])["contraintes_actuelles"]
    sig_a = ops.signature_generation("moyenne", 42, prefs, 5, [], ds)
    assert sig_a != ops.signature_generation("moyenne", 42, prefs, 5, [], LUN)      # session différente


def test_jour_ajoute_par_l_assistant_prend_la_date_suivante_de_son_nom():
    inst, _ = ops.instance("moyenne", 42, (LUN, MER, VEN))
    plus = ops.ajouter_jour(inst)                                                 # premier nom libre après vendredi
    assert plus.jours[-1]["libelle"] == "mardi"
    assert dates_session(plus, (LUN, MER, VEN))["J4"] == "2027-01-19"


def test_capacite_par_date_et_alertes():
    inst, _ = ops.instance("grande", 42, (LUN,))
    cap = ops.capacite_session(inst, {"J1": "2027-01-11"}, [])
    assert cap["places"] == 60 and cap["soutenances"] == 60
    assert not cap["suffisant"] and any("disponible" in p for p in cap["problemes"])   # jurys > créneaux
    inst, _ = ops.instance("moyenne", 42, (LUN, MER, VEN))
    absence = ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", "J2", periode="journee",
                                                   date_jour="2027-01-13")
    cap = ops.capacite_session(inst, dates_session(inst, (LUN, MER, VEN)), [absence])
    j2 = cap["par_jour"][1]
    assert j2["places"] == 36 and "Enseignant 01" in j2["journee_complete"] and cap["suffisant"]


def test_anciennes_sessions_inchangees():
    inst, _ = ops.instance("moyenne", 42, LUN)                                    # date de début (ancien mode)
    assert dates_session(inst, LUN) == {"J1": "2027-01-11", "J2": "2027-01-12", "J3": "2027-01-13"}
    assert ops.date_debut_de({"calendrier": {"date_debut": "2027-01-11"}}) == LUN
    assert ops.date_debut_de({}) is None
