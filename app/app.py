"""Application PFA EMSI — gestion des soutenances de fin d'études.

    .\\.venv\\Scripts\\python.exe -m streamlit run app\\app.py

Organisation :
  app/vues/      3 espaces (tableau de bord, planification guidée, historique et perturbations)
                 + espace scientifique séparé (évaluation, lecture seule)
  app/ui/        thème, barre supérieure, calendrier cliquable, fenêtres, composants
  planif/        logique métier : moteurs, vérificateur indépendant, operations.py (stockage local, versions),
                 modifications.py (modifications manuelles vérifiées)

Les anciennes pages (planifier, plannings, absences, organiser, planning) restent enregistrées mais MASQUÉES :
leurs liens et les anciens parcours restent valides ; la navigation n'affiche que les trois espaces.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

from ui.theme import appliquer_theme  # noqa: E402

st.set_page_config(page_title="Planification des soutenances — PFA EMSI", page_icon=":material/event_available:",
                   layout="wide", initial_sidebar_state="expanded")
appliquer_theme()
st.logo(str(Path(__file__).parent / "assets" / "logo.svg"), size="large")

pages = {
    "": [
        st.Page("vues/accueil.py", title="Tableau de bord", icon=":material/space_dashboard:", default=True),
        st.Page("vues/planification.py", title="Planification", icon=":material/edit_calendar:"),
        st.Page("vues/historique.py", title="Historique", icon=":material/history:"),
        # Anciennes pages : masquées, conservées (liens, parcours et tests existants restent valides).
        st.Page("vues/planifier.py", title="Planifier (ancienne page)", visibility="hidden"),
        st.Page("vues/plannings.py", title="Plannings (ancienne page)", visibility="hidden"),
        st.Page("vues/absences.py", title="Absences imprévues (ancienne page)", visibility="hidden"),
        st.Page("vues/organiser.py", title="Organiser (ancienne page)", visibility="hidden"),
        st.Page("vues/planning.py", title="Planning et modifications (ancienne page)", visibility="hidden"),
    ],
    "Espace scientifique": [
        st.Page("vues/evaluation.py", title="Évaluation scientifique", icon=":material/science:"),
    ],
}
navigation = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.html('<div class="pfa-info">Données fictives · modèles locaux, sans coût · stockage local<br>'
            'PFA IA &amp; Data — EMSI</div>')

navigation.run()
