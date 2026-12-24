"""Calendrier modifiable, données de session saisies, préférences manuelles.

Le glisser-déposer est vérifié dans un vrai navigateur (Edge) ; ici : la grille produite, la cohérence des créneaux
signalés comme interdits avec le vérificateur, et les modifications par la fenêtre (même chemin de vérification et
d'enregistrement que le dépôt)."""

import re
import sys
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from planif import modifications as mo  # noqa: E402
from planif import operations as ops  # noqa: E402

RACINE = Path(__file__).resolve().parents[1]
APP = RACINE / "app" / "app.py"
sys.path.insert(0, str(RACINE / "app"))
DATES = (date(2027, 1, 11), date(2027, 1, 12), date(2027, 1, 13))


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


@pytest.fixture
def execution():
    inst, gen = ops.instance("moyenne", 42, DATES)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    return ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, date_debut=DATES)


def ouvrir_calendrier(exe) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=300)
    at.session_state["pf_execution"] = exe["id"]
    at.session_state["pf_aller"] = 5
    at.session_state["pf_cfg"] = {"taille": "moyenne", "graine": 42, "limite": 5.0}
    at.run()
    at.switch_page("vues/planification.py").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


# ----------------------------------------------------------------- grille
def test_grille_salles_en_colonnes_horaires_en_lignes(execution):
    from ui.calendrier_edit import calendrier_html
    plan = ops.charger_planning(execution["plannings"]["cpsat"])
    inst = ops.charger_instance(plan["instance_sha"])
    html = calendrier_html(inst, plan["planning"], plan["calendrier"]["dates"], vue="jour", jour="J1")
    assert html.count("<th>") == len(inst.salles)                              # une colonne par salle
    assert len(re.findall(r'<td class="h">', html)) == 12                      # 12 créneaux de 30 min
    assert html.count('data-salle="R') == 12 * len(inst.salles)               # chaque case est une cible de dépôt
    du_jour = [a for a in plan["planning"]["affectations"] if a["creneau"].startswith("J1-")]
    assert html.count('class="carte') == len(du_jour)
    periode = calendrier_html(inst, plan["planning"], plan["calendrier"]["dates"], vue="periode")
    assert periode.count('class="carte') == len(plan["planning"]["affectations"])
    assert "Lun. 11/01" in periode and "Mer. 13/01" in periode


def test_creneaux_interdits_coherents_avec_le_verificateur(execution):
    """Une case NON signalée interdite et libre accepte le déplacement ; une case interdite le refuse."""
    from planif.modele import preferences_depuis_dict
    from ui.calendrier_edit import creneaux_bloques
    plan = ops.charger_planning(execution["plannings"]["cpsat"])
    inst = ops.charger_instance(plan["instance_sha"])
    prefs = preferences_depuis_dict({"preferences": execution["preferences"]}, inst)
    bloques = creneaux_bloques(inst, plan["planning"], prefs)
    occupees = {(a["creneau"], a["salle"]) for a in plan["planning"]["affectations"]}
    verifies = 0
    for a in plan["planning"]["affectations"][:6]:
        for c in inst.creneaux[:24]:
            for r in inst.salles[:1]:
                if (c.id, r.id) in occupees or c.id == a["creneau"]:
                    continue
                res = mo.verifier_modification(plan["id"], [{"type": "deplacer", "soutenance": a["soutenance"],
                                                             "creneau": c.id, "salle": r.id}])
                assert res["valide"] == (c.id not in bloques[a["soutenance"]]), (a["soutenance"], c.id, res["raisons"])
                verifies += 1
    assert verifies > 30


# ----------------------------------------------------------------- modifications depuis le calendrier
def _deplacement(plan, valide=True):
    inst = ops.charger_instance(plan["instance_sha"])
    a = sorted(plan["planning"]["affectations"], key=lambda x: x["soutenance"])[0]
    for c in inst.creneaux:
        for r in inst.salles:
            ch = [{"type": "deplacer", "soutenance": a["soutenance"], "creneau": c.id, "salle": r.id}]
            if (c.id, r.id) != (a["creneau"], a["salle"]) and mo.verifier_modification(plan["id"], ch)["valide"] == valide:
                return a["soutenance"], c, r.id
    raise AssertionError


