"""Solveur CP-SAT : contraintes dures, préférences souples et dures, irréalisabilité."""

from dataclasses import asdict

import pytest

from planif.generateur import generer
from planif.modele import poids_regroupement
from planif.solveur_cpsat import resoudre
from planif.verificateur import verifier
from tests.conftest import construire_instance, en_json, pref


def creneau_de(planning, s):
    return next(a["creneau"] for a in planning["affectations"] if a["soutenance"] == s)


@pytest.mark.parametrize("agreger", [True, False])
def test_petite_instance_optimale_et_valide(agreger):
    inst, prefs = generer("petite", 42)
    pl = resoudre(inst, prefs, limite_temps_s=30, graine=42, agreger_salles=agreger)
    assert pl["mesures"]["statut_solveur"] == "OPTIMAL"
    assert pl["statut"] == "complet"
    rapport = verifier(*en_json(inst, prefs), pl)
    assert rapport["valide"], rapport["violations_dures"]


def test_les_deux_modeles_donnent_le_meme_optimum():
    inst, prefs = generer("petite", 3)
    a = resoudre(inst, prefs, graine=3, agreger_salles=True)
    b = resoudre(inst, prefs, graine=3, agreger_salles=False)
    assert a["mesures"]["objectif_interne"] == b["mesures"]["objectif_interne"]


def test_objectif_interne_coherent_avec_score_du_verificateur():
    """Objectif CP-SAT = Z du vérificateur + Σ λ_e · borne_e (même modèle, calcul indépendant)."""
    inst, prefs = generer("petite", 42)
    pl = resoudre(inst, prefs, graine=42)
    v = verifier(*en_json(inst, prefs), pl)
    decalage = sum(poids_regroupement(g["enseignant"], prefs) * g["borne_inferieure"]
                   for g in v["regroupement"]["detail"])
    assert pl["mesures"]["objectif_interne"] == v["score_Z"] + decalage


def test_cd3_un_enseignant_ne_siege_pas_deux_fois_au_meme_creneau():
    # A siège dans S1 et S2 ; 2 salles, 2 créneaux : sans CD3, les deux pourraient être en même temps.
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "A", ["A", "C"])],
                               {"A": [], "B": [], "C": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "matin")], nb_salles=2)
    pl = resoudre(inst, [])
    assert creneau_de(pl, "S1") != creneau_de(pl, "S2")


def test_cd6_indisponibilite_respectee(mini_deux_creneaux):
    mini_deux_creneaux.enseignants[1].indisponibilites = ["J1-C1"]   # B absent le matin
    pl = resoudre(mini_deux_creneaux, [])
    assert creneau_de(pl, "S1") == "J1-C2"


def test_ps1_preference_souple_eviter(mini_deux_creneaux):
    pl = resoudre(mini_deux_creneaux, [pref("P1", "A", "eviter", periodes=["matin"])])
    assert creneau_de(pl, "S1") == "J1-C2"


def test_ps2_preference_souple_souhaiter(mini_deux_creneaux):
    pl = resoudre(mini_deux_creneaux, [pref("P1", "B", "souhaiter", periodes=["apres-midi"])])
    assert creneau_de(pl, "S1") == "J1-C2"


def test_preference_souple_ceder_devant_une_plus_forte(mini_deux_creneaux):
    prefs = [pref("P1", "A", "eviter", periodes=["matin"], force="faible"),
             pref("P2", "B", "eviter", periodes=["apres-midi"], force="forte")]
    pl = resoudre(mini_deux_creneaux, prefs)
    assert creneau_de(pl, "S1") == "J1-C1"      # on viole la faible (2) plutôt que la forte (10)
    v = verifier(*en_json(mini_deux_creneaux, prefs), pl)
    assert v["valide"] and v["preferences_souples"]["satisfaites"] == 1


def test_preference_dure_devient_contrainte_dure(mini_deux_creneaux):
    # Préférence souple forte contre préférence DURE : la dure doit l'emporter quoi qu'il coûte.
    prefs = [pref("P1", "A", "eviter", dure=True, periodes=["apres-midi"]),
             pref("P2", "B", "eviter", periodes=["matin"], force="forte")]
    pl = resoudre(mini_deux_creneaux, prefs)
    assert creneau_de(pl, "S1") == "J1-C1"
    v = verifier(*en_json(mini_deux_creneaux, prefs), pl)
    assert v["preferences_dures"] == {"total": 1, "respectees": 1}


def test_preference_dure_souhaiter(mini_deux_creneaux):
    pl = resoudre(mini_deux_creneaux, [pref("P1", "A", "souhaiter", dure=True, creneaux=["J1-C2"])])
    assert creneau_de(pl, "S1") == "J1-C2"


def test_ps3_regroupement_sur_jours_reels():
    # A a 2 soutenances ; J1 et J2 ont chacun 2 créneaux. Le regroupement doit les mettre le même jour.
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "A", ["A", "C"])],
                               {"A": [], "B": [], "C": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi"),
                                ("J2-C1", "J2", "matin"), ("J2-C2", "J2", "apres-midi")])
    pl = resoudre(inst, [])
    assert creneau_de(pl, "S1")[:2] == creneau_de(pl, "S2")[:2]
    v = verifier(*en_json(inst, []), pl)
    a = next(g for g in v["regroupement"]["detail"] if g["enseignant"] == "A")
    assert a["jours_reels"] == 1 and a["ecart_a_la_borne"] == 0


def test_instance_irrealisable_statut_infeasible():
    # A siège 3 fois avec seulement 2 créneaux : CP-SAT doit répondre INFEASIBLE
    # (le contrôle de cohérence le détecte aussi ; voir le test suivant pour un cas plus subtil).
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "A", ["A", "C"]), ("S3", "D", ["D", "A"])],
                               {"A": [], "B": [], "C": [], "D": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi")], nb_salles=3)
    pl = resoudre(inst, [])
    assert pl["mesures"]["statut_solveur"] == "INFEASIBLE"
    assert pl["statut"] == "incomplet" and len(pl["non_planifiees"]) == 3
    assert not verifier(*en_json(inst, []), pl)["valide"]


def test_irrealisable_malgre_conditions_necessaires():
    """Cas plus subtil : chaque enseignant a assez de créneaux, mais les jurys se croisent."""
    from planif.coherence import verifier_coherence
    # Triangle A-B, B-C, C-A sur 2 créneaux : 3 soutenances deux à deux en conflit.
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "B", ["B", "C"]), ("S3", "C", ["C", "A"])],
                               {"A": [], "B": [], "C": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi")], nb_salles=3)
    assert verifier_coherence(inst, [])["conditions_necessaires_ok"]
    assert resoudre(inst, [])["mesures"]["statut_solveur"] == "INFEASIBLE"
