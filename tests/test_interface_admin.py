"""Anciennes pages (masquées dans la navigation, conservées) + tableau de bord et historique actuels.

Tests fonctionnels SANS navigateur (streamlit.testing.AppTest) : ils vérifient la structure, les textes, les
boutons et les données enregistrées, pas le rendu visuel. Stockage opérationnel isolé, traduction par la
baseline à règles.
"""

import hashlib
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from planif import operations as ops  # noqa: E402
from planif.demo import charger_resultats  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app" / "app.py"
PAGES = {"accueil": "Tableau de bord", "planifier": "Planifier les soutenances",
         "plannings": "Plannings", "absences": "Absences imprévues", "historique": "Historique",
         "evaluation": "Évaluation scientifique"}
RES = charger_resultats()
avec_resultats = pytest.mark.skipif(RES["nlp"] is None or RES["perturbation"] is None
                                    or RES["traduction_llm"] is None, reason="fichiers de résultats absents")


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def textes_tableaux(at) -> str:
    """Contenu des tableaux affichés (pages actuelles : historique en tableaux)."""
    return " ".join(d.value.astype(str).to_string() for d in at.dataframe)


def textes_html(at) -> str:
    from html import unescape
    return unescape(" ".join(h.proto.body for h in at.get("html")))


def ouvrir(page: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=240).run()
    at.switch_page(f"vues/{page}.py").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def bouton(at, debut):
    return next(b for b in at.button if b.label.startswith(debut))


def generer_via_page(taille="moyenne", absence=None) -> AppTest:
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value(taille).run()
    at.slider(key="plan_limite").set_value(5.0).run()
    if absence:
        ens, jour, debut, fin = absence
        at.selectbox(key="ind_ens").set_value(ens)
        at.selectbox(key="ind_jour").set_value(jour)
        at.selectbox(key="ind_debut").set_value(debut)
        at.selectbox(key="ind_fin").set_value(fin)
        bouton(at, "Ajouter l'indisponibilité").click().run()
    bouton(at, "Générer le planning").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def choisir_version(at, methode):
    """Page Plannings : version initiale de la méthode (sélection par libellé affiché)."""
    sb = at.selectbox(key="pl_version")
    lettre = "A — CP-SAT" if methode == "cpsat" else "B — Contract Net"
    sb.select_index(next(i for i, o in enumerate(sb.options) if o.startswith("Version initiale") and lettre in o)).run()


# ----------------------------------------------------------------- navigation
@pytest.mark.parametrize("page", list(PAGES))
def test_navigation(page):
    assert [t.value for t in ouvrir(page).title] == [PAGES[page]]


def test_point_d_entree_sans_historique():
    at = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception and at.title[0].value == "Tableau de bord"
    assert any("Pour commencer" in m.value for m in at.markdown)              # premiers pas, pas de faux chiffres
    assert not at.metric                                                      # pas d'indicateurs décoratifs
    assert any("Aucun planning retenu" in i.value for i in at.info)


# ----------------------------------------------------------------- planifier
def test_parcours_complet_avec_absence_horaire_respectee():
    """Scénario demandé : 30 soutenances, E03 indisponible mardi de 10:00 à 11:30."""
    at = generer_via_page("moyenne", ("E03", "J2", "10:00", "11:30"))
    exes = ops.lister_executions()
    assert len(exes) == 1
    e = exes[0]
    assert e["modele_temporel"] == "v2-30min"
    assert ops.indisponibilites_initiales_de(e) == [{"enseignant": "E03", "jour": "J2", "periode": "horaire", "debut": "10:00",
                              "fin": "11:30", "creneaux": ["J2-C4", "J2-C5", "J2-C6"]}]   # 10:00, 10:30, 11:00
    assert any("Planning généré avec succès" in s.value for s in at.success)
    inst = ops.charger_instance(e["instance_sha"])
    jury = {s.id: s.jury for s in inst.soutenances}
    for m in ("cpsat", "contract_net"):                                       # les deux méthodes
        p = ops.charger_planning(e["plannings"][m])
        assert p["verification"]["valide"]
        assert not {a["creneau"] for a in p["planning"]["affectations"] if "E03" in jury[a["soutenance"]]} \
            & {"J2-C4", "J2-C5", "J2-C6"}
    assert not any(m.label == "Messages échangés" for m in at.metric)         # comparaison : page Plannings
    at.run()                                                                   # rafraîchissement : pas de relance
    bouton(at, "Générer le planning").click().run()                           # identique : pas de doublon
    assert len(ops.lister_executions()) == 1


