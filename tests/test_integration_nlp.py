"""Intégration texte libre -> traduction -> planificateurs, et expérience comparative."""

import csv
import json

import pytest

from planif.evaluation import lire_trace
from planif.experience_nlp import InstancesDifferentes, executer_experience, verifier_meme_instance
from planif.generateur import generer
from planif.modele import charger_instance, charger_preferences, lire_json
from planif.nlp.fournisseurs import FournisseurFactice, FournisseurIndisponible, FournisseurRegles
from planif.nlp.integration import appliquer_phrases_gold, fabriquer_fournisseur, preferences_depuis_texte
from planif.pipeline import executer
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier
from tests.conftest import en_json

VALIDE = {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
    {"type": "eviter", "dure": True, "jours": ["lundi"], "periodes": ["matin"], "creneaux": [],
     "force": "forte", "extrait": "absent lundi matin"}]}


@pytest.fixture(scope="module")
def sortie_texte(tmp_path_factory):
    racine = tmp_path_factory.mktemp("texte")
    return racine, executer("petite", 42, ["cpsat", "contract_net"], racine=racine, afficher=False,
                            preferences="texte", fournisseur=FournisseurRegles())


def test_preferences_textuelles_arrivent_aux_planificateurs(sortie_texte):
    racine, s = sortie_texte
    emp = s["empreintes"]
    assert emp["preferences_fichier"] != emp["preferences_reference_fichier"]
    fichier = lire_json(racine / emp["preferences_fichier"])
    assert "NON-LLM" in fichier["source"] and fichier["rapport_traduction"]["est_llm"] is False
    inst = charger_instance(racine / emp["instance_fichier"])
    utilisees = charger_preferences(racine / emp["preferences_fichier"], inst)
    attendues, _ = preferences_depuis_texte(inst, FournisseurRegles())
    assert utilisees == attendues                     # ce qui est traduit est ce qui est utilisé
    for approche in ("cpsat", "contract_net"):
        r = s["approches"][approche]
        # Le planning respecte les préférences DURES traduites, et le vérificateur les a comptées.
        assert r["verification"]["valide"]
        trace = lire_trace(r["trace"])
        assert trace["nlp"]["source_preferences"] == "texte" and trace["nlp"]["est_llm"] is False
        assert trace["empreintes"]["preferences_sha256"] == emp["preferences_sha256"]


def test_coherence_preferences_traduites_et_reference(sortie_texte, tmp_path):
    """Jeu « generateur » : mêmes contraintes (type, dureté, cible) que la référence.

    La FORCE peut différer (le générateur la tire au hasard, la baseline la déduit
    du texte) : elle change les poids de l'objectif, donc parfois le planning.
    On vérifie donc l'égalité hors force, et la validité contre la référence.
    """
    racine, txt = sortie_texte
    ref = executer("petite", 42, ["cpsat", "contract_net"], racine=tmp_path, afficher=False)
    verifier_meme_instance(ref, txt)
    inst = charger_instance(racine / txt["empreintes"]["instance_fichier"])

    def sans_force(chemin):
        return sorted((p.enseignant, p.type, p.dure, tuple(p.cible.jours), tuple(p.cible.periodes),
                       tuple(p.cible.creneaux)) for p in charger_preferences(chemin, inst))
    assert sans_force(racine / txt["empreintes"]["preferences_fichier"]) == \
        sans_force(tmp_path / ref["empreintes"]["preferences_fichier"])
    for approche in ("cpsat", "contract_net"):
        assert txt["approches"][approche]["verification_reference"]["valide"]
        assert ref["approches"][approche]["verification"]["valide"]


def test_phrase_rejetee_ne_cree_aucune_contrainte():
    inst, _ = generer("petite", 42)
    inst.enseignants[0].preferences_texte = ["phrase illisible"]
    inst.enseignants[1].preferences_texte = ["phrase valide"]
    for e in inst.enseignants[2:]:
        e.preferences_texte = []
    f = FournisseurFactice({"phrase illisible": "<pas du json>", "phrase valide": json.dumps(VALIDE)})
    prefs, rapport = preferences_depuis_texte(inst, f)
    assert rapport["nb_acceptees"] == 1 and rapport["nb_rejetees"] == 1
    assert rapport["rejetees"][0]["motif"] == "json_invalide"
    assert {p.enseignant for p in prefs} == {inst.enseignants[1].id}
    assert all(p.texte_source != "phrase illisible" for p in prefs)
    # La seule contrainte dure vient de la phrase acceptée, et le solveur la respecte.
    planning = resoudre(inst, prefs, graine=42)
    v = verifier(*en_json(inst, prefs), planning)
    assert v["valide"] and v["preferences_dures"] == {"total": 1, "respectees": 1}


def test_fournisseur_ollama_absent_refuse_proprement():
    with pytest.raises(FournisseurIndisponible):
        fabriquer_fournisseur("ollama", hote="http://127.0.0.1:9")


def test_jeu_gold_reference_et_ambiguites():
    inst, _ = generer("petite", 42)
    inst, ref = appliquer_phrases_gold(inst, 42)
    gold = {g["phrase"]: g for g in lire_json("data/gold/preferences_gold.json")["phrases"]}
    jours = {j["libelle"] for j in inst.jours}
    for e in inst.enseignants:
        g = gold[e.preferences_texte[0]]
        assert all(set(p["jours"]) <= jours for p in g["preferences"])    # pas de jour hors instance
        assert len([p for p in ref if p.enseignant == e.id]) == len(g["preferences"])
    _, rapport = preferences_depuis_texte(inst, FournisseurRegles())
    ambigues = [e for e in inst.enseignants if not gold[e.preferences_texte[0]]["traduisible"]]
    assert rapport["nb_rejetees"] >= len(ambigues)


def test_comparaison_refusee_si_instances_differentes():
    with pytest.raises(InstancesDifferentes):
        verifier_meme_instance({"empreintes": {"instance_sha256": "a"}}, {"empreintes": {"instance_sha256": "b"}})


def test_experience_reproductible_et_complete(tmp_path):
    a = executer_experience(["petite"], [42], ["generateur", "gold"], FournisseurRegles(),
                            racine=tmp_path, afficher=False)
    b = executer_experience(["petite"], [42], ["generateur", "gold"], FournisseurRegles(),
                            racine=tmp_path, afficher=False)
    assert len(a["lignes"]) == 8                        # 2 jeux x 2 sources x 2 méthodes
    assert {(l["jeu_phrases"], l["source_preferences"], l["methode"]) for l in a["lignes"]} == {
        (j, s, m) for j in ("generateur", "gold") for s in ("reference", "texte") for m in ("cpsat", "contract_net")}
    variables = {"temps_s", "run_id"}
    assert [{k: v for k, v in l.items() if k not in variables} for l in a["lignes"]] == \
           [{k: v for k, v in l.items() if k not in variables} for l in b["lignes"]]
    assert a["run_id"] != b["run_id"] and a["avertissement"] and not a["est_llm"]
    for l in a["lignes"]:
        assert l["fournisseur"] == "—" if l["source_preferences"] == "reference" else "NON-LLM" in l["fournisseur"]
    with open(a["chemins"][1], encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 8
