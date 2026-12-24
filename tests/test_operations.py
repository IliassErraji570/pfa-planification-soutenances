"""Exécutions opérationnelles : stockage local, historique, versions, préférences validées."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from planif import operations as ops
from planif.nlp.fournisseurs import FournisseurFactice, FournisseurRegles

RACINE = Path(__file__).resolve().parents[1]
REGLE = {"type": "eviter", "dure": True, "jours": ["lundi"], "periodes": ["matin"], "creneaux": [],
         "force": "forte"}


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def empreinte_dossier(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(d.rglob("*")):
        if f.is_file():
            h.update(f.name.encode() + f.read_bytes())
    return h.hexdigest()


@pytest.fixture
def execution_petite():
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    return ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)


# ---------- Génération ----------
def test_execution_commune_deux_plannings_memes_donnees(execution_petite):
    e = execution_petite
    assert e["type"] == "generation" and set(e["plannings"]) == {"cpsat", "contract_net"}
    p1, p2 = (ops.charger_planning(e["plannings"][m]) for m in ("cpsat", "contract_net"))
    assert p1["id"] != p2["id"]
    assert p1["instance_sha"] == p2["instance_sha"] == e["instance_sha"]
    assert p1["execution"] == p2["execution"] == e["id"] and p1["parent"] is None
    for p in (p1, p2):     # vérificateur appelé pour chaque méthode, verdict enregistré
        assert "valide" in p["verification"] and p["verification"]["nb_soutenances"] == 15
        assert e["verdicts"][p["methode"]]["valide"] == p["verification"]["valide"]
    assert e["preferences"] and e["commit"]


def test_historique_relu_apres_redemarrage(execution_petite, stockage_isole):
    code = ("import json; from planif import operations as o; "
            "print(json.dumps([e['id'] for e in o.lister_executions()]))")
    sortie = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=RACINE,
                            env={**__import__("os").environ, "PLANIF_OPERATIONS_DIR": str(stockage_isole)})
    assert json.loads(sortie.stdout) == [execution_petite["id"]]
    inst = ops.charger_instance(execution_petite["instance_sha"])
    assert len(inst.soutenances) == 15


def test_instance_stockee_une_seule_fois(execution_petite, stockage_isole):
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)
    assert len(list((stockage_isole / "instances").glob("*.json"))) == 1
    assert len(ops.lister_executions()) == 2


def test_signature_detecte_une_relance_identique(execution_petite):
    inst, gen = ops.instance("petite", 42)
    prefs, _ = ops.preferences_autorisees("petite", 42, inst, gen)
    assert ops.execution_existante(ops.signature_generation("petite", 42, prefs, 5, []))["id"] == \
        execution_petite["id"]
    assert ops.execution_existante(ops.signature_generation("petite", 42, prefs, 6, [])) is None
    assert ops.execution_existante(ops.signature("petite", 42, prefs, 5)) is None    # le modèle compte


def test_aucune_ecriture_dans_les_resultats_scientifiques(stockage_isole):
    avant = {d: empreinte_dossier(RACINE / d) for d in ("runs", "results")}
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)
    assert {d: empreinte_dossier(RACINE / d) for d in ("runs", "results")} == avant


# ---------- Replanification ----------
def test_replanification_deux_enfants_parent_intact(execution_petite, stockage_isole):
    parent_id = execution_petite["plannings"]["contract_net"]        # choix manuel de la référence
    chemin_parent = stockage_isole / "plannings" / f"{parent_id}.json"
    octets_parent = chemin_parent.read_bytes()
    inst = ops.charger_instance(execution_petite["instance_sha"])
    parent = ops.charger_planning(parent_id)
    choix = next(p for p in ops.perturbations_possibles(parent, inst) if p["touchees"] > 0)
    rep = ops.replanifier(parent_id, choix["enseignant"], choix["jour"], limite_deterministe=5)
    assert chemin_parent.read_bytes() == octets_parent                # parent jamais modifié
    assert rep["planning_parent"] == parent_id and rep["methode_parent"] == "contract_net"
    e1, e2 = (ops.charger_planning(rep["plannings"][m]) for m in ("cpsat", "contract_net"))
    assert e1["id"] != e2["id"] and e1["parent"] == e2["parent"] == parent_id
    assert e1["perturbation"] == e2["perturbation"] == rep["perturbation"]   # même perturbation
    assert e1["instance_sha"] == e2["instance_sha"] != parent["instance_sha"]
    assert {x["id"] for x in ops.enfants(parent_id)} == {e1["id"], e2["id"]}
    for e in (e1, e2):
        jury = {s.id: s.jury for s in ops.charger_instance(e["instance_sha"]).soutenances}
        assert not [a for a in e["planning"]["affectations"]
                    if a["creneau"] in rep["perturbation"]["creneaux"] and choix["enseignant"] in jury[a["soutenance"]]]
        assert e["replanification"]["nb_impactees"] == choix["touchees"]


def test_replanification_d_un_enfant_chaine_les_versions():
    """Moyenne instance (3 jours) : une perturbation réalisable existe ; l'enfant devient parent à son tour."""
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)
    p0 = e["plannings"]["cpsat"]
    enfant = None
    for c in [p for p in ops.perturbations_possibles(ops.charger_planning(p0), inst) if p["touchees"] > 0][:5]:
        rep1 = ops.replanifier(p0, c["enseignant"], c["jour"], limite_deterministe=5)
        if ops.charger_planning(rep1["plannings"]["cpsat"])["verification"]["valide"]:
            enfant = rep1["plannings"]["cpsat"]
            break
    assert enfant, "aucune perturbation réalisable trouvée parmi les 5 premières"
    inst_enfant = ops.charger_instance(ops.charger_planning(enfant)["instance_sha"])
    c2 = next(p for p in ops.perturbations_possibles(ops.charger_planning(enfant), inst_enfant)
              if p["enseignant"] != c["enseignant"] and p["touchees"] > 0)
    rep2 = ops.replanifier(enfant, c2["enseignant"], c2["jour"], limite_deterministe=5)
    petit_enfant = ops.charger_planning(rep2["plannings"]["cpsat"])
    assert petit_enfant["parent"] == enfant and rep2["execution_parent"] == rep1["id"]
    # La deuxième perturbation s'ajoute à la première (instance enfant déjà perturbée).
    indispo = next(x for x in ops.charger_instance(petit_enfant["instance_sha"]).enseignants
                   if x.id == c["enseignant"]).indisponibilites
    assert set(rep1["perturbation"]["creneaux"]) <= set(indispo)


