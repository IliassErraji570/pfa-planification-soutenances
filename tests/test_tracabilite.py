"""Reproductibilité CP-SAT (B1), empreintes SHA-256 (C8), unicité de run_id (C9)."""

import hashlib

import pytest

from planif.evaluation import (VERSION_TRACE, ecrire_trace, empreinte_sha256, lire_trace,
                               nouveau_run_id)
from planif.generateur import generer
from planif.modele import ecrire_json, lire_json
from planif.pipeline import executer
from planif.solveur_cpsat import raison_arret, resoudre


# ---------- Empreintes ----------
def test_empreinte_sha256_correspond_au_contenu(tmp_path):
    f = tmp_path / "a.json"
    f.write_bytes(b'{"x": 1}')
    assert empreinte_sha256(f) == hashlib.sha256(b'{"x": 1}').hexdigest()
    f.write_bytes(b'{"x": 2}')
    assert empreinte_sha256(f) != hashlib.sha256(b'{"x": 1}').hexdigest()


# ---------- run_id ----------
def test_run_id_unique_meme_seconde():
    ids = {nouveau_run_id("cpsat", "petite_seed1") for _ in range(2000)}
    assert len(ids) == 2000
    assert all(i.endswith("_cpsat_petite_seed1") for i in ids)


def test_trace_jamais_ecrasee(tmp_path):
    planning = {"statut": "complet", "mesures": {}}
    rapport = {"valide": True, "nb_placees": 0, "nb_soutenances": 0, "nb_violations_dures": 0,
               "violations_par_code": {}, "preferences_souples": {"taux": None},
               "preferences_dures": {"respectees": 0, "total": 0},
               "regroupement": {"ecart_total": 0}, "score_Z": 0}
    args = (tmp_path, "id_fixe", "cpsat", "inst", {}, planning, rapport, "p.json")
    ecrire_trace(*args)
    with pytest.raises(FileExistsError):
        ecrire_trace(*args)


def test_planning_jamais_ecrase(tmp_path):
    ecrire_json(tmp_path / "p.json", {"a": 1}, ecraser=False)
    with pytest.raises(FileExistsError):
        ecrire_json(tmp_path / "p.json", {"a": 2}, ecraser=False)
    assert lire_json(tmp_path / "p.json") == {"a": 1}


def test_lecture_ancienne_trace_v1(tmp_path):
    ancienne = {"run_id": "2026-11-28T20-14-47_cpsat_petite_seed42", "commit": "aucun_commit",
                "parametres": {"limite_temps_s": 60}}
    ecrire_json(tmp_path / "v1.json", ancienne)
    t = lire_trace(tmp_path / "v1.json")
    assert t["version_trace"] == 1
    assert t["empreintes"] == {"instance_sha256": None, "preferences_sha256": None}
    assert t["parametres"] == {"limite_temps_s": 60}     # rien d'autre n'est inventé


# ---------- Trace produite par le pipeline ----------
@pytest.fixture(scope="module")
def sortie_pipeline(tmp_path_factory):
    racine = tmp_path_factory.mktemp("projet")
    return racine, executer("petite", 3, ["cpsat", "contract_net"], racine=racine, afficher=False)


def test_trace_contient_parametres_cpsat(sortie_pipeline):
    _, sortie = sortie_pipeline
    trace = lire_trace(sortie["approches"]["cpsat"]["trace"])
    assert trace["version_trace"] == VERSION_TRACE
    p = trace["parametres"]
    for cle in ("random_seed", "num_workers", "limite_deterministe", "limite_temps_reel_s"):
        assert cle in p
    r = trace["resultats"]
    for cle in ("statut_solveur", "optimalite_prouvee", "arret", "reproductible",
                "temps_deterministe", "temps_reel_solveur_s", "parametres_solveur"):
        assert cle in r
    assert r["parametres_solveur"] == {"random_seed": 3, "num_workers": 1,
                                       "max_deterministic_time": p["limite_deterministe"],
                                       "max_time_in_seconds": p["limite_temps_reel_s"]}


def test_trace_contient_empreintes_exactes(sortie_pipeline):
    racine, sortie = sortie_pipeline
    attendu_i = empreinte_sha256(racine / "data" / "instances" / "petite_seed3.json")
    attendu_p = empreinte_sha256(racine / "data" / "preferences" / "petite_seed3.json")
    for approche in ("cpsat", "contract_net"):
        trace = lire_trace(sortie["approches"][approche]["trace"])
        assert trace["empreintes"]["instance_sha256"] == attendu_i
        assert trace["empreintes"]["preferences_sha256"] == attendu_p
        planning = lire_json(racine / trace["planning"])
        assert planning["empreintes"]["instance_sha256"] == attendu_i


