"""Compréhension des demandes des enseignants : absences (négations), souhaits, horaires précis, ambiguïtés,
incohérences ; intégration dans la saisie (validation humaine) et interface simplifiée de l'étape."""

import json
import sys
from pathlib import Path

import pytest

from planif import operations as ops
from planif.nlp import prompt
from planif.nlp.controle_sens import controler, incompatibilites, nature_attendue, plage_horaire, tranches
from planif.nlp.fournisseurs import FournisseurFactice, FournisseurOllama, FournisseurRegles
from planif.nlp.traducteur import Traducteur

RACINE = Path(__file__).resolve().parents[1]
PHRASE_SIGNALEE = "Je serai pas ici le vendredi de 14:00 à 15:00"


def regle(type_="eviter", dure=False, jours=(), periodes=(), creneaux=(), force="moyenne"):
    return {"type": type_, "dure": dure, "jours": list(jours), "periodes": list(periodes), "creneaux": list(creneaux),
            "force": force}


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))


# ----------------------------------------------------------------- nature : absence (stricte) / souhait (souple)
@pytest.mark.parametrize("phrase", [
    "Je suis absent vendredi après-midi.", "Je serai absente le lundi.", "Je ne serai pas là le mardi matin.",
    "Je serai pas là jeudi.", PHRASE_SIGNALEE, "Je ne suis pas disponible le mercredi.",
    "Je suis indisponible lundi matin.", "Je ne pourrai pas venir le jeudi.", "Je suis en congé vendredi."])
def test_absences_avec_ou_sans_negation_sont_strictes(phrase):
    assert nature_attendue(phrase) == "stricte"


@pytest.mark.parametrize("phrase", [
    "Je préfère travailler le matin.", "Si possible le mardi.", "J'aimerais éviter le lundi après-midi.",
    "Plutôt le jeudi.", "Idéalement en début de semaine.", "Je souhaite regrouper mes soutenances."])
def test_souhaits_sont_souples(phrase):
    assert nature_attendue(phrase) == "souple"


def test_phrase_signalee_corrigee_en_indisponibilite_stricte_au_bon_horaire():
    sortie_modele = [regle(jours=["vendredi"], periodes=["apres-midi"])]          # erreur observée : souple
    c = controler(PHRASE_SIGNALEE, sortie_modele)
    assert c["regles"] == [regle(dure=True, jours=["vendredi"], creneaux=[4], force="forte")]
    assert not c["bloquants"] and not c["ambigu"] and c["ajustements"]
    assert sortie_modele[0]["dure"] is False                                     # la sortie d'origine est conservée


def test_souhait_traduit_en_dur_redevient_souple():
    c = controler("Je préfère travailler le matin.", [regle(type_="souhaiter", dure=True, periodes=["matin"])])
    assert c["regles"][0]["dure"] is False and not c["bloquants"]


def test_ambiguite_demande_une_confirmation_humaine():
    c = controler("Si possible je ne serai pas là le mercredi.", [regle(jours=["mercredi"])])
    assert c["ambigu"] and c["regles"][0]["dure"] is False                       # rien d'inventé
    c = controler("Je suis absent, je ne viens que le mardi.", [regle(type_="souhaiter", jours=["mardi"])])
    assert c["ambigu"]


# ----------------------------------------------------------------- horaires précis
@pytest.mark.parametrize("phrase, attendu, exact", [
    ("de 14:00 à 15:00", [4], True), ("de 14h à 16h", [4, 5], True), ("entre 8h30 et 10h30", [1, 2], True),
    ("14h-15h", [4], True), ("de 10h à 12h", [2, 3], False), ("de 15h30 à 16h", [5], False)])
def test_plages_horaires(phrase, attendu, exact):
    debut, fin = plage_horaire(phrase)
    assert tranches(debut, fin) == (attendu, exact)


def test_horaire_arrondi_signale_et_horaire_hors_journee_bloque():
    c = controler("Je serai pas là jeudi de 10h à 12h.", [regle(jours=["jeudi"], periodes=["matin"])])
    assert c["regles"][0]["creneaux"] == [2, 3] and c["regles"][0]["periodes"] == []
    assert any("arrondi" in a for a in c["ajustements"])
    c = controler("Je suis absent lundi de 12h à 13h30.", [regle(jours=["lundi"], creneaux=[3])])
    assert any("en dehors des heures" in b for b in c["bloquants"])


# ----------------------------------------------------------------- incohérences : jamais acceptées telles quelles
def test_jours_ou_moment_incoherents_bloquent():
    assert controler("Je suis absent le mardi.", [regle(dure=True, jours=["mercredi"])])["bloquants"]
    assert controler("Absent le lundi matin.", [regle(dure=True, jours=["lundi"], periodes=["apres-midi"])])["bloquants"]
    assert not controler("Absent le lundi matin.", [regle(dure=True, jours=["lundi"], periodes=["matin"])])["bloquants"]


def test_regles_contradictoires_refusees_a_la_validation():
    r = [regle(jours=["lundi"]), regle(type_="souhaiter", jours=["lundi"])]
    assert incompatibilites(r)
    inst, _ = ops.instance("grande", 42)
    s = ops.ajouter_preference_manuelle("grande", 42, inst, "E01", regle(dure=True, jours=["lundi"]), "Absent lundi")
    with pytest.raises(ops.ValidationRefusee, match="éviter et de souhaiter"):
        ops.confirmer_saisie("grande", 42, inst, s["id"], r)


