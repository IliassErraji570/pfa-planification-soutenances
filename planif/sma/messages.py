"""Messages et bus de communication du SMA.

Le bus est le SEUL moyen de communication entre agents : c'est lui qui compte
les messages (F7), par performatif. Chaque réponse est aussi un message compté.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum


class Performatif(str, Enum):
    CFP = "CFP"                            # appel d'offres
    PROPOSE = "PROPOSE"                    # offre
    REFUSE = "REFUSE"                      # refus de faire une offre
    ACCEPT_PROPOSAL = "ACCEPT-PROPOSAL"    # attribution : réservation temporaire demandée
    REJECT_PROPOSAL = "REJECT-PROPOSAL"    # offre non retenue, ou annulation d'une réservation
    INFORM = "INFORM"                      # information : réservation faite, confirmation, réinitialisation
    FAILURE = "FAILURE"                    # échec de la réservation demandée


@dataclass
class Message:
    emetteur: str
    destinataire: str
    performatif: Performatif
    contenu: dict = field(default_factory=dict)
    conversation: str = ""   # identifiant de la négociation (ex. "S012-t1")


class Bus:
    def __init__(self, garder_journal: bool = False):
        self.agents: dict = {}
        self.compteur: Counter = Counter()
        self.journal: list[Message] = [] if garder_journal else None

    def inscrire(self, agent) -> None:
        self.agents[agent.id] = agent

    def _compter(self, msg: Message) -> None:
        self.compteur[msg.performatif.value] += 1
        if self.journal is not None:
            self.journal.append(msg)

    def envoyer(self, msg: Message) -> Message | None:
        """Livre le message au destinataire et renvoie sa réponse éventuelle."""
        self._compter(msg)
        reponse = self.agents[msg.destinataire].traiter(msg)
        if reponse is not None:
            self._compter(reponse)
        return reponse

    @property
    def total(self) -> int:
        return sum(self.compteur.values())
