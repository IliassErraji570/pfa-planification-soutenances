"""Coordinateur Contract Net (manager) : une tâche = placer une soutenance.

Déroulement pour une soutenance s (architecture_technique.md §4.3) :
  1. CFP aux salles                -> PROPOSE (créneaux libres) / REFUSE
  2. CFP aux 3 membres du jury     -> PROPOSE (coût par créneau) / REFUSE
  3. choix du créneau et de la salle de coût total minimal
  4. ACCEPT-PROPOSAL à la salle et au jury -> INFORM (réservé temporairement) / FAILURE
  5. si tous INFORM : INFORM "confirmer" à chacun ; sinon REJECT-PROPOSAL "annuler"
     à ceux qui avaient réservé (rien n'est gardé à moitié), puis option suivante
  6. REJECT-PROPOSAL aux salles dont l'offre n'est pas retenue

Tours : si des soutenances restent non placées, on réinitialise les agendas et
on recommence en les traitant en premier. Arrêt après `max_tours` (R-4).
"""

from __future__ import annotations

import time

from planif.modele import (POIDS_FORCE, Instance, Preference, creneaux_cibles,
                           creneaux_interdits, poids_regroupement)
from planif.sma.agents import AgentEnseignant, AgentSalle
from planif.sma.messages import Bus, Message, Performatif as P

ID_COORD = "coordinateur"


