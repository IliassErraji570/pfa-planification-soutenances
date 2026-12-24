# Script de la vidéo de secours (3 minutes)

Livrable du cahier des charges : « Vidéo de secours, 3 minutes, en cas de panne pendant la démonstration ». Ce script prépare l'enregistrement ; **la vidéo elle-même reste à enregistrer** (⚠ À FAIRE).

## Préparation

```powershell
$env:PLANIF_OPERATIONS_DIR = "$env:TEMP\pfa_video"      # stockage vierge : l'historique réel n'est pas touché
.\.venv\Scripts\python.exe -m streamlit run app\app.py
```

- Ollama lancé avec `qwen2.5:3b` (vérifier avec `.\installer.ps1 -VerifierSeulement`).
- Taille d'écran fixe, zoom du navigateur à 90 %, notifications désactivées.
- Éviter de générer 60 soutenances en direct (environ 27 s) : utiliser 30 soutenances.

## Déroulé (180 s)

| Temps | Écran | Action | Commentaire (voix ou sous-titre) |
|---|---|---|---|
| 0:00–0:15 | Tableau de bord vide | — | « Planifier des soutenances : salles, jurys complets, disponibilités, préférences. Deux méthodes comparées sur les mêmes données fictives : CP-SAT et Contract Net. » |
| 0:15–0:40 | Planifier | 30 soutenances, lundi 14/12/2026 ; indisponibilité initiale *Enseignant 03, mardi 10:00–11:30* | « Les indisponibilités connues sont des contraintes strictes. Créneaux de 30 minutes. » |
| 0:40–1:00 | Préférences | Saisir « Je ne peux pas le mercredi matin. » → Traduire → Confirmer | « Le LLM local traduit en contrainte ; rien n'est utilisé sans validation humaine. » |
| 1:00–1:20 | Planifier | Générer → calendrier | « Les deux méthodes reçoivent les mêmes données ; le vérificateur indépendant contrôle chaque planning. » |
| 1:20–1:40 | Plannings | Comparaison A / B ; « Définir comme planning de référence » ; retour au tableau de bord : **Valide** | « La référence est choisie par l'administrateur, puis revérifiée en permanence. » |
| 1:40–2:10 | Absences imprévues | Absence d'un enseignant concerné, 14:00–15:30 → Replanifier | « Soutenances déplacées, ancien et nouveau créneau ; le planning d'origine est conservé. » |
| 2:10–2:35 | Planifier | Indisponibilité *Enseignant 01, lundi 08:30–11:30* → Générer → « Impossible… » → « Tester cette solution » | « En cas de conflit, l'application explique et teste des pistes sur une copie, sans rien modifier. » |
| 2:35–3:00 | Évaluation scientifique | Onglets A2, A3, A4 | « Résultats historiques en créneaux de 60 minutes : CP-SAT meilleur en qualité, Contract Net beaucoup plus rapide ; rappel des contraintes strictes du LLM : 33 %, d'où la validation humaine. » |

## Vérifications avant de publier la vidéo

- Aucun chiffre énoncé qui ne soit pas visible à l'écran ou dans `docs/resultats_experimentaux.md`.
- Le bandeau « deux modèles temporels » de l'espace scientifique est visible.
- Durée ≤ 3 minutes.
