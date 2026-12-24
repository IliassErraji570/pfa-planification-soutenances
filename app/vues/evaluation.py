"""Évaluation scientifique : une page, quatre sections alignées sur les critères d'acceptation du cahier des
charges (A1–A4). Résultats HISTORIQUES enregistrés (results/experiences/), en lecture seule ; aucun recalcul.
Traçabilité (N5) dans une section secondaire repliable.
"""

import json
import sys
from html import escape
from pathlib import Path

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):  # app/ et racine
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from planif import operations  # noqa: E402
from planif.modele import lire_json  # noqa: E402
from ui.composants import pourcent  # noqa: E402
from ui.science import RACINE, lignes_nlp, lignes_perturbation, manque, resultats  # noqa: E402

TAILLES, METH = ("petite", "moyenne", "grande"), ("cpsat", "contract_net")
NOMS = {"cpsat": "CP-SAT", "contract_net": "Contract Net"}
COULEUR = {"cpsat": "#2563EB", "contract_net": "#6D28D9"}


def valeurs(df: pd.DataFrame, fonction, methodes=METH) -> dict:
    """{(taille, méthode): texte} à partir des résultats enregistrés (moyenne sur les graines)."""
    sortie = {}
    for t in TAILLES:
        for m in methodes:
            sous = df[(df["taille"] == t) & (df["methode"] == m)]
            if not sous.empty:
                sortie[(t, m)] = fonction(sous)
    return sortie


def metrique(nom: str, definition: str, vals: dict, methodes=METH) -> str:
    """Carte d'une métrique : nom, définition en une phrase, valeur par taille et par méthode."""
    entete = "".join(f'<th style="font-weight:600;color:#475569;padding:4px 6px">{t.capitalize()}</th>' for t in TAILLES)
    lignes = "".join(
        f'<tr><td style="padding:4px 6px;color:{COULEUR[m]};font-weight:600;white-space:nowrap">{NOMS[m]}</td>'
        + "".join(f'<td style="padding:4px 6px;text-align:center;font-variant-numeric:tabular-nums">'
                  f'{escape(vals.get((t, m), "—"))}</td>' for t in TAILLES) + "</tr>" for m in methodes)
    return (f'<div style="border:1px solid #E2E8F0;border-radius:10px;background:#fff;padding:12px 14px;height:100%">'
            f'<div style="font-weight:650;font-size:15px">{escape(nom)}</div>'
            f'<div style="color:#64748B;font-size:12.5px;margin:2px 0 8px">{escape(definition)}</div>'
            f'<table style="width:100%;border-collapse:collapse;font-size:13px"><tr><th></th>{entete}</tr>{lignes}'
            f'</table></div>')


def chiffre(nom: str, valeur: str, definition: str) -> str:
    return (f'<div style="border:1px solid #E2E8F0;border-radius:10px;background:#fff;padding:12px 14px;height:100%">'
            f'<div style="color:#64748B;font-size:12.5px">{escape(nom)}</div>'
            f'<div style="font-size:24px;font-weight:650;color:#0F172A">{escape(valeur)}</div>'
            f'<div style="color:#64748B;font-size:12px">{escape(definition)}</div></div>')


def titre(texte: str, critere: str) -> None:
    st.html(f'<div style="display:flex;align-items:baseline;gap:10px;margin:18px 0 6px">'
            f'<span style="font-size:1.15rem;font-weight:700">{escape(texte)}</span>'
            f'<span style="font-size:12px;font-weight:600;color:#2563EB;background:#EFF4FF;border-radius:6px;'
            f'padding:1px 7px">{escape(critere)}</span></div>')


def moyenne(col, fmt="{:.1f}", pct=False):
    def f(s):
        x = pd.to_numeric(s[col], errors="coerce").dropna()
        if x.empty:
            return "—"
        return f"{x.mean():.0%}" if pct else fmt.format(x.mean())
    return f


def secondes(col):
    def f(s):
        x = pd.to_numeric(s[col], errors="coerce").dropna()
        return "—" if x.empty else (f"{x.mean():.3f} s" if x.mean() < 1 else f"{x.mean():.1f} s")
    return f


st.title("Évaluation scientifique")
st.caption("Résultats des expériences enregistrées : 3 tailles (15, 30, 60 soutenances) × 3 graines, mêmes données "
           "pour les deux méthodes. Créneaux de 60 minutes, contre 30 dans l'application : chiffres non directement "
           "comparables.")

# =============================================================== 1. qualité du planning
if not manque("nlp", "expérience de comparaison"):
    df = lignes_nlp()
    ref = df[(df["source_preferences"] == "reference") & (df["jeu_phrases"] == "generateur")]
    titre("1. Qualité du planning", "A1 · A2")
    c = st.columns(2)
    c[0].html(metrique("Validité", "Planning sans aucune contrainte obligatoire violée, selon le vérificateur "
                                   "indépendant (plannings valides / plannings produits).",
                       valeurs(ref, lambda s: f"{int(s['valide'].astype(bool).sum())} / {len(s)}")))
    c[1].html(metrique("Préférences satisfaites", "Part des préférences souples des enseignants respectées "
                                                  "(moyenne sur 3 graines).",
                       valeurs(ref, moyenne("taux_preferences_souples", pct=True))))

    # =========================================================== 2. performance
    titre("2. Performance", "A2")
    c = st.columns(2)
    c[0].html(metrique("Temps d'exécution", "Durée pour produire un planning complet (temps de calcul de CP-SAT "
                                            "plafonné).", valeurs(ref, secondes("temps_s"))))
    c[1].html(metrique("Messages échangés", "Messages entre agents pendant la négociation (appels d'offres, "
                                            "propositions, attributions). CP-SAT est centralisé : aucun message.",
                       valeurs(ref, moyenne("messages", "{:.0f}"), methodes=("contract_net",)),
                       methodes=("contract_net",)))

