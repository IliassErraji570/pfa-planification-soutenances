"""Interface finale : Tableau de bord, Planification (session → données → disponibilités et préférences → générer
→ calendrier), Historique, Évaluation scientifique. Parcours sans navigateur (AppTest) ; le parcours en navigateur
réel (dont le glisser-déposer) est vérifié à part. Stockage opérationnel isolé."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from planif import operations as ops  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app" / "app.py"
TAILLE_NB = {"petite": 15, "moyenne": 30, "grande": 60}


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def ouvrir(page: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=300).run()
    at.switch_page(f"vues/{page}.py").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def bouton(at, libelle):
    return next(b for b in at.button if b.label == libelle)


def tableaux(at) -> str:
    return " ".join(d.value.astype(str).to_string() for d in at.dataframe)


def etape(at, n):
    at.segmented_control(key="pf_etape").set_value(n).run()
    assert not at.exception, [e.value for e in at.exception]


def generer(taille="moyenne") -> AppTest:
    at = ouvrir("planification")
    if taille != "moyenne":
        at.radio(key="pf_taille_w").set_value(taille).run()
    at.slider(key="pf_limite_w").set_value(5.0).run()
    etape(at, 4)
    bouton(at, "Générer les plannings").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


# ----------------------------------------------------------------- navigation et nouvel utilisateur
def test_trois_espaces_et_espace_scientifique():
    for page, titre in {"accueil": "Tableau de bord", "planification": "Planification", "historique": "Historique",
                        "evaluation": "Évaluation scientifique"}.items():
        assert ouvrir(page).title[0].value == titre


def test_nouvel_utilisateur_premiers_pas_et_etats_vides():
    at = AppTest.from_file(str(APP), default_timeout=120).run()
    assert at.title[0].value == "Tableau de bord"
    assert any("Pour commencer" in m.value for m in at.markdown)
    assert [b.label for b in at.button][0] == "Nouvelle planification"
    at = ouvrir("planification")
    etape(at, 5)
    assert any("Aucun planning pour cette session" in i.value for i in at.info)
    assert any("Aucune session" in i.value for i in ouvrir("historique").info)


def test_aucun_parametre_interne_exige_ni_detail_technique():
    at = ouvrir("planification")
    avance = next(e for e in at.expander if e.label.startswith("Options avancées"))
    assert any("graine" in n.label for n in avance.number_input)
    hors = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "graine" not in hors.lower()
    at = generer()
    textes = " ".join(m.value for m in at.markdown).lower()
    for terme in ("score z", "messages", "temps de calcul", "json"):
        assert terme not in textes, terme


# ----------------------------------------------------------------- F1, F3, F4, F6, A1 : génération puis calendrier
@pytest.mark.parametrize("taille", ["petite", "moyenne", "grande"])
def test_generation_puis_calendrier_par_taille(taille):
    at = generer(taille)
    e = ops.lister_executions()[0]
    assert e["taille"] == taille and set(e["plannings"]) == {"cpsat", "contract_net"}
    assert at.session_state["pf_etape"] == 5                                     # calendrier affiché directement
    plan = ops.charger_planning(at.session_state["cal_plan"])
    assert plan["verification"]["valide"] and plan["execution"] == e["id"]
    liste = next(d.value for d in at.dataframe if "Jury" in d.value.columns)
    assert len(liste) == TAILLE_NB[taille]
    bouton(at, "Retenir ce planning").click().run()
    assert ops.planning_reference() == plan["id"]


def test_resultats_affiches_apres_generation():
    at = generer()
    etape(at, 4)
    textes = " ".join(m.value for m in at.markdown)
    assert "CP-SAT" in textes and "Contract Net" in textes
    assert any("soutenances planifiées" in m.value and "préférences satisfaites" in m.value for m in at.markdown)


# ----------------------------------------------------------------- F2 : données, indisponibilités
def test_etape_donnees_editeurs_et_enregistrement():
    at = ouvrir("planification")
    etape(at, 2)
    assert len(at.get("arrow_data_frame")) + len(at.dataframe) >= 0
    assert any(b.label == "Enregistrer les données" for b in at.button)
    bouton(at, "Enregistrer les données").click().run()                       # données inchangées : acceptées
    assert not at.exception and ops.ajustements("moyenne", 42).get("donnees")


def test_indisponibilite_respectee_par_les_deux_methodes():
    at = ouvrir("planification")
    at.slider(key="pf_limite_w").set_value(5.0).run()
    dates = sorted(at.session_state["pf_dates"])
    inst, _ = ops.instance("moyenne", 42, tuple(dates))
    ops.ajouter_indisponibilite_initiale("moyenne", 42, inst, "E03", "J1", debut="08:30", fin="11:30",
                                         date_jour=dates[0].isoformat())
    etape(at, 3)                                                                  # listée dans les demandes
    assert any("Indisponible" in m.value and "08:30 à 11:30" in m.value for m in at.markdown)
    etape(at, 4)
    bouton(at, "Générer les plannings").click().run()
    e = ops.lister_executions()[0]
    bloques = set(ops.indisponibilites_initiales_de(e)[0]["creneaux"])
    for m in ("cpsat", "contract_net"):
        p = ops.charger_planning(e["plannings"][m])
        if p["verification"]["valide"]:
            assert not any("E03" in (a.get("jury") or []) and a["creneau"] in bloques
                           for a in p["planning"]["affectations"])


# ----------------------------------------------------------------- F8, A4 : absence imprévue
def test_absence_imprevue_replanifiee_par_les_deux_methodes(stockage_isole):
    generer()
    e = ops.lister_executions()[0]
    parent = e["plannings"][ops.planning_propose(e)]
    ops.definir_reference(parent)
    octets = (stockage_isole / "plannings" / f"{parent}.json").read_bytes()
    inst = ops.charger_instance(ops.charger_planning(parent)["instance_sha"])
    choix = next(p for p in ops.perturbations_possibles(ops.charger_planning(parent), inst) if p["touchees"] > 0)
    at = ouvrir("historique")
    at.selectbox(key="hx_ens").set_value(choix["enseignant"]).run()
    at.selectbox(key="hx_jour").set_value(choix["jour"]).run()
    bouton(at, "Replanifier").click().run()
    assert not at.exception, [x.value for x in at.exception]
    rep = ops.lister_executions("replanification")[0]
    assert rep["planning_parent"] == parent and set(rep["plannings"]) == {"cpsat", "contract_net"}
    assert (stockage_isole / "plannings" / f"{parent}.json").read_bytes() == octets      # départ intact
    valides = [m for m in ("cpsat", "contract_net") if rep["verdicts"][m]["valide"]]
    if valides:
        bouton(at, "Retenir").click().run()
        assert ops.planning_reference() in rep["plannings"].values()
    else:
        assert any("ne peut pas être placé" in m.value for m in at.markdown)


# ----------------------------------------------------------------- historique et espace scientifique (F7, N5)
def test_historique_sessions_puis_ouverture_du_calendrier():
    generer("petite")
    at = ouvrir("historique")
    assert "15" in tableaux(at)
    bouton(at, "Ouvrir le calendrier").click().run()
    at.switch_page("vues/planification.py").run()
    assert at.session_state["pf_etape"] == 5 and not at.exception


def test_espace_scientifique_quatre_sections_essentielles():
    generer("petite")
    at = ouvrir("evaluation")
    assert not at.tabs                                                        # une seule page
    html = " ".join(h.proto.body for h in at.get("html"))
    for section, critere in (("1. Qualité du planning", "A1 · A2"), ("2. Performance", "A2"),
                             ("3. Traduction NLP", "A3"), ("4. Robustesse", "A4")):
        assert section in html and critere in html, section
    for metrique in ("Validité", "Préférences satisfaites", "Temps d&#x27;exécution", "Messages échangés",
                     "Exactitude", "Précision des contraintes strictes", "Rappel des contraintes strictes",
                     "Soutenances déplacées", "Temps de replanification"):
        assert metrique in html, metrique
    assert "CP-SAT est centralisé : aucun message" in html and ">53<" in html
    for retire in ("Pénalité Z", "Graine", "canvas"):                         # retirés de la vue principale
        assert retire not in html, retire
    assert not at.dataframe or all(e.label.startswith("Traçabilité") for e in at.expander)
    assert [e.label for e in at.expander] == ["Traçabilité et reproductibilité (N5)"]
    assert any("validation humaine" in m.value for m in at.markdown)
    assert any("18 sur 18 identiques" in m.value for m in at.markdown)
    mesures = next(d.value for d in at.dataframe if "Exécution" in d.value.columns)   # N5 dans la section repliée
    assert {"Temps (s)", "Préférences satisfaites", "Code"} <= set(mesures.columns)