def test_absence_impossible_affiche_aucun_planning_valide():
    at = generer_via_page("petite", ("E01", "J1", "08:30", "17:00"))
    assert any("Impossible de générer un planning valide avec les contraintes actuelles" in e.value
               for e in at.error)
    assert not at.success and not any(b.label == "Définir comme planning de référence" for b in at.button)
    assert not at.get("html") or not any("pfa-cal" in h.proto.body for h in at.get("html"))   # rien d'affiché


def test_suppression_d_une_absence_avant_generation():
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("petite").run()
    bouton(at, "Ajouter l'indisponibilité").click().run()
    assert len(ops.lister_indisponibilites_initiales("petite", 42)) == 1
    bouton(at, "Supprimer").click().run()
    assert ops.lister_indisponibilites_initiales("petite", 42) == []


def test_preferences_avancees_validation_humaine_et_rejet():
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("petite").run()
    at.toggle(key="plan_prefs_avancees").set_value(True).run()
    at.radio(key="pref_traducteur").set_value("regles").run()
    at.text_input(key="pref_phrase").set_value("Je voudrais la salle 3.")
    bouton(at, "Traduire").click().run()
    s = ops.etat_preferences("petite", 42)["saisies"][0]
    assert s["statut"] == "rejetee" and s["preferences"] == []                 # rejet : aucune contrainte
    at.text_input(key="pref_phrase").set_value("Je suis absent le lundi matin.")
    bouton(at, "Traduire").click().run()
    inst, gen = ops.instance("petite", 42)
    assert ops.preferences_autorisees("petite", 42, inst, gen)[1]["saisies_confirmees"] == 0   # en attente
    bouton(at, "Confirmer").click().run()
    assert not at.exception
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    assert resume["saisies_confirmees"] == 1 and len(prefs) == len(gen) + 1


