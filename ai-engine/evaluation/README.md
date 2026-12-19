# ai-engine/evaluation

Mesure de la qualité de la recherche, sur des questions dont on connaît la bonne fiche.

```bash
# depuis ai-engine/, avec le vrai modèle (téléchargé au premier lancement)
python -m evaluation.evaluate            # les deux jeux, résumé
python -m evaluation.evaluate test -v    # un jeu, question par question, et effet des seuils possibles
```

## Deux jeux de questions

Une question par ligne, avec la ou les fiches qui y répondent (`"expected": []` : hors sujet) et,
pour une relance, les questions précédentes (`"history"`).

| Jeu | Fichier | Rôle | Contenu |
|---|---|---|---|
| **dev** | [`questions.jsonl`](questions.jsonl) | Régler le système : modèle, taille des passages, seuil | 41 questions du domaine (35 en français, 4 en arabe, 2 en anglais), 16 hors sujet dont 3 salutations |
| **test** | [`questions_test.jsonl`](questions_test.jsonl) | Vérifier qu'un réglage se généralise : **jamais utilisé pour régler** | 66 questions du domaine (52 en français, 6 en arabe, 3 en anglais, 5 relances), 5 hors sujet proches du domaine |

Pourquoi deux jeux : un réglage choisi sur des questions peut « coller » à ces questions sans
progresser vraiment. Le jeu test, écrit avant toute mesure, avec des formulations plus naturelles,
l'a montré : l'ancienne version obtenait 73 % de hit@1 sur dev, mais 45 % sur test.

Ajouter une question au jeu dev quand le chatbot se trompe en démonstration. Ne pas modifier le
jeu test pour qu'il réussisse : il ne serait plus un test.

## Mesures

| Mesure | Signification |
|---|---|
| hit@1 | la bonne fiche est le premier document trouvé |
| hit@5 | la bonne fiche est parmi les 5 premiers documents |
| MRR | moyenne de 1/rang de la bonne fiche (1 = toujours première) |
| réponses correctes | la réponse réellement renvoyée cite la bonne fiche, ou répond « rien trouvé » à une question hors sujet : ce que voit l'utilisateur |

## Résultats (19 décembre 2026)

Les deux versions mesurées sur les mêmes jeux de questions :

| Jeu | Mesure | Avant : MiniLM, passages de 50 mots, seuil 0,45 | **Après : e5-small, passages de 100 mots, seuil 0,80** |
|---|---|---|---|
| test | hit@1 | 45 % | **70 %** |
| test | hit@5 | 83 % | **94 %** |
| test | MRR | 0,60 | **0,79** |
| test | réponses correctes | 43/71 (61 %) | **55/71 (77 %)** |
| dev | hit@1 | 73 % | 73 % |
| dev | hit@5 | 95 % | **100 %** |
| dev | MRR | 0,81 | **0,83** |
| dev | réponses correctes | **45/57 (79 %)** | 43/57 (75 %) |

Le gain est net pour les vraies questions : sur test, 55 questions du domaine sur 66 reçoivent
la bonne fiche, contre 42 avant. En revanche, le hors sujet est moins bien écarté : sur dev,
6 questions hors sujet sur 16 sont rejetées (dont les 3 salutations), contre 11 avant. C'est
pourquoi le total de dev baisse légèrement (voir « Seuil » et « Limites »).

Mesuré sur un processeur AVX2 sans AVX-512 : le fichier quantifié d'e5, prévu pour AVX-512 VNNI,
y fonctionne sans perte mesurable.

## Pistes essayées

Choix faits sur le jeu dev, confirmés sur le jeu test. Mesures exploratoires (questions
calculées par lots, d'où ± 0,02 de MRR par rapport au script) :

| Essai | MRR dev | MRR test | Décision |
|---|---|---|---|
| MiniLM quantifié, 50 mots (ancienne version) | 0,80 | 0,61 | remplacé |
| e5-small quantifié, 50 mots | 0,84 | 0,74 | — |
| e5-small complet (470 Mo), 100 mots | 0,87 | 0,78 | pas mieux que la version quantifiée, quatre fois plus lourd |
| **e5-small quantifié (118 Mo), 100 mots** | **0,83 à 0,85** | **0,79 à 0,80** | **retenu** |
| e5-small quantifié, 150 mots | 0,80 | 0,73 | passages trop longs : un passage mélange plusieurs points |
| + recherche par mots-clés BM25 (fusion RRF) | 0,85 | 0,80 | gain dans le bruit, code en plus : abandonné |
| e5-base quantifié (279 Mo), 100 mots | 0,94 | 0,78 | meilleur sur dev seulement, 160 Mo et 3 fois plus de calcul : abandonné |
| + reranker `mmarco-mMiniLMv2` (cross-encoder) | 0,96 | 0,79 | meilleur sur dev seulement, 0,7 à 1 s par question : abandonné |

Les deux derniers essais illustrent le piège du réglage sur un seul jeu : de grands gains sur dev,
aucun sur test.

## Choix du seuil `RAG_MIN_SCORE`

Sous ce score, l'AI Engine répond qu'il n'a rien trouvé plutôt que de citer des passages hors
sujet. Règle (la même que pour l'ancien seuil) : **le seuil le plus haut qui ne rejette aucune
question du domaine du jeu dev**. Les scores d'e5 sont tassés, d'où des seuils proches de 0,8.

| Seuil | Questions du domaine rejetées (dev, sur 41) | Questions hors sujet acceptées (dev, sur 16) |
|---|---|---|
| 0,78 | 0 | 15 |
| **0,80 (retenu)** | **0** | **13** |
| 0,82 | 1 | 6 |
| 0,84 | 4 | 4 |
| 0,86 | 7 | 1 |

Sur test, le seuil de 0,80 ne rejette aucune question du domaine. Un seuil plus haut écarterait
plus de hors sujet, mais rejetterait d'abord des questions en arabe et en anglais, dont les
scores sont plus bas (les fiches sont en français).

Les salutations et remerciements (« Bonjour », « Merci », « مرحبا ») ne passent pas par le
seuil : une règle les reconnaît (`nlp/text.py`) et l'AI Engine répond par un message de
présentation, sans source.

## Limites connues

- **Hors sujet proche du domaine accepté** (carte d'identité, passeport, création d'entreprise) :
  e5 les juge aussi proches des fiches que de vraies questions. Aucun seuil ne les sépare ; la
  génération par Claude pourra les écarter en jugeant si les passages répondent à la question.
- **Questions en arabe et en anglais** moins bien classées qu'en français (les fiches sont en
  français) : par exemple « سُرقت رخصة السياقة » place la fiche G3 au 7e rang.
- **Relances ambiguës** : « Et si je l'ai perdu ? » après une question sur le renouvellement du
  permis trouve G9 (perte des points) au lieu de G3 (duplicata).
