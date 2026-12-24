"""Exécutions opérationnelles (interface) : stockage local, historique, versions, préférences validées.

Ce module n'ajoute AUCUNE logique de planification : il appelle le générateur, CP-SAT,
Contract Net, le vérificateur, la perturbation et le traducteur existants, puis enregistre.

Stockage (séparé des résultats scientifiques runs/ et results/, jamais touchés ici) :

    data/operations/                      (dossier modifiable via PLANIF_OPERATIONS_DIR, ex. tests)
      instances/<sha16>.json              instance, stockée une seule fois par contenu
      preferences/<taille>_seed<g>.json   état de travail des préférences (validation humaine)
      executions/<EXE|REP-…>.json         exécution commune : génération (EXE) ou replanification (REP)
      plannings/<PLAN-…>.json             un planning par méthode, avec parent éventuel

Règles : un planning ou une exécution n'est JAMAIS réécrit (écriture exclusive) ; une
replanification crée deux nouveaux plannings enfants et laisse le parent intact.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import secrets
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from planif import demo
from planif.coherence import verifier_coherence
from planif.dates import (dates_session, details_soutenances, est_dates_choisies, jour_semaine, libelles_session,
                          valider_dates_choisies)
from planif.evaluation import info_git, versions
from planif.generateur import TAILLES, generer
from planif.modele import (Instance, Preference, creneaux_interdits, ecrire_json, instance_depuis_dict,
                           instance_vers_dict, lire_json, preferences_depuis_dict)
from planif.nlp.controle_sens import controler as controler_sens
from planif.nlp.controle_sens import incompatibilites as incompatibilites_regles
from planif.nlp.integration import etiquette
from planif.nlp.schema import DEBUT_CRENEAU, valider_preference_item
from planif.nlp.traducteur import ResultatTraduction, Traducteur, vers_preferences
from planif.perturbation import appliquer_perturbation, mesurer_deplacements, soutenances_impactees
from planif.sma.coordinateur import Coordinateur
from planif.solveur_cpsat import LIMITE_DETERMINISTE, resoudre
from planif.temps import PLAGES, V2_30MIN, creneaux_chevauchant, minutes, modele_de
from planif.verificateur import verifier

RACINE = Path(__file__).resolve().parent.parent
METHODES = ("cpsat", "contract_net")
STATUTS_SAISIE = ("en_attente", "confirmee", "rejetee")
PERIODES = {"journee": "Journée entière", "matin": "Matin", "apres-midi": "Après-midi"}
# L'application de gestion utilise le modèle 30 min ; les expériences scientifiques restent en v1 (60 min).
MODELE = V2_30MIN
# Poids de l'équilibrage entre les jours, application administrative v2 UNIQUEMENT. Valeur explicitement validée
# par l'utilisateur le 11/12/2026, après analyse du calibrage β ∈ {0, 1, 2, 5} sur 3 tailles × 3 graines
# (results/calibrage_equilibrage/) : seule valeur qui équilibre les deux méthodes, au prix d'un regroupement
# des enseignants moins bon. MÊME valeur pour CP-SAT et Contract Net, en génération, en replanification et dans
# l'assistant de résolution des conflits. Les expériences scientifiques v1 restent à β = 0.
POIDS_EQUILIBRAGE = 5
HEURES_PERIODE = {"journee": (PLAGES[0][0], PLAGES[-1][1]), "matin": PLAGES[0][:2], "apres-midi": PLAGES[1][:2]}


# ---------------------------------------------------------------------------
# Dossiers, identifiants, écritures
# ---------------------------------------------------------------------------
def dossier() -> Path:
    return Path(os.environ.get("PLANIF_OPERATIONS_DIR", RACINE / "data" / "operations"))


def _sous(nom: str) -> Path:
    d = dossier() / nom
    d.mkdir(parents=True, exist_ok=True)
    return d


def nouvel_identifiant(prefixe: str) -> str:
    """Lisible, triable chronologiquement, unique (suffixe aléatoire)."""
    return f"{prefixe}-{datetime.now():%Y%m%d-%H%M%S-%f}-{secrets.token_hex(2)}"


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ecrire_atomique(chemin: Path, contenu: dict) -> None:
    """Pour l'état de travail des préférences (seul fichier réécrit) : pas de fichier à moitié écrit."""
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, chemin)


# ---------------------------------------------------------------------------
# Instances (générateur existant ; stockage par contenu)
# ---------------------------------------------------------------------------
def instance(taille: str, graine: int, date_debut: date | None = None) -> tuple[Instance, list[Preference]]:
    """Données de l'application de gestion : générateur existant, modèle 30 min.
    date_debut : session DATÉE (jours ouvrés réels, noms de jours = vrais jours de la semaine). Sans date :
    jours nommés lundi, mardi… (anciens enregistrements ; identique à une session commençant un lundi)."""
    if est_dates_choisies(date_debut):
        return instance_dates_choisies(taille, graine, valider_dates_choisies(date_debut))
    libelles = libelles_session(date_debut, TAILLES[taille]["jours"]) if date_debut else None
    return generer(taille, graine, MODELE, libelles_jours=libelles)


def instance_dates_choisies(taille: str, graine: int, dates: tuple[date, ...]) -> tuple[Instance, list[Preference]]:
    """Données pour des DATES CHOISIES librement (non consécutives possibles, au plus 5 noms de jours distincts).

    Le tirage du générateur reste celui de la taille (mêmes soutenances, jurys, indisponibilités et préférences
    par numéro de jour) : seuls les noms de jours changent. Plus de dates que de jours générés : jours ajoutés
    (12 créneaux, aucune indisponibilité connue). Moins de dates : les derniers jours générés sont retirés, avec
    les indisponibilités et les cibles de préférences qui les visaient (une préférence qui ne visait QUE ces jours
    disparaît). Les jours suivent l'ordre chronologique des dates (J1 = première date)."""
    noms = [jour_semaine(d).lower() for d in dates]
    base = TAILLES[taille]["jours"]
    if len(noms) >= base:
        inst, prefs = generer(taille, graine, MODELE, libelles_jours=noms[:base])
        for nom in noms[base:]:
            inst = ajouter_jour(inst, libelle=nom)
        return inst, prefs
    complement = [n for n in LIBELLES_SEMAINE if n not in noms][:base - len(noms)]
    inst, prefs = generer(taille, graine, MODELE, libelles_jours=noms + complement)
    return retirer_derniers_jours(inst, prefs, base - len(noms))


def retirer_derniers_jours(inst: Instance, prefs: list[Preference], k: int) -> tuple[Instance, list[Preference]]:
    """Copie sans les k derniers jours (créneaux, indisponibilités et cibles de préférences correspondants)."""
    if k <= 0:
        return copy.deepcopy(inst), list(prefs)
    if k >= len(inst.jours):
        raise ValueError("Une session doit garder au moins un jour.")
    nouvelle = copy.deepcopy(inst)
    retires = {j["id"] for j in nouvelle.jours[-k:]}
    nouvelle.jours = nouvelle.jours[:-k]
    gardes = {c.id for c in nouvelle.creneaux if c.jour not in retires}
    nouvelle.creneaux = [c for c in nouvelle.creneaux if c.id in gardes]
    for e in nouvelle.enseignants:
        e.indisponibilites = [t for t in e.indisponibilites if t in gardes]
    sortie = []
    for p in prefs:
        jours = [j for j in p.cible.jours if j not in retires]
        creneaux = [t for t in p.cible.creneaux if t in gardes]
        visait = bool(p.cible.jours or p.cible.creneaux)
        if visait and not jours and not creneaux:
            continue                                         # ne visait que des jours retirés
        sortie.append(replace(p, cible=replace(p.cible, jours=jours, creneaux=creneaux)))
    return nouvelle, sortie


# ---------------------------------------------------------------------------
# Ajustements VALIDÉS par l'administrateur (après test d'une variante) : jours ajoutés, indisponibilités
# connues libérées, jurys modifiés. État séparé (ajustements/<clé>.json) appliqué à une COPIE de l'instance
# du générateur ; les données du générateur ne sont jamais modifiées.
# ---------------------------------------------------------------------------
LIBELLES_SEMAINE = ["lundi", "mardi", "mercredi", "jeudi", "vendredi"]


def ajustements(taille: str, graine: int) -> dict:
    chemin = _sous("ajustements") / f"{_cle(taille, graine)}.json"
    vide = {"jours_supplementaires": 0, "liberations": {}, "jurys": {}, "journal": []}
    return {**vide, **lire_json(chemin)} if chemin.exists() else vide


def _sauver_ajustements(taille: str, graine: int, aj: dict) -> None:
    _ecrire_atomique(_sous("ajustements") / f"{_cle(taille, graine)}.json", aj)


def ajustements_effectifs(aj: dict) -> dict:
    """Partie qui modifie les données (sans le journal) : sert à l'enregistrement et à la signature."""
    sortie = {k: aj[k] for k in ("jours_supplementaires", "liberations", "jurys")}
    if aj.get("donnees"):
        sortie["donnees"] = aj["donnees"]
    return sortie


# ---------------------------------------------------------------------------
# Données de la session saisies par l'administrateur (étudiants / soutenances, enseignants, salles, jurys).
# Elles REMPLACENT, sur une copie, les listes du générateur (dont les indisponibilités par enseignant sont gardées) ;
# les données du générateur ne sont jamais modifiées. Enregistrées dans ajustements/<clé>.json (« donnees »).
# ---------------------------------------------------------------------------
def donnees_de(inst: Instance) -> dict:
    return {"salles": [{"id": r.id, "nom": r.nom} for r in inst.salles],
            "enseignants": [{"id": e.id, "nom": e.nom} for e in inst.enseignants],
            "soutenances": [{"id": s.id, "titre": s.titre, "etudiant": s.etudiant, "encadrant": s.encadrant,
                             "jury": list(s.jury)} for s in inst.soutenances]}