def test_deplacement_par_la_fenetre_verifie_enregistre_puis_annule(execution, stockage_isole):
    plan = ops.charger_planning(execution["plannings"][ops.planning_propose(execution)])
    sid, c, salle = _deplacement(plan)
    at = ouvrir_calendrier(execution)
    at.selectbox(key="cal_choix").set_value(sid).run()
    next(b for b in at.button if b.label == "Ouvrir").click().run()
    at.selectbox(key=f"cal_j_{sid}").set_value(c.jour)
    at.selectbox(key=f"cal_h_{sid}").set_value(c.index)
    at.selectbox(key=f"cal_s_{sid}").set_value(salle)
    next(b for b in at.button if b.label == "Vérifier et déplacer").click().run()
    assert not at.exception, [e.value for e in at.exception]
    nouveau = ops.charger_planning(at.session_state["cal_plan"])
    assert nouveau["parent"] == plan["id"] and nouveau["verification"]["valide"]
    assert next(a for a in nouveau["planning"]["affectations"] if a["soutenance"] == sid)["creneau"] == c.id
    assert (stockage_isole / "plannings" / f"{plan['id']}.json").exists()               # l'ancien est gardé
    assert any("Modification enregistrée" in s.value for s in at.success)
    next(b for b in at.button if b.label == "Annuler cette modification").click().run()
    retabli = ops.charger_planning(at.session_state["cal_plan"])
    assert retabli["planning"]["affectations"] == plan["planning"]["affectations"]


def test_deplacement_impossible_refuse_sans_enregistrement(execution, stockage_isole):
    plan = ops.charger_planning(execution["plannings"][ops.planning_propose(execution)])
    sid, c, salle = _deplacement(plan, valide=False)
    avant = sorted(p.name for p in (stockage_isole / "plannings").glob("*.json"))
    at = ouvrir_calendrier(execution)
    at.selectbox(key="cal_choix").set_value(sid).run()
    next(b for b in at.button if b.label == "Ouvrir").click().run()
    at.selectbox(key=f"cal_j_{sid}").set_value(c.jour)
    at.selectbox(key=f"cal_h_{sid}").set_value(c.index)
    at.selectbox(key=f"cal_s_{sid}").set_value(salle)
    next(b for b in at.button if b.label == "Vérifier et déplacer").click().run()
    assert any("Impossible" in e.value for e in at.error)
    assert sorted(p.name for p in (stockage_isole / "plannings").glob("*.json")) == avant


def test_bascule_cpsat_contract_net_et_retenir(execution):
    at = ouvrir_calendrier(execution)
    at.segmented_control(key="cal_methode").set_value("contract_net").run()
    assert ops.charger_planning(at.session_state["cal_plan"])["methode"] == "contract_net"
    at.segmented_control(key="cal_methode").set_value("cpsat").run()
    assert ops.charger_planning(at.session_state["cal_plan"])["methode"] == "cpsat"
    next(b for b in at.button if b.label == "Retenir ce planning").click().run()
    assert ops.planning_reference() == at.session_state["cal_plan"]


def test_modification_conservee_apres_rechargement(execution):
    plan = ops.charger_planning(execution["plannings"][ops.planning_propose(execution)])
    ops.definir_reference(plan["id"])
    sid, c, salle = _deplacement(plan)
    mod = mo.enregistrer_modification(plan["id"], [{"type": "deplacer", "soutenance": sid, "creneau": c.id,
                                                    "salle": salle}], "Modification depuis le calendrier")
    at = AppTest.from_file(str(APP), default_timeout=300).run()                  # nouvelle session = rechargement
    next(b for b in at.button if b.label == "Ouvrir le calendrier").click().run()
    at.switch_page("vues/planification.py").run()
    assert at.session_state["cal_plan"] == mod["plannings"][plan["methode"]]
    assert any("version modifiée" in m.value for m in at.markdown)