# ----------------------------------------------------------------- replanification
def test_replanification_manuelle_parent_intact(stockage_isole):
    generer_via_page("moyenne")
    e = ops.lister_executions()[0]
    at = ouvrir("absences")
    assert not any(b.label == "Replanifier" for b in at.button)               # aucun choix automatique
    parent_id = e["plannings"]["contract_net"]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    at.selectbox(key="abs_plan").set_value(parent_id).run()
    inst = ops.charger_instance(e["instance_sha"])
    parent = ops.charger_planning(parent_id)
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    at.selectbox(key="rep_ens").set_value(ens).run()
    at.selectbox(key="rep_jour").set_value(jour).run()
    at.selectbox(key="rep_debut").set_value("14:00").run()
    at.selectbox(key="rep_fin").set_value("15:30").run()
    at.slider(key="rep_limite").set_value(5.0).run()
    bouton(at, "Replanifier").click().run()
    assert not at.exception, [x.value for x in at.exception]
    reps = ops.lister_executions("replanification")
    assert len(reps) == 1 and reps[0]["planning_parent"] == parent_id
    assert (reps[0]["perturbation"]["debut"], reps[0]["perturbation"]["fin"]) == ("14:00", "15:30")
    assert len(reps[0]["perturbation"]["creneaux"]) == 3                       # 14:00, 14:30, 15:00
    assert hashlib.sha256((stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()).digest() == \
        hashlib.sha256(octets).digest()
    assert {ops.charger_planning(p)["parent"] for p in reps[0]["plannings"].values()} == {parent_id}
    assert any(("Nouveau planning valide" in s.value) for s in at.success) or \
        any("Impossible de replanifier" in x.value for x in at.error)


# ----------------------------------------------------------------- historique
def test_historique_consulter_apres_redemarrage():
    inst, gen = ops.instance("petite", 42)
    prefs, resume = ops.preferences_autorisees("petite", 42, inst, gen)
    e = ops.creer_execution("petite", 42, prefs, resume, limite_deterministe=5)
    at = ouvrir("historique")                                                  # nouvelle session = redémarrage
    assert at.selectbox(key="hx_exe").value == e["id"]                         # session retrouvée
    assert "15" in textes_tableaux(at)
    at.switch_page("vues/plannings.py").run()
    for m in ("cpsat", "contract_net"):
        choisir_version(at, m)
        at.segmented_control(key=f"vue_pl_{e['plannings'][m]}").set_value("Liste détaillée").run()
        df = next(d.value for d in at.dataframe if "Jury" in d.value.columns)
        assert len(df) == 15 and "Sujet" in df.columns


# ----------------------------------------------------------------- espace scientifique
@avec_resultats
def test_espace_scientifique_limite_nlp_et_infaisables():
    at = ouvrir("evaluation")
    rappel = RES["traduction_llm"]["metriques"]["rappel_contraintes_dures"]
    assert f"{rappel:.0%}" in " ".join(h.proto.body for h in at.get("html"))
    assert any("validation humaine" in m.value.lower() for m in at.markdown)
    impossibles = sum(l["instance_perturbee_realisable"] is False for l in RES["perturbation"]["lignes"]
                      if l["methode"] == "cpsat")
    assert any(f"{impossibles} scénario(s)" in c.value and "impossibles" in c.value for c in at.caption)
    assert not any("results/experiences" in x.value for x in [*at.info, *at.caption, *at.markdown])   # pas de chemins
    assert ops.lister_executions() == []                                      # consulter ne crée rien


# ----------------------------------------------------------------- correctifs v2 (replanification, dates, modèles)
def replanifier_via_page(plan_id, ens, jour, debut, fin) -> AppTest:
    at = ouvrir("absences")
    at.selectbox(key="abs_plan").set_value(plan_id).run()
    at.selectbox(key="rep_ens").set_value(ens).run()
    at.selectbox(key="rep_jour").set_value(jour).run()
    at.selectbox(key="rep_debut").set_value(debut).run()
    at.selectbox(key="rep_fin").set_value(fin).run()
    at.slider(key="rep_limite").set_value(5.0).run()
    bouton(at, "Replanifier").click().run()
    assert not at.exception, [x.value for x in at.exception]
    return at


def test_replanification_impossible_message_simple_et_details_repliés(stockage_isole):
    generer_via_page("moyenne")
    e = ops.lister_executions()[0]
    parent_id = e["plannings"][ops.planning_propose(e)]
    octets = (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes()
    at = replanifier_via_page(parent_id, "E01", "J1", "08:30", "17:00")
    assert any("Impossible de replanifier" in x.value for x in at.error)
    texte = " ".join(m.value for m in at.markdown)
    assert "Étudiant 001" in texte and "préférence stricte" in texte and "absent lundi toute la journée" in texte
    assert not any("Nouveau planning valide" in s.value for s in at.success)   # jamais présenté comme valide
    assert any(x.label == "Détails techniques" for x in at.expander)
    assert (stockage_isole / "plannings" / f"{parent_id}.json").read_bytes() == octets


def test_replanification_realisable_affiche_les_deplacements(stockage_isole):
    generer_via_page("moyenne", ("E03", "J2", "10:00", "11:30"))
    e = ops.lister_executions()[0]
    parent_id = e["plannings"][ops.planning_propose(e)]
    parent = ops.charger_planning(parent_id)
    inst = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours if x.id != "E03"
                     and ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    at = replanifier_via_page(parent_id, ens, jour, "14:00", "15:30")
    assert any("Nouveau planning valide" in s.value for s in at.success)
    df = next(d.value for d in at.dataframe if "Ancien créneau" in d.value.columns)
    assert list(df.columns) == ["Étudiant", "Ancien créneau", "Nouveau créneau", "Nouvel intitulé", "Salle"]
    assert all("–" in v and "/20" in v for v in df["Nouveau créneau"])        # « Lundi 14/12/2026 16:00–16:30 »
    assert all(v.startswith("Soutenance — ") for v in df["Nouvel intitulé"])
    rep = ops.lister_executions("replanification")[0]
    enfant = ops.charger_planning(rep["plannings"][ops.planning_propose(rep)])
    jury = {s.id: s.jury for s in inst.soutenances}
    assert not {a["creneau"] for a in enfant["planning"]["affectations"] if ens in jury[a["soutenance"]]} \
        & set(rep["perturbation"]["creneaux"])                               # l'absence est respectée


def test_anciens_plannings_1h_non_proposes_en_replanification(monkeypatch):
    from planif.temps import V1_60MIN, V2_30MIN
    monkeypatch.setattr(ops, "MODELE", V1_60MIN)                             # un enregistrement « ancien modèle »
    inst, gen = ops.instance("petite", 2026)
    prefs, resume = ops.preferences_autorisees("petite", 2026, inst, gen)
    v1 = ops.creer_execution("petite", 2026, prefs, resume, limite_deterministe=5)
    monkeypatch.setattr(ops, "MODELE", V2_30MIN)
    assert ops.modele_execution(v1) == "v1-60min"
    at = ouvrir("absences")
    assert not any(s.key == "abs_plan" for s in at.selectbox)               # rien de proposable
    assert any("Aucun planning valide" in i.value for i in at.info)
    assert any("créneaux d'1 h" in c.value for c in at.caption)
    inst2, gen2 = ops.instance("petite", 2026)
    prefs2, resume2 = ops.preferences_autorisees("petite", 2026, inst2, gen2)
    v2 = ops.creer_execution("petite", 2026, prefs2, resume2, limite_deterministe=5)
    at = ouvrir("absences")
    options = at.selectbox(key="abs_plan").options
    assert len(options) == 2 and all("Planning du" in o for o in options)
    assert not set(v1["plannings"].values()) & {o for o in options}
    at = ouvrir("historique")
    assert len(at.selectbox(key="hx_exe").options) == 2                        # anciens enregistrements lisibles
    at.selectbox(key="hx_exe").set_value(v1["id"]).run()
    assert any("Ancien modèle" in c.value for c in at.caption) and not at.exception


def test_dates_lisibles_jamais_tronquees():
    import sys
    sys.path.insert(0, str(APP.parent))
    from ui.composants import date_lisible
    assert date_lisible("2026-12-10T04:17:48") == "10/12/2026 à 04:17"
    assert date_lisible("2026-12-10") == "10/12/2026" and date_lisible("") == "—"


def test_intitules_dates_visibles_dans_l_interface():
    from datetime import date
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("moyenne").run()
    at.date_input(key="plan_date").set_value(date(2026, 12, 10)).run()      # un jeudi : accepté
    assert not at.error and not bouton(at, "Générer le planning").disabled
    assert any("du Jeudi 10/12/2026 au Lundi 14/12/2026" in c.value for c in at.caption)   # jours ouvrés
    at.date_input(key="plan_date").set_value(date(2026, 12, 14)).run()
    assert any("du Lundi 14/12/2026 au Mercredi 16/12/2026" in c.value for c in at.caption)
    at.slider(key="plan_limite").set_value(5.0).run()
    bouton(at, "Générer le planning").click().run()
    assert not at.exception, [x.value for x in at.exception]
    html = next(h.proto.body for h in at.get("html") if "pfa-cal" in h.proto.body)
    assert "Soutenance — Mardi 15/12/2026" in html and "Projet" not in html and "(encadrant)" in html
    e = ops.lister_executions()[0]
    at.segmented_control(key=f"vue_plan_{e['id']}").set_value("Liste détaillée").run()
    df = next(d.value for d in at.dataframe if "Intitulé" in d.value.columns)
    assert {"Intitulé", "Date", "Jour", "Début", "Fin", "Étudiant(s)", "Jury", "Salle"} <= set(df.columns)
    at = ouvrir("historique")
    assert "du lundi 14/12/2026 au mercredi 16/12/2026 (3 dates)" in textes_tableaux(at)
    at.switch_page("vues/plannings.py").run()
    for m in ("cpsat", "contract_net"):
        choisir_version(at, m)
        html = next(h.proto.body for h in at.get("html") if "pfa-cal" in h.proto.body)
        assert html.count('class="carte') == 30 and "Soutenance — Lundi 14/12/2026" in html, m

# ----------------------------------------------------------------- architecture en 6 rubriques
def test_tableau_de_bord_en_attente_puis_reference_choisie_dans_plannings():
    generer_via_page("moyenne")
    at = ouvrir("accueil")
    assert any("Aucun planning retenu" in i.value for i in at.info)            # pas encore de référence
    assert any("choisissez le planning à retenir" in w.value for w in at.warning)   # alerte
    assert not at.get("html") or not any("pfa-cal" in h.proto.body for h in at.get("html"))   # pas de calendrier
    e = ops.lister_executions()[0]
    at = ouvrir("plannings")
    assert any(m.label == "Messages échangés" for m in at.metric)              # comparaison A / B ici
    assert {"A — optimisation globale (CP-SAT)", "B — négociation entre agents (Contract Net)"} <= \
        {c.split(" ★")[0] for d in at.dataframe for c in d.value.columns}
    bouton(at, "Définir comme planning de référence").click().run()
    propose = e["plannings"][ops.planning_propose(e)]
    assert ops.planning_reference() == propose
    at = ouvrir("accueil")
    assert any(":green-badge[:material/verified: Valide]" in m.value for m in at.markdown)
    assert any("30 soutenances" in m.value for m in at.markdown)
    at = ouvrir("absences")                                                   # référence présélectionnée
    assert at.selectbox(key="abs_plan").value == propose


def test_absence_deja_couverte_pas_de_replanification():
    generer_via_page("moyenne", ("E03", "J2", "10:00", "11:30"))              # indisponibilité INITIALE
    e = ops.lister_executions()[0]
    ops.definir_reference(e["plannings"][ops.planning_propose(e)])
    at = ouvrir("absences")
    at.selectbox(key="rep_ens").set_value("E03").run()
    at.selectbox(key="rep_jour").set_value("J2").run()
    at.selectbox(key="rep_debut").set_value("10:00").run()
    at.selectbox(key="rep_fin").set_value("11:30").run()
    assert any("déjà prise en compte" in w.value for w in at.warning)
    assert bouton(at, "Replanifier").disabled
    assert ops.lister_executions("replanification") == []


def test_replanification_puis_confirmation_de_la_nouvelle_reference(stockage_isole):
    generer_via_page("moyenne")
    e = ops.lister_executions()[0]
    parent_id = e["plannings"][ops.planning_propose(e)]
    ops.definir_reference(parent_id)
    parent = ops.charger_planning(parent_id)
    inst = ops.charger_instance(parent["instance_sha"])
    ens, jour = next((x.id, j["id"]) for x in inst.enseignants for j in inst.jours
                     if ops.soutenances_touchees(parent, inst, x.id, j["id"], debut="14:00", fin="15:30"))
    at = replanifier_via_page(parent_id, ens, jour, "14:00", "15:30")
    assert any("Nouveau planning valide" in s.value for s in at.success)
    assert ops.planning_reference() == parent_id                              # pas de changement automatique
    assert any(m.label == "Messages échangés" for m in at.metric)              # 6. comparaison
    bouton(at, "Définir comme planning de référence").click().run()
    rep = ops.lister_executions("replanification")[0]
    assert ops.planning_reference() == rep["plannings"][ops.planning_propose(rep)]
    at = ouvrir("historique")
    assert "★" in textes_tableaux(at)                                          # session du planning retenu

# ----------------------------------------------------------------- assistant de résolution des conflits
def test_assistant_conflits_tester_abandonner_enregistrer(stockage_isole):
    at = generer_via_page("moyenne", ("E01", "J1", "08:30", "11:30"))      # conflit de l'Étudiant 001
    assert any("Impossible de générer" in x.value for x in at.error)
    assert any("Comment résoudre ce problème" in h.proto.body for h in at.get("html"))
    assert {"Soutenances demandées", "Soutenances bloquées", "Planifiables ensemble"} <= {m.label for m in at.metric}
    assert any("Assouplir la préférence stricte de Enseignant 01" in m.value for m in at.markdown)
    avant = {p.name: p.read_bytes() for p in stockage_isole.rglob("*.json")}
    bouton(at, "Tester cette solution").click().run()                          # 1re piste : préférence
    assert not at.exception, [x.value for x in at.exception]
    assert any("Solution valide trouvée avec cette variante" in s.value for s in at.success)
    assert any("stricte → souple" in m.value for m in at.markdown)
    assert {p.name: p.read_bytes() for p in stockage_isole.rglob("*.json")} == avant   # copie temporaire
    bouton(at, "Abandonner cette variante").click().run()
    assert not any("Solution valide trouvée" in s.value for s in at.success)
    assert {p.name: p.read_bytes() for p in stockage_isole.rglob("*.json")} == avant
    bouton(at, "Tester cette solution").click().run()
    bouton(at, "Enregistrer la variante").click().run()                       # sans confirmation : refusé
    assert any("Indiquez la confirmation" in w.value for w in at.warning)
    assert len(ops.lister_executions()) == 1
    at.text_input(key="conf_PROP-1").set_value("Accord de l'Enseignant 01 par courriel")
    at.checkbox(key="accord_PROP-1").check()
    bouton(at, "Enregistrer la variante").click().run()
    assert not at.exception, [x.value for x in at.exception]
    exes = ops.lister_executions()
    assert len(exes) == 2 and exes[0]["variante"] and ops.planning_propose(exes[0])
    assert any("Planning généré avec succès" in s.value for s in at.success)
    at = ouvrir("historique")                                                  # dernière exécution affichée
    assert "Ajustement validé" in textes_tableaux(at) and "courriel" in textes_tableaux(at)

def test_tableau_des_preferences_affiche_l_assouplissement():
    inst, gen = ops.instance("moyenne", 42)
    stricte = next(p for p in gen if p.dure)
    ops.assouplir_preference("moyenne", 42, f"gen:{stricte.id}", "Accord écrit de l'enseignant")
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("moyenne").run()
    at.toggle(key="plan_prefs_avancees").set_value(True).run()
    df = next(d.value for d in at.dataframe if "Nature" in d.value.columns)
    ligne = df[df["ID"] == stricte.id].iloc[0]
    assert ligne["Nature"] == "Assouplie (stricte à l'origine)" and "Accord écrit" in ligne["Remarque"]
    assert set(df["Nature"]) <= {"Stricte", "Souple", "Assouplie (stricte à l'origine)"}

def test_ajustements_valides_consultables_et_annulables_dans_planifier():
    from planif import variantes as va
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    a = ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", "J1", debut="08:30", fin="11:30")
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, indisponibilites_initiales=[a])
    p = next(x for x in va.analyser("moyenne", 42, e)["propositions"] if x["type"] == "assouplir_preference")
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=5)
    r = va.enregistrer("moyenne", 42, [p["modification"]], "Accord de l'Enseignant 01", t, e, None, 5)
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("moyenne").run()
    assert any(x.label.startswith("Ajustements validés (1 en vigueur") for x in at.expander)
    assert any("Accord de l'Enseignant 01" in c.value for c in at.caption)
    nb = len(ops.lister_executions())
    at.text_input(key=f"motif_{r['variante']['id']}").set_value("Accord retiré")
    bouton(at, "Annuler cet ajustement").click().run()
    assert not at.exception, [x.value for x in at.exception]
    assert len(va.lister_annulations()) == 1 and len(ops.lister_executions()) == nb       # pas de régénération
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("moyenne").run()
    assert any(x.label.startswith("Ajustements validés (0 en vigueur, 1 annulé") for x in at.expander)

