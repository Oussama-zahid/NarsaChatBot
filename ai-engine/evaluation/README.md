# ai-engine/evaluation

Mesure de la recherche, des réponses réellement renvoyées, de leur fiabilité et du temps de
traitement, sur des questions dont on connaît la bonne fiche (et, pour certaines, les faits
attendus dans la réponse).

```bash
# depuis ai-engine/, avec le vrai modèle (téléchargé au premier lancement)
python -m evaluation.evaluate                     # les trois jeux, résumé
python -m evaluation.evaluate test -v             # un jeu, question par question, et effet des seuils possibles
python -m evaluation.evaluate dev --json dev.json # enregistre toutes les mesures, question par question
```

L'évaluation n'appelle aucun modèle de langage (ni Claude, ni le modèle local) : elle mesure le
mode extractif, déterministe. La réponse hybride du modèle local se mesure à part, avec
[`compare_modes.py`](compare_modes.py) (voir « Modèle local et réponse hybride »).

## Trois jeux de questions

Une question par ligne, avec la ou les fiches qui y répondent (`"expected": []` : hors sujet ou
absente de la base), pour une relance les questions précédentes (`"history"`), et pour certaines
les faits que la réponse doit contenir (`"facts"`, « a|b » pour deux formulations acceptées,
comparés sans casse ni accents).

