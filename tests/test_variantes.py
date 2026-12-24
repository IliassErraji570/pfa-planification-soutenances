"""Assistant de résolution des conflits : analyse, test sur copie temporaire, enregistrement validé."""

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from planif import operations as ops, variantes as va
from planif.generateur import generer
from planif.modele import instance_vers_dict
from planif.temps import V2_30MIN
from planif.verificateur import verifier


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def generation_en_conflit(debut="08:30", fin="11:30"):
    """Exemple réel : moyenne, graine 42, Enseignant 01 indisponible lundi (déclaration initiale)."""
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    a = ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", "J1", debut=debut, fin=fin)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=10, indisponibilites_initiales=[a])
    assert ops.planning_propose(e) is None
    return e, a


def instantane(dossier: Path) -> dict:
    return {p.relative_to(dossier).as_posix(): p.read_bytes() for p in dossier.rglob("*.json")}


def proposition(analyse, type_, **criteres):
    return next(p for p in analyse["propositions"] if p["type"] == type_
                and all(p["modification"].get(k) == v for k, v in criteres.items()))


def test_analyse_exemple_etudiant_001_sans_chiffre_invente():
    e, _ = generation_en_conflit()
    an = va.analyser("moyenne", 42, e)
    assert an["demandees"] == 30
    assert [b["etudiant"] for b in an["bloquees"]] == ["Étudiant 001"]
    assert an["resultats_initiaux"] == {"cpsat_statut": "INFEASIBLE", "cpsat_placees": None,
                                        "contract_net_placees": 29, "total": 30}       # seulement le connu
    jury = {j["nom"]: j["raisons"] for j in an["explication"]["bloquees"][0]["jury"]}
    assert jury["Enseignant 08"] == ["indisponible mercredi toute la journée"]
    assert jury["Enseignant 02"] == ["indisponible lundi après-midi"]
    assert "a demandé à ne pas siéger mardi après-midi (préférence stricte)" in jury["Enseignant 01"]
    titres = [p["titre"] for p in an["propositions"]]
    assert titres[0].startswith("Assouplir la préférence stricte de Enseignant 01 (mardi après-midi)")
    assert any("Enseignant 02 le lundi après-midi" in t for t in titres)
    assert any("Ajouter une journée de soutenances : le jeudi" in t for t in titres)
    assert all(p["modification"]["ancien"] != "E08" for p in an["propositions"]          # encadrant jamais retiré
               if p["type"] == "remplacer_membre_jury")


def test_conflit_de_preference_stricte_resolu_par_variante_temporaire(stockage_isole):
    e, _ = generation_en_conflit()
    an = va.analyser("moyenne", 42, e)
    p = proposition(an, "assouplir_preference", origine="gen:P001")
    avant = instantane(stockage_isole)
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
    assert instantane(stockage_isole) == avant                       # aucune écriture pendant le test
    assert t["valide"] and t["debloquees"] == ["Étudiant 001"]
    for m in ("cpsat", "contract_net"):                               # les deux méthodes, mêmes données
        r = t["resultats"][m]
        assert r["valide"] and r["placees"] == r["total"] == 30 and r["accord_verificateur"]
    assert t["resultats"]["cpsat"]["statut_solveur"] in ("OPTIMAL", "FEASIBLE")
    assert t["resultats"]["cpsat"]["deplacees_vs_initial"] is None   # pas de planning initial CP-SAT
    assert isinstance(t["resultats"]["contract_net"]["deplacees_vs_initial"], int)
    assert t["differences"] == ["Préférence de Enseignant 01 : stricte → souple (« Je suis absent le mardi "
                                "après-midi. »)."]
    # la préférence enregistrée reste stricte
    inst, gen = ops.instance("moyenne", 42)
    prefs, _ = ops.preferences_autorisees("moyenne", 42, inst, gen)
    assert next(x for x in prefs if x.enseignant == "E01" and x.type == "eviter" and x.cible.jours == ["J2"]).dure


