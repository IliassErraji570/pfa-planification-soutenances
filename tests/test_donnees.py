"""Chargement, validation et reproductibilité des données."""

from dataclasses import asdict

import pytest

from planif.coherence import verifier_coherence
from planif.generateur import TAILLES, generer
from planif.modele import (DonneesInvalides, charger_instance, charger_preferences, ecrire_json,
                           instance_depuis_dict, instance_vers_dict, preferences_vers_dict)
from tests.conftest import construire_instance, pref


@pytest.mark.parametrize("taille", list(TAILLES))
def test_generation_tailles_et_coherence(taille):
    inst, prefs = generer(taille, 7)
    cfg = TAILLES[taille]
    assert len(inst.soutenances) == cfg["soutenances"]
    assert len(inst.enseignants) == cfg["enseignants"]
    assert len(inst.salles) == cfg["salles"]
    assert len(inst.creneaux) == cfg["jours"] * 6
    for s in inst.soutenances:
        assert len(s.jury) == 3 and s.encadrant in s.jury
    assert inst.meta["coherence"]["conditions_necessaires_ok"]


def test_generateur_reproductible():
    a, pa = generer("grande", 123)
    b, pb = generer("grande", 123)
    c, _ = generer("grande", 124)
    assert asdict(a) == asdict(b) and pa == pb
    assert asdict(a) != asdict(c)


def test_aller_retour_json(tmp_path):
    inst, prefs = generer("petite", 1)
    ecrire_json(tmp_path / "i.json", instance_vers_dict(inst))
    ecrire_json(tmp_path / "p.json", preferences_vers_dict(prefs, "petite_seed1", "test"))
    inst2 = charger_instance(tmp_path / "i.json")
    assert asdict(inst2) == asdict(inst)
    assert charger_preferences(tmp_path / "p.json", inst2) == prefs


def test_phrase_composee_donne_plusieurs_preferences():
    # On cherche une graine qui produit au moins une phrase composée.
    for graine in range(50):
        _, prefs = generer("grande", graine)
        par_texte = {}
        for p in prefs:
            par_texte.setdefault((p.enseignant, p.texte_source), []).append(p)
        multiples = [v for v in par_texte.values() if len(v) > 1]
        if multiples:
            assert {p.type for p in multiples[0]} == {"eviter", "regrouper"}
            return
    pytest.fail("aucune phrase composée générée sur 50 graines")


def test_validation_rejette_jury_sans_encadrant():
    inst = construire_instance([("S1", "A", ["B", "C"])], {"A": [], "B": [], "C": []},
                               [("J1-C1", "J1", "matin")])
    with pytest.raises(DonneesInvalides, match="CD5"):
        instance_depuis_dict(asdict(inst))


def test_validation_rejette_jury_incomplet():
    inst = construire_instance([("S1", "A", ["A"])], {"A": [], "B": []},
                               [("J1-C1", "J1", "matin")], taille_jury=2)
    with pytest.raises(DonneesInvalides, match="CD4"):
        instance_depuis_dict(asdict(inst))


def test_validation_rejette_preference_invalide(tmp_path, mini_deux_creneaux):
    mauvaise = pref("P1", "A", "eviter", jours=["J9"])   # jour inexistant
    ecrire_json(tmp_path / "p.json", preferences_vers_dict([mauvaise], "mini", "test"))
    with pytest.raises(DonneesInvalides, match="jours inconnus"):
        charger_preferences(tmp_path / "p.json", mini_deux_creneaux)


def test_coherence_detecte_instance_irrealisable():
    # B est indisponible sur tous les créneaux : condition nécessaire violée.
    inst = construire_instance([("S1", "A", ["A", "B"])], {"A": [], "B": ["J1-C1", "J1-C2"]},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi")])
    rapport = verifier_coherence(inst, [])
    assert not rapport["conditions_necessaires_ok"]
    assert any("B" in p for p in rapport["problemes"])
    assert rapport["realisabilite"].startswith("irréalisable")


def test_coherence_tient_compte_des_preferences_dures(mini_deux_creneaux):
    prefs = [pref("P1", "B", "eviter", dure=True, jours=["J1"])]   # B absent toute la journée
    assert not verifier_coherence(mini_deux_creneaux, prefs)["conditions_necessaires_ok"]
    souple = [pref("P1", "B", "eviter", dure=False, jours=["J1"])]
    assert verifier_coherence(mini_deux_creneaux, souple)["conditions_necessaires_ok"]