# ---------- Préférences et validation humaine ----------
def test_generateur_activable_et_en_attente_jamais_transmise():
    inst, gen = ops.instance("petite", 42)
    prefs, r = ops.preferences_autorisees("petite", 42, inst, gen)
    assert len(prefs) == len(gen) == r["generateur_actives"]
    ops.definir_generateur_actif("petite", 42, gen[0].id, False)
    s = ops.traduire_et_enregistrer("petite", 42, "E03", "Je suis absent le lundi matin.", FournisseurRegles())
    assert s["statut"] == "en_attente" and s["propositions"]
    prefs, r = ops.preferences_autorisees("petite", 42, inst, gen)
    assert len(prefs) == len(gen) - 1 and r["saisies_en_attente"] == 1      # en attente : non transmise
    ops.confirmer_saisie("petite", 42, inst, s["id"], s["propositions"])
    prefs, r = ops.preferences_autorisees("petite", 42, inst, gen)
    assert len(prefs) == len(gen) and r["saisies_confirmees"] == 1
    assert len({p.id for p in prefs}) == len(prefs)
    assert any(p.enseignant == "E03" and p.dure and p.cible.jours == ["J1"] for p in prefs)


def test_correction_humaine_tracee():
    inst, _ = ops.instance("petite", 42)
    s = ops.traduire_et_enregistrer("petite", 42, "E03", "Je suis absent le lundi matin.", FournisseurRegles())
    corrigee = [{**REGLE, "periodes": ["apres-midi"]}]
    s2 = ops.confirmer_saisie("petite", 42, inst, s["id"], corrigee)
    assert s2["corrigee"] and s2["decision"] == "corrigée puis confirmée"
    assert s2["traduction_brute"]["preferences"][0]["periodes"] == ["matin"]   # sortie LLM conservée


@pytest.mark.parametrize("regle, message", [
    ({**REGLE, "jours": ["vendredi"]}, "absent"),          # petite : lundi et mardi seulement
    ({**REGLE, "jours": [], "periodes": []}, "cible vide"),
    ({**REGLE, "type": "inconnu"}, "type inconnu"),
])
def test_correction_invalide_refusee(regle, message):
    inst, _ = ops.instance("petite", 42)
    s = ops.traduire_et_enregistrer("petite", 42, "E03", "Je suis absent le lundi matin.", FournisseurRegles())
    with pytest.raises(ops.ValidationRefusee, match=message):
        ops.confirmer_saisie("petite", 42, inst, s["id"], [regle])
    assert ops.etat_preferences("petite", 42)["saisies"][0]["statut"] == "en_attente"


def test_rejet_automatique_puis_correction_manuelle():
    inst, gen = ops.instance("petite", 42)
    s = ops.traduire_et_enregistrer("petite", 42, "E03", "phrase", FournisseurFactice({}, defaut="pas du json"))
    assert s["statut"] == "rejetee" and s["motif_automatique"] == "json_invalide"
    assert ops.preferences_autorisees("petite", 42, inst, gen)[1]["saisies_confirmees"] == 0
    ops.confirmer_saisie("petite", 42, inst, s["id"], [REGLE])           # saisie manuelle par l'humain
    assert ops.preferences_autorisees("petite", 42, inst, gen)[1]["saisies_confirmees"] == 1
    ops.rejeter_saisie("petite", 42, s["id"])
    assert ops.preferences_autorisees("petite", 42, inst, gen)[1]["saisies_confirmees"] == 0