def valider_donnees(donnees: dict, taille_jury: int = 3) -> list[str]:
    """Erreurs en langage simple (liste vide = données correctes)."""
    erreurs = []
    salles, ens, sout = donnees.get("salles", []), donnees.get("enseignants", []), donnees.get("soutenances", [])
    if not salles:
        erreurs.append("Ajoutez au moins une salle.")
    if not sout:
        erreurs.append("Ajoutez au moins une soutenance.")
    for nom, liste, cle in (("salle", salles, "nom"), ("enseignant", ens, "nom"), ("étudiant", sout, "etudiant")):
        valeurs = [str(x.get(cle) or "").strip() for x in liste]
        if any(not v for v in valeurs):
            erreurs.append(f"Un nom de {nom} est vide.")
        doublons = sorted({v for v in valeurs if v and valeurs.count(v) > 1})
        if doublons:
            erreurs.append(f"Nom de {nom} en double : {', '.join(doublons)}.")
    ids_ens = {e["id"] for e in ens}
    noms = {e["id"]: e["nom"] for e in ens}
    for s in sout:
        qui = s.get("etudiant") or "une soutenance"
        jury = [m for m in s.get("jury", []) if m]
        if s.get("encadrant") not in ids_ens:
            erreurs.append(f"{qui} : choisissez un encadrant.")
            continue
        if s["encadrant"] not in jury:
            erreurs.append(f"{qui} : l'encadrant ({noms[s['encadrant']]}) doit faire partie du jury.")
        if len(jury) != taille_jury or len(set(jury)) != taille_jury or not set(jury) <= ids_ens:
            erreurs.append(f"{qui} : le jury doit compter {taille_jury} enseignants différents.")
    return erreurs


def appliquer_donnees(inst: Instance, donnees: dict) -> Instance:
    from planif.modele import Enseignant, Salle, Soutenance
    nouvelle = copy.deepcopy(inst)
    indispo = {e.id: e.indisponibilites for e in inst.enseignants}
    textes = {e.id: e.preferences_texte for e in inst.enseignants}
    nouvelle.salles = [Salle(id=r["id"], nom=r["nom"]) for r in donnees["salles"]]
    nouvelle.enseignants = [Enseignant(id=e["id"], nom=e["nom"], indisponibilites=list(indispo.get(e["id"], [])),
                                       preferences_texte=list(textes.get(e["id"], []))) for e in donnees["enseignants"]]
    nouvelle.soutenances = [Soutenance(id=s["id"], titre=s.get("titre") or "", etudiant=s["etudiant"],
                                       encadrant=s["encadrant"], jury=list(s["jury"])) for s in donnees["soutenances"]]
    return nouvelle


def enregistrer_donnees(taille: str, graine: int, donnees: dict) -> dict:
    """Valide puis enregistre les données de la session (tracé). ValidationRefusee si incorrectes."""
    erreurs = valider_donnees(donnees)
    if erreurs:
        raise ValidationRefusee(" ".join(erreurs))
    aj = ajustements(taille, graine)
    aj["donnees"] = donnees
    aj["journal"].append({"date": _maintenant(), "action": "donnees_modifiees",
                          "resume": f"{len(donnees['soutenances'])} soutenances, {len(donnees['enseignants'])} "
                                    f"enseignants, {len(donnees['salles'])} salles"})
    _sauver_ajustements(taille, graine, aj)
    enregistrer_evenement("donnees_modifiees", taille, graine, {"resume": aj["journal"][-1]["resume"]})
    return aj


def reinitialiser_donnees(taille: str, graine: int) -> dict:
    """Revient aux données générées (tracé ; l'ancienne saisie reste dans le journal)."""
    aj = ajustements(taille, graine)
    if aj.pop("donnees", None) is not None:
        aj["journal"].append({"date": _maintenant(), "action": "donnees_reinitialisees"})
        _sauver_ajustements(taille, graine, aj)
        enregistrer_evenement("donnees_reinitialisees", taille, graine, {})
    return aj


def ajouter_jour(inst: Instance, libelle: str | None = None) -> Instance:
    """Copie avec un jour de soutenance de plus (mêmes 12 créneaux de 30 min que les autres jours).
    Le jour ajouté est le JOUR OUVRÉ SUIVANT le dernier jour de la session (vendredi → lundi), quel que soit
    le premier jour, en sautant un nom de jour déjà utilisé (dates choisies non consécutives) ; « libelle »
    impose son nom. Aucune indisponibilité n'est connue pour ce jour : à confirmer auprès des enseignants."""
    if len(inst.jours) >= len(LIBELLES_SEMAINE):
        raise ValueError("La session compte déjà 5 jours ouvrés (maximum).")
    nouvelle = copy.deepcopy(inst)
    k = len(nouvelle.jours) + 1
    utilises = {j["libelle"] for j in inst.jours}
    if libelle is None:
        dernier = LIBELLES_SEMAINE.index(inst.jours[-1]["libelle"])
        libelle = next(LIBELLES_SEMAINE[(dernier + i) % len(LIBELLES_SEMAINE)] for i in range(1, 6)
                       if LIBELLES_SEMAINE[(dernier + i) % len(LIBELLES_SEMAINE)] not in utilises)
    elif libelle in utilises or libelle not in LIBELLES_SEMAINE:
        raise ValueError(f"Nom de jour invalide ou déjà utilisé : {libelle}")
    jid = f"J{k}"
    nouvelle.jours.append({"id": jid, "libelle": libelle})
    modele = [c for c in inst.creneaux if c.jour == inst.jours[0]["id"]]
    nouvelle.creneaux += [replace(c, id=f"{jid}-C{c.index}", jour=jid, jour_libelle=libelle) for c in modele]
    return nouvelle


def remplacer_membre_jury(inst: Instance, soutenance: str, ancien: str, nouveau: str) -> Instance:
    """Copie où un membre (jamais l'encadrant) est remplacé par un autre enseignant."""
    nouvelle = copy.deepcopy(inst)
    s = next(x for x in nouvelle.soutenances if x.id == soutenance)
    if ancien == s.encadrant:
        raise ValueError("L'encadrant ne peut pas être retiré du jury.")
    if ancien not in s.jury or nouveau in s.jury or nouveau not in {e.id for e in inst.enseignants}:
        raise ValueError("Remplacement de membre du jury incohérent.")
    s.jury = [nouveau if m == ancien else m for m in s.jury]
    return nouvelle


def appliquer_ajustements(inst: Instance, aj: dict) -> Instance:
    nouvelle = copy.deepcopy(inst)
    if aj.get("donnees"):
        nouvelle = appliquer_donnees(nouvelle, aj["donnees"])
    for _ in range(aj.get("jours_supplementaires", 0)):
        nouvelle = ajouter_jour(nouvelle)
    for ens, creneaux in aj.get("liberations", {}).items():
        e = next((x for x in nouvelle.enseignants if x.id == ens), None)
        if e is None:
            continue                                         # enseignant retiré des données de la session
        e.indisponibilites = sorted(set(e.indisponibilites) - set(creneaux))
    for sid, jury in aj.get("jurys", {}).items():
        s = next((x for x in nouvelle.soutenances if x.id == sid), None)
        if s is None:
            continue                                         # soutenance retirée des données de la session
        if s.encadrant not in jury:
            raise ValueError(f"{sid} : l'encadrant doit rester dans le jury.")
        s.jury = list(jury)
    return nouvelle


def instance_effective(taille: str, graine: int, date_debut: date | None = None) -> tuple[Instance, list[Preference]]:
    """Données du générateur (datées si date_debut) + ajustements validés (sans les indisponibilités initiales)."""
    inst, prefs = instance(taille, graine, date_debut)
    return appliquer_ajustements(inst, ajustements(taille, graine)), prefs