def test_conflit_d_indisponibilite_resolu_par_variante_temporaire(stockage_isole):
    e, a = generation_en_conflit()
    an = va.analyser("moyenne", 42, e)
    initiale = proposition(an, "liberer_indisponibilite", origine="initiale", indisponibilite=a["id"])
    connue = proposition(an, "liberer_indisponibilite", origine="connue", enseignant="E02")
    assert initiale["modification"]["creneaux"] == a["creneaux"] and connue["modification"]["moment"] == \
        "lundi après-midi"
    avant = instantane(stockage_isole)
    for p in (initiale, connue):
        t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
        assert t["valide"] and all(r["valide"] for r in t["resultats"].values())
    assert instantane(stockage_isole) == avant
    assert ops.lister_indisponibilites_initiales("moyenne", 42) == [a]     # rien supprimé


def test_scenario_qui_reste_impossible():
    """E01 absent tout le lundi : S001 et S006 bloquées. Libérer E02 lundi après-midi ne débloque que S001."""
    e, _ = generation_en_conflit("08:30", "17:00")
    an = va.analyser("moyenne", 42, e)
    assert {b["etudiant"] for b in an["bloquees"]} == {"Étudiant 001", "Étudiant 006"}
    m = {"type": "liberer_indisponibilite", "enseignant": "E02", "origine": "connue", "indisponibilite": None,
         "creneaux": [f"J1-C{k}" for k in range(7, 13)], "moment": "lundi après-midi"}
    t = va.tester("moyenne", 42, [m], e, limite_deterministe=10)
    assert not t["valide"] and t["propose"] is None
    assert not t["resultats"]["cpsat"]["valide"] and not t["resultats"]["contract_net"]["valide"]
    assert t["resultats"]["cpsat"]["statut_solveur"] == "INFEASIBLE"
    assert t["debloquees"] == []                                    # S001 : E01 reste absent lundi


def test_verificateur_independant_reste_souverain():
    e, a = generation_en_conflit()
    p = proposition(va.analyser("moyenne", 42, e), "liberer_indisponibilite", origine="connue", enseignant="E02")
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
    etat = va.etat_courant("moyenne", 42)
    inst, prefs, _ = va.appliquer(etat, [p["modification"]])
    planning = json.loads(json.dumps(t["resultats"]["cpsat"]["planning"]))
    assert verifier(asdict(inst), {"preferences": [asdict(x) for x in prefs]}, planning)["valide"]
    jury = {s.id: s.jury for s in inst.soutenances}
    x = next(x for x in planning["affectations"] if "E01" in jury[x["soutenance"]])
    x["creneau"] = a["creneaux"][0]                                    # sur l'indisponibilité déclarée
    assert "CD6" in verifier(asdict(inst), {"preferences": [asdict(x) for x in prefs]}, planning)["violations_par_code"]


def test_enregistrement_exige_confirmation_et_solution_valide():
    e, _ = generation_en_conflit()
    p = proposition(va.analyser("moyenne", 42, e), "assouplir_preference", origine="gen:P001")
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
    with pytest.raises(ValueError, match="confirmation"):
        va.enregistrer("moyenne", 42, [p["modification"]], "  ", t, e, None, 5)
    with pytest.raises(ValueError, match="valide"):
        va.enregistrer("moyenne", 42, [p["modification"]], "accord", {**t, "valide": False}, e, None, 5)


def test_variante_validee_enregistree_tracee_et_generation_liee(stockage_isole):
    e, _ = generation_en_conflit()
    fichier_initial = (stockage_isole / "executions" / f"{e['id']}.json").read_bytes()
    p = proposition(va.analyser("moyenne", 42, e), "assouplir_preference", origine="gen:P001")
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
    r = va.enregistrer("moyenne", 42, [p["modification"]], "Accord de l'Enseignant 01 (courriel)", t, e, None, 5)
    var, nouvelle = r["variante"], r["execution"]
    assert nouvelle["variante"] == var["id"] and ops.planning_propose(nouvelle)          # planning valide
    assert va.charger_variante(var["id"])["confirmation"] == "Accord de l'Enseignant 01 (courriel)"
    assert var["execution_initiale"] == e["id"] and var["execution_resultat"] == nouvelle["id"]
    etat = ops.etat_preferences("moyenne", 42)
    assert etat["assouplissements"][0]["origine"] == "gen:P001" and etat["assouplissements"][0]["variante"] == var["id"]
    assert (stockage_isole / "executions" / f"{e['id']}.json").read_bytes() == fichier_initial
    # données du générateur intactes
    inst, _ = ops.instance("moyenne", 42)
    assert instance_vers_dict(inst) == instance_vers_dict(generer("moyenne", 42, V2_30MIN)[0])