def test_historique_trace_les_decisions_humaines():
    from planif import variantes as va
    inst, gen = ops.instance("moyenne", 42)
    prefs, resume = ops.preferences_autorisees("moyenne", 42, inst, gen)
    a = ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E01", "J1", debut="08:30", fin="11:30")
    e = ops.creer_execution("moyenne", 42, prefs, resume, limite_deterministe=5, indisponibilites_initiales=[a])
    p = next(x for x in va.analyser("moyenne", 42, e)["propositions"] if x["type"] == "assouplir_preference")
    t = va.tester("moyenne", 42, [p["modification"]], e, limite_deterministe=5)
    r = va.enregistrer("moyenne", 42, [p["modification"]], "Accord de l'Enseignant 01", t, e, None, 5)
    ops.definir_reference(r["execution"]["plannings"][ops.planning_propose(r["execution"])])
    va.annuler(r["variante"]["id"], "Accord retiré")
    souple = next(x for x in gen if not x.dure)
    ops.definir_generateur_actif("moyenne", 42, souple.id, False)
    at = ouvrir("historique")
    journal = next(d.value for d in at.dataframe if "Décision" in d.value.columns)
    textes = " ".join(journal["Décision"]) + " " + " ".join(journal["Détail"])
    for attendu in ("Planning retenu (", "Ajustement validé", "Ajustement annulé",
                    f"Préférence {souple.id} (souple) désactivée", "Motif : Accord retiré"):
        assert attendu in textes, attendu
    assert len(journal) == 4