def test_deux_executions_identiques_ne_s_ecrasent_pas(tmp_path):
    a = executer("petite", 1, ["cpsat"], racine=tmp_path, afficher=False)
    b = executer("petite", 1, ["cpsat"], racine=tmp_path, afficher=False)
    ta, tb = a["approches"]["cpsat"]["trace"], b["approches"]["cpsat"]["trace"]
    assert ta != tb and ta.exists() and tb.exists()
    assert len(list((tmp_path / "runs").glob("*.json"))) == 2
    # Même instance régénérée : mêmes empreintes.
    assert lire_trace(ta)["empreintes"] == lire_trace(tb)["empreintes"]


# ---------- Reproductibilité CP-SAT ----------
def test_cpsat_reproductible_avec_limite_deterministe():
    """Arrêt par limite déterministe : deux exécutions donnent exactement le même planning."""
    inst, prefs = generer("moyenne", 42)
    r1 = resoudre(inst, prefs, limite_deterministe=0.3, limite_temps_s=120, graine=42)
    r2 = resoudre(inst, prefs, limite_deterministe=0.3, limite_temps_s=120, graine=42)
    m1, m2 = r1["mesures"], r2["mesures"]
    assert m1["arret"] in ("preuve", "limite_deterministe") and m1["reproductible"]
    assert m1["statut_solveur"] == m2["statut_solveur"]
    assert m1["objectif_interne"] == m2["objectif_interne"]
    assert r1["affectations"] == r2["affectations"]


def test_feasible_jamais_presente_comme_optimal():
    inst, prefs = generer("moyenne", 42)
    for limite in (0.3, 30.0):
        m = resoudre(inst, prefs, limite_deterministe=limite, graine=42)["mesures"]
        assert m["optimalite_prouvee"] == (m["statut_solveur"] == "OPTIMAL")


def test_garde_fou_temps_reel_rend_non_reproductible():
    inst, prefs = generer("grande", 42)
    m = resoudre(inst, prefs, limite_deterministe=1000, limite_temps_s=0.2, graine=42)["mesures"]
    assert m["statut_solveur"] != "OPTIMAL"
    assert m["arret"] == "limite_temps_reel" and m["reproductible"] is False


def test_plusieurs_workers_non_garanti_reproductible(mini_deux_creneaux):
    m = resoudre(mini_deux_creneaux, [], nb_workers=2)["mesures"]
    assert m["reproductible"] is False


@pytest.mark.parametrize("statut, det, reel, attendu", [
    ("OPTIMAL", 0.1, 0.1, "preuve"),
    ("INFEASIBLE", 0.1, 0.1, "preuve"),
    ("FEASIBLE", 30.0, 25.0, "limite_deterministe"),
    ("UNKNOWN", 30.0, 25.0, "limite_deterministe"),
    ("FEASIBLE", 12.0, 120.0, "limite_temps_reel"),
    ("MODEL_INVALID", 0.0, 0.0, "autre"),
])
def test_raison_arret(statut, det, reel, attendu):
    assert raison_arret(statut, det, reel, 30.0, 120.0) == attendu


def test_empreinte_code_deterministe_et_perimetre_limite(tmp_path):
    from planif.evaluation import empreinte_code, versions
    a, b = empreinte_code(), empreinte_code()
    assert a == b and len(a["sha256"]) == 64 and a["nb_fichiers"] > 40
    assert versions()["code_sha256"] == a["sha256"]
    # copie minimale : seuls le code et les dépendances comptent
    (tmp_path / "planif").mkdir()
    (tmp_path / "planif" / "x.py").write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("a==1\n", encoding="utf-8")
    ref = empreinte_code(tmp_path)
    for chemin in ("data/operations/e.json", "results/r.json", "runs/t.json", ".venv/lib.py",
                   "planif/__pycache__/x.cpython-312.pyc", "docs/n.md"):
        (tmp_path / chemin).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / chemin).write_text("bruit", encoding="utf-8")
    assert empreinte_code(tmp_path) == ref                                   # exclusions respectées
    (tmp_path / "planif" / "x.py").write_text("print(2)\n", encoding="utf-8")
    assert empreinte_code(tmp_path)["sha256"] != ref["sha256"]               # toute modification du code