def test_gold_jamais_modifie():
    gold = RACINE / "data" / "gold" / "preferences_gold.json"
    assert hashlib.sha256(gold.read_bytes()).hexdigest()[:12] == "b7a1d6a84e20"


# ---------- Absences déclarées (contraintes strictes) ----------
def creneaux_de(planning, inst, enseignant):
    jury = {s.id: s.jury for s in inst.soutenances}
    return {a["creneau"] for a in planning["affectations"] if enseignant in jury[a["soutenance"]]}


def test_creneaux_par_periode():
    inst, _ = ops.instance("moyenne", 42)                               # modèle 30 min : 12 créneaux / jour
    assert ops.creneaux_periode(inst, "J1", "matin") == [f"J1-C{i}" for i in range(1, 7)]
    assert ops.creneaux_periode(inst, "J1", "apres-midi") == [f"J1-C{i}" for i in range(7, 13)]
    assert len(ops.creneaux_periode(inst, "J1", "journee")) == 12
    with pytest.raises(ValueError):
        ops.creneaux_periode(inst, "J1", "soir")


def test_absences_par_instance_sans_melange_et_persistantes(stockage_isole):
    inst, _ = ops.instance("petite", 42)
    a = ops.ajouter_absence("petite", 42, inst, "E03", "J1", "matin")
    assert ops.ajouter_absence("petite", 42, inst, "E03", "J1", "matin")["id"] == a["id"]   # pas de doublon
    assert ops.lister_absences("petite", 1) == [] and ops.lister_absences("moyenne", 42) == []
    code = ("import json; from planif import operations as o; "
            "print(json.dumps([x['id'] for x in o.lister_absences('petite', 42)]))")
    sortie = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=RACINE,
                            env={**__import__("os").environ, "PLANIF_OPERATIONS_DIR": str(stockage_isole)})
    assert json.loads(sortie.stdout) == [a["id"]]                                          # après redémarrage
    with pytest.raises(ValueError):
        ops.ajouter_absence("petite", 42, inst, "E03", "J5", "matin")                      # jour hors instance
    ops.supprimer_absence("petite", 42, a["id"])
    assert ops.lister_absences("petite", 42) == []


def test_absence_partielle_n_interdit_que_la_periode():
    inst, _ = ops.instance("moyenne", 42)
    base = set(next(e for e in inst.enseignants if e.id == "E03").indisponibilites)
    a = ops.ajouter_absence("moyenne", 42, inst, "E03", "J1", "matin")
    modifiee = ops.instance_avec_absences(inst, [a])
    indispo = set(next(e for e in modifiee.enseignants if e.id == "E03").indisponibilites)
    assert indispo == base | {f"J1-C{i}" for i in range(1, 7)}
    assert not indispo & {f"J1-C{i}" for i in range(7, 13)} - base
    assert set(next(e for e in inst.enseignants if e.id == "E03").indisponibilites) == base   # original intact


def test_absence_respectee_par_les_deux_methodes_et_controlee():
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    absences = [ops.ajouter_absence("moyenne", 42, inst, "E03", "J1", "journee"),
                ops.ajouter_absence("moyenne", 42, inst, "E05", "J2", "apres-midi")]
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, absences=absences)
    assert len(e["indisponibilites_initiales"]) == 2 and "absences" not in e
    inst_e = ops.charger_instance(e["instance_sha"])
    plans = {m: ops.charger_planning(e["plannings"][m]) for m in ("cpsat", "contract_net")}
    assert plans["cpsat"]["instance_sha"] == plans["contract_net"]["instance_sha"]       # mêmes données
    for m, p in plans.items():
        assert p["verification"]["valide"], (m, p["verification"]["violations_dures"])
        for a in absences:
            assert not creneaux_de(p["planning"], inst_e, a["enseignant"]) & set(a["creneaux"]), m
    # Le vérificateur indépendant détecte une absence violée (injection volontaire).
    from dataclasses import asdict
    from planif.verificateur import verifier
    planning = json.loads(json.dumps(plans["cpsat"]["planning"]))
    s_e03 = next(s.id for s in inst_e.soutenances if "E03" in s.jury)
    next(x for x in planning["affectations"] if x["soutenance"] == s_e03)["creneau"] = "J1-C1"
    r = verifier(asdict(inst_e), {"preferences": e["preferences"]}, planning)
    assert not r["valide"] and "CD6" in r["violations_par_code"]