def test_plannings_vue_par_jour_filtre_salle_et_export_csv():
    from datetime import date
    inst, gen = ops.instance("grande", 42)
    prefs, resume = ops.preferences_autorisees("grande", 42, inst, gen)
    e = ops.creer_execution("grande", 42, prefs, resume, limite_deterministe=3, date_debut=date(2026, 12, 14))
    plan_id = e["plannings"]["contract_net"]
    plan = ops.charger_planning(plan_id)
    ops.definir_reference(plan_id)
    at = ouvrir("plannings")
    html = next(h.proto.body for h in at.get("html") if "pfa-cal" in h.proto.body)
    assert html.count('class="carte') == 60
    at.segmented_control(key=f"jour_pl_{plan_id}").set_value("J2").run()
    html = next(h.proto.body for h in at.get("html") if "pfa-cal" in h.proto.body)
    jour_de = {c.id: c.jour for c in inst.creneaux}
    attendu = sum(1 for a in plan["planning"]["affectations"] if jour_de[a["creneau"]] == "J2")
    assert html.count('class="carte') == attendu and "<th>Mardi 15/12/2026</th>" in html and "Lundi 14/12" not in html
    at.multiselect(key=f"salles_pl_{plan_id}").set_value(["R1"]).run()
    html = next(h.proto.body for h in at.get("html") if "pfa-cal" in h.proto.body)
    attendu_r1 = sum(1 for a in plan["planning"]["affectations"] if jour_de[a["creneau"]] == "J2" and a["salle"] == "R1")
    assert html.count('class="carte') == attendu_r1 and "Salle 2" not in html
    at.segmented_control(key=f"vue_pl_{plan_id}").set_value("Liste détaillée").run()
    df = next(d.value for d in at.dataframe if "Intitulé" in d.value.columns)
    assert len(df) == attendu_r1 and set(df["Salle"]) == {"Salle 1"}
    assert any(b.label.startswith("Exporter la liste affichée") for b in at.get("download_button"))