class Coordinateur:
    def __init__(self, inst: Instance, prefs: list[Preference], max_tours: int = 5,
                 nb_options: int = 3, garder_journal: bool = False):
        self.inst = inst
        self.max_tours = max_tours
        self.nb_options = nb_options          # options essayées si une confirmation échoue
        self.id = ID_COORD
        self.bus = Bus(garder_journal)
        self.bus.inscrire(self)               # le coordinateur reçoit aussi des messages
        T = inst.ids_creneaux()
        self.ordre_creneaux = {t: i for i, t in enumerate(T)}
        jour_de = {c.id: c.jour for c in inst.creneaux}
        self.salles = [AgentSalle(r.id, T) for r in inst.salles]
        self.enseignants = {}
        for e in inst.enseignants:
            souples = [(creneaux_cibles(p.cible, inst.creneaux), p.type, POIDS_FORCE[p.force])
                       for p in prefs
                       if p.enseignant == e.id and p.traduisible and not p.dure and p.type != "regrouper"]
            self.enseignants[e.id] = AgentEnseignant(
                e.id, creneaux_interdits(e.id, inst, prefs), souples,
                poids_regroupement(e.id, prefs), jour_de)
        for agent in [*self.salles, *self.enseignants.values()]:
            self.bus.inscrire(agent)

    def traiter(self, msg: Message) -> None:   # le coordinateur n'est jamais sollicité
        return None

    def _envoyer(self, dest: str, perf: P, contenu: dict, conv: str) -> Message | None:
        return self.bus.envoyer(Message(ID_COORD, dest, perf, contenu, conv))

    # ------------------------------------------------------------------
    def executer(self) -> dict:
        debut = time.perf_counter()
        # Ordre initial : soutenances dont le jury est le plus chargé d'abord
        # (information publique : les jurys sont connus de tous).
        charge = {e.id: len(self.inst.soutenances_de(e.id)) for e in self.inst.enseignants}
        ordre = sorted(self.inst.soutenances, key=lambda s: -sum(charge[m] for m in s.jury))
        meilleur, tours = None, 0
        for tour in range(1, self.max_tours + 1):
            tours = tour
            if tour > 1:
                for agent_id in list(self.bus.agents):
                    if agent_id != ID_COORD:
                        self._envoyer(agent_id, P.INFORM, {"action": "reinitialiser"}, f"tour{tour}")
            affectations, echecs = [], {}
            for s in ordre:
                resultat = self._negocier(s, tour)
                if isinstance(resultat, dict):
                    affectations.append(resultat)
                else:
                    echecs[s.id] = resultat
            if meilleur is None or len(affectations) > len(meilleur[0]):
                meilleur = (affectations, echecs)
            if not echecs:
                break
            # Heuristique « squeaky wheel » : les soutenances en échec passent devant.
            ordre = [s for s in ordre if s.id in echecs] + [s for s in ordre if s.id not in echecs]

        affectations, echecs = meilleur
        return {
            "instance": self.inst.meta.get("nom"),
            "approche": "contract_net",
            "statut": "incomplet" if echecs else "complet",
            "affectations": sorted(affectations, key=lambda a: a["soutenance"]),
            "non_planifiees": [{"soutenance": s, "cause": c} for s, c in sorted(echecs.items())],
            "mesures": {
                "temps_s": round(time.perf_counter() - debut, 4),
                "messages": self.bus.total,
                "messages_par_performatif": dict(sorted(self.bus.compteur.items())),
                "tours": tours,
                "max_tours": self.max_tours,
                "statut_solveur": None,
                "remarque": "squelette séquentiel simplifié (voir planif/sma/__init__.py)",
            },
        }

    # ------------------------------------------------------------------
    def _negocier(self, s, tour: int) -> dict | str:
        """Renvoie l'affectation obtenue, ou une chaîne expliquant l'échec."""
        conv = f"{s.id}-t{tour}"
        # 1. Appel d'offres aux salles
        offres_salles = {}
        for salle in self.salles:
            rep = self._envoyer(salle.id, P.CFP, {"soutenance": s.id}, conv)
            if rep.performatif == P.PROPOSE:
                offres_salles[salle.id] = rep.contenu["creneaux"]
        if not offres_salles:
            return "aucune salle libre"
        candidats = sorted({t for ts in offres_salles.values() for t in ts}, key=self.ordre_creneaux.get)

        def rejeter_salles(sauf=None):
            for sid in offres_salles:
                if sid != sauf:
                    self._envoyer(sid, P.REJECT_PROPOSAL, {"soutenance": s.id}, conv)

        # 2. Appel d'offres au jury
        couts, refus = {}, []
        for m in s.jury:
            rep = self._envoyer(m, P.CFP, {"soutenance": s.id, "creneaux_candidats": candidats}, conv)
            if rep.performatif == P.PROPOSE:
                couts[m] = rep.contenu["couts"]
            else:
                refus.append(m)
        if refus:
            rejeter_salles()
            return f"membre(s) du jury sans créneau compatible : {', '.join(refus)}"

        # 3. Options = créneaux acceptés par tout le jury et par au moins une salle
        communs = set.intersection(*(set(c) for c in couts.values()))
        options = []
        for t in communs:
            salle = next(sid for sid in sorted(offres_salles) if t in offres_salles[sid])
            options.append((sum(c[t] for c in couts.values()), self.ordre_creneaux[t], t, salle))
        options.sort()
        if not options:
            rejeter_salles()
            return "aucun créneau commun au jury et aux salles libres"

        # 4-5. Attribution avec confirmation atomique
        for _, _, t, salle in options[: self.nb_options]:
            participants = [salle, *s.jury]
            reserves, echec = [], None
            for agent_id in participants:
                rep = self._envoyer(agent_id, P.ACCEPT_PROPOSAL, {"soutenance": s.id, "creneau": t}, conv)
                if rep.performatif == P.INFORM:
                    reserves.append(agent_id)
                else:
                    echec = f"{agent_id} : {rep.contenu.get('raison')}"
                    break
            if echec is None:
                for agent_id in participants:
                    self._envoyer(agent_id, P.INFORM, {"action": "confirmer", "soutenance": s.id,
                                                       "creneau": t}, conv)
                rejeter_salles(sauf=salle)
                return {"soutenance": s.id, "creneau": t, "salle": salle, "jury": list(s.jury)}
            for agent_id in reserves:   # annulation de toutes les réservations temporaires
                self._envoyer(agent_id, P.REJECT_PROPOSAL, {"action": "annuler", "soutenance": s.id,
                                                            "creneau": t}, conv)
        rejeter_salles()
        return f"échec de confirmation ({echec})"


def negocier(inst: Instance, prefs: list[Preference], max_tours: int = 5) -> dict:
    return Coordinateur(inst, prefs, max_tours=max_tours).executer()
