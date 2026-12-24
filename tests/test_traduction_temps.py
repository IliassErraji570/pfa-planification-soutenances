"""Conversion des créneaux traduits (grille d'1 h du schéma) vers une instance 60 ou 30 min."""

import pytest

from planif.generateur import generer
from planif.modele import lire_json
from planif.nlp.evaluation_traduction import CHEMIN_GOLD
from planif.nlp.traducteur import ResultatTraduction, vers_preferences
from planif.temps import V2_30MIN


def convertir(regle, inst):
    t = {"traduisible": True, "confiance": 1.0, "raison_rejet": "", "preferences": [{**regle, "extrait": "x"}]}
    return vers_preferences(ResultatTraduction("x", "acceptee", traduction=t), "E01", inst)[0]


@pytest.mark.parametrize("taille", ["petite", "moyenne", "grande"])
def test_non_regression_v1_identique_a_la_correspondance_par_numero(taille):
    """En v1 (1 h), la conversion horaire donne exactement l'ancienne correspondance numéro -> créneau."""
    inst, _ = generer(taille, 42)
    index_de = {(c.jour, c.index): c.id for c in inst.creneaux}
    jours_inst = {j["libelle"] for j in inst.jours}
    for g in lire_json(CHEMIN_GOLD)["phrases"]:
        for p in g["preferences"]:
            if not p["creneaux"] or not set(p["jours"]) <= jours_inst:
                continue
            jours = [j["id"] for j in inst.jours if not p["jours"] or j["libelle"] in p["jours"]]
            ancien = sorted(index_de[(d, i)] for d in jours for i in p["creneaux"])
            assert convertir(p, inst).cible.creneaux == ancien, g["id"]


def test_v2_un_numero_horaire_donne_deux_creneaux_de_30_minutes():
    inst, _ = generer("moyenne", 42, V2_30MIN)
    debut = {c.id: (c.jour, c.debut) for c in inst.creneaux}
    p = convertir({"type": "eviter", "dure": True, "jours": ["mardi"], "periodes": [], "creneaux": [4],
                   "force": "forte"}, inst)
    assert [debut[c] for c in p.cible.creneaux] == [("J2", "14:00"), ("J2", "14:30")]     # pas 10:00 !
    p = convertir({"type": "eviter", "dure": False, "jours": [], "periodes": [], "creneaux": [1, 2],
                   "force": "moyenne"}, inst)                                               # « avant 10h30 »
    assert {debut[c][1] for c in p.cible.creneaux} == {"08:30", "09:00", "09:30", "10:00"}
    assert len(p.cible.creneaux) == 4 * len(inst.jours)