@avec_resultats
def test_evaluation_signale_les_deux_modeles_temporels_et_les_limites():
    at = ouvrir("evaluation")
    assert any("Créneaux de 60 minutes, contre 30" in c.value for c in at.caption)
    assert any("journée entière" in c.value for c in at.caption)                # hypothèse de la perturbation

# ----------------------------------------------------------------- session datée librement, préférences lisibles
def test_date_week_end_decalee_et_jours_feries_signales():
    from datetime import date
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("grande").run()
    at.date_input(key="plan_date").set_value(date(2026, 12, 26)).run()      # samedi
    assert any("samedi 26/12/2026" in i.value and "lundi 28/12/2026" in i.value for i in at.info)
    assert any("du Lundi 28/12/2026 au Vendredi 01/01/2027" in c.value and "jours fériés" in c.value
               for c in at.caption)
    at.date_input(key="plan_date").set_value(date(2026, 12, 24)).run()      # jeudi
    assert any("du Jeudi 24/12/2026 au Mercredi 30/12/2026" in c.value for c in at.caption)
    assert at.selectbox(key="ind_jour").options[:2] == ["Jeudi 24/12/2026", "Vendredi 25/12/2026"]


def test_indisponibilite_hors_session_signalee_jamais_supprimee():
    from datetime import date
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("petite").run()
    at.date_input(key="plan_date").set_value(date(2026, 12, 24)).run()      # jeudi 24, vendredi 25
    at.selectbox(key="ind_ens").set_value("E01")
    at.selectbox(key="ind_jour").set_value("J2")
    bouton(at, "Ajouter l'indisponibilité").click().run()
    assert ops.lister_indisponibilites_initiales("petite", 42)[0]["date_jour"] == "2026-12-25"
    at.date_input(key="plan_date").set_value(date(2026, 12, 28)).run()      # lundi 28, mardi 29
    assert any("en dehors de la session choisie" in w.value for w in at.warning)
    assert len(ops.lister_indisponibilites_initiales("petite", 42)) == 1


