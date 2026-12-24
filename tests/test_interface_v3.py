"""Pages « Organiser » et « Planning et modifications » (masquées, conservées) : parcours sans navigateur.

Le calendrier cliquable (composant v2) n'émet pas de clic dans AppTest : la même fenêtre s'ouvre par la liste
(« Voir / modifier »), chemin testé ici. Stockage opérationnel isolé."""

from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from planif import modifications as mo  # noqa: E402
from planif import operations as ops  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app" / "app.py"
ADMIN = ("accueil", "organiser", "planning", "historique")
TECHNIQUES = ("CP-SAT", "Contract Net", "solveur", "score Z", "graine", "seed", "empreinte", "sha")
REPLIS_AUTORISES = ("Détails techniques", "Gérer les préférences (avancé)", "Paramètres avancés")


@pytest.fixture(autouse=True)
def stockage_isole(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANIF_OPERATIONS_DIR", str(tmp_path / "operations"))
    return tmp_path / "operations"


def ouvrir(page: str, at: AppTest | None = None) -> AppTest:
    at = at or AppTest.from_file(str(APP), default_timeout=240).run()
    at.switch_page(f"vues/{page}.py").run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def bouton(at, libelle):
    return next(b for b in at.button if b.label == libelle)


def textes_visibles(noeud, sortie=None) -> list[str]:
    """Textes affichés hors des sections repliées autorisées à contenir du vocabulaire technique."""
    sortie = [] if sortie is None else sortie
    if getattr(noeud, "type", None) == "expander" and any(noeud.label.startswith(x) for x in REPLIS_AUTORISES):
        return sortie
    valeur = getattr(noeud, "value", None)
    if isinstance(valeur, str):
        sortie.append(valeur)
    for attr in ("label", "body"):
        v = getattr(noeud, attr, None)
        if isinstance(v, str):
            sortie.append(v)
    for enfant in getattr(noeud, "children", {}).values():
        textes_visibles(enfant, sortie)
    return sortie


def generer_moyenne() -> tuple[AppTest, dict]:
    at = ouvrir("organiser")
    at.slider(key="org_limite").set_value(5.0).run()
    at.segmented_control(key="org_etape").set_value(5).run()
    bouton(at, "Générer le planning").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Planning valide" in s.value for s in at.success)
    bouton(at, "Utiliser ce planning").click().run()
    return at, ops.charger_planning(ops.planning_reference())


# ----------------------------------------------------------------- navigation
# ----------------------------------------------------------------- organiser
def test_dates_libres_ajout_retrait_week_end_refuse():
    at = ouvrir("organiser")
    at.segmented_control(key="org_etape").set_value(2).run()
    dates = list(at.session_state["org_dates"])
    assert len(dates) == 3                                                    # moyenne : 3 dates proposées
    samedi = next(d for d in (date(2027, 3, 1 + k) for k in range(7)) if d.weekday() == 5)
    at.date_input(key="org_date_ajout").set_value(samedi)
    bouton(at, "Ajouter cette date").click().run()
    assert any("week-end" in e.value for e in at.error)
    retirer = next(b for b in at.button if b.label == "Retirer")
    retirer.click().run()
    assert len(at.session_state["org_dates"]) == 2
    assert any("Capacité" in m.value for m in at.markdown)
    vendredi = date(2027, 3, 5)
    at.date_input(key="org_date_ajout").set_value(vendredi)
    bouton(at, "Ajouter cette date").click().run()
    assert vendredi in at.session_state["org_dates"] and not at.exception


def test_dates_insuffisantes_signalees():
    at = ouvrir("organiser")
    at.selectbox(key="org_taille").set_value("grande").run()
    at.segmented_control(key="org_etape").set_value(2).run()
    while len(at.session_state["org_dates"]) > 1:
        next(b for b in at.button if b.label == "Retirer").click().run()
    assert any("Dates insuffisantes" in w.value for w in at.warning)


def test_generation_utilise_les_dates_choisies(stockage_isole):
    at, plan = generer_moyenne()
    choisies = {d.isoformat() for d in at.session_state["org_dates"]}
    assert set(plan["calendrier"]["dates"].values()) == choisies
    assert {d["date"] for d in plan["soutenances"]} <= choisies


# ----------------------------------------------------------------- planning et modifications
def _deplacement_valide(plan):
    inst = ops.charger_instance(plan["instance_sha"])
    sid = sorted(plan["soutenances"], key=lambda d: (d["jour"], d["debut"], d["salle_id"]))[0]["soutenance"]
    for c in inst.creneaux:
        for r in inst.salles:
            ch = [{"type": "deplacer", "soutenance": sid, "creneau": c.id, "salle": r.id}]
            if mo.verifier_modification(plan["id"], ch)["valide"]:
                return sid, c, r
    raise AssertionError


def test_modification_depuis_la_fenetre_verifiee_confirmee_tracee():
    _, plan = generer_moyenne()
    sid, c, r = _deplacement_valide(plan)
    at = ouvrir("planning")
    at.selectbox(key="pl_choix").set_value(sid).run()
    bouton(at, "Voir / modifier").click().run()
    at.selectbox(key=f"m_jour_{sid}").set_value(c.jour)
    at.selectbox(key=f"m_heure_{sid}").set_value(c.index)
    at.selectbox(key=f"m_salle_{sid}").set_value(r.id)
    bouton(at, "Vérifier").click().run()
    assert any("Modification possible" in s.value for s in at.success), [e.value for e in at.error]
    at.text_input(key=f"m_motif_{sid}").set_value("Demande de l'étudiant")
    bouton(at, "Enregistrer la modification").click().run()
    assert any("Cochez" in e.value for e in at.error)                        # confirmation obligatoire
    at.checkbox(key=f"m_conf_{sid}").check()
    bouton(at, "Enregistrer la modification").click().run()
    assert not at.exception
    nouvelle = ops.charger_planning(ops.planning_reference())
    assert nouvelle["parent"] == plan["id"] and nouvelle["modification"]["motif"] == "Demande de l'étudiant"
    assert any("Modification enregistrée" in s.value for s in at.success)
    from planif import variantes
    assert any(d["texte"].startswith("Soutenance modifiée") for d in variantes.journal_decisions())


def test_modification_impossible_expliquee_et_non_enregistree(stockage_isole):
    _, plan = generer_moyenne()
    a, b = sorted(plan["planning"]["affectations"], key=lambda x: x["soutenance"])[:2]
    inst = ops.charger_instance(plan["instance_sha"])
    cb = next(c for c in inst.creneaux if c.id == b["creneau"])
    at = ouvrir("planning")
    at.selectbox(key="pl_choix").set_value(a["soutenance"]).run()
    bouton(at, "Voir / modifier").click().run()
    sid = a["soutenance"]
    at.selectbox(key=f"m_jour_{sid}").set_value(cb.jour)
    at.selectbox(key=f"m_heure_{sid}").set_value(cb.index)
    at.selectbox(key=f"m_salle_{sid}").set_value(b["salle"])
    avant = sorted(p.name for p in (stockage_isole / "plannings").glob("*.json"))
    at.text_input(key=f"m_motif_{sid}").set_value("essai")
    at.checkbox(key=f"m_conf_{sid}").check()
    bouton(at, "Enregistrer la modification").click().run()
    assert any("Modification impossible" in e.value for e in at.error)
    assert sorted(p.name for p in (stockage_isole / "plannings").glob("*.json")) == avant


def test_absence_declaree_depuis_le_planning_puis_nouvelle_version():
    _, plan = generer_moyenne()
    inst = ops.charger_instance(plan["instance_sha"])
    choix = next(p for p in ops.perturbations_possibles(plan, inst) if p["touchees"] > 0)
    at = ouvrir("planning")
    bouton(at, "Déclarer une absence").click().run()
    at.selectbox(key="abs_ens").set_value(choix["enseignant"]).run()
    at.selectbox(key="abs_jour").set_value(choix["jour"]).run()
    assert any("soutenance(s) concernée(s)" in m.value for m in at.markdown)
    bouton(at, "Replanifier").click().run()
    assert not at.exception, [e.value for e in at.exception]
    ok = any("Nouvelle version trouvée" in s.value for s in at.success)
    ko = any("Aucune nouvelle version" in e.value for e in at.error)
    assert ok or ko
    if ok:
        bouton(at, "Utiliser cette version").click().run()
        ref = ops.charger_planning(ops.planning_reference())
        assert ref["parent"] == plan["id"] and ref["perturbation"]["enseignant"] == choix["enseignant"]


# ----------------------------------------------------------------- tableau de bord et historique
def test_fonctions_avancees_toujours_accessibles():
    at = ouvrir("organiser")
    at.segmented_control(key="org_etape").set_value(4).run()
    assert any(e.label.startswith("Gérer les préférences (avancé)") for e in at.expander)
    assert any(b.label == "Traduire" for b in at.button)                      # saisie en texte libre (NLP)
    generer_moyenne()
    at = ouvrir("planning")
    assert any(e.label.startswith("Détails techniques") for e in at.expander)
    assert any(e.label.startswith("Versions de ce planning") for e in at.expander)
