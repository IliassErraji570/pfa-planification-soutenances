"""Squelette Contract Net : planning valide, comptage, confirmation atomique, échecs expliqués."""

from planif.generateur import generer
from planif.sma.coordinateur import Coordinateur
from planif.sma.messages import Message, Performatif as P
from planif.verificateur import verifier
from tests.conftest import construire_instance, en_json, pref


def test_petite_instance_complete_et_valide():
    inst, prefs = generer("petite", 42)
    coord = Coordinateur(inst, prefs, max_tours=5)
    pl = coord.executer()
    r = verifier(*en_json(inst, prefs), pl)
    assert pl["statut"] == "complet" and r["valide"], r["violations_dures"]
    m = pl["mesures"]
    assert m["messages"] == sum(m["messages_par_performatif"].values()) > 0
    assert 1 <= m["tours"] <= 5


def test_respecte_les_preferences_dures(mini_deux_creneaux):
    prefs = [pref("P1", "A", "eviter", dure=True, periodes=["matin"])]
    pl = Coordinateur(mini_deux_creneaux, prefs).executer()
    assert pl["affectations"][0]["creneau"] == "J1-C2"


def test_suit_la_preference_souple(mini_deux_creneaux):
    pl = Coordinateur(mini_deux_creneaux, [pref("P1", "B", "eviter", periodes=["matin"])]).executer()
    assert pl["affectations"][0]["creneau"] == "J1-C2"


def test_confirmation_atomique_annule_les_reservations(mini_deux_creneaux):
    """B répond FAILURE à toute attribution : rien ne doit rester réservé chez A ni dans la salle."""
    coord = Coordinateur(mini_deux_creneaux, [], max_tours=2, garder_journal=True)
    agent_b = coord.enseignants["B"]
    traiter_normal = agent_b.traiter

    def traiter_defaillant(msg):
        if msg.performatif == P.ACCEPT_PROPOSAL:
            return Message("B", msg.emetteur, P.FAILURE, {"raison": "panne simulée"}, msg.conversation)
        return traiter_normal(msg)

    agent_b.traiter = traiter_defaillant
    pl = coord.executer()
    assert pl["statut"] == "incomplet"
    assert "échec de confirmation" in pl["non_planifiees"][0]["cause"]
    for agent in [coord.enseignants["A"], agent_b, *coord.salles]:
        assert not agent.temporaire and not agent.confirme
    assert pl["mesures"]["tours"] == 2                         # limite de tours respectée
    assert any(m.performatif == P.REJECT_PROPOSAL and m.contenu.get("action") == "annuler"
               for m in coord.bus.journal)
    assert not verifier(*en_json(mini_deux_creneaux, []), pl)["valide"]


def test_echec_explique_sur_instance_irrealisable():
    inst = construire_instance([("S1", "A", ["A", "B"]), ("S2", "B", ["B", "C"]), ("S3", "C", ["C", "A"])],
                               {"A": [], "B": [], "C": []},
                               [("J1-C1", "J1", "matin"), ("J1-C2", "J1", "apres-midi")], nb_salles=3)
    pl = Coordinateur(inst, [], max_tours=3).executer()
    assert pl["statut"] == "incomplet" and pl["mesures"]["tours"] == 3
    assert pl["non_planifiees"] and all(np_["cause"] for np_ in pl["non_planifiees"])
    assert not verifier(*en_json(inst, []), pl)["valide"]