def test_tableau_des_preferences_phrase_regle_categorie():
    from datetime import date
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("grande").run()
    at.date_input(key="plan_date").set_value(date(2026, 12, 24)).run()
    at.toggle(key="plan_prefs_avancees").set_value(True).run()
    df = next(d.value for d in at.dataframe if "Règle appliquée" in d.value.columns)
    assert {"Phrase d'origine", "Catégorie", "Règle appliquée", "Nature", "Remarque"} <= set(df.columns)
    assert not (df["Règle appliquée"] == "—").any()
    regroup = df[df["Catégorie"] == "Regroupement"]
    assert len(regroup) and regroup["Règle appliquée"].str.startswith("Regrouper ses soutenances").all()
    assert df["Remarque"].str.contains("phrase à 2 règles").any()
    assert any("Préférence stricte" in h.proto.body for h in at.get("html"))     # explication visible


def test_correction_d_une_preference_par_l_interface():
    at = ouvrir("planifier")
    at.selectbox(key="plan_taille").set_value("moyenne").run()
    at.toggle(key="plan_prefs_avancees").set_value(True).run()
    pid = at.selectbox(key="cor_choix_moyenne").value
    at.toggle(key=f"cor_{pid}_d").set_value(True)
    at.text_input(key=f"cor_motif_{pid}").set_value("Accord écrit de l'enseignant")
    bouton(at, "Enregistrer la correction").click().run()
    assert not at.exception, [x.value for x in at.exception]
    c = ops.etat_preferences("moyenne", 42)["corrections"][0]
    assert c["preference"] == pid and c["regle_corrigee"]["dure"] and c["confirmation"].startswith("Accord")
    at.text_input(key=f"ann_motif_{c['id']}").set_value("Erreur")
    bouton(at, "Annuler la correction").click().run()
    assert ops.etat_preferences("moyenne", 42)["corrections"][0]["annulation"]["motif"] == "Erreur"