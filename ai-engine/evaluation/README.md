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
| **dev** | [`questions.jsonl`](questions.jsonl) | Régler le système : modèle, taille des passages, titres traduits, seuil | 41 questions du domaine (35 en français, 4 en arabe, 2 en anglais), 16 hors sujet dont 3 salutations |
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

Les versions successives, mesurées sur les mêmes jeux de questions (mode extractif) :

| Jeu | Mesure | 0.2.0 : MiniLM, passages de 50 mots, seuil 0,45 | 0.3.0 : e5-small, passages de 100 mots, seuil 0,80 | 0.4.0 : + titres traduits en arabe et en anglais | **0.5.0 : + vocabulaire du domaine** |
|---|---|---|---|---|---|
| test | hit@1 | 45 % | **70 %** | 68 % | 68 % |
| test | hit@5 | 83 % | 94 % | **100 %** | **100 %** |
| test | MRR | 0,60 | 0,79 | **0,81** | **0,81** |
| test | réponses correctes | 43/71 (61 %) | 55/71 (77 %) | 58/71 (82 %) | **61/71 (86 %)** |
| dev | hit@1 | 73 % | 73 % | **88 %** | **88 %** |
| dev | hit@5 | 95 % | **100 %** | 98 % | 98 % |
| dev | MRR | 0,81 | 0,83 | **0,93** | **0,93** |
| dev | réponses correctes | 45/57 (79 %) | 43/57 (75 %) | 46/57 (81 %) | **56/57 (98 %)** |

Sur test, 57 questions du domaine sur 66 reçoivent la bonne fiche (42 avec la version 0.2.0), et
4 questions hors sujet sur 5 sont écartées. La règle du vocabulaire ne change pas le classement
des fiches (hit@1, MRR) : elle décide seulement s'il faut répondre.

### Par langue

Les fiches sont en français. Leurs titres traduits en arabe et en anglais (`titre_ar`,
`titre_en`, ajoutés au texte indexé) aident surtout les questions en arabe :

| Questions du domaine | Nombre (dev / test) | MRR dev, sans → avec titres traduits | MRR test, sans → avec | Réponses correctes test, sans → avec |
|---|---|---|---|---|
| français | 35 / 52 | 0,90 → 0,93 | 0,84 → 0,86 | 47 → 48 sur 52 |
| arabe | 4 / 6 | 0,49 → **0,83** | 0,49 → **0,62** | 3 → **5** sur 6 |
| anglais | 2 / 3 | 0,42 → **1,00** | 0,73 → 0,58 | 2 → 2 sur 3 |
| relances (en français) | 0 / 5 | — | 0,59 → 0,60 | 3 → 3 sur 5 |

Avec 2 ou 3 questions en anglais par jeu, une seule question qui change de rang fait varier le
MRR de 0,15 ou plus : les chiffres anglais montrent une tendance, pas une mesure précise. Il
faudrait plus de questions en arabe et en anglais pour conclure.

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
| **+ titre de la fiche traduit en arabe et en anglais dans le texte indexé** | **0,93** | **0,81** | **retenu** : gain surtout en arabe, confirmé sur test |

Les deux derniers essais illustrent le piège du réglage sur un seul jeu : de grands gains sur dev,
aucun sur test.

## Choix du seuil `RAG_MIN_SCORE`