def test_absence_impossible_jamais_presentee_comme_valide():
    """petite_seed42 : E01 absent tout le lundi (2 jours seulement) -> aucun planning possible."""
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    a = ops.ajouter_absence("petite", 42, inst, "E01", "J1", "journee")
    e = ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5, absences=[a])
    assert e["verdicts"]["cpsat"]["statut_solveur"] == "INFEASIBLE"
    assert not e["verdicts"]["cpsat"]["valide"] and not e["verdicts"]["contract_net"]["valide"]
    assert ops.planning_propose(e) is None


def test_signature_tient_compte_des_absences():
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    e = ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)
    a = ops.ajouter_absence("petite", 42, inst, "E03", "J1", "matin")
    assert ops.execution_existante(ops.signature_generation("petite", 42, prefs, 5, [a])) is None
    assert ops.execution_existante(ops.signature_generation("petite", 42, prefs, 5, []))["id"] == e["id"]


@pytest.mark.parametrize("verdicts, attendu", [
    ({"cpsat": (True, 40), "contract_net": (True, 60)}, "cpsat"),
    ({"cpsat": (True, 70), "contract_net": (True, 60)}, "contract_net"),
    ({"cpsat": (True, 50), "contract_net": (True, 50)}, "cpsat"),                    # égalité : CP-SAT
    ({"cpsat": (False, None), "contract_net": (True, 90)}, "contract_net"),
    ({"cpsat": (False, None), "contract_net": (False, None)}, None),
])
def test_planning_propose(verdicts, attendu):
    e = {"verdicts": {m: {"valide": v, "score_Z": z} for m, (v, z) in verdicts.items()}}
    assert ops.planning_propose(e) == attendu


def test_replanification_par_periode():
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)
    parent = ops.charger_planning(e["plannings"]["cpsat"])
    choix = next((ens.id, j["id"]) for ens in inst.enseignants for j in inst.jours
                 if ops.soutenances_touchees(parent, inst, ens.id, j["id"], "matin"))
    rep = ops.replanifier(parent["id"], *choix, limite_deterministe=5, periode="matin")
    assert rep["perturbation"]["periode"] == "matin"
    assert rep["perturbation"]["creneaux"] == ops.creneaux_periode(inst, choix[1], "matin")
    for m in ("cpsat", "contract_net"):
        enfant = ops.charger_planning(rep["plannings"][m])
        inst_e = ops.charger_instance(enfant["instance_sha"])
        assert not creneaux_de(enfant["planning"], inst_e, choix[0]) & set(rep["perturbation"]["creneaux"])


# ---------- Modèle 30 min : absences et replanification à l'horaire précis ----------
def test_application_en_modele_30_minutes_et_etats_separes(stockage_isole):
    inst, _ = ops.instance("moyenne", 42)
    assert inst.parametres["modele_temporel"] == "v2-30min" and inst.parametres["creneaux_par_jour"] == 12
    ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="10:00", fin="11:30")
    assert (stockage_isole / "absences" / "moyenne_seed42_v2-30min.json").exists()
    assert not (stockage_isole / "absences" / "moyenne_seed42.json").exists()   # ancien état v1 jamais relu


def test_absence_horaire_bloque_les_creneaux_qui_chevauchent():
    inst, _ = ops.instance("moyenne", 42)
    a = ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="10:00", fin="11:30")
    debuts = {c.id: c.debut for c in inst.creneaux}
    assert a["periode"] == "horaire" and [debuts[c] for c in a["creneaux"]] == ["10:00", "10:30", "11:00"]
    with pytest.raises(ValueError, match="grille"):
        ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="10:15", fin="11:00")
    with pytest.raises(ValueError, match="Aucun créneau"):
        ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="11:30", fin="14:00")   # pause du midi
    with pytest.raises(ValueError):
        ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="11:00", fin="10:00")


def test_absence_horaire_respectee_par_les_deux_methodes():
    """Scénario de validation : 30 soutenances, E03 indisponible mardi de 10:00 à 11:30."""
    from planif.verificateur import verifier
    from dataclasses import asdict
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    a = ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="10:00", fin="11:30")
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, absences=[a])
    assert e["modele_temporel"] == "v2-30min" and e["indisponibilites_initiales"][0]["debut"] == "10:00"
    inst_e = ops.charger_instance(e["instance_sha"])
    for m in ("cpsat", "contract_net"):
        p = ops.charger_planning(e["plannings"][m])
        assert p["verification"]["valide"], m
        assert not creneaux_de(p["planning"], inst_e, "E03") & set(a["creneaux"]), m
    planning = json.loads(json.dumps(ops.charger_planning(e["plannings"]["contract_net"])["planning"]))
    s = next(x.id for x in inst_e.soutenances if "E03" in x.jury)
    next(x for x in planning["affectations"] if x["soutenance"] == s)["creneau"] = a["creneaux"][1]   # 10:30
    r = verifier(asdict(inst_e), {"preferences": e["preferences"]}, planning)
    assert "CD6" in r["violations_par_code"]