def test_enregistrement_reduction_d_une_indisponibilite_declaree():
    e, a = generation_en_conflit("08:30", "15:00")                     # lundi matin + 14:00–15:00
    p = proposition(va.analyser("moyenne", 42, e), "liberer_indisponibilite", origine="initiale",
                    indisponibilite=a["id"])
    assert p["modification"]["moment"] == "lundi matin"
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=10)
    assert t["valide"]
    r = va.enregistrer("moyenne", 42, [p["modification"]], "Accord de l'Enseignant 01", t, e, None, 5)
    reste = ops.lister_indisponibilites_initiales("moyenne", 42)
    assert [(x["enseignant"], x["jour"], x["debut"], x["fin"]) for x in reste] == [("E01", "J1", "14:00", "15:00")]
    assert ops.indisponibilites_initiales_de(r["execution"])[0]["debut"] == "14:00"
    assert ops.planning_propose(r["execution"])


def test_enregistrement_d_une_journee_ajoutee():
    from datetime import date
    e, _ = generation_en_conflit()
    p = proposition(va.analyser("moyenne", 42, e), "ajouter_jour")
    t = va.tester("moyenne", 42, [p["modification"]], e, date(2026, 12, 14), limite_deterministe=10)
    assert t["valide"] and t["differences"] == ["Une journée ajoutée : jeudi (12 créneaux de 30 min)."]
    r = va.enregistrer("moyenne", 42, [p["modification"]], "Salles et enseignants confirmés", t, e,
                       date(2026, 12, 14), 5)
    assert ops.ajustements("moyenne", 42)["jours_supplementaires"] == 1
    inst_n = ops.charger_instance(r["execution"]["instance_sha"])
    assert inst_n.jours[-1]["libelle"] == "jeudi" and len(inst_n.creneaux) == 4 * 12
    assert r["execution"]["calendrier"]["dates"]["J4"] == "2026-12-17"
    assert ops.planning_propose(r["execution"])

# ----------------------------------------------------------------- annulation des ajustements validés
def _enregistrer(e, type_, **criteres):
    from datetime import date
    p = proposition(va.analyser("moyenne", 42, e), type_, **criteres)
    t = va.tester("moyenne", 42, [p["modification"]], e, date(2026, 12, 14), limite_deterministe=5)
    assert t["valide"]
    return va.enregistrer("moyenne", 42, [p["modification"]], "Accord confirmé", t, e, date(2026, 12, 14), 5)


def test_annulation_assouplissement_trace_sans_regeneration(stockage_isole):
    e, _ = generation_en_conflit()
    r = _enregistrer(e, "assouplir_preference", origine="gen:P001")
    nb_exe = len(ops.lister_executions())
    with pytest.raises(ValueError, match="confirmation"):
        va.annuler(r["variante"]["id"], " ")
    ann = va.annuler(r["variante"]["id"], "L'enseignant revient sur son accord")
    assert len(ops.lister_executions()) == nb_exe                           # aucune régénération
    assert (stockage_isole / "variantes" / f"{r['variante']['id']}.json").exists()   # ancienne trace conservée
    assert ann["variante"] == r["variante"]["id"] and ann["confirmation"].startswith("L'enseignant")
    etat = ops.etat_preferences("moyenne", 42)
    assert etat["assouplissements"][0]["annulation"]["id"] == ann["id"]      # rien d'effacé
    inst, gen = ops.instance("moyenne", 42)
    prefs, _ = ops.preferences_autorisees("moyenne", 42, inst, gen)
    assert sum(p.dure for p in prefs) == sum(p.dure for p in gen)          # de nouveau stricte
    l = next(x for x in ops.preferences_reference_affichees("moyenne", 42, inst, gen) if x["id"] == "P001")
    assert l["nature"] == "stricte" and l["transmise_stricte"]
    statuts = {a["variante"]["id"]: a["en_vigueur"] for a in va.lister_ajustements("moyenne", 42)}
    assert statuts == {r["variante"]["id"]: False}
    with pytest.raises(ValueError, match="déjà annulée"):
        va.annuler(r["variante"]["id"], "encore")


