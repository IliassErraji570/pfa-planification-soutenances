"""Fonctions de planif/demo.py utilisées par l'application (sans Streamlit, sans Ollama).

Les anciennes fonctions de démonstration (instance_demo, traduire_phrase, preparer_preferences,
tableau_planning, grille_planning, demo_perturbation, charger_comparaison_modeles, tailles) n'étaient plus
appelées que par ce fichier : elles ont été retirées. Les comportements qu'elles couvraient sont vérifiés
ci-dessous directement avec les modules utilisés par l'application (traducteur, planifier, indicateurs).
"""

import json

from planif.demo import charger_resultats, indicateurs, obtenir_fournisseur, planifier
from planif.generateur import generer
from planif.nlp.fournisseurs import FournisseurFactice, FournisseurRegles
from planif.nlp.traducteur import JourHorsInstance, Traducteur, vers_preferences


def traduire(phrase, fournisseur, inst, enseignant="E01"):
    r = Traducteur(fournisseur).traduire(phrase)
    return r, (vers_preferences(r, enseignant, inst, prochain_id=900) if r.acceptee else [])


def test_traduction_acceptee_rejetee_et_jour_hors_instance():
    inst, _ = generer("petite", 42)
    r, prefs = traduire("Je suis absent le lundi matin.", FournisseurRegles(), inst)
    assert r.acceptee and prefs[0].dure and prefs[0].cible.jours == ["J1"]
    r, prefs = traduire("Je voudrais la salle 3.", FournisseurRegles(), inst)
    assert not r.acceptee and prefs == []
    r = Traducteur(FournisseurRegles()).traduire("Pas le vendredi.")          # petite : lundi, mardi
    try:
        vers_preferences(r, "E01", inst)
        assert False, "jour hors instance accepté"
    except JourHorsInstance:
        pass


def test_phrase_traduite_utilisee_par_les_deux_methodes():
    inst, ref = generer("petite", 42)
    _, ajout = traduire("Je suis absent le lundi matin.", FournisseurRegles(), inst)
    prefs = list(ref) + ajout
    for k, p in enumerate(prefs, start=1):
        p.id = f"P{k:03d}"
    for methode in ("cpsat", "contract_net"):
        ind = indicateurs(planifier(inst, prefs, methode, limite_deterministe=5))
        assert ind["valide"] and ind["dures"]["respectees"] == ind["dures"]["total"] >= 1


def test_contrainte_irrealisable_signalee_sans_chiffre_trompeur():
    inst, ref = generer("petite", 42)
    _, ajout = traduire("Je suis absent le lundi.", FournisseurRegles(), inst)
    prefs = list(ref) + ajout
    for k, p in enumerate(prefs, start=1):
        p.id = f"P{k:03d}"
    ind = indicateurs(planifier(inst, prefs, "cpsat", limite_deterministe=5))
    assert ind["statut_solveur"] == "INFEASIBLE" and not ind["valide"] and ind["placees"] == 0
    # Pas de satisfaction ni de score affichés pour un planning vide (sinon « 100 % » trompeur).
    assert ind["taux_souples"] is None and ind["score_Z"] is None


def test_sortie_illisible_rejetee_sans_contrainte():
    inst, _ = generer("petite", 42)
    r, prefs = traduire("n'importe quoi", FournisseurFactice({}, defaut="pas du json"), inst)
    assert not r.acceptee and r.motif == "json_invalide" and prefs == []


def test_ollama_absent_message_explicite(monkeypatch):
    import planif.demo as demo
    monkeypatch.setattr(demo, "fabriquer_fournisseur", lambda *a, **k: (_ for _ in ()).throw(
        demo.FournisseurIndisponible("x")))
    f, msg = obtenir_fournisseur("ollama")
    assert f is None and "Ollama" in msg
    f, msg = obtenir_fournisseur("regles")
    assert f is not None and "NON-LLM" in msg


def test_chargement_des_resultats_tolere_les_fichiers_manquants(tmp_path):
    vide = charger_resultats(tmp_path)
    assert vide["nlp"] is None and vide["perturbation"] is None and vide["gold"] is None
    (tmp_path / "results" / "experiences").mkdir(parents=True)
    (tmp_path / "results" / "experiences" / "2026_x_experience_nlp_a.json").write_text(
        json.dumps({"est_llm": False}), encoding="utf-8")
    assert charger_resultats(tmp_path)["nlp"] is None           # baseline non-LLM jamais prise pour un LLM
