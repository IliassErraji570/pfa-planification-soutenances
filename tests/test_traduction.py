"""Traduction des préférences : schéma, rejets, jeu annoté, évaluation. Sans Ollama."""

import copy
import json
from collections import Counter

import pytest

from planif.generateur import generer
from planif.modele import lire_json
from planif.nlp.evaluation_traduction import CHEMIN_GOLD, evaluer, executer, valider_gold
from planif.nlp.fournisseurs import FournisseurFactice, FournisseurOllama, FournisseurRegles
from planif.nlp.prompt import EXEMPLES, messages
from planif.nlp.schema import SCHEMA_TRADUCTION, creneaux_semaine, valider_traduction
from planif.nlp.traducteur import JourHorsInstance, Traducteur, traduire_instance, vers_preferences
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier
from tests.conftest import en_json

VALIDE = {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
    {"type": "eviter", "dure": False, "jours": ["mardi"], "periodes": ["apres-midi"], "creneaux": [],
     "force": "moyenne", "extrait": "pas le mardi après-midi"}]}


def modifie(chemin, valeur):
    """Copie de VALIDE avec une modification ; chemin = clés successives."""
    t = copy.deepcopy(VALIDE)
    cible = t
    for cle in chemin[:-1]:
        cible = cible[cle]
    if valeur is KeyError:
        del cible[chemin[-1]]
    else:
        cible[chemin[-1]] = valeur
    return t


# ---------- Schéma ----------
def test_schema_accepte_une_traduction_valide():
    assert valider_traduction(VALIDE) == []


@pytest.mark.parametrize("chemin, valeur, message", [
    (["confiance"], KeyError, "champs manquants"),
    (["inattendu"], 1, "non autorisés"),
    (["confiance"], 1.5, "confiance"),
    (["confiance"], "0.9", "confiance"),
    (["traduisible"], "oui", "booléen"),
    (["preferences"], [], "aucune préférence"),
    (["preferences", 0, "type"], "interdire", "type inconnu"),
    (["preferences", 0, "jours"], ["samedi"], "non autorisée"),
    (["preferences", 0, "creneaux"], [7], "non autorisée"),
    (["preferences", 0, "creneaux"], [True], "non autorisée"),
    (["preferences", 0, "jours"], ["mardi", "mardi"], "doublons"),
    (["preferences", 0, "dure"], "non", "booléen"),
    (["preferences", 0, "force"], "extreme", "force inconnue"),
    (["preferences", 0, "extrait"], KeyError, "champs manquants"),
    (["preferences", 0, "couleur"], "bleu", "non autorisés"),
])
def test_schema_rejette(chemin, valeur, message):
    erreurs = valider_traduction(modifie(chemin, valeur))
    assert erreurs and any(message in e for e in erreurs), erreurs


def test_schema_regles_de_coherence():
    vide = modifie(["preferences", 0], {**VALIDE["preferences"][0], "jours": [], "periodes": []})
    assert any("cible vide" in e for e in valider_traduction(vide))
    regroup_dur = modifie(["preferences", 0], {**VALIDE["preferences"][0], "type": "regrouper",
                                               "jours": [], "periodes": [], "dure": True})
    assert any("regroupement" in e for e in valider_traduction(regroup_dur))
    melange = modifie(["preferences", 0, "creneaux"], [4])
    assert any("combinés" in e for e in valider_traduction(melange))
    non_trad = {"traduisible": False, "confiance": 0.9, "raison_rejet": "", "preferences": []}
    assert any("raison_rejet" in e for e in valider_traduction(non_trad))
    non_trad_prefs = {**VALIDE, "traduisible": False, "raison_rejet": "vague"}
    assert any("préférences sont fournies" in e for e in valider_traduction(non_trad_prefs))


def test_creneaux_semaine_compare_par_le_sens():
    matin = {"type": "souhaiter", "dure": False, "jours": [], "periodes": ["matin"], "creneaux": []}
    index = {**matin, "periodes": [], "creneaux": [1, 2, 3]}
    assert creneaux_semaine(matin) == creneaux_semaine(index) and len(creneaux_semaine(matin)) == 15


