# Conformité au cahier des charges (I3 — Contract Net contre CP-SAT)

Matrice établie le 23/12/2026 pour l'interface finale. Pour chaque exigence : la fonctionnalité qui la réalise,
son emplacement dans l'application et les tests automatiques qui la prouvent. Les tests d'interface marqués
« navigateur » ont aussi été rejoués dans un vrai navigateur (Edge, 1366 × 768).

Organisation de l'application : **Tableau de bord** · **Planification** (étapes 1 à 5) · **Historique et
perturbations** (onglets Exécutions, Absence imprévue, Décisions et versions) · **Espace scientifique**
(séparé, lecture seule).

## Exigences fonctionnelles

| Exigence | Fonctionnalité | Emplacement dans l'interface | Tests |
|---|---|---|---|
| **F1** Générateur en 3 tailles (60 soutenances, 20 enseignants, 5 salles, 5 jours) | `planif/generateur.py`, déterministe (graine) | Planification › 1. Instance et données (15, 30, 60 soutenances ; onglets Enseignants, Salles, Soutenances) | `test_donnees::test_generation_tailles_et_coherence`, `test_generateur_reproductible`, `test_interface_finale::test_parcours_complet_par_taille[petite/moyenne/grande]` |
| **F2** Contraintes dures et préférences | Contraintes CD1–CD7, préférences souhaitées / à éviter, regroupement | Planification › 1 (onglet Contraintes, expliqué en clair), 2. Indisponibilités, 3. Préférences | `test_solveur::test_cd3…`, `test_cd6_indisponibilite_respectee`, `test_verificateur::test_cd2…/cd4…`, `test_interface_finale::test_indisponibilite_respectee_par_les_deux_methodes` |
| **F3** Baseline CP-SAT | `planif/solveur_cpsat.py` (inchangé) | Planification › 4. Calcul et comparaison (carte CP-SAT, statut du solveur) | `test_solveur::test_petite_instance_optimale_et_valide`, `test_les_deux_modeles_donnent_le_meme_optimum`, `test_interface_finale::test_parcours_complet_par_taille` |
| **F4** Contract Net (appel d'offres, propositions, attribution) | `planif/sma/` (coordinateur, agents enseignants et salles, bus de messages) | Planification › 4 (carte Contract Net, messages échangés) | `test_sma::test_petite_instance_complete_et_valide`, `test_confirmation_atomique_annule_les_reservations`, `test_interface_finale::test_parcours_complet_par_taille` |
| **F5** Agent LLM qui traduit le texte libre | `planif/nlp/` ; Ollama `qwen2.5:3b` local, repli par règles | Planification › 3. Préférences (onglet « Ajouter une préférence en français », exemples de phrases, état de l'assistant) | `test_ollama::*` (4 tests, Ollama requis), `test_traduction::*`, `test_integration_nlp::test_preferences_textuelles_arrivent_aux_planificateurs`, `test_interface_finale::test_preference_en_francais_traduite_puis_validee_par_un_humain` (navigateur) |
| **F6** Vérificateur indépendant | `planif/verificateur.py` (inchangé), appliqué à chaque planning | Planification › 4 (« Vérification indépendante », badge Valide) ; Tableau de bord (état du planning retenu, revérifié) | `test_verificateur::*`, `test_operations::test_reference_choix_manuel…`, `test_interface_finale::test_parcours_complet_par_taille` |
| **F7** Messages et temps de calcul | Mesures enregistrées par exécution | Planification › 4 (cartes et tableau comparatif) ; Historique › Exécutions ; Espace scientifique | `test_interface_finale::test_parcours_complet_par_taille` (lignes « Temps de calcul », « Messages échangés »), `test_tracabilite::test_trace_contient_parametres_cpsat` |
| **F8** Perturbation : un enseignant devient indisponible, les deux approches replanifient | `operations.replanifier` (même planning de départ, deux versions enfants, départ intact) | Historique et perturbations › Absence imprévue (navigateur) | `test_perturbation::*`, `test_interface_finale::test_absence_imprevue_replanifiee_par_les_deux_methodes` |

## Exigences non fonctionnelles

| Exigence | Réalisation | Emplacement | Tests |
|---|---|---|---|
| **N1** Reproductibilité | Versions figées (`requirements.txt`), graines fixées, script d'installation ; 18 résultats de référence recalculés à l'identique | Espace scientifique › Paramètres et reproductibilité | `test_temps::test_instances_v1_identiques_a_celles_des_experiences`, `test_donnees::test_generateur_reproductible`, `test_interface_finale::test_espace_scientifique_parametres_et_reproductibilite` ; recalcul 18/18 (`docs/attestation_reproduction.md`) |
| **N2** Secrets | Aucune clé ni mot de passe ; `.env` exclu (`.gitignore`), `.env.example` seul versionné | — | `test_conformite::test_n2_aucun_secret_dans_le_code_et_env_exclu` |
| **N3** Données fictives | Générateur : « Enseignant 01 », « Étudiant 001 », « Projet fictif » | Bandeau de la barre latérale, Tableau de bord | `test_conformite::test_n3_donnees_fictives_uniquement` |
| **N4** Coût nul | OR-Tools, Python, Ollama local ; aucun service payant | Barre latérale (« modèles locaux, sans coût ») | `test_demo::test_ollama_absent_message_explicite` (fonctionnement sans service externe) |
| **N5** Traçabilité | Chaque exécution enregistre date, version du code (`code_sha256`), versions, paramètres ; rien n'est réécrit | Historique › Exécutions (tableau des paramètres), Décisions et versions | `test_tracabilite::*`, `test_interface_finale::test_historique_parametres_resultats_et_planning` |
| **N6** Actions sensibles simulées ou validées | Rien n'a d'effet réel ; traduction utilisée seulement après validation humaine ; corrections, ajustements, modifications avec confirmation écrite | Planification › 3 (validation), assistant de conflits, fenêtre de modification | `test_interface_finale::test_preference_en_francais…`, `test_operations::test_correction_humaine_tracee`, `test_modifications::test_motif_obligatoire…` |

## Critères d'acceptation

| Critère | Démonstration | Emplacement | Tests |
|---|---|---|---|
| **A1** Contraintes dures respectées dans chaque planning déclaré valide | Le vérificateur indépendant contrôle chaque planning ; un planning invalide n'est jamais proposé | Planification › 4 ; Historique | `test_verificateur::test_planning_incomplet_jamais_valide`, `test_equilibrage::test_contraintes_dures_toujours_prioritaires` |
| **A2** Par taille : préférences satisfaites, temps, messages face à CP-SAT | Tableau comparatif dans l'application ; résultats 3 tailles × 3 graines | Planification › 4 ; Espace scientifique › CP-SAT contre Contract Net | `test_interface_finale::test_parcours_complet_par_taille` (3 tailles) |
| **A3** Traduction sur au moins 50 phrases étiquetées | Jeu annoté de 53 phrases (`data/gold/`), évaluation enregistrée | Espace scientifique › Traduction NLP (53 phrases) | `test_traduction::test_jeu_annote_valide_et_suffisant`, `test_ollama::test_ollama_evaluation_complete` |
| **A4** Perturbation : soutenances déplacées et temps de replanification, pour les deux approches | Tableau comparatif de la replanification (déplacées, temps, messages) | Historique et perturbations › Absence imprévue ; Espace scientifique › Robustesse | `test_interface_finale::test_absence_imprevue_replanifiee_par_les_deux_methodes`, `test_experiences::test_experience_perturbation_conserve_le_cas_irrealisable` |