def test_annulation_reduction_d_indisponibilite_retablit_la_plage():
    e, a = generation_en_conflit("08:30", "15:00")
    r = _enregistrer(e, "liberer_indisponibilite", origine="initiale", indisponibilite=a["id"])
    assert [(x["debut"], x["fin"]) for x in ops.lister_indisponibilites_initiales("moyenne", 42)] == [("14:00", "15:00")]
    va.annuler(r["variante"]["id"], "Erreur de saisie")
    assert [(x["enseignant"], x["jour"], x["debut"], x["fin"]) for x in ops.lister_indisponibilites_initiales("moyenne", 42)] \
        == [("E01", "J1", "08:30", "15:00")]


def test_annulation_bloquee_si_l_etat_a_change_depuis():
    e, a = generation_en_conflit("08:30", "15:00")
    r = _enregistrer(e, "liberer_indisponibilite", origine="initiale", indisponibilite=a["id"])
    reste = ops.lister_indisponibilites_initiales("moyenne", 42)[0]
    ops.supprimer_indisponibilite_initiale("moyenne", 42, reste["id"])     # modification manuelle ultérieure
    statut = next(x for x in va.lister_ajustements("moyenne", 42) if x["variante"]["id"] == r["variante"]["id"])
    assert not statut["annulable"] and "modifiée ou supprimée" in statut["blocage"]
    with pytest.raises(ValueError, match="modifiée ou supprimée"):
        va.annuler(r["variante"]["id"], "test")
    assert ops.lister_indisponibilites_initiales("moyenne", 42) == []      # rien n'a bougé


def test_annulation_jour_ajoute_bloquee_puis_possible():
    e, _ = generation_en_conflit()
    r = _enregistrer(e, "ajouter_jour")
    assert ops.ajustements("moyenne", 42)["jours_supplementaires"] == 1
    base, _ = ops.instance_effective("moyenne", 42)
    x = ops.ajouter_indisponibilite_initiale("moyenne", 42, base, "E02", "J4", debut="08:30", fin="09:00")
    with pytest.raises(ValueError, match="supprimez-les"):
        va.annuler(r["variante"]["id"], "test")
    ops.supprimer_indisponibilite_initiale("moyenne", 42, x["id"])
    va.annuler(r["variante"]["id"], "Salle indisponible le jeudi")
    assert ops.ajustements("moyenne", 42)["jours_supplementaires"] == 0
    assert len(ops.instance_effective("moyenne", 42)[0].jours) == 3


def test_annulation_jury_rend_la_reference_a_revoir():
    e, _ = generation_en_conflit()
    r = _enregistrer(e, "remplacer_membre_jury")
    nouvelle = r["execution"]
    ops.definir_reference(nouvelle["plannings"][ops.planning_propose(nouvelle)])
    assert ops.etat_tableau_de_bord()["etat"] == "valide"
    va.annuler(r["variante"]["id"], "Règlement : composition non autorisée")
    assert ops.ajustements("moyenne", 42)["jurys"] == {}
    etat = ops.etat_tableau_de_bord()
    assert etat["etat"] == "a_revoir" and any("jury" in x for x in etat["controle"]["raisons"])


def test_annulation_trace_ancienne_sans_effets_bloquee_pour_une_indisponibilite(stockage_isole):
    from planif.modele import ecrire_json
    e, a = generation_en_conflit()
    r = _enregistrer(e, "liberer_indisponibilite", origine="initiale", indisponibilite=a["id"])
    chemin = stockage_isole / "variantes" / f"{r['variante']['id']}.json"
    ancienne = {k: v for k, v in ops.lire_json(chemin).items() if k != "effets"}   # format d'avant
    ecrire_json(chemin, ancienne)                                           # (stockage de test isolé)
    statut = va.lister_ajustements("moyenne", 42)[0]
    assert not statut["annulable"] and "Trace enregistrée avant" in statut["blocage"]