def test_replanification_horaire_parent_intact(stockage_isole):
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)
    parent_id = e["plannings"]["cpsat"]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    parent = ops.charger_planning(parent_id)
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    rep = ops.replanifier(parent_id, ens, jour, limite_deterministe=5, debut="14:00", fin="15:30")
    assert (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes() == octets
    assert rep["perturbation"]["periode"] == "horaire" and rep["perturbation"]["debut"] == "14:00"
    debuts = {c.id: c.debut for c in inst.creneaux}
    assert [debuts[c] for c in rep["perturbation"]["creneaux"]] == ["14:00", "14:30", "15:00"]
    for m in ("cpsat", "contract_net"):
        enfant = ops.charger_planning(rep["plannings"][m])
        assert enfant["parent"] == parent_id
        inst_e = ops.charger_instance(enfant["instance_sha"])
        assert not creneaux_de(enfant["planning"], inst_e, ens) & set(rep["perturbation"]["creneaux"])


def test_replanification_horaire_controlee_valide_et_reverifiee(stockage_isole):
    """Scénario contrôlé où une solution existe : 12 créneaux de 30 min, indisponibilités appliquées une seule
    fois, jury complet disponible, deux méthodes valides et re-vérifiées par le vérificateur indépendant."""
    from dataclasses import asdict
    from planif.verificateur import verifier
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    a = ops.ajouter_absence("moyenne", 42, inst, "E03", "J2", debut="10:00", fin="11:30")
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, absences=[a])
    parent_id = e["plannings"]["cpsat"]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    parent = ops.charger_planning(parent_id)
    inst_parent = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst_parent.enseignants for j in inst_parent.jours if x.id != "E03"
                     and len(ops.soutenances_touchees(parent, inst_parent, x.id, j["id"], debut="14:00",
                                                      fin="15:30")) >= 2)      # l'absence touche le planning
    rep = ops.replanifier(parent_id, ens, jour, limite_deterministe=5, debut="14:00", fin="15:30")
    assert (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes() == octets
    inst_p = ops.charger_instance(rep["instance_sha"])
    assert {len([c for c in inst_p.creneaux if c.jour == j["id"]]) for j in inst_p.jours} == {12}
    avant = {x.id: x.indisponibilites for x in inst_parent.enseignants}
    for x in inst_p.enseignants:                                           # appliquées une seule fois
        assert len(x.indisponibilites) == len(set(x.indisponibilites))
        ajout = set(rep["perturbation"]["creneaux"]) if x.id == ens else set()
        assert set(x.indisponibilites) == set(avant[x.id]) | ajout
    assert {c for c in avant["E03"]} >= set(a["creneaux"])                 # l'absence initiale est conservée
    assert rep["verdicts"]["cpsat"]["statut_solveur"] in ("OPTIMAL", "FEASIBLE")
    jury = {s.id: s.jury for s in inst_p.soutenances}
    indispo = {x.id: set(x.indisponibilites) for x in inst_p.enseignants}
    for m in ("cpsat", "contract_net"):
        assert rep["verdicts"][m]["valide"], m
        enfant = ops.charger_planning(rep["plannings"][m])
        assert len(enfant["planning"]["affectations"]) == 30
        r = verifier(asdict(inst_p), {"preferences": rep["preferences"]}, enfant["planning"])
        assert r["valide"] and not r["violations_par_code"], m
        for x in enfant["planning"]["affectations"]:                      # tout le jury est disponible
            assert all(x["creneau"] not in indispo[mb] for mb in jury[x["soutenance"]])
            assert x["creneau"] in {c.id for c in inst_p.creneaux}


def test_replanification_impossible_expliquee_sans_relacher(stockage_isole):
    """Cas réel signalé : E01 absent lundi 08:30–17:00 (moyenne, graine 42). E01 est déjà indisponible mardi
    matin et a une préférence STRICTE « pas mardi après-midi » ; E08 est indisponible mercredi. S001 et S006
    n'ont alors plus aucun créneau commun : impossibilité réelle, jamais présentée comme valide."""
    from planif.modele import preferences_depuis_dict
    from planif.solveur_cpsat import resoudre
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5)
    parent_id = e["plannings"]["cpsat"]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    rep = ops.replanifier(parent_id, "E01", "J1", limite_deterministe=5, debut="08:30", fin="17:00")
    assert (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes() == octets
    assert ops.planning_propose(rep) is None
    assert not rep["verdicts"]["cpsat"]["valide"] and not rep["verdicts"]["contract_net"]["valide"]
    assert rep["verdicts"]["cpsat"]["statut_solveur"] == "INFEASIBLE"     # impossibilité prouvée
    exp = ops.expliquer_impossibilite(rep)
    assert {b["soutenance"] for b in exp["bloquees"]} == {"S001", "S006"}
    e01 = next(j for j in exp["bloquees"][0]["jury"] if j["enseignant"] == "E01")["raisons"]
    assert e01 == ["absent lundi toute la journée (absence imprévue)", "indisponible mardi matin",
                   "a demandé à ne pas siéger mardi après-midi (préférence stricte)"]
    # La cause est bien la préférence stricte : sans elle (contrôle hors application), CP-SAT trouve.
    inst_p = ops.charger_instance(rep["instance_sha"])
    p = preferences_depuis_dict({"preferences": rep["preferences"]}, inst_p)
    sans = [q for q in p if not (q.enseignant == "E01" and q.dure)]
    assert resoudre(inst_p, sans, limite_deterministe=5, graine=42)["mesures"]["statut_solveur"] in ("OPTIMAL",
                                                                                                    "FEASIBLE")


def test_replanification_refuse_un_autre_modele_temporel(monkeypatch):
    from planif.temps import V1_60MIN
    inst, gen = ops.instance("petite", 2026)
    prefs, resume = ops.preferences_autorisees("petite", 2026, inst, gen)
    e = ops.creer_execution("petite", 2026, prefs, resume, limite_deterministe=5)
    assert ops.modele_execution(e) == "v2-30min"
    monkeypatch.setattr(ops, "MODELE", V1_60MIN)                           # application « v1 » face à un plan v2
    with pytest.raises(ValueError, match="modèle"):
        ops.replanifier(e["plannings"]["cpsat"], "E01", "J1", limite_deterministe=5, debut="08:30", fin="09:30")


def test_modele_execution_relit_les_anciens_enregistrements():
    inst, gen = ops.instance("petite", 2026)
    prefs, resume = ops.preferences_autorisees("petite", 2026, inst, gen)
    e = ops.creer_execution("petite", 2026, prefs, resume, limite_deterministe=5)
    ancien = {k: v for k, v in e.items() if k != "modele_temporel"}
    assert ops.modele_execution(ancien) == "v2-30min"                      # relu depuis l'instance


def test_plages_lisibles():
    inst, _ = ops.instance("petite", 2026)
    ids = lambda j, ks: {f"{j}-C{k}" for k in ks}                          # noqa: E731
    assert ops.plages_lisibles(inst, ids("J1", range(1, 13))) == ["lundi toute la journée"]
    assert ops.plages_lisibles(inst, ids("J2", range(1, 7))) == ["mardi matin"]
    assert ops.plages_lisibles(inst, ids("J2", [4, 5, 6, 7])) == ["mardi 10:00–11:30", "mardi 14:00–14:30"]


# ----------------------------------------------------------------- architecture cible : notions, référence, états
def _generation(taille="moyenne", graine=42, indispos=None):
    inst, gen = ops.instance(taille, graine)
    prefs, resume = ops.preferences_autorisees(taille, graine, inst, gen)
    return ops.creer_execution(taille, graine, prefs, resume, limite_deterministe=5,
                               indisponibilites_initiales=indispos or [])


def test_indisponibilite_initiale_puis_absence_imprevue_jamais_appliquees_deux_fois(stockage_isole):
    inst, _ = ops.instance("moyenne", 42)
    initiale = ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E03", "J2", debut="10:00", fin="11:30")
    e = _generation(indispos=[initiale])
    assert ops.indisponibilites_initiales_de(e)[0]["creneaux"] == initiale["creneaux"]
    parent_id = e["plannings"]["cpsat"]
    inst_parent = ops.charger_instance(e["instance_sha"])
    e03 = next(x for x in inst_parent.enseignants if x.id == "E03").indisponibilites
    assert len(e03) == len(set(e03)) and set(initiale["creneaux"]) <= set(e03)
    # même plage déclarée en absence imprévue : déjà couverte, rien n'est ajouté une seconde fois
    rep = ops.replanifier(parent_id, "E03", "J2", limite_deterministe=5, debut="10:00", fin="11:30")
    assert rep["nature"] == "absence_imprevue" and rep["creneaux_deja_indisponibles"] == initiale["creneaux"]
    assert rep["soutenances_touchees"] == [] and rep["verdicts"]["cpsat"]["nb_deplacees"] == 0
    e03_p = next(x for x in ops.charger_instance(rep["instance_sha"]).enseignants if x.id == "E03").indisponibilites
    assert e03_p == e03                                                     # identique : pas de doublon
    # plage qui déborde : seuls les créneaux nouveaux s'ajoutent
    rep2 = ops.replanifier(parent_id, "E03", "J2", limite_deterministe=5, debut="09:30", fin="11:30")
    assert rep2["perturbation"]["creneaux"] == ["J2-C3", *initiale["creneaux"]]
    assert rep2["creneaux_deja_indisponibles"] == initiale["creneaux"]
    e03_2 = next(x for x in ops.charger_instance(rep2["instance_sha"]).enseignants if x.id == "E03").indisponibilites
    assert sorted(e03_2) == sorted(set(e03) | {"J2-C3"}) and len(e03_2) == len(e03) + 1


def test_replanification_refusee_sur_un_planning_non_valide():
    inst, _ = ops.instance("petite", 42)
    a = ops.ajouter_indisponibilite_initiale("petite", 42, inst, "E01", "J1", debut="08:30", fin="17:00")
    e = _generation("petite", 42, [a])
    assert ops.planning_propose(e) is None
    with pytest.raises(ValueError, match="valide"):
        ops.replanifier(e["plannings"]["cpsat"], "E02", "J2", limite_deterministe=5, debut="08:30", fin="09:00")


def test_reference_choix_manuel_journalise_sans_modifier_les_plannings(stockage_isole):
    assert ops.etat_tableau_de_bord()["etat"] == "aucun"
    e = _generation()
    etat = ops.etat_tableau_de_bord()
    assert etat["etat"] == "aucun" and etat["reference"] is None            # proposé, pas encore choisi
    assert any("choisissez le planning à retenir" in a["texte"] for a in ops.alertes())
    fichiers = {p.name: p.read_bytes() for p in (stockage_isole / "plannings").glob("*.json")}
    ops.definir_reference(e["plannings"]["contract_net"])
    ops.definir_reference(e["plannings"]["cpsat"])                          # le dernier choix fait foi
    assert ops.planning_reference() == e["plannings"]["cpsat"]
    etat = ops.etat_tableau_de_bord()
    assert len(ops.journal_references()) == 2 and etat["etat"] == "valide"       # revérifié
    assert etat["controle"]["sur_ses_donnees"] and etat["controle"]["contraintes_actuelles"]
    assert not etat["controle"]["donnees_modifiees"]
    assert {p.name: p.read_bytes() for p in (stockage_isole / "plannings").glob("*.json")} == fichiers
    # replanification valide : la référence ne change pas toute seule
    parent = ops.charger_planning(e["plannings"]["cpsat"])
    inst = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    rep = ops.replanifier(parent["id"], ens, jour, limite_deterministe=5, debut="14:00", fin="15:30")
    assert ops.planning_reference() == parent["id"]
    assert ops.etat_tableau_de_bord()["etat"] == "en_attente"               # décision humaine attendue
    assert any("attend d'être choisie" in a["texte"] for a in ops.alertes())
    enfant = rep["plannings"][ops.planning_propose(rep)]
    ops.definir_reference(enfant)
    assert ops.planning_reference() == enfant
    assert [p["id"] for p in ops.famille(enfant)][0] == parent["id"]        # versions : parent puis enfants
    tout = {*e["plannings"].values(), *rep["plannings"].values()}            # A et B initiales + 2 enfants
    assert {p["id"] for p in ops.famille(parent["id"])} == tout == {p["id"] for p in ops.famille(enfant)}
    assert {p["id"] for p in ops.famille(e["plannings"]["contract_net"])} == tout


def test_reference_refusee_pour_un_planning_non_valide():
    inst, _ = ops.instance("petite", 42)
    a = ops.ajouter_indisponibilite_initiale("petite", 42, inst, "E01", "J1", debut="08:30", fin="17:00")
    e = _generation("petite", 42, [a])
    assert ops.etat_tableau_de_bord()["etat"] == "aucun"                    # aucune référence possible
    assert any("aucun planning valide" in a["texte"] for a in ops.alertes())
    with pytest.raises(ValueError, match="non valide"):
        ops.definir_reference(e["plannings"]["cpsat"])
    assert ops.planning_reference() is None

# ----------------------------------------------------------------- état RÉEL du planning de référence
def _reference_moyenne():
    e = _generation()
    ref = e["plannings"][ops.planning_propose(e)]
    ops.definir_reference(ref)
    return e, ref


def test_reference_a_revoir_si_les_contraintes_actuelles_ne_sont_plus_respectees():
    e, ref = _reference_moyenne()
    assert ops.etat_tableau_de_bord()["etat"] == "valide"
    plan = ops.charger_planning(ref)
    inst = ops.charger_instance(plan["instance_sha"])
    jury = {s.id: s.jury for s in inst.soutenances}
    a = plan["planning"]["affectations"][0]
    cren = next(c for c in inst.creneaux if c.id == a["creneau"])
    ens = jury[a["soutenance"]][0]
    ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, ens, cren.jour, debut=cren.debut, fin=cren.fin)
    etat = ops.etat_tableau_de_bord()
    assert etat["etat"] == "a_revoir" and etat["controle"]["sur_ses_donnees"]
    assert any("CD6" not in r and ens in r for r in etat["controle"]["raisons"])
    assert any("ne respecte plus les contraintes actuelles" in x["texte"] for x in ops.alertes())


