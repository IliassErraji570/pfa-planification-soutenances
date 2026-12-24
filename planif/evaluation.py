"""Traces d'exécution (N5) et comparaison PRUDENTE des approches.

Règles de comparaison (docs/cadrage/protocole_evaluation.md) :
- on compare les scores Z calculés par le VÉRIFICATEUR, jamais ceux des approches ;
- un planning non valide n'est pas comparé en qualité ;
- si CP-SAT n'est pas OPTIMAL, on parle d'écart à la « meilleure solution
  connue », pas d'écart à l'optimum ;
- si le score de référence vaut 0, l'écart relatif n'est pas défini : on
  renvoie l'écart absolu et on le signale.
"""

from __future__ import annotations

import hashlib
import platform
import secrets
import subprocess
from datetime import datetime
from pathlib import Path

from planif import __version__
from planif.modele import ecrire_json, lire_json

# Version du format de trace. Les traces sans ce champ sont de version 1
# (avant le 28/11/2026 : pas d'empreintes, run_id à la seconde).
VERSION_TRACE = 2


def empreinte_sha256(chemin: Path) -> str:
    """Empreinte SHA-256 des octets exacts du fichier (C8)."""
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def nouveau_run_id(approche: str, instance: str) -> str:
    """Identifiant unique (C9) : horodatage à la microseconde + 6 caractères aléatoires.

    Le suffixe aléatoire évite les collisions même si deux exécutions démarrent
    dans la même microseconde (ou si l'horloge recule). Il n'influence aucun calcul.
    """
    horodatage = datetime.now().strftime("%Y-%m-%dT%H-%M-%S-%f")
    return f"{horodatage}_{secrets.token_hex(3)}_{approche}_{instance}"


def lire_trace(chemin: Path) -> dict:
    """Lit une trace, ancienne (v1) ou nouvelle (v2), sous une forme commune.

    Les champs absents des anciennes traces valent None : ils ne sont jamais inventés.
    """
    trace = lire_json(chemin)
    trace.setdefault("version_trace", 1)
    trace.setdefault("empreintes", {"instance_sha256": None, "preferences_sha256": None})
    trace.setdefault("phase", None)
    trace.setdefault("trace_initiale", None)
    return trace


def info_git() -> dict:
    """Commit courant et présence de modifications non commitées."""
    def git(*args):
        try:
            r = subprocess.run(["git", *args], capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None
    commit = git("rev-parse", "--short", "HEAD")
    statut = git("status", "--porcelain")
    return {"commit": commit or "aucun_commit", "modifications_non_commitees": bool(statut)}


RACINE_CODE = Path(__file__).resolve().parent.parent
# Périmètre de l'empreinte du code : le code source et les dépendances figées, rien d'autre
# (ni .venv, ni caches, ni données opérationnelles, ni résultats générés, ni documentation).
PERIMETRE_CODE = ("planif/**/*.py", "app/**/*.py", "requirements.txt", "pyproject.toml")


def empreinte_code(racine: Path = RACINE_CODE) -> dict:
    """Empreinte SHA-256 DÉTERMINISTE du code, calculée sans Git : identifie la version exacte du code même
    lorsque des modifications ne sont pas commitées. Chemins relatifs triés, octets exacts de chaque fichier."""
    fichiers = sorted({p for motif in PERIMETRE_CODE for p in Path(racine).glob(motif)
                       if p.is_file() and "__pycache__" not in p.parts},
                      key=lambda p: p.relative_to(racine).as_posix())
    h = hashlib.sha256()
    for p in fichiers:
        h.update(p.relative_to(racine).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).hexdigest().encode("ascii") + b"\n")
    return {"sha256": h.hexdigest(), "nb_fichiers": len(fichiers), "perimetre": list(PERIMETRE_CODE)}


def versions() -> dict:
    try:
        from ortools import __version__ as v_ortools
    except ImportError:
        v_ortools = None
    return {"python": platform.python_version(), "ortools": v_ortools, "planif": __version__,
            "code_sha256": empreinte_code()["sha256"]}


def ecart_relatif(z: float, z_ref: float, statut_ref: str) -> dict:
    """Écart de z par rapport à z_ref (référence = CP-SAT)."""
    nature = ("écart à l'optimum prouvé" if statut_ref == "OPTIMAL"
              else "écart à la meilleure solution connue (optimalité non prouvée)")
    if z_ref == 0:
        return {"nature": nature, "ecart_absolu": z - z_ref, "ecart_relatif": None,
                "remarque": "Score de référence nul : écart relatif non défini, écart absolu seul."}
    return {"nature": nature, "ecart_absolu": z - z_ref,
            "ecart_relatif": round((z - z_ref) / z_ref, 4), "remarque": ""}


def comparer(resultats: dict) -> dict | None:
    """resultats = {"cpsat": (planning, rapport), "contract_net": (planning, rapport)}."""
    if "cpsat" not in resultats or "contract_net" not in resultats:
        return None
    (p_ref, v_ref), (p_sma, v_sma) = resultats["cpsat"], resultats["contract_net"]
    if not v_ref["valide"] or not v_sma["valide"]:
        return {"comparable": False,
                "raison": "Au moins un planning n'est pas valide : pas de comparaison de qualité.",
                "cpsat_valide": v_ref["valide"], "contract_net_valide": v_sma["valide"]}
    return {"comparable": True,
            **ecart_relatif(v_sma["score_Z"], v_ref["score_Z"], p_ref["mesures"]["statut_solveur"])}


def ecrire_trace(dossier_runs: Path, run_id: str, approche: str, instance: str,
                 parametres: dict, planning: dict, rapport: dict, chemin_planning: Path,
                 empreintes: dict | None = None, phase: str | None = None,
                 trace_initiale: str | None = None, complements: dict | None = None) -> Path:
    """Écrit runs/<run_id>.json. Refuse d'écraser une trace existante (FileExistsError).

    phase : None (exécution simple), "initial" ou "apres_perturbation" (scénario F8).
    trace_initiale : run_id de la trace initiale correspondante (phase après perturbation).
    """
    trace = {
        "version_trace": VERSION_TRACE,
        "run_id": run_id,
        "phase": phase,
        "trace_initiale": trace_initiale,
        "date": datetime.now().isoformat(timespec="microseconds"),
        **info_git(),
        "versions": versions(),
        "approche": approche,
        "instance": instance,
        "empreintes": empreintes or {"instance_sha256": None, "preferences_sha256": None},
        "parametres": parametres,
        "planning": str(chemin_planning),
        "resultats": {
            "statut_planning": planning["statut"],
            "valide": rapport["valide"],
            "nb_placees": rapport["nb_placees"],
            "nb_soutenances": rapport["nb_soutenances"],
            "violations_dures": rapport["nb_violations_dures"],
            "violations_par_code": rapport["violations_par_code"],
            "taux_preferences_souples": rapport["preferences_souples"]["taux"],
            "preferences_dures_respectees": (f"{rapport['preferences_dures']['respectees']}"
                                             f"/{rapport['preferences_dures']['total']}"),
            "regroupement_ecart_total": rapport["regroupement"]["ecart_total"],
            "score_Z": rapport["score_Z"],
            **planning["mesures"],
        },
    }
    for cle, valeur in (complements or {}).items():   # ex. {"nlp": {...}} : champs ADDITIONNELS seulement
        if cle in trace:
            raise ValueError(f"Le complément « {cle} » écraserait un champ standard de la trace")
        trace[cle] = valeur
    chemin = Path(dossier_runs) / f"{run_id}.json"
    ecrire_json(chemin, trace, ecraser=False)
    return chemin