| Jeu | Fichier | Rôle | Contenu |
|---|---|---|---|
| **dev** | [`questions.jsonl`](questions.jsonl) | Régler le système : modèle, taille des passages, titres traduits, seuil, réécriture, recomposition | 89 questions : 70 du domaine (62 en lettres latines, dont 3 en darija et 4 avec des fautes de frappe ; 6 en arabe, dont 2 en darija ; 2 en anglais), 19 hors sujet ou absentes de la base, dont 3 salutations. Faits attendus annotés pour 28 questions, dont les 9 questions de non-régression |
| **test** | [`questions_test.jsonl`](questions_test.jsonl) | Vérifier qu'un réglage se généralise : **jamais utilisé pour régler** | 91 questions : 83 du domaine (73 en lettres latines, dont 3 en darija et 2 avec des fautes de frappe ; 7 en arabe, dont 1 en darija ; 3 en anglais ; 5 relances), 8 hors sujet ou absentes de la base. Faits attendus annotés pour 15 questions |
| **test2** | [`questions_test2.jsonl`](questions_test2.jsonl) | Mesure la plus neutre : écrit le 21 décembre 2026, **avant** les corrections tirées des échecs du jeu test (voir plus bas), et **jamais utilisé pour régler** | 45 questions : 37 du domaine (12 en arabe ; 6 en darija, dont 3 en lettres arabes ; 4 en anglais ; 11 en français, dont 3 avec des fautes de frappe ; 4 relances), 8 hors sujet ou absentes de la base, dont 5 pièges qui contiennent un mot du domaine (« assurance auto la moins chère », « moniteur d'auto-école »…). Faits attendus annotés pour 4 questions |

Pourquoi plusieurs jeux : un réglage choisi sur des questions peut « coller » à ces questions sans
progresser vraiment. Le jeu test, écrit avant toute mesure, avec des formulations plus naturelles,
l'a montré : l'ancienne version obtenait 73 % de hit@1 sur dev, mais 45 % sur test.

Ajouter une question au jeu dev quand le chatbot se trompe en démonstration. Ne pas modifier le
jeu test pour qu'il réussisse : il ne serait plus un test.

Le jeu test a fini par servir de guide : les limites connues (plus bas) viennent en partie de ses
échecs, et les corriger revient à régler sur test. D'où test2, écrit avant ces corrections. Ses
échecs ne doivent inspirer aucune règle : on corrige à partir de dev et des limites déjà
documentées, puis on regarde ce que devient test2.

## Boucle d'amélioration : les questions à revoir

Le chatbot journalise chaque question (AI Engine) et chaque avis 👍/👎 ou signalement (Backend).
[`candidates.py`](candidates.py) relit ces journaux et liste les questions à revoir : celles qui
n'ont rien trouvé, et celles dont la réponse a reçu 👎 ou un signalement (avec le commentaire).
C'est le travail du « bot trainer » : décider si la question est vraiment hors base, si la base a
un trou, ou si le chatbot ne l'a pas comprise, puis l'ajouter au jeu dev avec la bonne fiche.

```bash
docker compose logs --no-log-prefix ai-engine backend > journaux.txt
python -m evaluation.candidates journaux.txt > a_revoir.jsonl   # "expected": null, à annoter
```

Chaque ligne produite a le format des jeux (`question`, `expected` à remplir) plus la raison, les
fiches citées et les commentaires. Les journaux contiennent les questions des utilisateurs : ni
`journaux.txt` ni `a_revoir.jsonl` ne sont versionnés (`.gitignore`).

## Mesures

| Mesure | Signification |
|---|---|
| hit@1 | la bonne fiche est le premier document trouvé |
| hit@5 | la bonne fiche est parmi les 5 premiers documents |
| P@5, R@5 | part des 5 premiers documents qui sont de bonnes fiches ; part des bonnes fiches trouvées parmi les 5 premiers (une question a souvent une seule bonne fiche : P@5 ne peut guère dépasser 0,2) |
| MRR | moyenne de 1/rang de la bonne fiche (1 = toujours première) |
| NDCG@5 | qualité du classement des 5 premiers documents, de 0 à 1 (1 = bonnes fiches en tête) |
| réponses correctes | la réponse réellement renvoyée cite la bonne fiche, ou répond « rien trouvé » à une question hors sujet : ce que voit l'utilisateur. Depuis le 22 décembre, aussi au sens **strict** : la **première** fiche citée est une bonne fiche (une réponse qui commence par une autre fiche induit en erreur, même si la bonne est citée plus bas) |
| précision du contexte | part des passages cités qui viennent d'une bonne fiche |
| rappel du contexte | part des faits attendus présents dans les passages cités |
| couverture des faits | part des faits attendus présents dans la réponse affichée (pertinence de la réponse) |
| fidélité | part des fragments de la réponse (3 mots ou plus) retrouvés mot pour mot dans la base : fiches, lexique, conseils, textes fixes. Les sources et l'avertissement final ne comptent pas |
| réponses avec texte introuvable | réponses dont au moins un fragment n'est pas dans la base (hallucination) |
| articles de loi vérifiés | références « art. 184 », « article 90 »… de la réponse retrouvées dans les fiches citées |
| réponses hors sujet | questions du domaine qui reçoivent une réponse sans aucune bonne fiche |
| refus corrects, refus à tort | « rien trouvé » pour une question absente de la base ; pour une question du domaine |
| longueur | nombre de mots de la réponse, sources comprises, avertissement final exclu |
| temps moyen, P95, erreurs | temps de `RagEngine.answer` par question ; 95 % des questions sont traitées en moins de P95 |
| cache | sans objet : l'AI Engine n'a pas de cache de réponses |

## Métriques RAGAS

[`ragas_eval.py`](ragas_eval.py) mesure quatre métriques de [RAGAS](https://docs.ragas.io) sur les
réponses rédigées par le modèle local. RAGAS et MLflow sont installés dans une image Docker à part
(profil `evaluation`) ; Ollama doit tourner sur la machine.

```bash
docker compose --profile evaluation build evaluation
# 1. les réponses du modèle local (environ 5 s par question)
docker compose --profile evaluation run --rm evaluation python -m evaluation.compare_modes local test2
# 2. leur notation (environ 20 s par question)
docker compose --profile evaluation run --rm evaluation python -m evaluation.ragas_eval test2
```

Résultats du 22 décembre 2026, sur les 37 questions du domaine de **test2**, le jeu jamais utilisé
pour régler (détail par question dans `results/ragas.json`, non versionné) :

| Métrique | Score | Repère | Question à laquelle elle répond |
|---|---|---|---|
| fidélité (*faithfulness*) | **0,85** | 0,00 avec les passages d'une autre question | Les affirmations de la réponse sont-elles dans les passages ? |
| pertinence (*answer relevancy*) | **0,87** | 0,79 entre deux questions sans rapport | La réponse traite-t-elle la question posée ? |
| précision du contexte (*context precision*) | **0,61** | — | Les fiches transmises au modèle sont-elles les bonnes ? |
| rappel du contexte (*context recall*) | **0,78** | — | Les bonnes fiches lui sont-elles transmises ? |

Fidélité et pertinence portent sur les 30 réponses rédigées par le modèle : les autres questions ont
été refusées, ou ont reçu les extraits exacts des fiches. Précision et rappel comparent les fiches
transmises aux fiches annotées (`IDBasedContextPrecision`, `IDBasedContextRecall`), sans juge.

Lecture honnête :

- **Le juge est le modèle qui a rédigé les réponses** (`qwen3:8b`), faute de budget pour un autre. Le
  repère de 0,00 prouve qu'il sait refuser une réponse sans appui, mais il se trompe parfois : il note
  0,50 « 100 km/h sur autoroute », qui est faux (120), et 0,50 « 60 km/h en ville », qui est juste. La
  moyenne donne une tendance ; une note isolée ne prouve rien.
- **La pertinence se lit au-dessus de 0,79**, pas de 0 : c'est la proximité que notre modèle
  d'embeddings donne déjà à deux questions sans rapport.
- **La précision est basse par construction** : jusqu'à 3 fiches sont transmises, alors qu'une question
  en a souvent une seule bonne (une fiche juste sur trois donne 0,33). Le rappel compte aussi comme
  manquante une fiche annotée qui n'est qu'une autre réponse possible.
- **RAGAS a servi** : lors d'un premier essai, la fidélité de 0,25 a révélé une réponse fausse (« la
  ceinture est obligatoire à l'arrière partout », alors que R2 ne l'impose à l'arrière que hors
  agglomération). À l'essai suivant, le modèle a répondu juste : ses réponses varient d'une fois à
  l'autre, d'où les extraits exacts affichés sous chacune.

## Suivi des expériences avec MLflow

[`track.py`](track.py) rejoue l'évaluation déterministe (15 s) avec le réglage en cours et enregistre
dans MLflow les paramètres, une centaine de mesures et le détail question par question.

```bash
# la référence, avec les mesures du modèle local et de RAGAS
docker compose --profile evaluation run --rm evaluation python -m evaluation.track reference --local-model
# un autre réglage : une variable d'environnement de config.py
docker compose --profile evaluation run --rm -e RAG_MIN_SCORE=0.84 evaluation python -m evaluation.track seuil-0.84
```

Le serveur MLflow démarre avec la première commande : http://localhost:5000, expérience « NARSA Chatbot -
RAG ». Pour comparer des réglages : cocher les exécutions, puis **Compare**. Pour l'arrêter :
`docker compose --profile evaluation stop mlflow` ; ses données restent dans le volume `mlflow-data`.

| Réglage | dev correctes | test2 correctes | test2 refus corrects | test2 refus à tort |
|---|---|---|---|---|
| **référence** (seuil 0,80, filtre du domaine) | **88/89** | **35/45** | 4/8 | 1/37 |
| seuil 0,84 | 88/89 | 34/45 | 4/8 | 2/37 |
| seuil 0,86 | 77/89 | 27/45 | 6/8 | 13/37 |
| sans filtre du domaine | 76/89 | 33/45 | 1/8 | 0/37 |

Le réglage retenu est le meilleur des quatre. Un seuil plus haut refuse des questions du domaine ; sans
le filtre du domaine, le chatbot répond à presque toutes les questions hors sujet.

## Sélection du modèle (CT)

[`select_model.py`](select_model.py) est l'étape « entraînement continu » de la CI. Aucun poids n'est
entraîné : le script choisit le modèle d'embeddings et son seuil, puis construit l'index.

1. Chaque candidat répond au jeu **dev** : une exécution MLflow par candidat, dans l'expérience « NARSA
   Chatbot - Sélection du modèle ».
2. Le meilleur **F1** l'emporte. À égalité, le seuil le plus bas : il refuse le moins de questions.
3. Le gagnant doit atteindre un F1 de **0,80 sur dev** et de **0,65 sur test2**, sans texte absent des
   fiches ni erreur. Sinon le script échoue, et la CI s'arrête avant de construire les images.
4. Validé, son index et ses réglages vont dans [`selected/`](../selected/README.md), que l'image Docker embarque.

Le F1 mesure « répondre quand il faut, avec la bonne fiche ». Une réponse est bonne si la première
fiche citée est attendue ; la précision la rapporte aux réponses données, le rappel aux questions du
domaine.

| Candidat (24 décembre 2026) | F1 sur dev | F1 sur test2 |
|---|---|---|
| **e5-small, seuil 0,80** | **0,886** | **0,727** |
| e5-small, seuil 0,84 | 0,886 | — |
| e5-small, seuil 0,86 | 0,828 | — |
| MiniLM, seuil 0,40 | 0,773 | — |
| MiniLM, seuil 0,45 | 0,744 | — |
| MiniLM, seuil 0,50 | 0,724 | — |

Les minimums arrêtent une régression, sans bloquer pour un simple changement de processeur, qui fait
varier le F1 de 0,03 environ ([mesures](#le-processeur-change-un-peu-les-résultats)). Celui de dev reste
au-dessus du meilleur MiniLM. test2 sert ici à valider, jamais à choisir.

```bash
docker compose --profile evaluation build evaluation     # après un changement de code
docker compose --profile evaluation run --rm evaluation python -m evaluation.select_model   # environ 1 min
```

Pour essayer un autre modèle ou un autre seuil : l'ajouter à `CANDIDATES`.

## FAISS (version 0.11.0, 22 décembre 2026)

L'index numpy est remplacé par FAISS (`IndexFlatIP`, recherche exacte). Vérifié sur les 225 questions
des trois jeux : mêmes fiches, mêmes réponses, mêmes mesures ; le score change de 0,0000001 au plus.
Comparer une question aux 485 passages prend 0,06 ms.

## Modèle local et réponse hybride (version 0.10.0, 22 décembre 2026)

**Pourquoi.** Même quand la bonne fiche est trouvée, la réponse extractive est longue (médiane de
316 à 402 mots selon le jeu), ne répond pas « oui » ou « non » à une question fermée, et une
question en arabe reçoit surtout du français (aucune des 27 réponses en arabe n'est
majoritairement en arabe). Rédiger la réponse demande un modèle de langage, et Claude demande des
crédits payants. D'où un modèle local, gratuit, qui tourne sur la machine : `qwen3:8b`
(8,2 milliards de paramètres, quantifié Q4_K_M, 5,2 Go), servi par Ollama 0.40.25, entièrement sur
le GPU de la machine de développement (NVIDIA RTX A2000, 8 Go) : environ 27 tokens par seconde.

**Critère strict.** « Réponses correctes » comptait une réponse juste dès qu'une bonne fiche était
citée, même en 3e position. `evaluate.py` affiche désormais aussi les réponses dont la première
fiche citée est une bonne fiche : 81/89 sur dev (88/89 au sens large).

**Consignes comparées** (jeu test2, modèle local seul, sans extraits) :

| Variante | Résultat | Décision |
|---|---|---|
| Consignes écrites pour Claude | 514 tokens par réponse en moyenne, environ 18 s : trop près du délai de 20 s | écartée |
| Consignes très courtes | réponses réduites à « Non », un fait faux | écartée |
| Consignes intermédiaires : 40 à 150 mots, réponse directe d'abord, aucun nombre inventé | médiane 52 mots, 4 à 8 s | **retenue** |
| Mode « réflexion » de qwen3 | 14 à 31 s, des erreurs quand même, JSON parfois tronqué | écartée |
| Retenue, plus « une question fermée a une réponse dès qu'un passage traite du cas » (sur les 18 questions refusées) | 3 refus à tort corrigés, mais 4 réponses fausses là où la recherche avait trouvé une mauvaise fiche, dont « le Code de la route ne prévoit pas de sanction pour excès de vitesse » | écartée |

**Relecture du modèle seul.** Les 29 réponses rédigées de test2, lues une à une : 21 justes ; 4
fausses parce que la recherche avait trouvé une mauvaise fiche ; 4 erreurs du modèle, dont 2
graves (« 100 km/h sur autoroute » en arabe, pour 120 ; une règle de priorité inventée, « celui
qui arrive en premier ») et 2 moyennes (« annulé » pour « suspendu » ; la visite technique « dans
une agence NARSA »). Environ une erreur sur sept : trop pour remplacer le texte des fiches.

**D'où la réponse hybride** (`rag/answer.py`, `compose_hybrid_answer`) : la réponse rédigée d'abord
(une cinquantaine de mots, dans la langue de la question), puis la mention « Réponse rédigée
automatiquement par un modèle de langage local… En cas de différence, ce sont les extraits qui font
foi », un trait, et les **extraits exacts** des fiches que le modèle a citées (la réponse extractive
limitée à ces fiches, sans conseil ni lexique). L'usager lit une réponse directe, et la preuve est
juste en dessous. Avant d'être montrée, la réponse rédigée passe des contrôles (`rag/generator.py`) :

- chaque nombre (montant, délai, points, vitesse, numéro de téléphone) doit figurer dans les passages
  envoyés ou dans la question, sinon la réponse rédigée est écartée et la réponse extractive est
  renvoyée ;
- une question en arabe doit recevoir une réponse qui contient de l'arabe ;
- une réponse tronquée ou un JSON invalide est écarté ; un renvoi à une fiche non envoyée est retiré.

Sur les 225 questions (première passe), le contrôle des nombres a écarté 7 réponses rédigées. 5 contenaient un nombre
inventé : amende du téléphone à « 1 000 DH » et à « 2 000 DH », renouvellement du permis à
« 1 200 DH », stage de récupération de points à « 0 MAD », et le numéro de téléphone de la NARSA
changé de +212 en **+213**. Une 6e mélangeait arabe, cyrillique et français : écartée pour un numéro
de liste mal reconnu, mais elle devait l'être. La 7e était un faux positif, « 3,500 kg » écrit à
l'anglaise : la virgule des milliers est reconnue depuis (6 réponses écartées à la seconde passe,
celle du tableau ci-dessous).

**Résultats** ([`compare_modes.py`](compare_modes.py), mode extractif contre mode hybride) :

| Mesure | dev extractif | dev hybride | test extractif | test hybride | test2 extractif | test2 hybride |
|---|---|---|---|---|---|---|
| 1re fiche citée attendue | 62/70 | 65/70 | 66/83 | 65/83 | 28/37 | 28/37 |
| seulement des fiches attendues | 39/70 | **57/70** | 33/83 | **56/83** | 15/37 | **23/37** |
| refus corrects | 19/19 | 19/19 | 8/8 | 8/8 | 4/8 | **8/8** |
| refus à tort | 0/70 | 2/70 | 1/83 | 8/83 | 1/37 | 4/37 |
| faits attendus dans la réponse | 34/35 | 34/35 | 14/15 | 12/15 | 4/4 | 4/4 |
| réponses rédigées par le modèle | — | 66/68 | — | 74/75 | — | 30/33 |
| mots lus d'abord (médiane) | 316 | **52** | 315 | **49** | 402 | **50** |
| mots en tout, extraits compris (médiane) | 316 | 323 | 315 | 299 | 402 | 324 |
| question en arabe, lue d'abord en arabe | 0/6 | **5/6** | 0/7 | **5/6** | 0/14 | **12/14** |
| temps : médiane / P95 / max | < 0,1 s | 4,4 / 9,1 / 17,8 s | < 0,1 s | 4,7 / 7,3 / 10,2 s | < 0,1 s | 5,0 / 6,7 / 8,6 s |

Lecture honnête :

- **Ce que l'on gagne** : une réponse directe de 50 mots au lieu de 300 à 400, dans la langue de
  la question (22 réponses sur 26 lues d'abord en arabe, contre 0) ; des fiches sans rapport en
  moins (le modèle ne cite que celles qui répondent) ; les 4 pièges de test2 qui passaient la
  recherche (« l'assurance auto la moins chère », « le salaire d'un moniteur », « devenir policier
  de la circulation », « recommande-moi un garage ») sont refusés.
- **Ce que l'on perd** : 14 refus à tort au lieu de 2. Dans 8 cas, la recherche avait trouvé une
  mauvaise fiche, et le refus vaut mieux qu'une réponse fausse. Dans 6 cas, la bonne fiche avait été
  envoyée et le modèle a refusé quand même, surtout sur des questions fermées (« Puis-je faire la
  démarche avec une procuration ? », « Les motos doivent-elles passer le contrôle technique ? ») :
  la variante de consignes qui les corrige crée des réponses fausses (tableau plus haut). Et 4 à 5 s
  d'attente par réponse. Le maximum, 17,8 s, est le pire cas : une longue liste rédigée (récupérer
  des points) puis écartée par le contrôle des nombres, et remplacée par la réponse extractive. Au-delà
  de 20 s, l'appel serait abandonné et la réponse extractive renvoyée.
- **Erreurs qui restent dans la partie rédigée** : le contrôle ne voit pas un nombre vrai mis au
  mauvais endroit (« 100 km/h sur autoroute » en arabe : 100 est la limite des camions de 3,5 à
  12 t, dans le même tableau), ni une phrase sans nombre inventée (la priorité « à celui qui arrive
  en premier », après une mauvaise fiche). C'est la raison des extraits : la fiche exacte est juste
  en dessous, et la mention dit qu'elle fait foi. Piste écartée : rejeter les réponses qui ne
  finissent pas par une référence à une fiche ; 12 sur 169, dont seulement 1 ou 2 erreurs.
- **Reproductibilité** : température 0,2 et graine fixe, mais le calcul sur GPU peut faire varier
  légèrement une réponse d'une exécution à l'autre (« 100 km/h » avait été écarté lors d'un essai
  précédent, avec une formulation qui contenait un autre nombre).
- La fidélité mot pour mot de `evaluate.py` ne s'applique pas à la partie rédigée, qui reformule
  par construction ; c'est le contrôle des nombres et les extraits qui en tiennent lieu.

**Faute corrigée vers le mauvais mot** (vue en démonstration le 22 décembre) : « comment je peux
renouvler mon permis ? » devenait « comment je peux rouler mon permis ? ». Seuls les mots routiers
servaient de cibles à la correction, et « rouler » atteignait juste le seuil (0,80) ; les passages
trouvés parlaient de conduite, et le modèle local a répondu « rien trouvé ». Une faute n'est
toujours corrigée que si un mot routier en est proche, mais elle l'est désormais vers le mot de la
base le plus proche, même hors du domaine : « renouveler » (0,95), et la réponse est celle de la
question bien écrite (G1). Aucune des 225 questions des jeux n'est réécrite autrement, les mesures
de `evaluate.py` sont inchangées ; test : `tests/test_nlp.py`.

## Version 0.9.0 : fiabilité et arabe (21 décembre 2026)

Deux étapes, mesurées chacune sur les trois jeux :

1. **règles corrigées**, à partir de dev et des limites connues de la version 0.8.0 (pas de
   test2) : une faute n'est corrigée que vers un mot de même son initial (« brûle » ne devient
   plus « roule ») ; thème signalisation découpé en feux, stop et lignes continues (une question
   sur le feu rouge ne commence plus par le panneau STOP) ; « voyager devant » rejoint le thème
   enfants ; un conseil d'achat sans démarche est écarté ;
2. **Résumé en arabe** des 54 fiches (`resume_ar`), indexé dans un passage jumeau du Résumé ; un
   jumeau trouvé est remplacé par la section française qui traite du sujet ; la réponse à une
   question en arabe commence par ce Résumé, réduit au sujet.

| Mesure | dev 0.8.0 | dev 0.9.0 | test 0.8.0 | test 0.9.0 | test2 0.8.0 | après l'étape 1 | test2 0.9.0 |
|---|---|---|---|---|---|---|---|
| hit@1 | 87 % | **89 %** | 77 % | **80 %** | 65 % | 65 % | **76 %** |
| MRR | 0,92 | **0,93** | 0,85 | **0,87** | 0,75 | 0,75 | **0,82** |
| réponses correctes | 87/89 | **88/89** | 77/91 | **82/91** | 32/45 | 32/45 | **35/45** |
| réponses hors sujet | 1/70 | 1/70 | 9/83 | **8/83** | 7/37 | 7/37 | **5/37** |
| refus corrects | 18/19 | **19/19** | 5/8 | **8/8** | 4/8 | 4/8 | 4/8 |
| refus à tort | 0/70 | 0/70 | 2/83 | **1/83** | 2/37 | 2/37 | **1/37** |
| couverture des faits | 96 % | 96 % | 87 % | **93 %** | 100 % | 100 % | 100 % |
| fidélité | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |

Lecture honnête :

- **test n'est plus un test neutre** : les règles de l'étape 1 viennent en partie de ses échecs
  (« Mon fils de 8 ans peut-il voyager devant ? », « meilleur GPS »). Ses progrès sur les refus
  (5/8 → 8/8) ne prouvent rien ; test2 est la mesure à retenir.
- **Les règles écrites à la main ne se généralisent pas** : l'étape 1 corrige les cas vus, mais
  laisse test2 inchangé (32/45). Les pièges de test2 sont formulés autrement (« l'assurance auto
  la moins chère », « recommande-moi un garage », « salaire d'un moniteur ») et passent encore.
- **Le Résumé en arabe, lui, se généralise** : il n'a été écrit pour aucune question. Sur test2,
  les questions en lettres arabes passent de 12/15 à 15/15 ; dev et test progressent aussi, car
  les passages en français gardent leurs vecteurs.
- Premier essai écarté : le Résumé arabe ajouté au texte du Résumé français. La recherche en
  français reculait (« vitesse maximale sur autoroute » citait R11, couverture des faits de 96 %
  à 89 % sur dev) : d'où le passage jumeau.

## Jeu test2 : point de départ (version 0.8.0, 21 décembre 2026)

Mesuré avant toute correction de la version suivante :

| Mesure | dev | test | test2 |
|---|---|---|---|
| hit@1 | 87 % | 77 % | **65 %** |
| MRR | 0,92 | 0,85 | **0,75** |
| réponses correctes | 87/89 (98 %) | 77/91 (85 %) | **32/45 (71 %)** |
| précision du contexte | 79 % | 64 % | 62 % |
| réponses hors sujet | 1/70 | 9/83 | 7/37 |
| refus corrects | 18/19 | 5/8 | 4/8 |
| refus à tort | 0/70 | 2/83 | 2/37 |
| fidélité | 100 % | 100 % | 100 % |

L'écart entre dev et test2 (22 points de hit@1) mesure ce que les règles écrites à la main
(thèmes, lexique darija) ne généralisent pas. test2 contient plus d'arabe et de pièges que les
deux autres jeux : ses chiffres sont les plus proches d'un usage réel, et les moins flatteurs.

## Version 0.8.0 : audit, réécriture et recomposition (21 décembre 2026)

Changements mesurés ici :

1. **réécriture de la question** (`nlp/rewrite.py`) : darija traduite en français pour la
   recherche, fautes de frappe corrigées vers les mots de la base ;
2. **quatre thèmes de conduite** (ceinture, casque, piétons, enfants) et une signalisation plus
   précise ; une question qui a un thème routier n'est plus rejetée par le vocabulaire ;
3. **recomposition de la réponse extractive** (`rag/answer.py`) : réponse directe d'abord,
   lignes et phrases d'un autre sujet retirées, exemple seulement s'il commence par le sujet
   demandé, présentations générales jamais citées en second, conseil de prévention sourcé (OMS),
   sources en fin de réponse (2 liens par fiche), lexique de 3 termes ;
4. **fiche R12** (panneau STOP, feux tricolores, lignes continues), qui manquait ;
5. **jeux élargis** : 9 questions de non-régression, questions en darija, avec fautes de frappe,
   absentes de la base ; faits attendus annotés.

« Avant » est mesuré sur les jeux élargis, avant tout changement de code et sans la fiche R12 :

| Mesure | dev avant | dev après | test avant | test après |
|---|---|---|---|---|
| hit@1 | 77 % | **87 %** | 73 % | **77 %** |
| hit@5 | 90 % | **99 %** | 90 % | **96 %** |
| P@5 / R@5 | 0,19 / 0,85 | **0,21 / 0,95** | 0,19 / 0,89 | **0,21 / 0,95** |
| MRR | 0,83 | **0,92** | 0,81 | **0,85** |
| NDCG@5 | 0,81 | **0,91** | 0,82 | **0,86** |
| réponses correctes | 75/89 (84 %) | **87/89 (98 %)** | 71/91 (78 %) | **77/91 (85 %)** |
| précision du contexte | 72 % | **79 %** | 60 % | **64 %** |
| rappel du contexte | 54 % | **93 %** | 60 % | **87 %** |
| couverture des faits | 61 % (28 q.) | **96 %** | 60 % (15 q.) | **87 %** |
| fidélité | 100 % | 100 % | 100 % | 100 % |
| réponses avec texte introuvable | 0 | 0 | 0 | 0 |
| articles de loi vérifiés | 110/110 | 121/121 | 154/154 | 161/161 |
| réponses hors sujet | 4/70 | **1/70** | 12/83 | **9/83** |
| refus corrects | 18/19 | 18/19 | **6/8** | 5/8 |
| refus à tort | 9/70 | **0/70** | 6/83 | **2/83** |
| longueur, moyenne (médiane) | 331 (304) mots | **290 (267)** | 356 (350) | **311 (282)** |
| erreurs | 0 | 0 | 0 | 0 |

Les 9 questions de non-régression (jeu dev ; elles sont aussi vérifiées par
`tests/test_regression.py`) :

| Question | Avant | Après |
|---|---|---|
| Quelle est la distance de sécurité sur autoroute ? | R11, 267 mots | R11, 260 mots |
| Quelle est la sanction pour utilisation du téléphone au volant ? | R3, R2 ; 329 mots, dont le tableau des vitesses | R3 (« 2e classe : téléphone tenu en main ») d'abord, R2 Téléphone, conseil OMS ; 267 mots |
| Quelle est la vitesse maximale sur autoroute ? | R2, R6 ; 479 mots | R2, R6 ; 434 mots |
| Que faire en cas d'accident avec blessés ? | R10 ; 287 mots | R10 ; 263 mots |
| Quelle est la différence entre une contravention et un délit ? | R3, R6 | R3, R6 : inchangé |
| Est-il obligatoire de porter la ceinture de sécurité ? | R2 entière (vitesse, alcool…) ; 308 mots | R2 Ceinture et conseil OMS ; **82 mots** |
| Quelle est la signification d'un panneau STOP ? | R3, C3, G7 : **aucune fiche ne répondait** | **R12** (Panneau STOP, exemple) ; 242 mots |
| Wach téléphone f yeddi f tomobil mamnou3 ? | N8, G1 : **hors sujet** (bonne fiche au 10e rang) | **R2** Téléphone, R3, G7 ; 249 mots |
| Donne-moi une information qui ne figure pas dans ta base documentaire. | « rien trouvé » | « rien trouvé » |

Questions en darija : sur dev, 5 sur 5 reçoivent une bonne fiche (1 avant) ; sur test, 4 sur 4
(1 avant). Exemples sur test : « wach smta wajiba f lor ? » (la ceinture est-elle obligatoire à
l'arrière ?) était refusée, elle reçoit R2 Ceinture ; « الحزام واجب فالطوموبيل؟ » était refusée,
elle reçoit R2 et R3.

**À lire avec prudence :**

- **Le lexique darija et les questions darija du jeu test ont le même auteur.** Le lexique a été
  écrit à partir du jeu dev, mais celui qui l'a écrit connaissait les formulations du jeu test :
  le 4/4 sur test est sans doute optimiste. Il faudrait des questions darija écrites par d'autres
  personnes pour le confirmer.
- 20 questions ont été ajoutées au jeu test **avant** l'écriture du code. Quelques lignes du
  détail du jeu test ont été vues pendant la mesure « avant » ; aucun réglage n'a été fait à
  partir du jeu test.
- **La fidélité de 100 % est assurée par construction** en mode extractif : la réponse est faite
  de lignes recopiées de la base. Elle prouve qu'aucun texte n'est inventé, pas que le texte
  gardé répond à la question : c'est le rôle de la couverture des faits et des réponses correctes.
  Le mode génératif (Claude) n'est pas mesuré, faute de clé d'API.
- **Une régression** : « Combien coûte un siège enfant homologué ? » (prix d'un produit, absent de
  la base) était refusée ; le nouveau thème « enfants » la fait accepter, avec la fiche R2 (refus
  corrects sur test : 6/8 → 5/8). De même sur dev pour « Quel siège auto choisir pour un bébé ? ».
- Les faits attendus ne sont annotés que pour 28 questions dev et 15 questions test.

**Temps de traitement.** Mesuré dans la même session, avant et après : 5,2 → 6,5 ms en moyenne
sur dev (P95 7,8 → 9,4 ms), 5,9 → 7,0 ms sur test (P95 8,5 → 10,2 ms). Un second passage du code
final, plus tard, a donné 15 ms (P95 24 ms) : le temps varie du simple au double selon la
charge du poste. Mesuré l'un après l'autre sur les 89 questions dev, la version précédente
(dernier commit) répond en 8,5 ms et la version 0.8.0 en 14,5 ms : la réécriture, la
recomposition et le lexique coûtent environ 6 ms par question, dont 8 ms d'embedding inchangés
dans les deux cas. Aucune erreur sur les 180 questions.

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

La version 0.6.0 (réponse mise en forme, Résumé en tête, exemples, sources officielles, lexique)
donne exactement les mêmes résultats : la recherche ne change pas, seule la réponse affichée
change. Le choix des fiches citées est mesuré plus bas (« Fiches citées dans la réponse »).

### Version 0.7.0 : le sujet de la question (20 décembre 2026)

Un passage proche du domaine n'est pas forcément pertinent. Pour « Quelle est la sanction pour
utilisation du téléphone au volant ? », le passage le plus similaire était la règle sur l'**alcool**
de la fiche R2 : le texte indexé de chaque passage commence par le titre de sa fiche (« vitesse,
alcool, ceinture, enfants, casque, téléphone »), si bien que tous les passages de R2 se ressemblent.
La version 0.7.0 ajoute :

1. **les thèmes** (`nlp/intent.py`) : distance de sécurité, distance de freinage, vitesse,
   signalisation, priorité, dépassement, alcool, téléphone, assurance, accident, blessés et secours,
   permis, sanctions. Ils sont reconnus par des expressions écrites à la main, dans la question et
   dans chaque passage (sur son propre texte, sans le titre de la fiche) ;
2. **un reclassement** (`rag/ranking.py`) : un passage qui traite du sujet de la question gagne
   jusqu'à 0,02 de score ;
3. **un contrôle de pertinence** : seuls les passages qui traitent du sujet de la question sont
   cités, et si aucun n'en traite, la réponse est « rien trouvé ». Le Résumé et l'Exemple d'une
   fiche ne sont affichés que s'ils traitent du sujet ;
4. **deux fiches** qui manquaient : R10 (accident : que faire) et R11 (distances de sécurité et de
   freinage) ;
5. **4 questions de non-régression** dans le jeu dev (distance de sécurité, vitesse sur autoroute,
   sanction du téléphone, accident avec blessés), vérifiées aussi par `tests/test_regression.py`.

Mesures sur les mêmes jeux, avec les mêmes vecteurs (voir « Vecteurs reproductibles ») :

| Version | dev hit@1 | dev MRR | dev réponses correctes | test hit@1 | test hit@5 | test MRR | test réponses correctes |
|---|---|---|---|---|---|---|---|
| Avant : recherche par similarité seule | 36/45 (80 %) | 0,87 | 59/61 | 50/66 (76 %) | 64/66 | 0,84 | 59/71 |
| + thèmes, reclassement, contrôle de pertinence | 38/45 (84 %) | 0,90 | 59/61 | 51/66 (77 %) | 64/66 | 0,85 | 60/71 |
| **+ fiches R10 et R11 (0.7.0)** | **39/45 (87 %)** | **0,92** | **60/61** | **51/66 (77 %)** | 63/66 | **0,85** | **60/71** |

Les fiches citées pour les 4 questions de non-régression :

| Question | Avant | 0.7.0 |
|---|---|---|
| Quelle est la distance de sécurité sur autoroute ? | registre des contradictions, puis R2 | **R11** (Sur autoroute, Résumé) |
| Quelle est la vitesse maximale sur autoroute ? | R2 (Résumé), R6 | R2 (Résumé, Vitesse), R6 : inchangé |
| Quelle est la sanction pour utilisation du téléphone au volant ? | R2 **Alcool** en tête, R3, R2 Casque | **R3** (2e classe, Résumé), R2 Téléphone |
| Que faire en cas d'accident avec blessés ? | R8 (victimes), R6, P8 (frais) : aucune fiche ne répondait | **R10** (obligations légales, Résumé) |

La fiche R10 ajoutée coûte une place sur test (hit@5 de 64 à 63) : « سُرقت رخصة السياقة الخاصة بي،
ماذا أفعل؟ » (permis volé, que faire ?) trouve maintenant R10, dont le titre arabe contient aussi
« ماذا تفعل ». Cette question était déjà mal traitée avant (fiche G6 citée).

### Vecteurs reproductibles

Le modèle quantifié calcule ses échelles sur tout le lot de textes encodés ensemble : un même
passage recevait un vecteur un peu différent selon ses voisins, jusqu'à 0,006 de score. Ajouter
une fiche déplaçait donc les autres, et une mesure « avant / après » mélangeait l'effet voulu et
ce bruit (± 2 questions sur test). Depuis la version 0.7.0, chaque passage est encodé seul, comme
la question (`rag/embedder.py`) : son vecteur ne dépend plus que de son texte, pour un temps
presque égal (7,7 s au lieu de 7,1 s pour 423 passages). Les versions antérieures du tableau
ci-dessus ont été mesurées avec l'ancien encodage par lots.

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

### Le processeur change un peu les résultats

Le fichier quantifié d'e5 arrondit ses calculs sur 8 bits à chaque couche : une différence infime au
départ s'amplifie. Deux causes, relevées le 24 décembre 2026 quand la validation du modèle a échoué
dans la CI avec un code qui venait de réussir trois fois :

- **Débordement sans instructions VNNI.** Le fichier est prévu pour les processeurs qui en ont. Sur un
  processeur simulé qui n'en a pas, les scores étaient faussés de 0,02 au plus. Corrigé par l'option
  `session.x64quantprecision` d'onnxruntime (`rag/embedder.py`).
- **Arrondis différents d'une famille de processeurs à l'autre.** Ils restent. Sur une même machine, changer
  seulement le niveau d'optimisation du calcul donne la même variation :

| Fichier du modèle | F1 dev | F1 test | F1 test2 | Mémoire du processus |
|---|---|---|---|---|
| **quantifié (retenu)** | **0,886** | **0,800** | **0,727** | **683 Mo** |
| quantifié, optimisations réduites | 0,857 | 0,788 | 0,701 | 683 Mo |
| complet (470 Mo) | 0,929 | 0,727 | 0,753 | 1 270 Mo |

Dans la CI, le modèle quantifié a obtenu 0,886 (AMD EPYC 7763) et 0,857 (AMD EPYC 9V74) sur dev. Un écart
de 0,03 ne prouve donc rien. Le fichier complet n'est pas meilleur partout, et prendrait presque toute la
mémoire du serveur Azure (1,75 Go pour trois conteneurs) : le quantifié est gardé.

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

Pour la version 0.7.0, d'autres essais ont été mesurés sur le jeu dev de 41 questions, sur les 3
premières questions de non-régression (la fiche accident n'existait pas encore) et sur le jeu test.
Tous les essais utilisent les mêmes vecteurs. La mesure est le nombre de questions dont la bonne
fiche arrive en tête :

| Essai | dev (sur 41) | non-régression (sur 3) | test (sur 66) | Décision |
|---|---|---|---|---|
| Similarité seule (avant) | 36 | 2 | 45 | — |
| **+ bonus de 0,02 aux passages qui traitent du sujet** | **36** | **3** | **47** | **retenu** |
| + bonus de 0,01 | 36 | 3 | 46 | — |
| + bonus de 0,03 | 36 | 3 | 47 | pas mieux que 0,02 |
| + pénalité de 0,01 aux passages hors sujet | — | — | 46 | moins bien : abandonné |
| + BM25 ajouté au score (poids de 0,005 à 0,03) | 34 | — | 46 à 47 | moins bien sur dev : abandonné |
| + BM25 en fusion RRF (k = 60) | 31 à 33 | — | 39 à 44 | nettement moins bien : abandonné |
| + BM25 pour reclasser les 10 ou 20 premiers | 34 | — | — | moins bien sur dev : abandonné |

La recherche hybride BM25 + vecteurs a donc été essayée de trois façons, sans gain : les fiches
sont courtes et rédigées avec les mêmes mots, si bien que les mots-clés de la question se
retrouvent partout. Le reranker cross-encoder (voir plus haut) n'a pas été mesuré de nouveau.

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
question du domaine n'est rejetée, ni sur dev ni sur test. Avec les 4 questions ajoutées en
version 0.7.0, la question du domaine la moins bien notée du jeu dev obtient toujours 0,84.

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

Le 20 décembre, les sigles du lexique propres à la route (ATF, PTAC, CNEH, FGAC, W18) ont été
ajoutés au vocabulaire : un essai de démonstration montrait que « C'est quoi l'ATF ? » était
rejetée, alors que la recherche trouvait la bonne fiche (R4). Les mesures ci-dessus n'ont pas
changé.

La règle se désactive avec `RAG_DOMAIN_FILTER=false`.

## Fiches citées dans la réponse

La bonne fiche n'est pas toujours la première trouvée (hit@1 de 68 % sur test), et les scores
sont tassés : l'écart médian entre les deux premières fiches est de 0,01. Une réponse cite donc
jusqu'à 3 fiches, mais chaque fiche en plus est un risque de hors sujet. Règle retenue : une
fiche autre que la plus proche n'est citée que si son score est à **0,025 au plus** de celui de
la première (`MAX_SCORE_GAP` dans `rag/answer.py`). Choisie sur dev : c'est le plus petit écart
qui ne fait perdre aucune bonne réponse (0,02 en fait perdre une).

| Règle | dev : réponses correctes | dev : fiches secondaires affichées | test : réponses correctes | test : fiches secondaires affichées |
|---|---|---|---|---|
| 3 fiches, sans condition (avant) | 56/57 | 31 | 61/71 | 77 |
| **3 fiches, écart de 0,025 au plus (retenu)** | **56/57** | **28** | **61/71** | **69** |
| 3 fiches, écart de 0,015 au plus | 55/57 | 22 | 61/71 | 60 |
| 2 fiches, écart de 0,025 au plus | 55/57 | 18 | 60/71 | 44 |
| 3 fiches, écart de 0,025 au plus, 10 passages cherchés au lieu de 5 | 56/57 | 43 | 61/71 | 97 |

Sur test, une fiche secondaire apporte la bonne réponse pour 12 questions sur 71 : les supprimer
coûterait plus que les fiches hors sujet qu'elles affichent parfois.

Depuis la version 0.7.0, le contrôle de pertinence s'ajoute à cette règle : une fiche proche mais
qui ne traite pas du sujet de la question n'est plus citée. Pour les 45 questions du domaine du
jeu dev, les fiches secondaires affichées passent de 33 à 31 (67 pour les 66 de test, inchangé).

## Limites connues

Version 0.9.0 (voir plus haut pour le détail) :

- **Darija** : le lexique couvre le vocabulaire des fiches (voiture, amende, ceinture, téléphone,
  feu rouge…), pas toute la darija ; un mot absent du lexique n'est pas traduit.
- **Fautes de frappe** : seules celles qui restent proches d'un mot de la base sont corrigées.
  « telefone au volan amende » (jeu test) cite R5 et R10 au lieu de R3.
- **Produits et achats** : les formulations de dev et test (« Quel siège auto choisir ? »,
  « meilleur GPS », « voiture avec un budget de 100 000 DH ») sont écartées depuis la version
  0.9.0, mais d'autres passent (test2 : « l'assurance auto la moins chère », « recommande-moi un
  garage ») : une règle écrite à la main ne couvre que ce qu'on a prévu.
- **Hors sujet sans mot d'achat** : « Quel est le salaire d'un moniteur d'auto-école ? »,
  « Comment devenir policier de la circulation ? » (test2) citent une fiche sans rapport.
- « Que se passe-t-il si ma voiture échoue au contrôle technique ? » (jeu dev) : la fiche C4
  n'arrive qu'au 10e rang.
- « Ch7al l'amende dyal la ceinture ? » (jeu dev) cite R3, mais après la présentation générale du
  code de la route, et le montant attendu n'apparaît pas dans la réponse.

- **Hors sujet qui contient un mot du domaine** : « Quelle voiture acheter avec un budget de
  100 000 DH ? » passe la règle du vocabulaire et cite une fiche sans rapport. En mode hybride, le
  modèle local écarte les 4 pièges de test2 de ce genre (voir « Modèle local et réponse hybride ») ;
  avec Claude, ce n'est pas mesuré (il faudrait une clé et des crédits).
- **Vraie question sans mot du domaine**, rejetée à tort : « Puis-je déposer mon dossier dans une
  agence Barid Al-Maghrib ? » (voir « Vocabulaire du domaine »).
- **Arabe** : depuis le Résumé en arabe (0.9.0), « كيف أتصل بالوكالة الوطنية للسلامة الطرقية؟ »
  trouve N3 au 1er rang (4e avant) et les pièces pour renouveler le permis trouvent G1 (I5 avant).
  Reste « سُرقت رخصة السياقة الخاصة بي » (test), où G3 n'est qu'au 5e rang. Seul le Résumé est
  traduit : le détail de la réponse reste en français.
- **Anglais** : pas de résumé traduit ; « I lost my car registration card » (test2) place I4 au
  4e rang. Avec 3 ou 4 questions anglaises par jeu, les chiffres ne montrent qu'une tendance.
- **Thèmes reconnus par des règles écrites à la main** : une formulation imprévue (« bigophone »,
  une faute de frappe, un mot arabe absent de la liste) n'a pas de thème. La question est alors
  traitée par la similarité seule, comme avant la version 0.7.0, sans contrôle de pertinence.
- **Égalités de score** : les passages d'une même fiche sont souvent à 0,003 près. Pour « Que faire
  en cas d'accident avec blessés ? », la réponse cite les obligations légales et le Résumé de R10
  plutôt que la section détaillée des premiers gestes, classée juste après.
- **Perte du permis ambiguë** : « Et si je l'ai perdu ? » après une question sur le renouvellement
  du permis trouve G9 (perte de tous les points) au lieu de G3 (duplicata). De même pour « J'ai
  perdu mon permis, que faire ? » : G3 n'arrive qu'au 6e passage, hors des 5 cherchés.
  « J'ai perdu mon permis, comment obtenir un duplicata ? » trouve G3.