# ----------------------------------------------------------------- données de la session
def test_donnees_saisies_utilisees_par_les_deux_methodes():
    inst, gen = ops.instance("petite", 42)
    d = ops.donnees_de(inst)
    d["salles"].append({"id": "R9", "nom": "Amphi B"})
    d["enseignants"].append({"id": "E99", "nom": "Mme Nouvelle"})
    s0 = d["soutenances"][0]
    s0["etudiant"], s0["titre"] = "Alice Martin", "Planification par contraintes"
    s0["jury"] = [s0["encadrant"], "E99", next(m for m in s0["jury"] if m != s0["encadrant"])]
    ops.enregistrer_donnees("petite", 42, d)
    base, gen = ops.instance_effective("petite", 42)
    assert "Amphi B" in [r.nom for r in base.salles] and "Mme Nouvelle" in [e.nom for e in base.enseignants]
    prefs, resume = ops.preferences_autorisees("petite", 42, base, gen)
    e = ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)
    for m in ("cpsat", "contract_net"):
        p = ops.charger_planning(e["plannings"][m])
        assert p["verification"]["valide"], m
        assert any(x["etudiants"] == ["Alice Martin"] for x in p["soutenances"])
    assert e["ajustements"]["donnees"] == d
    ops.reinitialiser_donnees("petite", 42)
    assert "Amphi B" not in [r.nom for r in ops.instance_effective("petite", 42)[0].salles]


@pytest.mark.parametrize("probleme, message", [
    (lambda d: d["soutenances"][0].update(jury=d["soutenances"][0]["jury"][:2]), "3 enseignants"),
    (lambda d: d["soutenances"][0].update(jury=[x for x in d["soutenances"][0]["jury"]
                                                if x != d["soutenances"][0]["encadrant"]] + ["E08"]), "encadrant"),
    (lambda d: d["salles"].clear(), "salle"),
    (lambda d: d["enseignants"].append({"id": "E50", "nom": d["enseignants"][0]["nom"]}), "double"),
])
def test_donnees_incorrectes_refusees(probleme, message):
    inst, _ = ops.instance("petite", 42)
    d = ops.donnees_de(inst)
    probleme(d)
    with pytest.raises(ops.ValidationRefusee, match=message):
        ops.enregistrer_donnees("petite", 42, d)
    assert not ops.ajustements("petite", 42).get("donnees")


# ----------------------------------------------------------------- préférences : saisie manuelle et analyse
def test_preference_manuelle_indisponibilite_stricte():
    inst, gen = ops.instance("moyenne", 42)
    regle = {"type": "eviter", "dure": True, "jours": ["mardi"], "periodes": ["matin"], "creneaux": [], "force": "forte"}
    s = ops.ajouter_preference_manuelle("moyenne", 42, inst, "E05", regle, "Saisie manuelle")
    assert s["statut"] == "confirmee" and s["fournisseur"] == "saisie manuelle"
    prefs, _ = ops.preferences_autorisees("moyenne", 42, inst, gen)
    assert any(p.enseignant == "E05" and p.dure for p in prefs)
    with pytest.raises(ops.ValidationRefusee):
        ops.ajouter_preference_manuelle("moyenne", 42, inst, "E05", {**regle, "jours": ["samedi"]}, "x")


def test_interface_preference_analyser_puis_valider(monkeypatch):
    import ui.preferences_simples
    monkeypatch.setattr(ui.preferences_simples, "fournisseur_llm", lambda: (None, "hors ligne"))   # règles simples
    at = AppTest.from_file(str(APP), default_timeout=300)
    at.session_state["pf_aller"] = 3
    at.run()
    at.switch_page("vues/planification.py").run()
    at.text_input(key="ps_phrase").set_value("Je ne suis pas disponible le mardi matin.")
    next(b for b in at.button if b.label == "Analyser").click().run()
    assert any("Indisponibilité" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Valider").click().run()
    etat = ops.etat_preferences("moyenne", 42)
    assert etat["saisies"][-1]["statut"] == "confirmee"
    assert not any("traduction_brute" in m.value or "{" in m.value for m in at.markdown)   # pas de JSON
