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
from planif.solveur_cpsat import POIDS_STABILITE   # même μ que CP-SAT (constante seulement)
from planif.sma.messages import Bus, Message, Performatif as P

ID_COORD = "coordinateur"


class Coordinateur:
    def __init__(self, inst: Instance, prefs: list[Preference], max_tours: int = 5,
                 nb_options: int = 3, garder_journal: bool = False, poids_equilibrage: int = 0):
        self.inst = inst
        self.max_tours = max_tours
        self.nb_options = nb_options          # options essayées si une confirmation échoue
        self.id = ID_COORD
        self.bus = Bus(garder_journal)
        self.bus.inscrire(self)               # le coordinateur reçoit aussi des messages
        T = inst.ids_creneaux()
        self.ordre_creneaux = {t: i for i, t in enumerate(T)}
        jour_de = {c.id: c.jour for c in inst.creneaux}
        # Équilibrage entre les jours (application v2 ; 0 = désactivé, comportement historique inchangé).
        # Information PUBLIQUE du coordinateur : nombre de soutenances déjà confirmées par jour.
        self.poids_equilibrage = poids_equilibrage
        self.jour_de = jour_de
        nb_jours = max(len(inst.jours), 1)
        self.cible_basse = len(inst.soutenances) // nb_jours
        self.cible_haute = -(-len(inst.soutenances) // nb_jours)
        self.charge_jour: dict[str, int] = {}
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

    def _penalite_jour(self, n: int) -> int:
        """Écart d'un jour à la cible [⌊N/|D|⌋, ⌈N/|D|⌉] (même définition que le terme CP-SAT)."""
        return max(0, n - self.cible_haute) + max(0, self.cible_basse - n)

    def _cout_equilibrage(self, t: str) -> int:
        """Variation RÉELLE de la pénalité d'équilibrage si la soutenance est placée au créneau t, calculée sur
        la charge du jour au moment de l'affectation (et non un bonus / malus constant)."""
        if not self.poids_equilibrage:
            return 0
        n = self.charge_jour.get(self.jour_de[t], 0)
        return self.poids_equilibrage * (self._penalite_jour(n + 1) - self._penalite_jour(n))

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
            self.charge_jour = {}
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
                **({"poids_equilibrage": self.poids_equilibrage} if self.poids_equilibrage else {}),  # β = 0 : mesures inchangées
                "remarque": "squelette séquentiel simplifié (voir planif/sma/__init__.py)",
            },
        }

    # ------------------------------------------------------------------
    def _negocier(self, s, tour: int, creneau_initial: str | None = None,
                  poids_stabilite: int = 0) -> dict | str:
        """Renvoie l'affectation obtenue, ou une chaîne expliquant l'échec.

        creneau_initial / poids_stabilite : en replanification seulement, une option
        qui quitte le créneau initial coûte `poids_stabilite` de plus (même μ que CP-SAT).
        """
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
            stabilite = poids_stabilite if creneau_initial is not None and t != creneau_initial else 0
            options.append((sum(c[t] for c in couts.values()) + stabilite + self._cout_equilibrage(t),
                            self.ordre_creneaux[t], t, salle))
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
                self.charge_jour[self.jour_de[t]] = self.charge_jour.get(self.jour_de[t], 0) + 1
                return {"soutenance": s.id, "creneau": t, "salle": salle, "jury": list(s.jury)}
            for agent_id in reserves:   # annulation de toutes les réservations temporaires
                self._envoyer(agent_id, P.REJECT_PROPOSAL, {"action": "annuler", "soutenance": s.id,
                                                            "creneau": t}, conv)
        rejeter_salles()
        return f"échec de confirmation ({echec})"


    # ------------------------------------------------------------------
    def _renegocier_stabilise(self, planning_initial: dict, ids_impactees: set[str],
                              poids_stabilite: int) -> tuple[list, dict, int]:
        """Renégociation de TOUTES les soutenances, en partant d'agendas vides.

        - les soutenances touchées passent en premier (elles doivent bouger) ;
        - chaque autre soutenance paie `poids_stabilite` si elle quitte son créneau
          initial : elle y retourne donc dès qu'il est encore possible ;
        - tours et heuristique « squeaky wheel » comme dans `executer`.
        """
        initial = {af["soutenance"]: af["creneau"] for af in planning_initial["affectations"]}
        charge = {e.id: len(self.inst.soutenances_de(e.id)) for e in self.inst.enseignants}
        par_charge = sorted(self.inst.soutenances, key=lambda s: -sum(charge[m] for m in s.jury))
        ordre = [s for s in par_charge if s.id in ids_impactees] + \
                [s for s in par_charge if s.id not in ids_impactees]
        meilleur, tours = None, 0
        for tour in range(1, self.max_tours + 1):
            tours = tour
            self.charge_jour = {}
            for agent_id in list(self.bus.agents):
                if agent_id != ID_COORD:
                    self._envoyer(agent_id, P.INFORM, {"action": "reinitialiser"}, f"repli{tour}")
            affectations, echecs = [], {}
            for s in ordre:
                t0 = None if s.id in ids_impactees else initial.get(s.id)
                r = self._negocier(s, tour, creneau_initial=t0, poids_stabilite=poids_stabilite)
                if isinstance(r, dict):
                    affectations.append(r)
                else:
                    echecs[s.id] = r
            if meilleur is None or len(affectations) > len(meilleur[0]):
                meilleur = (affectations, echecs)
            if not echecs:
                break
            ordre = [s for s in ordre if s.id in echecs] + [s for s in ordre if s.id not in echecs]
        return meilleur[0], meilleur[1], tours

    def replanifier(self, planning_initial: dict, perturbation: dict,
                    poids_stabilite: int = POIDS_STABILITE) -> dict:
        """Replanification après perturbation (F8).

        `self.inst` doit être l'instance PERTURBÉE : l'agent de l'enseignant
        concerné connaît donc déjà sa nouvelle indisponibilité.

        1. Planning initial restauré dans les agendas des agents.
           (Hors messages : dans un vrai SMA, chaque agent détient déjà son agenda.)
        2. L'enseignant concerné INFORME le coordinateur de son indisponibilité.
        3. Le coordinateur LIBÈRE les soutenances touchées (REJECT-PROPOSAL "liberer").
        4. Réparation locale : seules ces soutenances sont renégociées (Contract Net).
        5. Repli : si l'une d'elles ne trouve pas de place, renégociation COMPLÈTE
           stabilisée (voir `_renegocier_stabilise`), signalée dans `mode_replanification`.
        """
        debut = time.perf_counter()
        sout = {s.id: s for s in self.inst.soutenances}
        interdits = set(perturbation["creneaux"])
        e_id = perturbation["enseignant"]
        impactees = [af for af in planning_initial["affectations"]
                     if af["creneau"] in interdits and e_id in sout[af["soutenance"]].jury]
        ids_impactees = {af["soutenance"] for af in impactees}

        # 1. Restauration de l'état (planning initial complet ; les touchées sont libérées en 3.)
        for af in planning_initial["affectations"]:
            for agent_id in [af["salle"], *sout[af["soutenance"]].jury]:
                self.bus.agents[agent_id].confirme[af["creneau"]] = af["soutenance"]

        # 2. Annonce de la perturbation par l'agent concerné
        self.bus.envoyer(Message(e_id, ID_COORD, P.INFORM,
                                 {"action": "indisponible", "jour": perturbation["jour"],
                                  "creneaux": sorted(interdits)}, "perturbation"))
        # 3. Libération des réservations devenues impossibles
        for af in impactees:
            for agent_id in [af["salle"], *sout[af["soutenance"]].jury]:
                self._envoyer(agent_id, P.REJECT_PROPOSAL, {"action": "liberer", "soutenance": af["soutenance"],
                                                            "creneau": af["creneau"]}, "perturbation")
        # 4. Réparation locale
        conservees = [af for af in planning_initial["affectations"] if af["soutenance"] not in ids_impactees]
        self.charge_jour = {}
        for af in conservees:
            self.charge_jour[self.jour_de[af["creneau"]]] = self.charge_jour.get(self.jour_de[af["creneau"]], 0) + 1
        charge = {e.id: len(self.inst.soutenances_de(e.id)) for e in self.inst.enseignants}
        ordre = sorted((sout[s] for s in ids_impactees), key=lambda s: -sum(charge[m] for m in s.jury))
        nouvelles, echecs = [], {}
        for s in ordre:
            r = self._negocier(s, 1)
            if isinstance(r, dict):
                nouvelles.append(r)
            else:
                echecs[s.id] = r

        if not echecs:
            mode, tours = "reparation_locale", 1
            affectations = conservees + nouvelles
        else:
            # 5. Repli : renégociation complète STABILISÉE sur l'instance perturbée
            mode = "replanification_complete_stabilisee (repli apres echec de la reparation locale)"
            affectations, echecs, tours_repli = self._renegocier_stabilise(
                planning_initial, ids_impactees, poids_stabilite)
            tours = 1 + tours_repli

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
                **({"poids_equilibrage": self.poids_equilibrage} if self.poids_equilibrage else {}),  # β = 0 : mesures inchangées
                "mode_replanification": mode,
                "echecs_reparation_locale": (sorted(set(ids_impactees) - {n["soutenance"] for n in nouvelles})
                                             if mode != "reparation_locale" else []),
                "remarque": "squelette séquentiel simplifié (voir planif/sma/__init__.py)",
            },
        }


def negocier(inst: Instance, prefs: list[Preference], max_tours: int = 5, poids_equilibrage: int = 0) -> dict:
    return Coordinateur(inst, prefs, max_tours=max_tours, poids_equilibrage=poids_equilibrage).executer()


def replanifier(inst_perturbee: Instance, prefs: list[Preference], planning_initial: dict,
                perturbation: dict, max_tours: int = 5, poids_stabilite: int = POIDS_STABILITE,
                poids_equilibrage: int = 0) -> dict:
    return Coordinateur(inst_perturbee, prefs, max_tours=max_tours, poids_equilibrage=poids_equilibrage).replanifier(
        planning_initial, perturbation, poids_stabilite)