def test_reference_toujours_valide_si_le_changement_ne_la_touche_pas():
    e, ref = _reference_moyenne()
    plan = ops.charger_planning(ref)
    inst = ops.charger_instance(plan["instance_sha"])
    occupe = {(m, a["creneau"]) for a in plan["planning"]["affectations"] for m in a["jury"]}
    libre = next(c for c in inst.creneaux if ("E01", c.id) not in occupe)
    ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", libre.jour, debut=libre.debut, fin=libre.fin)
    etat = ops.etat_tableau_de_bord()
    assert etat["etat"] == "valide" and etat["controle"]["donnees_modifiees"]


def test_reference_invalide_si_le_verificateur_detecte_une_violation(stockage_isole):
    from planif.modele import ecrire_json
    e, ref = _reference_moyenne()
    chemin = stockage_isole / "plannings" / f"{ref}.json"
    plan = ops.lire_json(chemin)
    a, b = plan["planning"]["affectations"][:2]
    b["creneau"], b["salle"] = a["creneau"], a["salle"]                     # conflit de salle fabriqué
    ecrire_json(chemin, plan)                                               # (stockage de test isolé)
    etat = ops.etat_tableau_de_bord()
    assert etat["etat"] == "invalide" and not etat["controle"]["sur_ses_donnees"]