# ---------- Rejets propres ----------
@pytest.mark.parametrize("brut, motif", [
    ("ceci n'est pas du JSON", "json_invalide"),
    ("", "json_invalide"),
    ('{"traduisible": true}', "schema_invalide"),
    (json.dumps({"traduisible": False, "confiance": 0.9, "raison_rejet": "vague", "preferences": []}),
     "non_traduisible"),
    (json.dumps({**VALIDE, "confiance": 0.3}), "confiance_insuffisante"),
])
def test_traducteur_rejette_proprement(brut, motif, mini_deux_creneaux):
    r = Traducteur(FournisseurFactice({"x": brut})).traduire("x")
    assert r.statut == "rejetee" and r.motif == motif
    assert vers_preferences(r, "A", mini_deux_creneaux) == []      # aucune contrainte créée


@pytest.mark.parametrize("phrase", ["Disponible samedi matin.", "Pas le dimanche.",
                                    "Le week-end me va.", "Sauf les jours fériés, le lundi."])
def test_jour_hors_calendrier_rejete_meme_si_le_fournisseur_accepte(phrase):
    """Cas observé avec llama3.2:3b : « samedi » traduit en « vendredi » (schéma limité à lundi-vendredi)."""
    remplace = modifie(["preferences", 0, "jours"], ["vendredi"])
    r = Traducteur(FournisseurFactice({phrase: json.dumps(remplace)})).traduire(phrase)
    assert r.statut == "rejetee" and r.motif == "jour_hors_calendrier"


def test_mots_proches_ne_declenchent_pas_le_garde_fou():
    r = Traducteur(FournisseurFactice({"Pas le mardi après-midi.": json.dumps(VALIDE)})).traduire(
        "Pas le mardi après-midi.")
    assert r.acceptee


def test_traducteur_accepte_une_sortie_valide():
    r = Traducteur(FournisseurFactice({"x": json.dumps(VALIDE)})).traduire("x")
    assert r.acceptee and r.traduction == VALIDE


def test_ollama_absent_donne_un_rejet_et_non_une_erreur():
    f = FournisseurOllama(hote="http://127.0.0.1:9")       # port fermé
    assert not f.disponible()
    r = Traducteur(f).traduire("Pas le lundi.")
    assert r.statut == "rejetee" and r.motif == "fournisseur_indisponible"


def test_prompt_contient_schema_et_exemples():
    msgs = messages("Pas le lundi.")
    assert msgs[0]["role"] == "system" and msgs[-1]["content"] == "Pas le lundi."
    for _, sortie in EXEMPLES:
        assert valider_traduction(sortie) == []          # les exemples respectent le schéma
    assert SCHEMA_TRADUCTION["additionalProperties"] is False


# ---------- Conversion vers le modèle ----------
def test_conversion_vers_preferences_de_l_instance():
    inst, _ = generer("petite", 42)            # 2 jours : lundi (J1), mardi (J2)
    t = {**VALIDE, "preferences": [
        {**VALIDE["preferences"][0]},
        {"type": "eviter", "dure": True, "jours": ["mardi"], "periodes": [], "creneaux": [5, 6],
         "force": "forte", "extrait": "je dois partir à 15h le mardi"},
        {"type": "souhaiter", "dure": False, "jours": [], "periodes": [], "creneaux": [1],
         "force": "moyenne", "extrait": "à 8h30"}]}
    r = Traducteur(FournisseurFactice({"x": json.dumps(t)})).traduire("x")
    prefs = vers_preferences(r, "E01", inst)
    assert prefs[0].cible.jours == ["J2"] and prefs[0].cible.periodes == ["apres-midi"]
    assert prefs[1].dure and prefs[1].cible.creneaux == ["J2-C5", "J2-C6"]
    assert prefs[2].cible.creneaux == ["J1-C1", "J2-C1"]
    assert all(p.enseignant == "E01" and p.texte_source == "x" for p in prefs)


def test_jour_absent_de_l_instance_est_rejete():
    inst, _ = generer("petite", 42)
    t = modifie(["preferences", 0, "jours"], ["vendredi"])
    r = Traducteur(FournisseurFactice({"x": json.dumps(t)})).traduire("x")
    with pytest.raises(JourHorsInstance):
        vers_preferences(r, "E01", inst)


