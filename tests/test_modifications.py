"""Modifications manuelles : vérification indépendante, refus expliqué, nouvelle version, annulation."""

from datetime import date

import pytest

from planif import modifications as mo
from planif import operations as ops
from planif import variantes

DATES = (date(2027, 1, 11), date(2027, 1, 13), date(2027, 1, 15))


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


@pytest.fixture
def plan():
    inst, gen = ops.instance("moyenne", 42, DATES)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, date_debut=DATES)
    p = ops.charger_planning(e["plannings"][ops.planning_propose(e)])
    ops.definir_reference(p["id"])
    return p


def _libre(plan, sid):
    """Un couple (créneau, salle) où le déplacement de sid est valide."""
    inst = ops.charger_instance(plan["instance_sha"])
    for c in inst.creneaux:
        for r in inst.salles:
            res = mo.verifier_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c.id,
                                                         "salle": r.id}])
            if res["valide"]:
                return c.id, r.id
    raise AssertionError("aucun déplacement possible")


def test_deplacement_valide_cree_une_version_et_garde_le_parent(plan, stockage_isole):
    chemin = stockage_isole / "plannings" / f"{plan['id']}.json"
    octets = chemin.read_bytes()
    sid = plan["planning"]["affectations"][0]["soutenance"]
    c, r = _libre(plan, sid)
    mod = mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c,
                                                    "salle": r}], "Demande de l'étudiant")
    assert chemin.read_bytes() == octets                                       # parent jamais réécrit
    nouveau = ops.charger_planning(mod["plannings"][plan["methode"]])
    assert nouveau["parent"] == plan["id"] and nouveau["verification"]["valide"]
    assert next(a for a in nouveau["planning"]["affectations"] if a["soutenance"] == sid)["creneau"] == c
    assert mod["avant"][0]["creneau"] != c or mod["avant"][0]["salle_id"] != r
    assert ops.planning_reference() == nouveau["id"]                           # la version utilisée suit
    assert mo.changements_entre(plan["id"], nouveau["id"])[0]["soutenance"] == sid
    textes = [d["texte"] for d in variantes.journal_decisions()]
    assert any(t.startswith("Soutenance modifiée") for t in textes)
    assert ops.verifier_reference(nouveau["id"])["contraintes_actuelles"]


def test_conflit_de_salle_refuse_avec_explication(plan, stockage_isole):
    a, b = plan["planning"]["affectations"][:2]
    autre = next(x for x in plan["planning"]["affectations"] if x["soutenance"] != a["soutenance"])
    res = mo.verifier_modification(plan["id"], [{"type": "deplacer", "soutenance": a["soutenance"],
                                                 "creneau": autre["creneau"], "salle": autre["salle"]}])
    assert not res["valide"] and any("salle" in r.lower() and "occupée" in r for r in res["raisons"])
    avant = sorted(p.name for p in (stockage_isole / "plannings").glob("*.json"))
    with pytest.raises(mo.ModificationRefusee):
        mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": a["soutenance"],
                                                  "creneau": autre["creneau"], "salle": autre["salle"]}], "test")
    assert sorted(p.name for p in (stockage_isole / "plannings").glob("*.json")) == avant   # rien écrit


def test_indisponibilite_refusee_en_clair(plan):
    inst = ops.charger_instance(plan["instance_sha"])
    for a in plan["planning"]["affectations"]:
        s = next(x for x in inst.soutenances if x.id == a["soutenance"])
        for m in s.jury:
            e = next(x for x in inst.enseignants if x.id == m)
            if e.indisponibilites:
                res = mo.verifier_modification(plan["id"], [{"type": "deplacer", "soutenance": s.id,
                                                             "creneau": e.indisponibilites[0]}])
                assert not res["valide"]
                assert any(f"{e.nom} est indisponible" in r for r in res["raisons"]), res["raisons"]
                return
    pytest.skip("aucune indisponibilité dans ces données")


def test_encadrant_non_remplacable_et_jury_valide(plan):
    inst = ops.charger_instance(plan["instance_sha"])
    s = inst.soutenances[0]
    res = mo.verifier_modification(plan["id"], [{"type": "remplacer_jury", "soutenance": s.id,
                                                 "ancien": s.encadrant, "nouveau": "E12"}])
    assert not res["valide"] and "encadrant" in res["raisons"][0]
    membre = next(m for m in s.jury if m != s.encadrant)
    res = mo.verifier_modification(plan["id"], [{"type": "remplacer_jury", "soutenance": s.id,
                                                 "ancien": membre, "nouveau": s.jury[0] if s.jury[0] != membre
                                                 else s.jury[1]}])
    assert not res["valide"] and "déjà" in res["raisons"][0]