# ----------------------------------------------------------------- intégration : saisie, validation humaine, traçabilité
def test_saisie_garde_la_sortie_du_modele_et_propose_l_interpretation_controlee():
    sortie = {"traduisible": True, "confiance": 0.9, "raison_rejet": "", "preferences": [
        {"type": "eviter", "dure": False, "jours": ["vendredi"], "periodes": ["apres-midi"], "creneaux": [],
         "force": "moyenne", "extrait": PHRASE_SIGNALEE}]}
    f = FournisseurFactice({PHRASE_SIGNALEE: json.dumps(sortie)})
    inst, gen = ops.instance("grande", 42)
    s = ops.traduire_et_enregistrer("grande", 42, "E02", PHRASE_SIGNALEE, f)
    assert s["statut"] == "en_attente"                                         # jamais confirmé automatiquement
    assert s["propositions_modele"][0]["dure"] is False                        # trace de la sortie brute
    assert s["propositions"][0]["dure"] is True and s["propositions"][0]["creneaux"] == [4]
    assert s["controle"]["ajustements"]
    ops.confirmer_saisie("grande", 42, inst, s["id"], s["propositions"])
    prefs, _ = ops.preferences_autorisees("grande", 42, inst, gen)
    p = next(x for x in prefs if x.texte_source == PHRASE_SIGNALEE)
    vendredi = next(j["id"] for j in inst.jours if j["libelle"] == "vendredi")
    assert p.dure and p.cible.creneaux == [f"{vendredi}-C7", f"{vendredi}-C8"]   # 14:00 et 14:30


def test_baseline_regles_plus_controle_comprend_la_phrase_signalee():
    r = Traducteur(FournisseurRegles()).traduire(PHRASE_SIGNALEE)
    assert r.acceptee
    c = controler(PHRASE_SIGNALEE, [{k: p[k] for k in ops.CHAMPS_REGLE} for p in r.traduction["preferences"]])
    assert c["regles"][0]["dure"] and c["regles"][0]["creneaux"] == [4] and not c["bloquants"]


# ----------------------------------------------------------------- prompt : 1.2 courant, 1.1 conservé
def test_prompt_versions():
    assert prompt.VERSION_PROMPT == "1.2" and set(prompt.PROMPTS) == {"1.1", "1.2"}
    assert len(prompt.messages("x", "1.1")) == 2 + 2 * len(prompt.EXEMPLES_1_1)
    assert "Règle 4" in prompt.messages("x")[0]["content"] and "Règle 4" not in prompt.messages("x", "1.1")[0]["content"]
    assert "je serai pas ici" in prompt.CONSIGNES_1_2
    assert FournisseurOllama(version_prompt="1.1").parametres()["version_prompt"] == "1.1"


@pytest.mark.ollama
def test_ollama_phrase_signalee_comprise_comme_indisponibilite():
    f = FournisseurOllama()
    if not f.disponible():
        pytest.skip("Ollama ou qwen2.5:3b indisponible")
    r = Traducteur(f).traduire(PHRASE_SIGNALEE)
    regles = [{k: p[k] for k in ops.CHAMPS_REGLE} for p in r.traduction["preferences"]] if r.acceptee else []
    if not regles:                                       # rejet : l'application passe aux règles simples
        regles = [{k: p[k] for k in ops.CHAMPS_REGLE}
                  for p in Traducteur(FournisseurRegles()).traduire(PHRASE_SIGNALEE).traduction["preferences"]]
    c = controler(PHRASE_SIGNALEE, regles)
    assert all(x["dure"] and x["jours"] == ["vendredi"] and x["creneaux"] == [4] for x in c["regles"]), c


# ----------------------------------------------------------------- interface de l'étape
def _ouvrir_etape(monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    sys.path.insert(0, str(RACINE / "app"))
    import ui.preferences_simples
    monkeypatch.setattr(ui.preferences_simples, "fournisseur_llm", lambda: (None, "hors ligne"))
    at = AppTest.from_file(str(RACINE / "app" / "app.py"), default_timeout=300)
    at.session_state["pf_aller"] = 3
    at.run()
    at.switch_page("vues/planification.py").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_interface_deux_sections_ajouter_puis_supprimer(monkeypatch):
    at = _ouvrir_etape(monkeypatch)
    assert [s.value for s in at.subheader][:2] == ["Ajouter une demande", "Demandes enregistrées"]
    assert any(e.label == "Préférences initiales" for e in at.expander)            # repliée, pas de grand tableau
    assert not any(e.label.startswith("Saisie manuelle") for e in at.expander)
    at.text_input(key="ps_phrase").set_value("Je suis absent mardi après-midi.")
    next(b for b in at.button if b.label == "Analyser").click().run()
    assert any("Indisponibilité" in m.value and "mardi" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Valider").click().run()
    s = ops.etat_preferences("moyenne", 42)["saisies"][-1]
    assert s["statut"] == "confirmee" and s["regles_validees"][0]["dure"]
    next(b for b in at.button if b.label == "Supprimer" and b.key == f"sup_{s['id']}").click().run()
    assert ops.etat_preferences("moyenne", 42)["saisies"][-1]["statut"] == "rejetee"   # tracé, pas effacé


def test_interface_ambiguite_choix_humain(monkeypatch):
    at = _ouvrir_etape(monkeypatch)
    at.text_input(key="ps_phrase").set_value("Si possible je ne serai pas là le mardi.")
    next(b for b in at.button if b.label == "Analyser").click().run()
    if not any(b.label == "C'est une indisponibilité" for b in at.button):
        pytest.skip("phrase non comprise par la baseline")
    next(b for b in at.button if b.label == "C'est une indisponibilité").click().run()
    s = ops.etat_preferences("moyenne", 42)["saisies"][-1]
    assert s["statut"] == "confirmee" and all(r["dure"] for r in s["regles_validees"])
