"""Modèle temporel v2 (30 min) et préservation stricte du modèle v1 (expériences scientifiques)."""

import hashlib
from dataclasses import asdict
from pathlib import Path

import pytest

from planif.generateur import HORAIRES, MARGE, generer
from planif.modele import DonneesInvalides, ecrire_json, instance_depuis_dict, instance_vers_dict, lire_json
from planif.temps import V1_60MIN, V2_30MIN, creneaux_chevauchant, modele_de

RACINE = Path(__file__).resolve().parents[1]


def test_v1_identique_aux_horaires_historiques():
    assert V1_60MIN.horaires() == HORAIRES and MARGE == 3


@pytest.mark.parametrize("taille", ["petite", "moyenne", "grande"])
@pytest.mark.parametrize("graine", [42, 123, 2026])
def test_v2_transpose_exactement_les_contraintes_de_v1(taille, graine):
    """Marge en temps : mêmes demi-journées indisponibles et mêmes préférences qu'en v1 (créneaux ×2)."""
    v1, p1 = generer(taille, graine)
    v2, p2 = generer(taille, graine, V2_30MIN)
    assert [s.jury for s in v1.soutenances] == [s.jury for s in v2.soutenances]
    assert [2 * len(e.indisponibilites) for e in v1.enseignants] == [len(e.indisponibilites) for e in v2.enseignants]
    assert [(p.type, p.dure, p.cible.jours, p.cible.periodes) for p in p1] == \
           [(p.type, p.dure, p.cible.jours, p.cible.periodes) for p in p2]
    assert v2.meta["coherence"]["conditions_necessaires_ok"]


def test_v1_par_defaut_et_explicite_identiques():
    for taille in ("petite", "moyenne", "grande"):
        a, pa = generer(taille, 42)
        b, pb = generer(taille, 42, V1_60MIN)
        assert asdict(a) == asdict(b) and pa == pb
        assert "modele_temporel" not in a.parametres and modele_de(a.parametres) == "v1-60min"


def test_instances_v1_identiques_a_celles_des_experiences(tmp_path):
    """Empreinte SHA-256 des instances régénérées = celle enregistrée dans les expériences historiques."""
    exp = sorted((RACINE / "results" / "experiences").glob("*experience_nlp_ollama*.json"))
    if not exp:
        pytest.skip("résultats d'expériences absents")
    lignes = lire_json(exp[-1])["lignes"]
    attendus = {(l["taille"], l["graine"]): l["instance_sha256"] for l in lignes if l["jeu_phrases"] == "generateur"}
    assert len(attendus) == 9
    for (taille, graine), sha in attendus.items():
        inst, _ = generer(taille, graine)
        chemin = tmp_path / f"{taille}_{graine}.json"
        ecrire_json(chemin, instance_vers_dict(inst))
        assert hashlib.sha256(chemin.read_bytes()).hexdigest() == sha, (taille, graine)


def test_v2_douze_creneaux_de_30_minutes():
    inst, prefs = generer("moyenne", 42, V2_30MIN)
    assert inst.parametres["duree_creneau_min"] == 30 and inst.parametres["creneaux_par_jour"] == 12
    assert inst.parametres["modele_temporel"] == "v2-30min" and inst.meta["nom"].endswith("_v2-30min")
    j1 = [c for c in inst.creneaux if c.jour == "J1"]
    assert [c.debut for c in j1] == ["08:30", "09:00", "09:30", "10:00", "10:30", "11:00",
                                     "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]
    assert j1[5].fin == "11:30" and j1[-1].fin == "17:00"
    assert [c.periode for c in j1] == ["matin"] * 6 + ["apres-midi"] * 6
    instance_depuis_dict(instance_vers_dict(inst))                      # validation (pas de chevauchement)
    assert inst.meta["coherence"]["conditions_necessaires_ok"]


def test_validation_refuse_des_creneaux_qui_se_chevauchent():
    inst, _ = generer("petite", 42, V2_30MIN)
    d = instance_vers_dict(inst)
    d["creneaux"][1]["debut"] = "08:45"                                 # chevauche 08:30–09:00
    d["creneaux"][1]["fin"] = "09:15"
    with pytest.raises(DonneesInvalides, match="chevauchent"):
        instance_depuis_dict(d)


@pytest.mark.parametrize("debut, fin, attendus", [
    ("10:00", "11:30", ["10:00", "10:30", "11:00"]),          # exemple de l'énoncé
    ("10:15", "10:45", ["10:00", "10:30"]),                   # début et fin au milieu d'un créneau
    ("11:30", "14:00", []),                                   # pause du midi : rien à bloquer
    ("11:00", "14:30", ["11:00", "14:00"]),                   # à cheval sur la pause
    ("08:30", "17:00", None),                                 # toute la journée : 12 créneaux
    ("07:00", "08:30", []),                                   # avant les heures de travail
])
def test_creneaux_chevauchant(debut, fin, attendus):
    inst, _ = generer("petite", 42, V2_30MIN)
    debuts = {c.id: c.debut for c in inst.creneaux}
    obtenus = [debuts[i] for i in creneaux_chevauchant(inst.creneaux, "J2", debut, fin)]
    assert obtenus == (attendus if attendus is not None else [c.debut for c in inst.creneaux if c.jour == "J2"])


def test_intervalle_inverse_refuse():
    inst, _ = generer("petite", 42, V2_30MIN)
    with pytest.raises(ValueError):
        creneaux_chevauchant(inst.creneaux, "J1", "11:00", "10:00")
