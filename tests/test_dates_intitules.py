"""Dates réelles, intitulés « Soutenance — Jeudi 10/12/2026 » et contenu du calendrier (application v2)."""

import re
import sys
from datetime import date
from pathlib import Path

import pytest

from planif import operations as ops
from planif.dates import dates_session, details_soutenances, intitule, jour_semaine, prochain_lundi

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from ui.calendrier import calendrier_html  # noqa: E402

LUNDI = date(2026, 12, 14)


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def test_jour_calcule_depuis_la_date():
    assert jour_semaine(date(2026, 12, 10)) == "Jeudi"
    assert intitule(date(2026, 12, 10)) == "Soutenance — Jeudi 10/12/2026"
    assert intitule(date(2027, 1, 1)) == "Soutenance — Vendredi 01/01/2027"
    assert prochain_lundi(date(2026, 12, 10)) == LUNDI and prochain_lundi(LUNDI) == LUNDI


def test_session_commence_un_lundi_et_jours_coherents():
    inst, _ = ops.instance("grande", 42)                                    # 5 jours
    dates = dates_session(inst, LUNDI)
    assert dates == {"J1": "2026-12-14", "J2": "2026-12-15", "J3": "2026-12-16", "J4": "2026-12-17",
                     "J5": "2026-12-18"}
    for j in inst.jours:                                                     # jour calculé = jour des données
        assert jour_semaine(date.fromisoformat(dates[j["id"]])).lower() == j["libelle"]
    with pytest.raises(ValueError, match="lundi"):
        dates_session(inst, date(2026, 12, 10))                              # un jeudi : refusé


@pytest.fixture
def execution():
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    return ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, date_debut=LUNDI)


@pytest.mark.parametrize("methode", ["cpsat", "contract_net"])
def test_donnees_structurees_issues_des_donnees_reelles(execution, methode):
    assert execution["calendrier"]["date_debut"] == "2026-12-14"
    plan = ops.charger_planning(execution["plannings"][methode])
    inst = ops.charger_instance(plan["instance_sha"])
    sout = {s.id: s for s in inst.soutenances}
    cren = {c.id: c for c in inst.creneaux}
    salles = {r.id: r.nom for r in inst.salles}
    noms = {e.id: e.nom for e in inst.enseignants}
    aff = {a["soutenance"]: a for a in plan["planning"]["affectations"]}
    details = plan["soutenances"]
    assert details == details_soutenances(inst, plan["planning"], plan["calendrier"]["dates"])  # enregistré = recalculé
    assert len(details) == len(aff) == 30
    for d in details:
        s, a = sout[d["soutenance"]], aff[d["soutenance"]]
        c = cren[a["creneau"]]
        assert d["etudiants"] == [s.etudiant]
        assert [m["id"] for m in d["jury"]] == s.jury and len(d["jury"]) == 3          # tout le jury
        assert [m["nom"] for m in d["jury"]] == [noms[m] for m in s.jury]
        assert [m["id"] for m in d["jury"] if m["role"] == "encadrant"] == [s.encadrant]
        assert (d["salle_id"], d["salle"]) == (a["salle"], salles[a["salle"]])
        assert (d["creneau"], d["debut"], d["fin"]) == (c.id, c.debut, c.fin)
        jour = date.fromisoformat(d["date"])
        assert d["date"] == plan["calendrier"]["dates"][c.jour]
        assert d["jour_semaine"] == jour_semaine(jour) and d["jour_semaine"].lower() == c.jour_libelle
        assert d["intitule"] == f"Soutenance — {jour_semaine(jour)} {jour:%d/%m/%Y}"


@pytest.mark.parametrize("methode", ["cpsat", "contract_net"])
def test_calendrier_affiche_personnes_salle_heures_sans_projet(execution, methode):
    plan = ops.charger_planning(execution["plannings"][methode])
    inst = ops.charger_instance(plan["instance_sha"])
    html = calendrier_html(inst, plan["planning"], dates=plan["calendrier"]["dates"])
    assert "Projet" not in html and not any(s.titre in html for s in inst.soutenances)
    cartes = re.findall(r'<div class="carte[^"]*" data-soutenance="(S\d+)">(.*?)</div></div>', html)
    assert len(cartes) == 30
    par_id = {d["soutenance"]: d for d in plan["soutenances"]}
    for sid, contenu in cartes:
        d = par_id[sid]
        assert d["intitule"] in contenu and f"{d['debut']}–{d['fin']}" in contenu and d["salle"] in contenu
        assert d["etudiants"][0] in contenu
        assert all(m["nom"] in contenu for m in d["jury"]) and "(encadrant)" in contenu
    assert "<th>Lundi 14/12/2026</th>" in html and "<th>Mercredi 16/12/2026</th>" in html
    assert html.count('<td class="h">') == 12                                 # créneaux de 30 min


def test_replanification_met_a_jour_l_intitule_sans_toucher_au_parent(execution, stockage_isole):
    parent_id = execution["plannings"]["cpsat"]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    parent = ops.charger_planning(parent_id)
    inst = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    rep = ops.replanifier(parent_id, ens, jour, limite_deterministe=5, debut="14:00", fin="15:30")
    assert (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes() == octets
    assert rep["calendrier"] == execution["calendrier"]
    avant = {d["soutenance"]: d for d in parent["soutenances"]}
    for m in ("cpsat", "contract_net"):
        enfant = ops.charger_planning(rep["plannings"][m])
        assert enfant["verification"]["valide"], m
        apres = {d["soutenance"]: d for d in enfant["soutenances"]}
        assert set(apres) == set(avant)                                      # identités conservées
        for s in enfant["replanification"]["deplacees"]:
            d = apres[s]
            jour_d = date.fromisoformat(d["date"])
            assert d["intitule"] == intitule(jour_d) and d["creneau"] != avant[s]["creneau"]
            assert d["etudiants"] == avant[s]["etudiants"] and d["jury"] == avant[s]["jury"]


def test_anciens_enregistrements_sans_date_restent_lisibles():
    inst, gen = ops.instance("petite", 2026)
    prefs, resume = ops.preferences_autorisees("petite", 2026, inst, gen)
    e = ops.creer_execution("petite", 2026, prefs, resume, limite_deterministe=5)      # sans date
    plan = ops.charger_planning(e["plannings"]["cpsat"])
    assert plan["calendrier"] is None
    assert all(d["date"] is None and d["intitule"].endswith("(date non définie)") for d in plan["soutenances"])
    html = calendrier_html(inst, plan["planning"])
    assert "<th>Lundi</th>" in html and "Projet" not in html
