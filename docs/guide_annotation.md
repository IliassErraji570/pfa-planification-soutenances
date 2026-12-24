# Guide d'annotation des préférences (A3)

Ce guide fixe les règles d'étiquetage du jeu `data/gold/preferences_gold.json`. Les règles ont été écrites **avant** les phrases. Le format de sortie est décrit dans `planif/nlp/schema.py`.

Statut : les conventions ci-dessous sont des **hypothèses de projet** (H-16 dans `decisions_et_hypotheses.md`). Elles ne viennent pas du cahier des charges.

## 1. Calendrier de référence

| Index | Début | Période |
|---|---|---|
| 1 | 08:30 | matin |
| 2 | 09:30 | matin |
| 3 | 10:30 | matin |
| 4 | 14:00 | après-midi |
| 5 | 15:00 | après-midi |
| 6 | 16:00 | après-midi |

Jours : lundi à vendredi. Chaque jour est un nom ; l'instance le convertit en `J1`…`J5`.

## 2. Règles

| Sujet | Règle |
|---|---|
| Type `eviter` | Refus, gêne ou impossibilité sur une cible (« pas le », « évitez », « compliqué », « me convient mal »). |
| Type `souhaiter` | Envie d'une cible (« je préfère », « de préférence », « serait parfait »), ou restriction (« que le », « seulement »). |
| Type `regrouper` | Regrouper ou enchaîner ses soutenances. Aucune cible, `dure = false`. |
| `dure = true` | **Uniquement** pour une impossibilité explicite : absent, indisponible, en congé, en déplacement, cours obligatoire, « je ne peux pas », « je dois partir », « que / seulement ». |
| Intensité ≠ dureté | « absolument », « vraiment » augmentent la **force**, mais pas la dureté. « Évitez absolument le jeudi matin » est `eviter`, `dure = false`, `force = forte`. |
| Heures | Si une heure est donnée, on utilise `creneaux` et on laisse `periodes` vide. « avant 10h » = créneaux qui commencent avant 10:00 = 1, 2. « après 14h » / « à partir de 15h » = créneaux qui commencent à cette heure ou plus tard. « à 14h » = 4. « je dois partir à 15h » = créneaux qui finissent après 15:00 = 5, 6. |
| Expressions | « fin de journée » = 6 ; « début de matinée » = 1 ; « fin de matinée » = 3 ; « début d'après-midi » = 4 ; « fin de semaine » = jeudi, vendredi ; « début de semaine » = lundi, mardi. |
| Restriction limitée à un jour | « Le jeudi, je ne suis disponible qu'à partir de 15h » se traduit par `eviter`, `dure = true`, jeudi, créneaux 1 à 4. Pas par `souhaiter` dure : un `souhaiter` dur interdirait **tous les autres jours** (sémantique CD7). |
| Phrases composées | Une préférence par proposition. Pas de fusion. |
| Force | `forte` : absolument, impératif, vraiment. `faible` : si possible, idéalement, de préférence. Sinon `moyenne`. Une impossibilité est notée `forte`. **La force est exclue du critère d'exactitude**, car elle est trop subjective (protocole §3). |

## 3. Phrases non traduisibles (rejet attendu)

Le traducteur doit **refuser** une phrase plutôt que de deviner dans ces cas :

| Cas | Exemple | Pourquoi |
|---|---|---|
| Aucune cible | « Je suis assez flexible. » | Pas de jour ni d'horaire. |
| Seuil indéfini | « Pas trop tôt si possible. » | « trop tôt » : 8h30 ? 9h30 ? On ne choisit pas à la place de l'enseignant. |
| Incertitude | « Je ne sais pas encore si je serai là mardi. » | Ni contrainte, ni préférence établie. |
| Date relative | « Pas la semaine prochaine. » | Ne correspond à aucun jour du calendrier. |
| Hors calendrier | « Disponible samedi matin. » | Le samedi n'existe pas dans le modèle. |
| Hors périmètre | « Je voudrais la salle 3. » ; préférences sur les collègues | Le modèle ne connaît que les jours et les horaires. |
| Référence inconnue | « Comme l'an dernier. » | L'information n'est pas disponible. |

## 4. Cas difficiles, documentés

| Id | Difficulté |
|---|---|
| G09, G12 | Refus **implicite** (« compliqué », « me conviennent mal ») : `eviter` sans négation grammaticale. |
| G10 | « absolument » = force, pas dureté. |
| G14 | « je dois partir à 15h » : contrainte dure exprimée comme une obligation ; créneaux 5 et 6. |
| G16 | « après 14h » est annoté en créneaux 4, 5, 6. C'est équivalent à « après-midi » : la comparaison se fait par le sens (voir §5). |
| G18 | Restriction limitée à un jour : traduite par un `eviter` dur du complément (voir §2). |
| G27 | Le mot « jurys » est présent mais la phrase parle de regroupement : elle **est** traduisible. |
| G44 | Deux bornes horaires donnent deux préférences, une par proposition. |
| G45 | « le reste de la semaine » = mardi à vendredi, puisque le lundi est exclu juste avant. |

## 5. Comparaison avec la sortie du traducteur

- Une préférence est comparée par son **sens** : type, dureté, et ensemble des créneaux (jour, index) visés sur la semaine complète. « matin » et « créneaux 1, 2, 3 » sont donc identiques.
- **Traduction exacte** (critère A3) : même décision traduisible / non traduisible, **et** même multiensemble de préférences (type, dureté, créneaux). La force et l'extrait sont ignorés.
- **Phrase ambiguë correctement traitée** : elle a été rejetée.

## 6. Limites de l'annotation

- Un seul annotateur, l'auteur du projet : aucun accord inter-annotateurs n'est possible (limite déjà prévue au protocole §5).
- L'auteur des annotations a aussi écrit la baseline à règles. Les scores de cette baseline sont donc **optimistes** et ne mesurent pas A3. A3 doit être mesuré avec un vrai LLM.
- Les exemples few-shot du prompt (`planif/nlp/prompt.py`) sont exclus du jeu de test, ce qui est vérifié par un test.