def test_remplacement_de_jury_trace_et_reconnu_par_les_contraintes_actuelles(plan):
    inst = ops.charger_instance(plan["instance_sha"])
    for a in plan["planning"]["affectations"]:
        s = next(x for x in inst.soutenances if x.id == a["soutenance"])
        membre = next(m for m in s.jury if m != s.encadrant)
        for e in inst.enseignants:
            if e.id in s.jury:
                continue
            ch = [{"type": "remplacer_jury", "soutenance": s.id, "ancien": membre, "nouveau": e.id}]
            if mo.verifier_modification(plan["id"], ch)["valide"]:
                mod = mo.enregistrer_modification(plan["id"], ch, "Remplacement accepté")
                nouveau = ops.charger_planning(mod["plannings"][plan["methode"]])
                assert e.id in ops.charger_instance(nouveau["instance_sha"]).soutenances[
                    [x.id for x in inst.soutenances].index(s.id)].jury
                assert ops.verifier_reference(nouveau["id"])["contraintes_actuelles"]   # jury modifié reconnu
                assert membre in [s2.jury for s2 in inst.soutenances if s2.id == s.id][0]  # parent intact
                return
    pytest.skip("aucun remplacement possible")


def test_echange_de_deux_soutenances(plan):
    aff = plan["planning"]["affectations"]
    for b in aff[1:]:
        ch = [{"type": "echanger", "soutenance": aff[0]["soutenance"], "avec": b["soutenance"]}]
        res = mo.verifier_modification(plan["id"], ch)
        if res["valide"]:
            assert {d["soutenance"] for d in res["avant"]} == {aff[0]["soutenance"], b["soutenance"]}
            apres = {d["soutenance"]: d for d in res["apres"]}
            assert apres[aff[0]["soutenance"]]["creneau"] == b["creneau"]
            assert apres[b["soutenance"]]["creneau"] == aff[0]["creneau"]
            return
    pytest.skip("aucun échange valide")


def test_motif_obligatoire_et_aucun_changement_refuse(plan):
    sid = plan["planning"]["affectations"][0]["soutenance"]
    with pytest.raises(mo.ModificationRefusee, match="motif"):
        mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid}], "  ")
    res = mo.verifier_modification(plan["id"], [{"type": "deplacer", "soutenance": sid}])
    assert not res["valide"] and "ne change rien" in res["raisons"][0]


def test_annulation_retablit_et_trace(plan):
    sid = plan["planning"]["affectations"][0]["soutenance"]
    c, r = _libre(plan, sid)
    mod = mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c,
                                                    "salle": r}], "Essai")
    with pytest.raises(mo.ModificationRefusee, match="motif"):
        mo.annuler_modification(mod["id"], "")
    ann = mo.annuler_modification(mod["id"], "Erreur de saisie")
    retabli = ops.charger_planning(ann["plannings"][plan["methode"]])
    assert retabli["planning"]["affectations"] == plan["planning"]["affectations"]
    assert retabli["parent"] == mod["plannings"][plan["methode"]] and mo.est_annulee(mod["id"])
    assert ops.planning_reference() == retabli["id"]
    with pytest.raises(mo.ModificationRefusee, match="déjà été annulée"):
        mo.annuler_modification(mod["id"], "encore")
    assert any(d["texte"].startswith("Modification annulée") for d in variantes.journal_decisions())


def test_annulation_bloquee_si_une_version_suit(plan):
    sid = plan["planning"]["affectations"][0]["soutenance"]
    c, r = _libre(plan, sid)
    mod = mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c,
                                                    "salle": r}], "Essai")
    v2 = ops.charger_planning(mod["plannings"][plan["methode"]])
    sid2 = v2["planning"]["affectations"][1]["soutenance"]
    c2, r2 = _libre(v2, sid2)
    mo.enregistrer_modification(v2["id"], [{"type": "deplacer", "soutenance": sid2, "creneau": c2, "salle": r2}],
                                "Deuxième")
    with pytest.raises(mo.ModificationRefusee, match="D'autres versions"):
        mo.annuler_modification(mod["id"], "trop tard")


def test_replanification_apres_modification(plan):
    sid = plan["planning"]["affectations"][0]["soutenance"]
    c, r = _libre(plan, sid)
    mod = mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c,
                                                    "salle": r}], "Essai")
    v2 = ops.charger_planning(mod["plannings"][plan["methode"]])
    inst = ops.charger_instance(v2["instance_sha"])
    choix = next(p for p in ops.perturbations_possibles(v2, inst) if p["touchees"] > 0)
    rep = ops.replanifier(v2["id"], choix["enseignant"], choix["jour"], limite_deterministe=5)
    assert rep["planning_parent"] == v2["id"]
