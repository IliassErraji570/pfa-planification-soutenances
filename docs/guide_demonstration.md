# Démonstration (10 à 15 minutes)

L'application met en valeur le sujet du PFA : comparer, sur les mêmes données fictives, une planification
centralisée (**CP-SAT**) et une négociation entre agents (**Contract Net**), avec des préférences écrites en
français. Les chiffres se lisent **à l'écran** : ne pas les annoncer de mémoire.

## Avant la séance

```powershell
cd C:\Users\DELL\Downloads\PFA-Planification-Soutenances
ollama list                                                   # qwen2.5:3b doit apparaître (Ollama lancé)
.\.venv\Scripts\python.exe -m pytest -q -m "not ollama"      # tout doit passer
$env:PLANIF_OPERATIONS_DIR = "$env:TEMP\pfa_demo"              # démonstration « vierge » (facultatif)
.\.venv\Scripts\python.exe -m streamlit run app\app.py        # http://localhost:8501
```

Plan B si Ollama ne répond pas : à l'étape 3, choisir « Règles simples (sans IA) » et le dire clairement.

## Déroulé

| Temps | Espace | Quoi faire et dire |
|---|---|---|
| 0:00–1:30 | Tableau de bord | Présenter l'objectif (texte d'introduction) et le guide de première utilisation. Données fictives, modèles locaux, aucun coût. |
| 1:30–3:00 | Planification › 1 | Choisir **30 soutenances** ; montrer les dates (ajout / retrait, capacité), puis l'onglet **Contraintes** (obligatoires / préférences) et l'onglet Enseignants. |
| 3:00–4:00 | Planification › 2 | Déclarer *Enseignant 03, 1re date, 08:30 → 11:30* : contrainte obligatoire, respectée par les deux méthodes. |
| 4:00–5:30 | Planification › 3 | Ouvrir « Exemples de phrases » ; saisir « Pas le vendredi après-midi. » → règle proposée **en attente** → la relire, puis **Confirmer** (validation humaine, N6). |
| 5:30–8:00 | Planification › 4 | Expliquer les deux méthodes (encadrés). **Lancer CP-SAT et Contract Net** → « Vérification indépendante » ; comparer préférences satisfaites, pénalités, temps, messages (A2) ; **Retenir** un planning. |
| 8:00–9:30 | Planification › 5 | Calendrier, filtre par enseignant (indisponibilités hachurées), recherche ; cliquer une soutenance → fenêtre de détails (modification vérifiée, en option). |
| 9:30–12:00 | Historique et perturbations › Absence imprévue | Choisir un enseignant qui siège ce jour-là → soutenances concernées → **Replanifier avec les deux méthodes** → soutenances déplacées, temps, messages (F8, A4) ; planning de départ intact ; retenir la nouvelle version. |
| 12:00–13:00 | Historique › Exécutions | Paramètres enregistrés (date, version du code, temps alloué, tours, poids d'équilibrage) : traçabilité N5. |
| 13:00–15:00 | Espace scientifique | Résultats 3 tailles × 3 graines, traduction sur 53 phrases (A3), robustesse ; onglet Paramètres et reproductibilité (18 résultats sur 18 identiques). Limites : simulation séquentielle des agents, rappel faible du LLM sur les impossibilités. |