def test_alertes_limitees_aux_donnees_de_la_reference():
    e, ref = _reference_moyenne()
    inst, _ = ops.instance("petite", 42)
    x = ops.ajouter_indisponibilite_initiale("petite", 42, inst, "E01", "J1", debut="08:30", fin="17:00")
    assert ops.planning_propose(_generation("petite", 42, [x])) is None      # échec sur d'autres données
    assert not any("aucun planning valide" in a["texte"] for a in ops.alertes())


def test_resume_reference_deplacees_et_absences_imprevues():
    e, ref = _reference_moyenne()
    assert ops.resume_reference(ref)["deplacees"] == 0
    parent = ops.charger_planning(ref)
    inst = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    rep = ops.replanifier(ref, ens, jour, limite_deterministe=5, debut="14:00", fin="15:30")
    enfant = rep["plannings"][ops.planning_propose(rep)]
    ops.definir_reference(enfant)
    r = ops.resume_reference(enfant)
    assert r["deplacees"] == rep["verdicts"][ops.planning_propose(rep)]["nb_deplacees"] and r["nb_versions"] == 2
    assert [(a["enseignant"], a["debut"]) for a in r["absences_imprevues"]] == [(ens, "14:00")]
    assert ops.etat_tableau_de_bord()["etat"] == "valide"                    # absence de la chaîne incluse