@pytest.mark.parametrize("taille", ["petite", "moyenne", "grande"])
def test_baseline_retrouve_les_preferences_du_generateur(taille):
    """Bout en bout sans LLM : texte du générateur -> règles -> mêmes contraintes que le générateur."""
    inst, attendues = generer(taille, 42)
    traduites, rejets = traduire_instance(inst, Traducteur(FournisseurRegles()))
    assert rejets == []

    def sig(prefs):
        return Counter((p.enseignant, p.type, p.dure, tuple(sorted(p.cible.jours)),
                        tuple(sorted(p.cible.periodes)), tuple(sorted(p.cible.creneaux))) for p in prefs)
    assert sig(traduites) == sig(attendues)


def test_preferences_traduites_utilisables_par_cpsat():
    inst, _ = generer("petite", 42)
    prefs, _ = traduire_instance(inst, Traducteur(FournisseurRegles()))
    planning = resoudre(inst, prefs, graine=42)
    assert verifier(*en_json(inst, prefs), planning)["valide"]


# ---------- Jeu annoté ----------
@pytest.fixture(scope="module")
def gold():
    return lire_json(CHEMIN_GOLD)


def test_jeu_annote_valide_et_suffisant(gold):
    assert valider_gold(gold) == []
    phrases = gold["phrases"]
    assert len(phrases) >= 50
    categories = Counter(g["categorie"] for g in phrases)
    assert len(categories) == 8 and min(categories.values()) >= 5
    prefs = [p for g in phrases for p in g["preferences"]]
    assert sum(not g["traduisible"] for g in phrases) >= 5
    assert sum(p["dure"] for p in prefs) >= 5
    assert {p["type"] for p in prefs} == {"eviter", "souhaiter", "regrouper"}
    assert sum(len(g["preferences"]) >= 2 for g in phrases) >= 5


def test_exemples_few_shot_hors_du_jeu_de_test(gold):
    textes = {g["phrase"].strip().lower() for g in gold["phrases"]}
    assert not {t.strip().lower() for t, _ in EXEMPLES} & textes


def test_valider_gold_detecte_les_erreurs(gold):
    abime = copy.deepcopy(gold)
    abime["phrases"].append(copy.deepcopy(abime["phrases"][0]))
    abime["phrases"][1]["preferences"][0]["jours"] = ["samedi"]
    erreurs = valider_gold(abime)
    assert any("double" in e for e in erreurs) and any("samedi" in e for e in erreurs)


# ---------- Évaluation ----------
def reponse_parfaite(g):
    prefs = [{**p, "extrait": g["phrase"]} for p in g["preferences"]]
    return json.dumps({"traduisible": g["traduisible"], "confiance": 1.0,
                       "raison_rejet": g.get("raison", ""), "preferences": prefs})


def test_evaluation_traducteur_parfait(gold):
    f = FournisseurFactice({g["phrase"]: reponse_parfaite(g) for g in gold["phrases"]})
    m = evaluer(Traducteur(f), gold)["metriques"]
    assert m["faux_rejets"] == 0
    assert all(v == 1.0 for k, v in m.items() if k != "faux_rejets")


def test_evaluation_traducteur_qui_rejette_tout(gold):
    refus = json.dumps({"traduisible": False, "confiance": 1.0, "raison_rejet": "refus", "preferences": []})
    m = evaluer(Traducteur(FournisseurFactice({}, defaut=refus)), gold)["metriques"]
    assert m["taux_rejet_ambigues"] == 1.0 and m["traductions_exactes"] == 0.0 and m["faux_rejets"] == 1.0
    assert m["precision_contraintes_dures"] is None      # aucune contrainte dure produite


def test_evaluation_sorties_illisibles(gold):
    m = evaluer(Traducteur(FournisseurFactice({}, defaut="<html>")), gold)["metriques"]
    assert m["taux_json_valide"] == 0.0 and m["taux_rejet_ambigues"] == 1.0


def test_evaluation_reproductible_et_tracee(tmp_path):
    a = executer(FournisseurRegles(), dossier_runs=tmp_path, afficher=False)
    b = executer(FournisseurRegles(), dossier_runs=tmp_path, afficher=False)
    assert a["metriques"] == b["metriques"] and a["run_id"] != b["run_id"]
    assert len(list(tmp_path.glob("*.json"))) == 2
    assert a["est_llm"] is False and a["jeu"]["sha256"] and a["parametres"]["version_prompt"] is None