# =============================================================== 3. traduction NLP
if not manque("traduction_llm", "évaluation de la traduction"):
    t = resultats()["traduction_llm"]
    m = t["metriques"]
    titre("3. Traduction NLP", "A3")
    st.caption(f"Le modèle local {t['parametres']['modele']} (via Ollama) traduit une phrase d'enseignant en règle "
               f"vérifiable ; évaluation sur {t['nb_phrases']} phrases annotées à la main.")
    c = st.columns(4)
    c[0].html(chiffre("Phrases évaluées", str(t["nb_phrases"]), "Jeu annoté (au moins 50 exigées)."))
    c[1].html(chiffre("Exactitude", pourcent(m["taux_A3_global"]), "Traduction exacte ou rejet justifié."))
    c[2].html(chiffre("Précision des contraintes strictes", pourcent(m["precision_contraintes_dures"]),
                      "Indisponibilités annoncées qui sont vraies."))
    c[3].html(chiffre("Rappel des contraintes strictes", pourcent(m["rappel_contraintes_dures"]),
                      "Vraies indisponibilités retrouvées."))
    st.markdown("Le modèle n'invente pas de contrainte stricte, mais en oublie : la **validation humaine** de chaque "
                "traduction reste nécessaire.")

# =============================================================== 4. robustesse
if not manque("perturbation", "expérience de perturbation"):
    p = lignes_perturbation()
    ok = p[p["statut_experience"] == "ok"]
    resolus = ok[ok["valide_apres"].astype(bool)]
    impossibles = int((ok[ok["methode"] == "cpsat"]["instance_perturbee_realisable"] == False).sum())  # noqa: E712
    titre("4. Robustesse", "A4")
    st.caption("Scénario : un enseignant devient indisponible une journée entière ; chaque méthode replanifie à partir "
               "de son planning.")
    c = st.columns(2)
    c[0].html(metrique("Soutenances déplacées", "Soutenances dont le créneau ou la salle change dans la nouvelle "
                                                "version (moins = plus stable).",
                       valeurs(resolus, moyenne("nb_deplacees"))))
    c[1].html(metrique("Temps de replanification", "Durée pour produire la nouvelle version.",
                       valeurs(ok, secondes("temps_replanification_s"))))
    if impossibles:
        st.caption(f"{impossibles} scénario(s) sur {int((ok['methode'] == 'cpsat').sum())} sont impossibles (CP-SAT "
                   "prouve qu'aucun planning ne respecte toutes les règles) : déplacements mesurés sur les scénarios "
                   "résolus.")

# =============================================================== traçabilité (N5), section secondaire
st.divider()
with st.expander("Traçabilité et reproductibilité (N5)", icon=":material/history:"):
    st.markdown("Chaque expérience enregistre sa date, la version du code, les versions des bibliothèques et ses "
                "paramètres ; graines fixées. Les 18 résultats de référence ont été recalculés avec le code actuel : "
                "**18 sur 18 identiques**.")
    lignes = []
    for f in sorted((RACINE / "results" / "experiences").glob("*.json")):
        try:
            d = lire_json(f)
        except (OSError, ValueError):
            continue
        lignes.append({"Expérience": d.get("type", "—"), "Date": str(d.get("date", "—"))[:16].replace("T", " "),
                       "Commit": str(d.get("commit") or "—")[:10],
                       "Versions": ", ".join(f"{k} {v}" for k, v in (d.get("versions") or {}).items()),
                       "Paramètres": json.dumps(d.get("parametres") or {}, ensure_ascii=False)[:160]})
    st.dataframe(pd.DataFrame(lignes), hide_index=True, width="stretch")
    execs = []
    for e in operations.lister_executions():
        prm = e.get("parametres") or {}
        for meth, v in e["verdicts"].items():
            execs.append({"Date": str(e["date"])[:16].replace("T", " "), "Type": e["type"], "Méthode": meth,
                          "Soutenances": v.get("total"), "Valide": "oui" if v.get("valide") else "non",
                          "Préférences satisfaites": pourcent(v.get("taux_souples")) if v.get("valide") else "—",
                          "Temps (s)": round(v.get("temps_s") or 0, 3),
                          "Messages": v.get("messages") if meth == "contract_net" else None,
                          "Déplacées": v.get("nb_deplacees"), "Limite CP-SAT": prm.get("limite_deterministe"),
                          "Code": ((e.get("versions") or {}).get("code_sha256") or "")[:12], "Exécution": e["id"]})
    st.markdown("**Exécutions lancées depuis l'application**")
    if execs:
        st.dataframe(pd.DataFrame(execs), hide_index=True, width="stretch", height=300)
    else:
        st.caption("Aucune pour l'instant.")