# ----------------------------------------------------------------- préférences affichées = préférences utilisées
def test_preference_assouplie_affichee_comme_telle_et_transmise_souple():
    inst, gen = ops.instance("moyenne", 42)
    stricte = next(p for p in gen if p.dure)
    l = next(x for x in ops.preferences_reference_affichees("moyenne", 42, inst, gen) if x["id"] == stricte.id)
    assert l["nature"] == "stricte" and l["transmise_stricte"]
    ops.assouplir_preference("moyenne", 42, f"gen:{stricte.id}", "Accord écrit de l'enseignant")
    l = next(x for x in ops.preferences_reference_affichees("moyenne", 42, inst, gen) if x["id"] == stricte.id)
    assert l["nature"] == "assouplie" and not l["transmise_stricte"]
    assert l["assouplissement"]["confirmation"] == "Accord écrit de l'enseignant"
    prefs, _ = ops.preferences_autorisees("moyenne", 42, inst, gen)            # cohérence avec les solveurs
    assert sum(p.dure for p in prefs) == sum(p.dure for p in gen) - 1


def test_desactiver_une_preference_stricte_exige_confirmation_et_trace():
    inst, gen = ops.instance("moyenne", 42)
    stricte = next(p for p in gen if p.dure)
    souple = next(p for p in gen if not p.dure)
    with pytest.raises(ValueError, match="confirmation"):
        ops.definir_generateur_actif("moyenne", 42, stricte.id, False, stricte=True)
    assert ops.etat_preferences("moyenne", 42)["generateur_inactives"] == [] and ops.lister_evenements() == []
    ops.definir_generateur_actif("moyenne", 42, souple.id, False)              # souple : un clic suffit
    ops.definir_generateur_actif("moyenne", 42, stricte.id, False, stricte=True, confirmation="Accord oral, 11/12")
    ops.definir_generateur_actif("moyenne", 42, stricte.id, True, stricte=True)
    evts = ops.lister_evenements()
    assert [(e["type"], e["preference"], e["stricte"]) for e in reversed(evts)] == [
        ("preference_desactivee", souple.id, False), ("preference_desactivee", stricte.id, True),
        ("preference_reactivee", stricte.id, True)]
    assert evts[1]["confirmation"] == "Accord oral, 11/12"
    prefs, _ = ops.preferences_autorisees("moyenne", 42, inst, gen)
    assert len(prefs) == len(gen) - 1                                         # seule la souple reste désactivée

def test_execution_enregistre_l_empreinte_du_code():
    from planif.evaluation import empreinte_code
    e = _generation("petite", 2026)
    assert e["versions"]["code_sha256"] == empreinte_code()["sha256"]