# ai-engine/evaluation

Mesure de la qualité de la recherche, sur des questions dont on connaît la bonne fiche.

```bash
# depuis ai-engine/, avec le vrai modèle (téléchargé au premier lancement)
python -m evaluation.evaluate
```

## Le jeu de questions

[`questions.jsonl`](questions.jsonl) : une question par ligne et la ou les fiches qui y répondent.

- 35 questions en français, une ou deux par grande démarche ;
- 4 en arabe et 2 en anglais, pour vérifier la recherche multilingue ;
- 6 hors sujet (`"expected": []`), dont 3 proches du domaine (passeport, train, banque).

Ajouter une question quand le chatbot se trompe en démonstration : c'est ainsi que le jeu
devient représentatif.

## Mesures

| Mesure | Signification |
|---|---|
| hit@1 | la bonne fiche est le premier document trouvé |
| hit@5 | la bonne fiche est parmi les 5 premiers documents |
| MRR | moyenne de 1/rang de la bonne fiche (1 = toujours première) |

## Résultats (17 décembre 2026, 605 passages)

| Modèle ONNX | Taille | hit@1 | hit@5 | MRR |
|---|---|---|---|---|
| `model.onnx` (complet) | 449 Mo | 76 % | 93 % | 0,83 |
| `model_quint8_avx2.onnx` (quantifié, **retenu**) | 113 Mo | 73 à 76 % | 95 % | 0,81 à 0,83 |

La version quantifiée est quatre fois plus légère sans perte mesurable : c'est elle qui est
utilisée (`EMBEDDING_MODEL_FILE`). Les mesures de la version complète datent d'avant
l'amélioration du découpage des tableaux, qui a fait varier hit@1 d'une question sur 41.

Points faibles relevés :
- « carte grise perdue » en arabe : la fiche I4 n'arrive que 16e ; en français, 3e derrière I5 ;
- les questions générales font parfois remonter la présentation du domaine avant la fiche.

## Choix du seuil `RAG_MIN_SCORE`

Sous ce score, l'AI Engine répond qu'il n'a rien trouvé plutôt que de citer des passages hors sujet.

| Seuil | Questions du domaine rejetées (sur 41) | Questions hors sujet acceptées (sur 6) |
|---|---|---|
| 0,40 | 0 | 3 |
| **0,45 (retenu)** | **0** | **3** |
| 0,50 | 3 | 3 |
| 0,55 | 6 | 0 |

Aucun seuil ne sépare tout : les questions hors sujet proches du domaine (passeport, train,
banque) obtiennent 0,54, plus que certaines vraies questions. On a choisi de ne jamais rejeter
une question du domaine ; les questions vraiment étrangères (cuisine, météo, football, entre
0,32 et 0,37) restent écartées. La génération par Claude pourra filtrer les cas limites, en
jugeant si les passages répondent vraiment à la question.
