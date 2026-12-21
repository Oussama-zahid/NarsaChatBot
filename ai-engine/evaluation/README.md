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

L'évaluation n'appelle jamais Claude : elle mesure le mode extractif, celui de la démonstration.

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
| réponses correctes | la réponse réellement renvoyée cite la bonne fiche, ou répond « rien trouvé » à une question hors sujet : ce que voit l'utilisateur |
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
  100 000 DH ? » passe la règle du vocabulaire et cite une fiche sans rapport. En mode génératif,
  Claude est chargé de les écarter ; ce n'est pas mesuré (il faudrait une clé et des crédits).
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