Sous ce score, l'AI Engine répond qu'il n'a rien trouvé plutôt que de citer des passages hors
sujet. Règle (la même que pour l'ancien seuil) : **le seuil le plus haut qui ne rejette aucune
question du domaine du jeu dev**. Les scores d'e5 sont tassés, d'où des seuils proches de 0,8.

| Seuil | Questions du domaine rejetées (dev, sur 41) | Questions hors sujet acceptées (dev, sur 16) |
|---|---|---|
| 0,78 | 0 | 14 |
| **0,80 (retenu)** | **0** | **13** |
| 0,82 | 0 | 6 |
| 0,83 | 0 | 4 |
| 0,84 | 1 | 3 |
| 0,86 | 6 | 1 |

Avec les titres traduits, la règle appliquée à la lettre donnerait 0,83 : la question du domaine
la moins bien notée du jeu dev obtient 0,84. Le seuil reste à 0,80, pour deux raisons :

1. à 0,83, il ne resterait aucune marge sous la question la moins bien notée, et ce sont les
   questions en arabe et en anglais qui ont les scores les plus bas ;
2. sur test, 0,83 rejetterait 2 questions en arabe qui reçoivent aujourd'hui la bonne fiche, sans
   écarter un seul hors sujet de plus.

Le deuxième argument vient du jeu test. C'est une entorse à la méthode, et elle est signalée ici :
sur ce point précis, le jeu test n'est plus tout à fait indépendant du réglage. À 0,80, aucune
question du domaine n'est rejetée, ni sur dev ni sur test.

Les salutations et remerciements (« Bonjour », « Merci », « مرحبا ») ne passent pas par le
seuil : une règle les reconnaît (`nlp/text.py`) et l'AI Engine répond par un message de
présentation, sans source.

## Vocabulaire du domaine (`RAG_DOMAIN_FILTER`)

Le seuil ne sépare pas le hors sujet proche du domaine : « Comment obtenir un passeport
biométrique ? » obtient 0,86, plus que certaines vraies questions (0,84 pour la moins bien notée
du jeu dev). Une règle s'ajoute donc
au seuil : **une question qui ne contient aucun mot du vocabulaire des démarches routières**
(permis, voiture, visite, amende, assurance, رخصة, سيارة, licence, car…) **reçoit « rien
trouvé »**. Pour une relance, la question précédente compte aussi (« Et si je l'ai perdu ? »).

Le vocabulaire (`nlp/text.py`) a été établi à partir des titres des fiches et du jeu dev :

| Jeu | Questions du domaine rejetées par la règle | Questions hors sujet rejetées par la règle |
|---|---|---|
| dev | 0/41 | 16/16 (dont les 3 salutations, déjà reconnues avant) |
| test | 1/66 | 4/5 |

Au premier passage sur test, deux vraies questions étaient rejetées. L'une l'était à cause d'un
oubli : « Téléphoner en *conduisant* » ne reconnaissait que « conduire » et « conduite ». Le
vocabulaire a été corrigé (toutes les formes en « condui- »). Ce correctif vient du jeu test,
qui n'est donc plus tout à fait indépendant sur ce point. Rien d'autre n'a été modifié après la
mesure sur test. Reste rejetée : « Puis-je déposer mon dossier dans une agence Barid
Al-Maghrib ? », qui n'a aucun mot propre au domaine. Y ajouter « dossier » ou « agence » laisserait
passer beaucoup de hors sujet, et ce serait un réglage sur le jeu test.

La règle se désactive avec `RAG_DOMAIN_FILTER=false`.

## Limites connues

- **Hors sujet qui contient un mot du domaine** : « Quelle voiture acheter avec un budget de
  100 000 DH ? » passe la règle du vocabulaire et cite une fiche sans rapport. En mode génératif,
  Claude est chargé de les écarter ; ce n'est pas mesuré (il faudrait une clé et des crédits).
- **Vraie question sans mot du domaine**, rejetée à tort : « Puis-je déposer mon dossier dans une
  agence Barid Al-Maghrib ? » (voir « Vocabulaire du domaine »).
- **Questions en arabe et en anglais** toujours moins bien classées qu'en français, malgré les
  titres traduits (MRR test de 0,62 et 0,58, contre 0,86) : par exemple « كيف أتصل بالوكالة
  الوطنية للسلامة الطرقية؟ » place la fiche N3 (contacts) au 4e rang.
- **Relances ambiguës** : « Et si je l'ai perdu ? » après une question sur le renouvellement du
  permis trouve G9 (perte des points) au lieu de G3 (duplicata).
