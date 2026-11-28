"""Agents salles et agents enseignants.

Chaque agent possède un agenda :
- `confirme`   : créneau -> soutenance (réservation définitive) ;
- `temporaire` : créneau -> soutenance (réservation en attente de confirmation).

Protocole de réservation en deux temps (confirmation atomique) :
1. ACCEPT-PROPOSAL  -> l'agent réserve temporairement, répond INFORM ou FAILURE ;
2. INFORM "confirmer" -> la réservation devient définitive ;
   REJECT-PROPOSAL "annuler" -> la réservation temporaire est supprimée.
"""

from __future__ import annotations

from planif.sma.messages import Message, Performatif as P


class AgentAvecAgenda:
    def __init__(self, id_agent: str):
        self.id = id_agent
        self.confirme: dict[str, str] = {}
        self.temporaire: dict[str, str] = {}

    def est_libre(self, creneau: str) -> bool:
        return creneau not in self.confirme and creneau not in self.temporaire

    def repondre(self, msg: Message, performatif: P, contenu: dict) -> Message:
        return Message(self.id, msg.emetteur, performatif, contenu, msg.conversation)

    def traiter(self, msg: Message) -> Message | None:
        c = msg.contenu
        if msg.performatif == P.CFP:
            return self.faire_offre(msg)
        if msg.performatif == P.ACCEPT_PROPOSAL:
            if self.peut_reserver(c["creneau"]):
                self.temporaire[c["creneau"]] = c["soutenance"]
                return self.repondre(msg, P.INFORM, {"etat": "reserve_temporairement"})
            return self.repondre(msg, P.FAILURE, {"raison": f"{c['creneau']} n'est plus disponible"})
        if msg.performatif == P.INFORM and c.get("action") == "confirmer":
            self.confirme[c["creneau"]] = self.temporaire.pop(c["creneau"])
            return None
        if msg.performatif == P.INFORM and c.get("action") == "reinitialiser":
            self.confirme.clear()
            self.temporaire.clear()
            return None
        if msg.performatif == P.REJECT_PROPOSAL and c.get("action") == "annuler":
            if self.temporaire.get(c["creneau"]) == c["soutenance"]:
                del self.temporaire[c["creneau"]]
            return None
        if msg.performatif == P.REJECT_PROPOSAL and c.get("action") == "liberer":
            # Replanification : on retire une réservation CONFIRMÉE devenue impossible.
            if self.confirme.get(c["creneau"]) == c["soutenance"]:
                del self.confirme[c["creneau"]]
            return None
        return None  # REJECT-PROPOSAL simple (offre non retenue) : rien à faire

    def peut_reserver(self, creneau: str) -> bool:
        return self.est_libre(creneau)

    def faire_offre(self, msg: Message) -> Message:
        raise NotImplementedError


class AgentSalle(AgentAvecAgenda):
    def __init__(self, id_salle: str, creneaux: list[str]):
        super().__init__(id_salle)
        self.creneaux = creneaux

    def faire_offre(self, msg: Message) -> Message:
        libres = [t for t in self.creneaux if self.est_libre(t)]
        if not libres:
            return self.repondre(msg, P.REFUSE, {"raison": "aucun créneau libre"})
        return self.repondre(msg, P.PROPOSE, {"creneaux": libres})


class AgentEnseignant(AgentAvecAgenda):
    """Les préférences restent PRIVÉES : l'agent ne communique qu'un coût par créneau.

    interdits     : créneaux interdits par les contraintes dures (CD6 + CD7).
    souples       : liste de (créneaux cibles, type, poids) pour PS1/PS2.
    lam           : poids du regroupement (PS3), même valeur que CP-SAT.
    """

    def __init__(self, id_ens: str, interdits: set[str], souples: list[tuple[set, str, int]],
                 lam: int, jour_de: dict[str, str]):
        super().__init__(id_ens)
        self.interdits = interdits
        self.souples = souples
        self.lam = lam
        self.jour_de = jour_de

    def peut_reserver(self, creneau: str) -> bool:
        return creneau not in self.interdits and self.est_libre(creneau)

    def cout(self, t: str) -> int:
        """Coût local d'un créneau : mêmes poids que l'objectif CP-SAT."""
        c = 0
        for cibles, type_, poids in self.souples:
            if (type_ == "eviter" and t in cibles) or (type_ == "souhaiter" and t not in cibles):
                c += poids
        jours_presents = {self.jour_de[x] for x in self.confirme}
        if self.jour_de[t] not in jours_presents:
            c += self.lam      # venir un jour de plus
        return c

    def faire_offre(self, msg: Message) -> Message:
        offres = {t: self.cout(t) for t in msg.contenu["creneaux_candidats"] if self.peut_reserver(t)}
        if not offres:
            return self.repondre(msg, P.REFUSE, {"raison": "aucun créneau candidat compatible"})
        return self.repondre(msg, P.PROPOSE, {"couts": offres})