def empreinte_instance(inst: Instance) -> str:
    texte = json.dumps(instance_vers_dict(inst), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


def stocker_instance(inst: Instance) -> str:
    sha = empreinte_instance(inst)
    chemin = _sous("instances") / f"{sha}.json"
    if not chemin.exists():
        ecrire_json(chemin, instance_vers_dict(inst), ecraser=False)
    return sha


def charger_instance(sha: str) -> Instance:
    return instance_depuis_dict(lire_json(_sous("instances") / f"{sha}.json"))


# ---------------------------------------------------------------------------
# Indisponibilités INITIALES déclarées avant la génération (contraintes STRICTES)
# ---------------------------------------------------------------------------
def _cle(taille: str, graine: int) -> str:
    """Clé des états de travail (absences, préférences) : suffixée par le modèle temporel,
    pour ne jamais relire un ancien état v1 (J1-C4 = 14:00) dans une instance v2 (J1-C4 = 10:00)."""
    return f"{taille}_seed{graine}_{MODELE.nom}"


def creneaux_periode(inst: Instance, jour: str, periode: str) -> list[str]:
    """Créneaux d'un jour : tous (journée entière), ou seulement ceux de la période."""
    if periode not in PERIODES:
        raise ValueError(f"Période inconnue : {periode}")
    return [c.id for c in inst.creneaux if c.jour == jour and (periode == "journee" or c.periode == periode)]


def creneaux_absence(inst: Instance, jour: str, periode: str | None = None, debut: str | None = None,
                     fin: str | None = None) -> tuple[list[str], str, str]:
    """Créneaux bloqués par une indisponibilité : par horaire (debut, fin), sinon par période.

    Tout créneau qui CHEVAUCHE l'intervalle est bloqué. Renvoie (créneaux, début, fin).
    """
    if debut is None or fin is None:
        debut, fin = HEURES_PERIODE[periode or "journee"]
    creneaux = creneaux_chevauchant(inst.creneaux, jour, debut, fin)
    if not creneaux:
        raise ValueError(f"Aucun créneau de soutenance entre {debut} et {fin} : rien à bloquer.")
    return creneaux, debut, fin


def lister_absences(taille: str, graine: int) -> list[dict]:
    chemin = _sous("absences") / f"{_cle(taille, graine)}.json"
    return lire_json(chemin)["absences"] if chemin.exists() else []


def _sauver_absences(taille: str, graine: int, absences: list[dict]) -> None:
    _ecrire_atomique(_sous("absences") / f"{_cle(taille, graine)}.json",
                     {"instance": _cle(taille, graine), "absences": absences})


def ajouter_absence(taille: str, graine: int, inst: Instance, enseignant: str, jour: str,
                    periode: str | None = None, debut: str | None = None, fin: str | None = None,
                    date_jour: str | None = None) -> dict:
    """Absence rattachée à UNE instance (taille + graine + modèle) ; un doublon exact n'est pas ajouté.

    Par horaire (debut, fin, pas de 30 min) ou par période (journée, matin, après-midi).
    date_jour (ISO) : date RÉELLE du jour visé. Si la date de début de session change ensuite, l'indisponibilité
    reste attachée à cette date (voir indisponibilites_session) ; sans date_jour : rattachée au numéro de jour."""
    if enseignant not in {e.id for e in inst.enseignants}:
        raise ValueError(f"Enseignant inconnu : {enseignant}")
    if jour not in {j["id"] for j in inst.jours}:
        raise ValueError(f"Jour inconnu pour cette instance : {jour}")
    horaire = debut is not None and fin is not None
    if horaire and not {debut, fin} <= set(MODELE.heures_possibles()):
        raise ValueError(f"Heures hors de la grille de {MODELE.duree_min} min : {debut}–{fin}")
    creneaux, debut, fin = creneaux_absence(inst, jour, periode, debut, fin)
    periode = "horaire" if horaire else (periode or "journee")
    absences = lister_absences(taille, graine)
    for a in absences:
        if (a["enseignant"], a.get("date_jour") or a["jour"], a.get("debut"), a.get("fin")) == \
                (enseignant, date_jour or jour, debut, fin):
            return a
    absence = {"id": nouvel_identifiant("ABS"), "enseignant": enseignant, "jour": jour, "periode": periode,
               "debut": debut, "fin": fin, "creneaux": creneaux, "date": _maintenant()}
    if date_jour:
        absence["date_jour"] = date_jour
    _sauver_absences(taille, graine, absences + [absence])
    return absence


def indisponibilites_session(taille: str, graine: int, inst: Instance,
                             dates: dict[str, str] | None) -> tuple[list[dict], list[dict]]:
    """Indisponibilités initiales applicables à la session courante : (actives, hors_session).

    Une indisponibilité DATÉE est rattachée au jour de la session qui porte sa date (numéro de jour et créneaux
    recalculés) ; si sa date n'appartient plus à la session, elle est mise de côté (jamais supprimée).
    Une indisponibilité sans date (ancien enregistrement) garde son numéro de jour."""
    par_date = {iso: jid for jid, iso in (dates or {}).items()}
    jours = {j["id"] for j in inst.jours}
    actives, hors = [], []
    for a in lister_absences(taille, graine):
        a = dict(a)
        if a.get("date_jour"):
            if a["date_jour"] not in par_date:
                hors.append(a)
                continue
            a["jour"] = par_date[a["date_jour"]]
        elif a["jour"] not in jours:
            hors.append(a)
            continue
        horaire = a.get("periode") == "horaire"
        a["creneaux"], _, _ = creneaux_absence(inst, a["jour"], None if horaire else a.get("periode"),
                                               a.get("debut") if horaire else None, a.get("fin") if horaire else None)
        actives.append(a)
    return actives, hors


def supprimer_absence(taille: str, graine: int, absence_id: str) -> None:
    _sauver_absences(taille, graine, [a for a in lister_absences(taille, graine) if a["id"] != absence_id])


# Vocabulaire métier. Deux notions DISTINCTES :
#   - indisponibilité INITIALE : connue avant la génération (page « Planifier »), rattachée aux données,
#     intégrée à l'instance au moment de la génération ;
#   - absence IMPRÉVUE : survient après qu'un planning existe (page « Absences imprévues »), appliquée à
#     l'instance du planning PARENT par replanifier() (champ « perturbation », nature « absence_imprevue »).
# Les anciens noms (ajouter_absence…) et le dossier de stockage « absences/ » sont conservés (compatibilité).
lister_indisponibilites_initiales = lister_absences
ajouter_indisponibilite_initiale = ajouter_absence
supprimer_indisponibilite_initiale = supprimer_absence


def indisponibilites_initiales_de(execution: dict) -> list[dict]:
    """Indisponibilités initiales d'une génération (anciens enregistrements : champ « absences »)."""
    return execution.get("indisponibilites_initiales", execution.get("absences")) or []


def instance_avec_absences(inst: Instance, absences: list[dict]) -> Instance:
    """Copie de l'instance où chaque absence s'ajoute aux indisponibilités de l'enseignant (CD6).

    CD6 est appliquée par CP-SAT et par Contract Net, et contrôlée par le vérificateur indépendant.
    L'instance d'origine n'est pas modifiée.
    """
    nouvelle = copy.deepcopy(inst)
    par_id = {e.id: e for e in nouvelle.enseignants}
    for a in absences:
        ens = par_id[a["enseignant"]]
        ens.indisponibilites = sorted(set(ens.indisponibilites) | set(a["creneaux"]))
    if absences:
        nouvelle.meta["absences_declarees"] = [_resume_absence(a) for a in absences]
    return nouvelle


def _resume_absence(a: dict) -> dict:
    return {k: a.get(k) for k in ("enseignant", "jour", "periode", "debut", "fin", "creneaux")}


def diagnostic(inst: Instance, prefs: list[Preference]) -> list[str]:
    """Raisons évidentes d'impossibilité (conditions nécessaires), en langage simple."""
    return verifier_coherence(inst, prefs)["problemes"]


# ---------------------------------------------------------------------------
# Préférences : référence générateur (activables) + saisies NLP (validation humaine)
# ---------------------------------------------------------------------------


def etat_preferences(taille: str, graine: int) -> dict:
    chemin = _sous("preferences") / f"{_cle(taille, graine)}.json"
    if chemin.exists():
        return lire_json(chemin)
    return {"instance": _cle(taille, graine), "generateur_inactives": [], "saisies": []}


def _sauver_etat(taille: str, graine: int, etat: dict) -> None:
    _ecrire_atomique(_sous("preferences") / f"{_cle(taille, graine)}.json", etat)


def enregistrer_evenement(type_: str, taille: str, graine: int, details: dict) -> dict:
    """Trace d'une décision humaine (fichier evenements/EVT-….json, jamais réécrit)."""
    evt = {"id": nouvel_identifiant("EVT"), "type": type_, "date": _maintenant(), "taille": taille,
           "graine": graine, "modele_temporel": MODELE.nom, **details}
    ecrire_json(_sous("evenements") / f"{evt['id']}.json", evt, ecraser=False)
    return evt


def lister_evenements() -> list[dict]:
    sortie = []
    for chemin in _sous("evenements").glob("*.json"):
        try:
            sortie.append(lire_json(chemin))
        except (OSError, ValueError):
            continue
    return sorted(sortie, key=lambda d: d["id"].split("-", 1)[1], reverse=True)


def definir_generateur_actif(taille: str, graine: int, pref_id: str, actif: bool, stricte: bool = False,
                             confirmation: str | None = None) -> dict:
    """Active / désactive une préférence de référence. Désactiver une préférence STRICTE revient à relâcher
    une contrainte obligatoire : confirmation écrite exigée et décision tracée (N6)."""
    if stricte and not actif and not (confirmation or "").strip():
        raise ValueError("Désactiver une préférence stricte exige une confirmation écrite.")
    etat = etat_preferences(taille, graine)
    inactives = set(etat["generateur_inactives"])
    avant = pref_id in inactives
    (inactives.discard if actif else inactives.add)(pref_id)
    etat["generateur_inactives"] = sorted(inactives)
    _sauver_etat(taille, graine, etat)
    if avant == actif:                                   # changement effectif seulement
        enregistrer_evenement("preference_reactivee" if actif else "preference_desactivee", taille, graine,
                              {"preference": pref_id, "stricte": stricte,
                               "confirmation": (confirmation or "").strip() or None})
    return etat


def traduire_et_enregistrer(taille: str, graine: int, enseignant: str, phrase: str, fournisseur) -> dict:
    """Traduit avec le module NLP existant. La saisie est EN ATTENTE (jamais confirmée
    automatiquement) ; une phrase rejetée par le traducteur est enregistrée « rejetée »."""
    r = Traducteur(fournisseur).traduire(phrase)
    brutes = r.traduction["preferences"] if r.acceptee else []
    controle = controler_sens(phrase, [{k: x[k] for k in CHAMPS_REGLE} for x in brutes]) if brutes else None
    saisie = {
        "id": nouvel_identifiant("SAI"), "date": _maintenant(), "enseignant": enseignant, "phrase": phrase,
        "fournisseur": etiquette(fournisseur), "est_llm": fournisseur.est_llm, "duree_s": r.duree_s,
        "traduction_brute": r.traduction, "motif_automatique": r.motif or None, "details_automatiques": r.details,
        "propositions": controle["regles"] if controle else [],
        "propositions_modele": brutes,                       # sortie du traducteur, avant contrôle de sens
        "controle": {k: controle[k] for k in ("ajustements", "bloquants", "ambigu")} if controle else None,
        "statut": "en_attente" if r.acceptee else "rejetee",
        "decision": None if r.acceptee else "rejet automatique du traducteur",
        "regles_validees": [], "preferences": [], "corrigee": False, "date_decision": None,
    }
    etat = etat_preferences(taille, graine)
    etat["saisies"].append(saisie)
    _sauver_etat(taille, graine, etat)
    return saisie


class ValidationRefusee(ValueError):
    """Règles saisies ou corrigées non conformes, ou incompatibles avec l'instance."""


def confirmer_saisie(taille: str, graine: int, inst: Instance, saisie_id: str, regles: list[dict]) -> dict:
    """Validation HUMAINE : `regles` = règles relues (et éventuellement corrigées) au format du schéma.

    Contrôles : format (schéma), puis conversion pour l'instance (jours existants), puis règles du modèle.
    """
    etat = etat_preferences(taille, graine)
    saisie = next(s for s in etat["saisies"] if s["id"] == saisie_id)
    if not regles:
        raise ValidationRefusee("Aucune règle à confirmer.")
    nettoyees = []
    for i, r in enumerate(regles, start=1):
        r = {k: r[k] for k in ("type", "dure", "jours", "periodes", "creneaux", "force") if k in r}
        erreurs = valider_preference_item(r, exiger_extrait=False, prefixe=f"Règle {i} : ")
        if erreurs:
            raise ValidationRefusee(" ; ".join(erreurs))
        nettoyees.append(r)
    contradictions = incompatibilites_regles(nettoyees)       # jamais de règles incompatibles entre elles
    if contradictions:
        raise ValidationRefusee(" ".join(contradictions))
    try:
        prefs = regles_vers_preferences(saisie["phrase"], saisie["enseignant"], nettoyees, inst)
    except ValueError as err:          # JourHorsInstance, DonneesInvalides
        raise ValidationRefusee(str(err)) from err
    proposees = [{k: p[k] for k in ("type", "dure", "jours", "periodes", "creneaux", "force")}
                 for p in saisie["propositions"]]
    saisie.update(statut="confirmee", regles_validees=nettoyees, preferences=[asdict(p) for p in prefs],
                  corrigee=nettoyees != proposees, date_decision=_maintenant(),
                  decision="confirmée telle quelle" if nettoyees == proposees else "corrigée puis confirmée")
    _sauver_etat(taille, graine, etat)
    return saisie


def ajouter_preference_manuelle(taille: str, graine: int, inst: Instance, enseignant: str, regle: dict,
                                texte: str) -> dict:
    """Saisie MANUELLE (sans traduction) : la personne qui la saisit la valide ; mêmes contrôles que confirmer_saisie."""
    saisie = {
        "id": nouvel_identifiant("SAI"), "date": _maintenant(), "enseignant": enseignant, "phrase": texte,
        "fournisseur": "saisie manuelle", "est_llm": False, "duree_s": 0.0, "traduction_brute": None,
        "motif_automatique": None, "details_automatiques": None, "propositions": [regle], "statut": "en_attente",
        "decision": None, "regles_validees": [], "preferences": [], "corrigee": False, "date_decision": None}
    etat = etat_preferences(taille, graine)
    etat["saisies"].append(saisie)
    _sauver_etat(taille, graine, etat)
    try:
        return confirmer_saisie(taille, graine, inst, saisie["id"], [regle])
    except ValidationRefusee:
        rejeter_saisie(taille, graine, saisie["id"])
        raise


def rejeter_saisie(taille: str, graine: int, saisie_id: str, decision: str = "rejetée par l'utilisateur") -> dict:
    etat = etat_preferences(taille, graine)
    saisie = next(s for s in etat["saisies"] if s["id"] == saisie_id)
    saisie.update(statut="rejetee", regles_validees=[], preferences=[], date_decision=_maintenant(),
                  decision=decision)
    _sauver_etat(taille, graine, etat)
    return saisie


def regles_vers_preferences(phrase: str, enseignant: str, regles: list[dict], inst: Instance) -> list[Preference]:
    """Règles au format du schéma (noms de jours « mercredi », périodes, numéros horaires) converties pour CES
    données (même conversion que le traducteur). Un jour absent de la session lève JourHorsInstance."""
    traduction = {"traduisible": True, "confiance": 1.0, "raison_rejet": "",
                  "preferences": [{**r, "extrait": phrase} for r in regles]}
    return vers_preferences(ResultatTraduction(phrase, "acceptee", traduction=traduction), enseignant, inst)


def _saisie_convertie(s: dict, inst: Instance) -> list[Preference]:
    """Règles VALIDÉES d'une saisie confirmée, reconverties pour la session courante (noms de jours → jours
    réels de la session datée). Anciens enregistrements sans règles validées : préférences enregistrées."""
    if s.get("regles_validees"):
        return regles_vers_preferences(s["phrase"], s["enseignant"], s["regles_validees"], inst)
    return preferences_depuis_dict({"preferences": s["preferences"]}, inst)


def regles_hors_session(taille: str, graine: int, inst: Instance) -> list[dict]:
    """Saisies confirmées et corrections dont un jour n'existe pas dans la session courante (ignorées, signalées)."""
    etat = etat_preferences(taille, graine)
    hors = []
    for s in etat["saisies"]:
        if s["statut"] == "confirmee":
            try:
                _saisie_convertie(s, inst)
            except ValueError as err:
                hors.append({"origine": f"sai:{s['id']}", "enseignant": s["enseignant"], "phrase": s["phrase"],
                             "raison": str(err)})
    for c in corrections_actives(etat):
        try:
            regles_vers_preferences(c["phrase"], c["enseignant"], [c["regle_corrigee"]], inst)
        except ValueError as err:
            hors.append({"origine": c["origine"], "enseignant": c["enseignant"], "phrase": c["phrase"],
                         "raison": str(err)})
    return hors


def preferences_avec_origine(taille: str, graine: int, inst: Instance,
                             prefs_generateur: list[Preference]) -> list[tuple[str, Preference]]:
    """(origine stable, préférence) dans l'ordre transmis aux solveurs. Origine : « gen:P003 » (référence
    générateur) ou « sai:SAI-…:2 » (2e règle d'une saisie confirmée). Les numéros P001… sont réattribués à
    chaque appel ; l'origine, elle, ne change pas (elle sert à tracer un assouplissement validé).

    Une CORRECTION validée d'une préférence de référence remplace la règle d'origine (qui reste conservée dans
    les données et dans la trace) ; un assouplissement validé s'applique ensuite. Une règle dont un jour n'existe
    pas dans la session courante est ignorée et signalée (regles_hors_session), jamais déplacée vers un autre jour."""
    etat = etat_preferences(taille, graine)
    inactives = set(etat["generateur_inactives"])
    assouplies = {a["origine"] for a in assouplissements_actifs(etat)}
    corrigees = {c["origine"]: c for c in corrections_actives(etat)}
    sortie = []
    for p in prefs_generateur:
        if p.id in inactives:
            continue
        origine, q = f"gen:{p.id}", copy.deepcopy(p)
        if origine in corrigees:
            try:
                c = regles_vers_preferences(p.texte_source, p.enseignant, [corrigees[origine]["regle_corrigee"]], inst)[0]
            except ValueError:
                continue                                   # jour hors session : signalé, non transmis
            q.type, q.dure, q.cible, q.force = c.type, c.dure, c.cible, c.force
        sortie.append((origine, q))
    for s in etat["saisies"]:
        if s["statut"] == "confirmee":
            try:
                prefs = _saisie_convertie(s, inst)
            except ValueError:
                continue                                   # jour hors session : signalé, non transmis
            sortie += [(f"sai:{s['id']}:{k}", p) for k, p in enumerate(prefs, start=1)]
    for k, (origine, p) in enumerate(sortie, start=1):
        p.id = f"P{k:03d}"
        if origine in assouplies:                     # assouplissement VALIDÉ par l'administrateur
            p.dure = False
    return sortie


# ---------------------------------------------------------------------------
# Corrections des préférences de RÉFÉRENCE (validation humaine, traçables, annulables ; l'origine est conservée)
# ---------------------------------------------------------------------------
CHAMPS_REGLE = ("type", "dure", "jours", "periodes", "creneaux", "force")


def regle_de(p: Preference, inst: Instance) -> dict:
    """Règle au format du schéma (noms de jours, périodes, numéros horaires 1..6) d'une préférence du modèle."""
    noms = {j["id"]: j["libelle"] for j in inst.jours}
    debuts = {c.id: c.debut for c in inst.creneaux}
    heures = {minutes(debuts[c]) for c in p.cible.creneaux}
    # numéro horaire k du schéma (grille d'1 h) dont la plage [début, début + 60 min[ contient le créneau
    numeros = sorted({k for k, h in DEBUT_CRENEAU.items() for m in heures if minutes(h) <= m < minutes(h) + 60})
    return {"type": p.type, "dure": p.dure, "jours": [noms[j] for j in p.cible.jours],
            "periodes": list(p.cible.periodes), "creneaux": numeros, "force": p.force}


def corrections_actives(etat: dict) -> list[dict]:
    return [c for c in etat.get("corrections", []) if not c.get("annulation")]


def corriger_preference(taille: str, graine: int, inst: Instance, prefs_generateur: list[Preference],
                        pref_id: str, regle: dict, confirmation: str) -> dict:
    """Correction d'une préférence de référence, APRÈS confirmation humaine écrite. La règle d'origine est
    enregistrée avec la correction ; la règle corrigée devient celle transmise aux deux méthodes."""
    if not confirmation.strip():
        raise ValidationRefusee("Une confirmation écrite est obligatoire pour corriger une préférence.")
    p = next(x for x in prefs_generateur if x.id == pref_id)
    regle = {k: regle[k] for k in CHAMPS_REGLE}
    erreurs = valider_preference_item(regle, exiger_extrait=False)
    if erreurs:
        raise ValidationRefusee(" ; ".join(erreurs))
    try:
        regles_vers_preferences(p.texte_source, p.enseignant, [regle], inst)
    except ValueError as err:
        raise ValidationRefusee(str(err)) from err
    etat = etat_preferences(taille, graine)
    origine = f"gen:{pref_id}"
    for c in corrections_actives(etat):                  # une seule correction en vigueur par préférence
        if c["origine"] == origine:
            raise ValidationRefusee("Une correction est déjà en vigueur : annulez-la d'abord.")
    correction = {"id": nouvel_identifiant("COR"), "origine": origine, "preference": pref_id,
                  "enseignant": p.enseignant, "phrase": p.texte_source, "regle_initiale": regle_de(p, inst),
                  "regle_corrigee": regle, "confirmation": confirmation.strip(), "date": _maintenant(),
                  "annulation": None}
    etat.setdefault("corrections", []).append(correction)
    _sauver_etat(taille, graine, etat)
    enregistrer_evenement("preference_corrigee", taille, graine,
                          {"correction": correction["id"], "preference": pref_id, "phrase": p.texte_source,
                           "regle_initiale": correction["regle_initiale"], "regle_corrigee": regle,
                           "confirmation": correction["confirmation"]})
    return correction


def annuler_correction(taille: str, graine: int, correction_id: str, motif: str) -> dict:
    """Annule une correction : la règle d'origine redevient celle transmise. Rien n'est effacé."""
    if not motif.strip():
        raise ValidationRefusee("Le motif de l'annulation est obligatoire.")
    etat = etat_preferences(taille, graine)
    c = next(x for x in etat.get("corrections", []) if x["id"] == correction_id)
    if c.get("annulation"):
        raise ValidationRefusee("Cette correction est déjà annulée.")
    c["annulation"] = {"date": _maintenant(), "motif": motif.strip()}
    _sauver_etat(taille, graine, etat)
    enregistrer_evenement("correction_annulee", taille, graine,
                          {"correction": correction_id, "preference": c["preference"], "phrase": c["phrase"],
                           "motif": motif.strip()})
    return c


def assouplissements_actifs(etat: dict) -> list[dict]:
    """Assouplissements validés et non annulés (une annulation ajoute « annulation », sans rien effacer)."""
    return [a for a in etat.get("assouplissements", []) if not a.get("annulation")]


def preferences_reference_affichees(taille: str, graine: int, inst: Instance,
                                    prefs_generateur: list[Preference]) -> list[dict]:
    """Préférences de référence telles qu'elles sont RÉELLEMENT transmises aux solveurs (même calcul que
    preferences_avec_origine) : active ou non, stricte / souple / assouplie, et trace de l'assouplissement."""
    etat = etat_preferences(taille, graine)
    inactives = set(etat["generateur_inactives"])
    effectives = {o: p for o, p in preferences_avec_origine(taille, graine, inst, prefs_generateur)}
    traces = {a["origine"]: a for a in assouplissements_actifs(etat)}
    corrections = {c["origine"]: c for c in corrections_actives(etat)}
    regles_par_phrase: dict[tuple, int] = {}
    for p in prefs_generateur:
        regles_par_phrase[(p.enseignant, p.texte_source)] = regles_par_phrase.get((p.enseignant, p.texte_source), 0) + 1
    lignes = []
    for p in prefs_generateur:
        origine = f"gen:{p.id}"
        eff = effectives.get(origine)
        if eff is None:                                   # désactivée : règle qu'elle aurait (correction comprise)
            eff = copy.deepcopy(p)
            if origine in corrections:
                try:
                    c = regles_vers_preferences(p.texte_source, p.enseignant,
                                                [corrections[origine]["regle_corrigee"]], inst)[0]
                    eff.type, eff.dure, eff.cible, eff.force = c.type, c.dure, c.cible, c.force
                except ValueError:
                    pass
            if origine in traces:
                eff.dure = False
        if origine in traces:
            nature = "assouplie"
        else:
            nature = "stricte" if eff.dure else "souple"
        lignes.append({"id": p.id, "origine": origine, "preference": p, "effective": eff,
                       "active": p.id not in inactives, "stricte_a_l_origine": p.dure, "nature": nature,
                       "transmise_stricte": bool(origine in effectives and effectives[origine].dure),
                       "assouplissement": traces.get(origine), "correction": corrections.get(origine),
                       "regles_dans_la_phrase": regles_par_phrase[(p.enseignant, p.texte_source)]})
    return lignes


def doublons_preferences(taille: str, graine: int, inst: Instance,
                         prefs_generateur: list[Preference]) -> dict[str, list[str]]:
    """Règles ACTIVES identiques pour un même enseignant (même type, dureté, jours, périodes, créneaux), quelle
    que soit leur origine (référence, saisie en français, correction) : {origine: [autres origines identiques]}.
    Une phrase composée qui donne plusieurs règles DIFFÉRENTES n'est pas un doublon."""
    groupes: dict[tuple, list[str]] = {}
    for origine, p in preferences_avec_origine(taille, graine, inst, prefs_generateur):
        cle = (p.enseignant, p.type, p.dure, tuple(sorted(p.cible.jours)), tuple(sorted(p.cible.periodes)),
               tuple(sorted(p.cible.creneaux)))
        groupes.setdefault(cle, []).append(origine)
    return {o: [x for x in g if x != o] for g in groupes.values() if len(g) > 1 for o in g}


def assouplir_preference(taille: str, graine: int, origine: str, confirmation: str, variante: str | None = None) -> dict:
    """Préférence stricte rendue souple, APRÈS confirmation humaine (texte obligatoire). Tracé, réversible."""
    if not confirmation.strip():
        raise ValueError("Une confirmation de l'enseignant est obligatoire pour assouplir une préférence.")
    etat = etat_preferences(taille, graine)
    trace = {"origine": origine, "confirmation": confirmation.strip(), "date": _maintenant(), "variante": variante}
    etat.setdefault("assouplissements", [])
    if origine not in {a["origine"] for a in assouplissements_actifs(etat)}:
        etat["assouplissements"].append(trace)
    _sauver_etat(taille, graine, etat)
    return trace


def preferences_autorisees(taille: str, graine: int, inst: Instance,
                           prefs_generateur: list[Preference]) -> tuple[list[Preference], dict]:
    """Préférences transmises aux solveurs : référence générateur ACTIVES + saisies CONFIRMÉES.
    Les saisies en attente ou rejetées ne sont jamais transmises."""
    etat = etat_preferences(taille, graine)
    inactives = set(etat["generateur_inactives"])
    gen = [p for p in prefs_generateur if p.id not in inactives]
    confirmees = [s for s in etat["saisies"] if s["statut"] == "confirmee"]
    presents = {e.id for e in inst.enseignants}               # enseignant retiré des données : règle non transmise
    sortie = [p for _, p in preferences_avec_origine(taille, graine, inst, prefs_generateur) if p.enseignant in presents]
    resume = {"generateur_actives": len(gen), "generateur_total": len(prefs_generateur),
              "saisies_confirmees": len(confirmees),
              "saisies_en_attente": sum(s["statut"] == "en_attente" for s in etat["saisies"]),
              "saisies_rejetees": sum(s["statut"] == "rejetee" for s in etat["saisies"]),
              "preferences": len(sortie)}
    return sortie, resume


# ---------------------------------------------------------------------------
# Lecture de l'historique
# ---------------------------------------------------------------------------
def charger_execution(ident: str) -> dict:
    return lire_json(_sous("executions") / f"{ident}.json")


def charger_planning(ident: str) -> dict:
    return lire_json(_sous("plannings") / f"{ident}.json")


def lister_executions(type_: str | None = None) -> list[dict]:
    """Plus récentes d'abord. Fichiers illisibles ignorés (jamais supprimés)."""
    sortie = []
    for chemin in _sous("executions").glob("*.json"):
        try:
            d = lire_json(chemin)
        except (OSError, ValueError):
            continue
        if type_ is None or d.get("type") == type_:
            sortie.append(d)
    return sorted(sortie, key=lambda d: d["id"].split("-", 1)[1], reverse=True)


def enfants(plan_id: str) -> list[dict]:
    out = []
    for chemin in _sous("plannings").glob("*.json"):
        try:
            d = lire_json(chemin)
        except (OSError, ValueError):
            continue
        if d.get("parent") == plan_id:
            out.append(d)
    return sorted(out, key=lambda d: d["id"])


# ---------------------------------------------------------------------------
# Génération : CP-SAT ET Contract Net, mêmes données, vérification, enregistrement
# ---------------------------------------------------------------------------
def _verdict(ind: dict) -> dict:
    return {k: ind[k] for k in ("valide", "placees", "total", "violations_dures", "taux_souples", "score_Z",
                                "temps_s", "messages", "statut_solveur", "optimalite_prouvee")}


def signature(taille: str, graine: int, prefs: list[Preference], limite: float, type_: str = "generation",
              extra: dict | None = None) -> str:
    """Empreinte d'une requête : sert à prévenir une relance involontaire identique."""
    texte = json.dumps({"type": type_, "taille": taille, "graine": graine, "limite": limite, "extra": extra,
                        "preferences": [{**asdict(p), "id": None} for p in prefs]}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


def execution_existante(sig: str) -> dict | None:
    return next((e for e in lister_executions() if e.get("signature") == sig), None)


def planning_propose(execution: dict) -> str | None:
    """Méthode dont le planning est montré par défaut : planning VALIDE au meilleur score Z
    (le plus faible) ; à égalité, CP-SAT. None si aucun planning valide."""
    valides = [m for m in METHODES if m in execution["verdicts"] and execution["verdicts"][m]["valide"]]
    if not valides:
        return None
    return min(valides, key=lambda m: (execution["verdicts"][m]["score_Z"], METHODES.index(m)))


def creer_execution(taille: str, graine: int, prefs: list[Preference], resume_preferences: dict,
                    limite_deterministe: float = LIMITE_DETERMINISTE,
                    progression: Callable[[str], None] | None = None,
                    indisponibilites_initiales: list[dict] | None = None, date_debut: date | None = None,
                    absences: list[dict] | None = None, variante: str | None = None) -> dict:
    """Les deux méthodes reçoivent la MÊME instance (indisponibilités initiales comprises, appliquées UNE fois)
    et les MÊMES préférences. date_debut (un lundi) : dates réelles et intitulés, enregistrés À CÔTÉ du
    planning (jamais dedans). « absences » : ancien nom du paramètre, accepté pour compatibilité.
    Les ajustements validés (jours ajoutés, libérations, jurys) s'appliquent à une copie des données ;
    « variante » : identifiant de la variante validée à l'origine de cette génération (traçabilité)."""
    if indisponibilites_initiales is not None and absences is not None:
        raise ValueError("Indiquer les indisponibilités initiales une seule fois.")
    avancer = progression or (lambda _m: None)
    absences = indisponibilites_initiales if indisponibilites_initiales is not None else (absences or [])
    aj = ajustements_effectifs(ajustements(taille, graine))
    base, _ = instance_effective(taille, graine, date_debut)   # données DATÉES (noms de jours réels)
    inst = instance_avec_absences(base, absences)
    calendrier = calendrier_de(inst, date_debut)            # jours réels, contrôlés contre les données
    sha = stocker_instance(inst)
    exe_id = nouvel_identifiant("EXE")
    plannings, verdicts = {}, {}
    for m in METHODES:
        avancer(f"{'CP-SAT' if m == 'cpsat' else 'Contract Net'} : planification et vérification")
        res = demo.planifier(inst, prefs, m, graine=graine, limite_deterministe=limite_deterministe,
                             poids_equilibrage=POIDS_EQUILIBRAGE)
        ind = demo.indicateurs(res)
        plan_id = nouvel_identifiant("PLAN")
        ecrire_json(_sous("plannings") / f"{plan_id}.json", {
            "id": plan_id, "type": "planning", "execution": exe_id, "methode": m, "parent": None,
            "perturbation": None, "date": _maintenant(), "taille": taille, "graine": graine,
            "instance_sha": sha, "planning": res["planning"], "verification": res["verification"],
            "indicateurs": ind, "calendrier": calendrier,
            "soutenances": details_soutenances(inst, res["planning"], calendrier and calendrier["dates"])},
            ecraser=False)
        plannings[m], verdicts[m] = plan_id, _verdict(ind)
    avancer("Enregistrement de l'exécution")
    execution = {
        "id": exe_id, "type": "generation", "date": _maintenant(), **info_git(), "versions": versions(),
        "taille": taille, "graine": graine, "instance_sha": sha, "instance_nom": inst.meta.get("nom"),
        "parametres": {"limite_deterministe": limite_deterministe, "graine_solveur": graine, "max_tours": 5,
                       "poids_equilibrage": POIDS_EQUILIBRAGE},
        "preferences": [asdict(p) for p in prefs], "resume_preferences": resume_preferences,
        "modele_temporel": inst.parametres.get("modele_temporel", "v1-60min"), "calendrier": calendrier,
        "indisponibilites_initiales": [_resume_absence(a) for a in absences],
        "ajustements": aj, "variante": variante,
        "plannings": plannings, "verdicts": verdicts, "diagnostic": diagnostic(inst, prefs),
        "signature": signature_generation(taille, graine, prefs, limite_deterministe, absences, date_debut, aj)}
    ecrire_json(_sous("executions") / f"{exe_id}.json", execution, ecraser=False)
    return execution


def signature_generation(taille: str, graine: int, prefs: list[Preference], limite: float, absences: list[dict],
                         date_debut: date | None = None, ajustements_: dict | None = None) -> str:
    """Même calcul pour l'interface (détection d'une relance identique) et pour l'enregistrement.
    La semaine choisie et les ajustements validés en font partie ; sans eux, signature identique à l'ancienne."""
    extra = _signature_absences(absences)
    if POIDS_EQUILIBRAGE:                       # β = 0 : signature identique à celle d'avant l'équilibrage
        extra["equilibrage"] = POIDS_EQUILIBRAGE
    if est_dates_choisies(date_debut):
        extra["dates_choisies"] = [d.isoformat() for d in valider_dates_choisies(date_debut)]
    elif date_debut:
        extra["date_debut"] = date_debut.isoformat()
    if ajustements_ and (ajustements_.get("jours_supplementaires") or ajustements_.get("liberations")
                         or ajustements_.get("jurys") or ajustements_.get("donnees")):
        extra["ajustements"] = ajustements_
    return signature(taille, graine, prefs, limite, extra=extra)


def _signature_absences(absences: list[dict]) -> dict:
    """Le modèle temporel fait partie de la signature : jamais de « doublon » entre v1 et v2."""
    return {"modele": MODELE.nom,
            "absences": sorted((a["enseignant"], a["jour"], a.get("debut"), a.get("fin")) for a in absences)}


# ---------------------------------------------------------------------------
# Replanification : même parent, même perturbation, deux méthodes, deux enfants
# ---------------------------------------------------------------------------
def soutenances_touchees(plan: dict, inst: Instance, enseignant: str, jour: str, periode: str = "journee",
                         debut: str | None = None, fin: str | None = None) -> list[str]:
    """Soutenances du planning où l'enseignant siège pendant l'indisponibilité (aperçu avant replanification)."""
    try:
        creneaux, _, _ = creneaux_absence(inst, jour, periode, debut, fin)
    except ValueError:
        return []
    pert = {"enseignant": enseignant, "jour": jour, "creneaux": creneaux, "graine": None}
    return soutenances_impactees(inst, plan["planning"], pert)


def creneaux_deja_indisponibles(inst: Instance, enseignant: str, creneaux: list[str]) -> list[str]:
    """Créneaux de l'absence imprévue DÉJÀ bloqués dans le planning (indisponibilité initiale, absence
    imprévue antérieure ou indisponibilité connue). Tous bloqués = rien de nouveau, replanifier est inutile."""
    connus = set(next(e for e in inst.enseignants if e.id == enseignant).indisponibilites)
    return [c for c in creneaux if c in connus]


def perturbations_possibles(plan: dict, inst: Instance) -> list[dict]:
    """Couples (enseignant, jour) avec le nombre de soutenances du plan touchées (0 possible)."""
    sortie = []
    for e in inst.enseignants:
        for j in inst.jours:
            pert = {"enseignant": e.id, "jour": j["id"],
                    "creneaux": [c.id for c in inst.creneaux if c.jour == j["id"]], "graine": None}
            sortie.append({"enseignant": e.id, "nom": e.nom, "jour": j["id"], "libelle": j["libelle"],
                           "touchees": len(soutenances_impactees(inst, plan["planning"], pert))})
    return sortie


def replanifier(plan_id: str, enseignant: str, jour: str, limite_deterministe: float = LIMITE_DETERMINISTE,
                progression: Callable[[str], None] | None = None, periode: str = "journee",
                debut: str | None = None, fin: str | None = None) -> dict:
    """Absence imprévue (horaire précis, ou journée / matin / après-midi) appliquée aux DEUX méthodes,
    depuis le même parent. Les créneaux bloqués sont ceux qui CHEVAUCHENT l'intervalle."""
    avancer = progression or (lambda _m: None)
    parent = charger_planning(plan_id)
    source = charger_execution(parent["execution"])
    inst = charger_instance(parent["instance_sha"])
    if modele_de(inst.parametres) != MODELE.nom:              # jamais deux modèles temporels mélangés
        raise ValueError(f"Ce planning utilise le modèle {modele_de(inst.parametres)} ; l'application "
                         f"replanifie uniquement les plannings {MODELE.nom}.")
    if enseignant not in {e.id for e in inst.enseignants} or jour not in {j["id"] for j in inst.jours}:
        raise ValueError("Enseignant ou jour inconnu pour cette instance.")
    if not parent["verification"]["valide"]:
        raise ValueError("Seul un planning valide peut être replanifié.")
    prefs = preferences_depuis_dict({"preferences": source["preferences"]}, inst)
    graine = source["graine"]
    calendrier = parent.get("calendrier") or source.get("calendrier")    # mêmes dates que le parent
    horaire = debut is not None and fin is not None
    creneaux, debut, fin = creneaux_absence(inst, jour, periode, debut, fin)
    periode = "horaire" if horaire else periode
    pert = {"enseignant": enseignant, "jour": jour, "periode": periode, "debut": debut, "fin": fin,
            "creneaux": creneaux, "graine": None}
    # L'instance du parent contient DÉJÀ les indisponibilités initiales et les absences imprévues antérieures :
    # on n'ajoute que l'absence imprévue (union d'ensembles : jamais appliquée deux fois).
    deja = creneaux_deja_indisponibles(inst, enseignant, creneaux)
    inst_p = appliquer_perturbation(inst, pert)
    sha_p = stocker_instance(inst_p)
    impactees = soutenances_impactees(inst_p, parent["planning"], pert)
    rep_id = nouvel_identifiant("REP")
    prefs_json = {"preferences": [asdict(p) for p in prefs]}
    plannings, verdicts = {}, {}
    for m in METHODES:
        avancer(f"{'CP-SAT' if m == 'cpsat' else 'Contract Net'} : replanification et vérification")
        if m == "cpsat":
            planning = resoudre(inst_p, prefs, limite_deterministe=limite_deterministe, graine=graine,
                                planning_reference=parent["planning"], poids_equilibrage=POIDS_EQUILIBRAGE)
            mode = planning["mesures"]["stabilite"]["mode"]
        else:
            planning = Coordinateur(inst_p, prefs, poids_equilibrage=POIDS_EQUILIBRAGE).replanifier(
                parent["planning"], pert)
            mode = planning["mesures"]["mode_replanification"]
        verification = verifier(asdict(inst_p), prefs_json, planning)
        ind = demo.indicateurs({"planning": planning, "verification": verification})
        dep = mesurer_deplacements(parent["planning"], planning, impactees)
        enfant_id = nouvel_identifiant("PLAN")
        ecrire_json(_sous("plannings") / f"{enfant_id}.json", {
            "id": enfant_id, "type": "planning", "execution": rep_id, "methode": m, "parent": plan_id,
            "perturbation": pert, "date": _maintenant(), "taille": source["taille"], "graine": graine,
            "instance_sha": sha_p, "planning": planning, "verification": verification, "indicateurs": ind,
            "replanification": {"mode": mode, **dep}, "calendrier": calendrier,
            "soutenances": details_soutenances(inst_p, planning, calendrier and calendrier["dates"])},
            ecraser=False)
        plannings[m] = enfant_id
        verdicts[m] = {**_verdict(ind), "nb_deplacees": dep["nb_deplacees"], "mode": mode}
    avancer("Enregistrement de la replanification")
    rep = {"id": rep_id, "type": "replanification", "nature": "absence_imprevue", "date": _maintenant(),
           **info_git(), "versions": versions(), "creneaux_deja_indisponibles": deja,
           "taille": source["taille"], "graine": graine, "modele_temporel": MODELE.nom, "calendrier": calendrier,
           "instance_sha": sha_p,
           "instance_source_sha": parent["instance_sha"], "planning_parent": plan_id,
           "methode_parent": parent["methode"], "execution_parent": parent["execution"], "perturbation": pert,
           "soutenances_touchees": impactees, "parametres": {"limite_deterministe": limite_deterministe, "poids_equilibrage": POIDS_EQUILIBRAGE},
           "preferences": prefs_json["preferences"], "plannings": plannings, "verdicts": verdicts,
           "diagnostic": diagnostic(inst_p, prefs),
           "signature": signature(source["taille"], graine, prefs, limite_deterministe, "replanification",
                                  {"parent": plan_id, "enseignant": enseignant, "jour": jour,
                                   "debut": debut, "fin": fin})}
    ecrire_json(_sous("executions") / f"{rep_id}.json", rep, ecraser=False)
    return rep


# ---------------------------------------------------------------------------
# Modèle temporel d'une exécution, explication d'une impossibilité (langage simple)
# ---------------------------------------------------------------------------
def modele_execution(e: dict) -> str:
    """« v1-60min » ou « v2-30min ». Les anciens enregistrements sans champ sont relus depuis l'instance."""
    if e.get("modele_temporel"):
        return e["modele_temporel"]
    return modele_de(charger_instance(e["instance_sha"]).parametres)


def plages_lisibles(inst: Instance, ids: set[str]) -> list[str]:
    """{J1-C1…J1-C12} → ["lundi toute la journée"] ; plages contiguës sinon (« mardi 10:00–11:30 »)."""
    sortie = []
    for j in inst.jours:
        du_jour = [c for c in inst.creneaux if c.jour == j["id"]]
        pris = [c for c in du_jour if c.id in ids]
        if not pris:
            continue
        nom = j["libelle"]
        if len(pris) == len(du_jour):
            sortie.append(f"{nom} toute la journée")
            continue
        for p, libelle in (("matin", "matin"), ("apres-midi", "après-midi")):
            de_p = [c for c in du_jour if c.periode == p]
            if de_p and all(c.id in ids for c in de_p):
                sortie.append(f"{nom} {libelle}")
                pris = [c for c in pris if c.periode != p]
        morceaux = []
        for c in sorted(pris, key=lambda c: c.debut):
            if morceaux and morceaux[-1][1] == c.debut:
                morceaux[-1][1] = c.fin
            else:
                morceaux.append([c.debut, c.fin])
        sortie += [f"{nom} {a}–{b}" for a, b in morceaux]
    return sortie


def expliquer_impossibilite(rep: dict) -> dict:
    """Pourquoi une génération ou une replanification n'a pas de solution valide, à partir des contraintes
    STRICTES enregistrées.

    Ne relâche rien : liste, pour chaque soutenance bloquée, ce qui rend chaque membre du jury indisponible
    (absence imprévue, indisponibilité initiale déclarée, indisponibilité connue, préférence stricte).
    Si aucune cause simple n'est isolée, le dit honnêtement (combinaison de contraintes)."""
    inst = charger_instance(rep["instance_sha"])
    prefs = preferences_depuis_dict({"preferences": rep["preferences"]}, inst)
    pert = rep.get("perturbation") or {"enseignant": None, "creneaux": []}
    absence = set(pert["creneaux"])
    source = rep if rep["type"] == "generation" else _execution_racine(rep)
    declarees: dict[str, set] = {}
    for a in indisponibilites_initiales_de(source) if source else []:
        declarees.setdefault(a["enseignant"], set()).update(a["creneaux"])
    tous = set(inst.ids_creneaux())
    noms = {e.id: e.nom for e in inst.enseignants}
    indispo = {e.id: set(e.indisponibilites) for e in inst.enseignants}
    interdits = {e.id: creneaux_interdits(e.id, inst, prefs) for e in inst.enseignants}

    def raisons(m: str) -> list[str]:
        r = []
        imprevue = absence if m == pert["enseignant"] else set()
        r += [f"absent {x} (absence imprévue)" for x in plages_lisibles(inst, imprevue)]
        initiale = declarees.get(m, set()) - imprevue
        r += [f"indisponible {x} (indisponibilité déclarée)" for x in plages_lisibles(inst, initiale)]
        autres = indispo[m] - imprevue - initiale
        r += [f"indisponible {x}" for x in plages_lisibles(inst, autres)]
        r += [f"a demandé à ne pas siéger {x} (préférence stricte)"
              for x in plages_lisibles(inst, interdits[m] - indispo[m])]
        return r

    bloquees = []
    for s in inst.soutenances:
        if not set.intersection(*(tous - interdits[m] for m in s.jury)):
            bloquees.append({"soutenance": s.id, "etudiant": s.etudiant,
                             "jury": [{"enseignant": m, "nom": noms[m], "raisons": raisons(m)} for m in s.jury]})
    surcharges = [{"enseignant": e.id, "nom": e.nom, "charge": len(inst.soutenances_de(e.id)),
                   "libres": len(tous - interdits[e.id])}
                  for e in inst.enseignants if len(inst.soutenances_de(e.id)) > len(tous - interdits[e.id])]
    strictes = any(p.dure for p in prefs)
    return {"bloquees": bloquees, "surcharges": surcharges, "preferences_strictes": strictes}


def _execution_racine(rep: dict) -> dict | None:
    """Génération d'origine d'une replanification (en remontant les replanifications successives)."""
    try:
        e = charger_execution(rep["execution_parent"])
        while e["type"] != "generation":
            e = charger_execution(e["execution_parent"])
        return e
    except (OSError, KeyError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Planning de référence : choix MANUEL de l'administrateur, journal séparé (data/operations/references.json).
# Les fichiers de planning ne sont jamais modifiés ; le dernier choix du journal fait foi.
# ---------------------------------------------------------------------------
def _chemin_references() -> Path:
    return dossier() / "references.json"


def journal_references() -> list[dict]:
    chemin = _chemin_references()
    return lire_json(chemin)["choix"] if chemin.exists() else []


def definir_reference(plan_id: str) -> dict:
    """Seul un planning VALIDE du modèle temporel actuel peut devenir la référence."""
    plan = charger_planning(plan_id)
    if not plan["verification"]["valide"]:
        raise ValueError("Un planning non valide ne peut pas devenir le planning de référence.")
    if modele_de(charger_instance(plan["instance_sha"]).parametres) != MODELE.nom:
        raise ValueError(f"Seuls les plannings {MODELE.nom} peuvent devenir la référence.")
    choix = {"planning": plan_id, "execution": plan["execution"], "date": _maintenant()}
    dossier().mkdir(parents=True, exist_ok=True)
    _ecrire_atomique(_chemin_references(), {"choix": journal_references() + [choix]})
    return choix


def planning_reference() -> str | None:
    """Identifiant du planning de référence actuel (None si aucun choix, ou fichier introuvable)."""
    for choix in reversed(journal_references()):
        if (_sous("plannings") / f"{choix['planning']}.json").exists():
            return choix["planning"]
    return None


def chaine_versions(plan: dict) -> list[dict]:
    """Planning et ses ancêtres, de la version initiale (génération) jusqu'à lui."""
    chaine = [plan]
    while chaine[0].get("parent"):
        chaine.insert(0, charger_planning(chaine[0]["parent"]))
    return chaine


def repartition_par_jour(inst: Instance, planning: dict) -> dict:
    """Soutenances par jour et écart à la cible [⌊N/|D|⌋, ⌈N/|D|⌉] (même définition que l'équilibrage)."""
    jour_de = {c.id: c.jour for c in inst.creneaux}
    n, nb = len(inst.soutenances), max(len(inst.jours), 1)
    bas, haut = n // nb, -(-n // nb)
    par_jour = {j["id"]: 0 for j in inst.jours}
    for a in planning.get("affectations", []):
        par_jour[jour_de[a["creneau"]]] += 1
    ecarts = {j: max(0, k - haut) + max(0, bas - k) for j, k in par_jour.items()}
    return {"par_jour": par_jour, "cible_basse": bas, "cible_haute": haut, "ecarts": ecarts,
            "ecart_total": sum(ecarts.values())}


def date_debut_de(execution: dict):
    """Session enregistrée avec une génération : tuple des DATES CHOISIES, sinon premier jour (jours ouvrés
    consécutifs), sinon None (anciens enregistrements sans dates)."""
    cal = execution.get("calendrier") or {}
    if cal.get("dates_choisies"):
        return tuple(date.fromisoformat(x) for x in cal["dates_choisies"])
    return date.fromisoformat(cal["date_debut"]) if cal.get("date_debut") else None


def calendrier_de(inst: Instance, session) -> dict | None:
    """Champ « calendrier » d'une exécution. Dates choisies : la liste est enregistrée telle quelle."""
    if not session:
        return None
    dates = dates_session(inst, session)
    if est_dates_choisies(session):
        choisies = valider_dates_choisies(session)
        return {"date_debut": choisies[0].isoformat(), "dates_choisies": [d.isoformat() for d in choisies],
                "dates": dates}
    return {"date_debut": session.isoformat(), "dates": dates}


def capacite_session(inst: Instance, dates: dict[str, str] | None = None,
                     indisponibilites: list[dict] | None = None) -> dict:
    """Capacité d'une session AVANT génération (conditions nécessaires, en langage simple).

    Par jour : places = créneaux × salles, enseignants absents (indisponibilités connues). Contrôles : assez de
    places pour toutes les soutenances ; chaque enseignant a au moins autant de créneaux disponibles que de
    soutenances où il siège. Une session « suffisante » ici peut encore être impossible (combinaisons) : la
    génération et le vérificateur indépendant tranchent."""
    inst_i = instance_avec_absences(inst, indisponibilites or [])
    noms = {e.id: e.nom for e in inst.enseignants}
    par_jour = []
    for j in inst.jours:
        cren = [c.id for c in inst.creneaux if c.jour == j["id"]]
        absents = [{"enseignant": e.id, "nom": e.nom, "creneaux": sorted(set(e.indisponibilites) & set(cren))}
                   for e in inst_i.enseignants if set(e.indisponibilites) & set(cren)]
        par_jour.append({"jour": j["id"], "date": (dates or {}).get(j["id"]), "libelle": j["libelle"],
                         "creneaux": len(cren), "places": len(cren) * len(inst.salles), "absents": absents,
                         "journee_complete": [a["nom"] for a in absents if len(a["creneaux"]) == len(cren)]})
    places = sum(x["places"] for x in par_jour)
    problemes = []
    if places < len(inst.soutenances):
        problemes.append(f"{places} places pour {len(inst.soutenances)} soutenances : ajoutez des dates.")
    total = len(inst.creneaux)
    for e in inst_i.enseignants:
        charge = sum(e.id in s.jury or e.id == s.encadrant for s in inst.soutenances)
        libres = total - len(set(e.indisponibilites))
        if charge > libres:
            problemes.append(f"{noms[e.id]} siège dans {charge} soutenances mais n'est disponible que sur "
                             f"{libres} créneau(x) : ajoutez des dates ou réduisez ses indisponibilités.")
    return {"par_jour": par_jour, "places": places, "soutenances": len(inst.soutenances),
            "suffisant": not problemes, "problemes": problemes}


def instance_contraintes_actuelles(plan: dict) -> Instance:
    """Contraintes ACTUELLEMENT applicables au planning : données du générateur + ajustements validés en
    vigueur + indisponibilités initiales actuelles + absences imprévues de sa propre chaîne de versions."""
    source = charger_execution(chaine_versions(plan)[0]["execution"])
    debut = date_debut_de(source)
    base, _ = instance_effective(source["taille"], source["graine"], debut)
    dates = dates_session(base, debut) if debut else None
    inst = instance_avec_absences(base, indisponibilites_session(source["taille"], source["graine"], base, dates)[0])
    for p in chaine_versions(plan):
        if p.get("perturbation"):
            inst = appliquer_perturbation(inst, p["perturbation"])
        if p.get("jurys_modifies"):                          # modification manuelle d'un jury (planif/modifications)
            inst = copy.deepcopy(inst)
            for sid, jury in p["jurys_modifies"].items():
                next(s for s in inst.soutenances if s.id == sid).jury = list(jury)
    return inst


def verifier_reference(plan_id: str) -> dict:
    """Double contrôle par le VÉRIFICATEUR INDÉPENDANT (réutilisé tel quel) :
    1. sur les données enregistrées avec le planning (intégrité) ;
    2. sur les contraintes actuellement applicables (indisponibilités, préférences validées, ajustements).
    Renvoie {"sur_ses_donnees", "contraintes_actuelles", "donnees_modifiees", "raisons"}."""
    plan = charger_planning(plan_id)
    source = charger_execution(chaine_versions(plan)[0]["execution"])
    execution = charger_execution(plan["execution"])
    inst_plan = charger_instance(plan["instance_sha"])
    prefs_plan = {"preferences": execution["preferences"]}
    propre = verifier(asdict(inst_plan), prefs_plan, plan["planning"])
    inst_now = instance_contraintes_actuelles(plan)
    base, gen = instance_effective(source["taille"], source["graine"], date_debut_de(source))
    prefs_now = [asdict(p) for p in preferences_autorisees(source["taille"], source["graine"], base, gen)[0]]
    actuel = verifier(asdict(inst_now), {"preferences": prefs_now}, plan["planning"])
    modifiees = (empreinte_instance(inst_now) != plan["instance_sha"]
                 or _sans_id(prefs_now) != _sans_id(execution["preferences"]))
    return {"sur_ses_donnees": propre["valide"], "contraintes_actuelles": actuel["valide"],
            "donnees_modifiees": modifiees,
            "raisons": [v["message"] for v in actuel["violations_dures"]][:5],
            "raisons_propres": [v["message"] for v in propre["violations_dures"]][:5]}


def _sans_id(prefs: list[dict]) -> list:
    """Préférences comparées par leur CONTENU (les numéros P001… sont réattribués à chaque calcul)."""
    return sorted(json.dumps({k: v for k, v in p.items() if k != "id"}, sort_keys=True) for p in prefs)


ETATS_TABLEAU = {
    "valide": "Le planning de référence respecte les contraintes actuellement applicables (vérificateur indépendant).",
    "a_revoir": "Le planning de référence était valide, mais les données ou contraintes ont changé depuis : il ne les "
                "respecte plus. Générez ou replanifiez.",
    "en_attente": "Une décision humaine est attendue (nouvelle version à confirmer) ou la vérification n'a pas pu "
                  "être faite.",
    "invalide": "Le vérificateur indépendant détecte une violation dans le planning de référence lui-même.",
    "aucun": "Aucun planning de référence n'est sélectionné.",
}


def version_en_attente(ref: str) -> dict | None:
    """Dernière replanification VALIDE issue de la référence et pas encore adoptée."""
    reps = [r for r in lister_executions("replanification") if r["planning_parent"] == ref]
    return reps[0] if reps and planning_propose(reps[0]) else None


def etat_tableau_de_bord() -> dict:
    """État du planning de RÉFÉRENCE (jamais « valide » du seul fait qu'une référence est choisie) :
    - aucun      : aucune référence sélectionnée ;
    - invalide   : le vérificateur détecte une violation sur les données du planning lui-même ;
    - a_revoir   : valide sur ses données, mais ne respecte plus les contraintes actuelles ;
    - en_attente : vérification impossible, ou nouvelle version replanifiée à confirmer ;
    - valide     : respecte les contraintes actuellement applicables."""
    ref = planning_reference()
    derniere = next(iter(lister_executions("generation")), None)
    sortie = {"reference": ref, "derniere_generation": derniere, "controle": None, "version_en_attente": None}
    if not ref:
        return {**sortie, "etat": "aucun"}
    try:
        controle = verifier_reference(ref)
    except (OSError, KeyError, ValueError, StopIteration) as err:
        return {**sortie, "etat": "en_attente", "controle": {"erreur": str(err)}}
    attente = version_en_attente(ref)
    if not controle["sur_ses_donnees"]:
        etat = "invalide"
    elif not controle["contraintes_actuelles"]:
        etat = "a_revoir"
    elif attente:
        etat = "en_attente"
    else:
        etat = "valide"
    return {**sortie, "etat": etat, "controle": controle, "version_en_attente": attente}


def resume_reference(ref: str) -> dict:
    """Informations du tableau de bord : session, déplacements depuis la version initiale, absences imprévues."""
    plan = charger_planning(ref)
    chaine = chaine_versions(plan)
    initial = {a["soutenance"]: a["creneau"] for a in chaine[0]["planning"]["affectations"]}
    deplacees = sum(1 for a in plan["planning"]["affectations"] if initial.get(a["soutenance"]) != a["creneau"])
    absences = [p["perturbation"] for p in chaine if p.get("perturbation")]
    return {"plan": plan, "dates": (plan.get("calendrier") or {}).get("dates"), "deplacees": deplacees,
            "absences_imprevues": absences, "nb_versions": len(chaine)}


def alertes() -> list[dict]:
    """Points d'attention (langage simple). Avec une référence : seulement ses propres données (taille, graine)."""
    sortie = []
    ref = planning_reference()
    gens = lister_executions("generation")
    if ref:
        source = charger_execution(chaine_versions(charger_planning(ref))[0]["execution"])
        cle = (source["taille"], source["graine"])
        gens = [g for g in gens if (g["taille"], g["graine"]) == cle]
        etat = etat_tableau_de_bord()
        if etat["etat"] == "a_revoir":
            sortie.append({"niveau": "erreur", "page": "plannings",
                           "texte": "Le planning retenu ne respecte plus les contraintes actuelles : "
                                    + "; ".join(etat["controle"]["raisons"][:2])})
        if etat["etat"] == "invalide":
            sortie.append({"niveau": "erreur", "page": "plannings",
                           "texte": "Le vérificateur indépendant détecte une erreur dans le planning retenu."})
        if etat["version_en_attente"]:
            sortie.append({"niveau": "info", "page": "plannings",
                           "texte": "Une nouvelle version (absence prise en compte) attend d'être choisie comme planning retenu."})
        reps = [r for r in lister_executions("replanification") if r["planning_parent"] == ref]
        if reps and not planning_propose(reps[0]):
            sortie.append({"niveau": "attention", "page": "absences",
                           "texte": "La dernière absence déclarée n'a pas permis de trouver une nouvelle version valide."})
    else:
        if gens and planning_propose(gens[0]):
            sortie.append({"niveau": "attention", "page": "plannings",
                           "texte": "Un planning valide est prêt : choisissez le planning à retenir (étape 4 de la planification)."})
        if gens and not planning_propose(gens[0]):
            sortie.append({"niveau": "erreur", "page": "planifier",
                           "texte": "La dernière génération n'a produit aucun planning valide."})
    if gens:
        etat_p = etat_preferences(gens[0]["taille"], gens[0]["graine"])
        attente = sum(s.get("statut") == "en_attente" for s in etat_p.get("saisies", []))
        if attente:
            sortie.append({"niveau": "info", "page": "planifier",
                           "texte": f"{attente} préférence(s) d'enseignant attendent votre validation."})
    return sortie


def famille(plan_id: str) -> list[dict]:
    """Versions d'un planning : les deux versions initiales de la génération (CP-SAT et Contract Net) et tous
    leurs descendants (replanifications successives), dans l'ordre chronologique."""
    racine = charger_planning(plan_id)
    while racine.get("parent"):
        racine = charger_planning(racine["parent"])
    initiales = charger_execution(racine["execution"])["plannings"]
    sortie, a_voir = [], [charger_planning(i) for i in initiales.values()]
    while a_voir:
        p = a_voir.pop(0)
        sortie.append(p)
        a_voir += enfants(p["id"])
    return sorted(sortie, key=lambda p: p["id"].split("-", 1)[1])