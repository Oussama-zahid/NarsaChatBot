# AI Engine — NARSA Chatbot

Service qui répond aux questions sur les démarches routières au Maroc à partir des fiches de
[`knowledge/`](knowledge/README.md). Le Backend l'appelle selon le contrat
[`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md) : `GET /v1/health` et `POST /v1/query`.

## Démarrer

```bash
cd ai-engine
python -m venv .venv
.venv\Scripts\activate            # Windows (Linux/macOS : source .venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn main:app --port 8001
```

Au premier démarrage, le modèle d'embeddings (135 Mo) est téléchargé dans `models/` et l'index
est construit dans `embeddings/` (une dizaine de secondes). Les démarrages suivants les réutilisent.
Le Backend le trouve à `http://localhost:8001` (variable `AI_ENGINE_URL`).

## Comment une question devient une réponse

```text
Indexation (au démarrage, si une fiche a changé)
  knowledge/*.md → en-tête YAML + texte (rag/knowledge.py)
               → sections de la fiche, puis passages de 100 mots au plus (nlp/chunking.py)
               → texte indexé : titre (+ titres arabe et anglais), section, passage
               → Résumé en arabe (resume_ar) : un passage jumeau du Résumé, indexé en arabe
               → thèmes du passage, lus dans sa section et son texte (nlp/intent.py)
               → un vecteur de 384 nombres par passage, encodé seul, préfixe « passage: » (rag/embedder.py)
               → index FAISS : embeddings/index.faiss + index.json (rag/index.py)

Requête (POST /v1/query, main.py) — chaque étape est mesurée et ajoutée à la trace
  langue de la réponse : celle demandée, ou détectée (arabe, anglais, sinon français)
  salutation seule (« Bonjour », « Merci ») → message de présentation, sans recherche
  question (+ question précédente si c'est une relance courte)
     → réécriture pour la recherche : darija traduite (« tomobil » → voiture, « الطوموبيل »),
       fautes de frappe corrigées sur les mots de la base (« otoroute » → autoroute) (nlp/rewrite.py)
     → intention : thèmes de la question (« téléphone » + « sanctions ») (nlp/intent.py)
     → vecteur, préfixe « query: » → similarité cosinus avec chaque passage (FAISS)
     → reclassement : jusqu'à +0,02 pour un passage qui traite du sujet (rag/ranking.py)
       → 5 passages les plus pertinents ; un jumeau arabe trouvé est remplacé par la section
         française de sa fiche qui traite du sujet (« حزام السلامة » → R2, Ceinture)
     → passages sous le score minimal écartés (RAG_MIN_SCORE = 0,80)
     → contrôle de pertinence : passages qui ne traitent pas du sujet de la question écartés
     → aucun passage retenu, ni mot du domaine ni thème routier dans la question (« passeport »),
       ou conseil d'achat sans démarche (« Quel siège auto choisir ? ») :
       « je n'ai trouvé aucune information fiable », sources vides
     → passages retenus : 3 fiches au plus ; la plus proche par 2 passages (et son Résumé s'il
       traite du sujet), chacune des autres par 1 passage si son score est à 0,025 au plus :
         mode génératif : Claude, ou le modèle local servi par Ollama, rédige la réponse à partir
         de ces seuls passages (rag/generator.py) ; la réponse du modèle local est contrôlée
         (nombres, langue) puis suivie des extraits exacts des fiches qu'il cite
         mode extractif, ou si le modèle échoue ou que sa réponse est écartée : réponse recomposée (rag/answer.py) —
         question en arabe : Résumé arabe de la fiche, réduit au sujet, puis le texte français ;
         section qui traite du sujet, Résumé, lignes d'un autre sujet retirées, exemple, fiches
         secondaires, conseil de prévention sourcé (rag/advice.py), lexique, sources à la fin
  → réponse + trace (étapes exécutées, durées, passages, X-Request-ID) + une ligne JSON au journal
```

## Modes de réponse

| Mode | Quand | Réponse |
|---|---|---|
| **Extractif** (par défaut) | `LLM_API_KEY` vide | La réponse directe d'abord, sans titre : la section de la fiche la plus proche qui traite du sujet de la question (« 2e classe : téléphone tenu en main » pour la sanction du téléphone), puis le Résumé. Les lignes sont recopiées telles qu'elles sont écrites (listes, tableaux, étiquettes de preuve [Officiel], [Secondaire]… dont le sens est rappelé sous la réponse), mais les lignes de liste ou de tableau et les phrases du Résumé qui portent sur un autre sujet sont retirées : la question sur le téléphone n'affiche plus le tableau des vitesses. Puis un exemple concret s'il traite du sujet, les fiches secondaires, un conseil de prévention sourcé (OMS), un lexique de 3 termes et la liste des sources (2 liens par fiche, officiels d'abord). Rien ne peut être inventé, mais la réponse n'est pas rédigée : elle ne s'adapte pas au niveau de l'utilisateur. |
| **Génératif, modèle local** (hybride) | `OLLAMA_URL` renseignée et Ollama lancé avec `qwen3:8b` : réglage par défaut de Docker Compose | Le modèle local rédige une réponse courte (40 à 150 mots, médiane 50) dans la langue de la question, réponse directe d'abord, fiches citées ([C5]). Suivent la mention « Réponse rédigée automatiquement par un modèle de langage local… En cas de différence, ce sont les extraits qui font foi », un trait, puis les **extraits exacts** des fiches qu'il a citées (la réponse extractive limitée à ces fiches, sans conseil ni lexique). Avant d'être montrée, la réponse rédigée est contrôlée : un nombre (montant, délai, points, vitesse) absent des passages et de la question, une question en arabe sans réponse en arabe ou une réponse tronquée la font écarter, et la réponse extractive est renvoyée. Gratuit, la question ne quitte pas la machine ; environ 5 s par réponse sur un GPU de 8 Go. |
| **Génératif, Claude** | `LLM_API_KEY` renseignée dans `ai-engine/.env` (prioritaire sur le modèle local) | Claude (`claude-opus-5-5`) rédige une réponse courte dans la langue de la question : réponse directe d'abord, langage simple, sigles expliqués, exemple tiré des passages, références et liens des sources officielles à la fin, fiches citées ([C5]). Il ne s'appuie que sur les passages transmis et répond « rien trouvé » s'ils ne répondent pas à la question. |

`GET /v1/health` indique le mode actif (`answer_mode`). En mode génératif, si l'appel échoue
(réseau, crédit épuisé, délai de 20 s dépassé, refus du modèle) ou si la réponse du modèle local
est écartée par les contrôles, l'AI Engine renvoie la réponse extractive : l'utilisateur reçoit
toujours une réponse, l'avertissement est écrit dans les journaux, et la trace de la réponse le
dit (`answer_mode` : `extractive`, `model` absent). Le Frontend affiche le modèle qui a rédigé la
réponse dans le détail « Comment cette réponse a été trouvée ».

**Activer le modèle local.** Installer [Ollama](https://ollama.com) (licence MIT), puis
télécharger le modèle (5,2 Go) :

```bash
ollama pull qwen3:8b
docker compose up --build -d   # Docker Compose pointe déjà vers http://host.docker.internal:11434
```

Sans Docker, renseigner `OLLAMA_URL=http://localhost:11434` dans `ai-engine/.env`. Au démarrage,
l'AI Engine charge le modèle en mémoire en arrière-plan (environ 1 min 40 s la première fois,
une vingtaine de secondes ensuite) et l'y garde 2 h : les questions posées pendant ce chargement
reçoivent la réponse extractive. Pour s'en passer avec Docker : `OLLAMA_URL= docker compose up -d`
(Git Bash), ou laisser Ollama arrêté. Comparaison avec le mode extractif et choix du réglage :
[`evaluation/README.md`](evaluation/README.md#modèle-local-et-réponse-hybride-version-0100-22-décembre-2026).

#### Mémoire utilisée par Ollama

Ollama garde en mémoire vive un cache des questions déjà lues, 8 Go au plus par défaut : 13,5 Go
mesurés pour son processus après une centaine d'appels. Sur une machine de 16 Go, tout ralentit. Ce
cache ne sert presque pas ici. Pour le désactiver (Windows, PowerShell), puis quitter et relancer Ollama :

```powershell
[Environment]::SetEnvironmentVariable('LLAMA_ARG_CACHE_RAM', '0', 'User')
```

Le processus reste alors à 7 Go (vérifié sur 11 questions différentes, Ollama 0.40.25).

**Activer Claude.** Créer une clé sur [platform.claude.com](https://platform.claude.com) (compte
Claude Console, distinct d'un abonnement claude.ai, avec des crédits), puis :

```bash
cp ai-engine/.env.example ai-engine/.env   # puis renseigner LLM_API_KEY=… dans ai-engine/.env
docker compose up -d ai-engine            # ou relancer uvicorn : la clé est lue au démarrage
```

La clé se met **uniquement** dans `ai-engine/.env` (ignoré par git, lu par Docker Compose), jamais
dans une variable d'environnement du système. Le service n'utilise que cette clé : ni la variable
`ANTHROPIC_API_KEY`, ni une connexion `ant auth login` présentes sur la machine.

**Coût et données.** Chaque question envoie à Anthropic la question, la question précédente si
c'est une relance, et les passages retrouvés (environ 2 000 tokens). Au tarif de
`claude-opus-5-5` (4 $ par million de tokens en entrée, 20 $ en sortie), une question coûte
de l'ordre de 1 à 3 centimes de dollar ; les salutations et les questions sans passage
pertinent ne déclenchent aucun appel. L'évaluation (`evaluation/`) n'appelle jamais Claude.

| Dossier / fichier | Rôle |
|---|---|
| `main.py`, `schemas.py` | Endpoints du contrat, validation, format d'erreur `{"error": {"code", "message"}}` |
| `config.py` | Configuration (variables d'environnement ou `.env`, voir `.env.example`) |
| `nlp/` | Nettoyage du Markdown, détection de la langue, découpage en passages, thèmes de la question et des passages (`intent.py`), réécriture de la question : darija et fautes de frappe (`rewrite.py`) |
| `rag/` | Chargement des fiches, embeddings, index, reclassement par thème (`ranking.py`), moteur et trace (`engine.py`), réponse extractive recomposée (`answer.py`) ou rédigée par Claude ou par le modèle local, avec ses contrôles (`generator.py`), sources des fiches (`fiches.py`), lexique (`glossary.py`), conseils de prévention (`advice.py`, `knowledge/conseils.yml`) |
| `evaluation/` | Jeux de questions annotées (dev 89, test 91, test2 45), mesure de la recherche, des réponses, de la fiabilité et de la latence, métriques RAGAS et suivi MLflow |
| `tests/` | Tests automatiques (faux modèle d'embeddings : rapides et sans téléchargement) |

## Choix techniques

- **Modèle d'embeddings** : `multilingual-e5-small`, entraîné pour retrouver des documents à partir
  d'une question, multilingue (une question en arabe retrouve une fiche en français), version
  quantifiée de 118 Mo, figée à un commit précis (voir [`models/README.md`](models/README.md)).
  Il a remplacé `paraphrase-multilingual-MiniLM-L12-v2` : bonne fiche en 1re position pour 70 % des
  questions du jeu test, contre 45 % (détails et pistes écartées : [`evaluation/README.md`](evaluation/README.md)).
- **onnxruntime + tokenizers, sans PyTorch ni fastembed** : image Docker légère, et fastembed charge
  un module natif (`mmh3`) bloqué par certaines politiques de sécurité Windows.
- **FAISS, avec un index exact** (`IndexFlatIP`, `rag/index.py`) : 485 passages (431 en français,
  plus le jumeau arabe du Résumé de chacune des 54 fiches) tiennent en mémoire, et les comparer tous
  à la question prend moins d'une milliseconde. Les index approchés de FAISS (IVF, HNSW) vont plus
  vite sur des dizaines de milliers de passages, mais peuvent en manquer un bon. Pas de serveur de
  base vectorielle à installer : l'index est un fichier de l'image Docker. Il remplace un calcul numpy
  équivalent (version 0.11.0) : mêmes réponses aux 225 questions d'évaluation.
- **Pas de LangChain** : chaque étape (réécriture, thèmes, seuil, contrôle de pertinence, contrôle des
  nombres) est propre au projet, testée et chronométrée dans la trace. Un cadre générique
  n'en remplacerait aucune, et ajouterait des dizaines de dépendances au service.
- **Chaque passage encodé seul** (`rag/embedder.py`) : le modèle quantifié calcule ses échelles sur
  tout le lot, si bien qu'un passage encodé avec d'autres recevait un vecteur qui dépendait de ses
  voisins (jusqu'à 0,006 de score). Ajouter une fiche déplaçait les autres et brouillait les mesures
  avant / après. Encodé seul, comme la question, un passage reçoit toujours le même vecteur, pour un
  temps presque égal (7,7 s au lieu de 7,1 s pour toute la base).
- **Le sujet de la question, en plus de la similarité** (`nlp/intent.py`, `rag/ranking.py`) : le
  texte indexé commence par le titre de la fiche, si bien que tous les passages de la fiche R2
  (« vitesse, alcool, ceinture, enfants, casque, téléphone ») se ressemblent. Pour la sanction du
  téléphone au volant, le passage le plus proche était la règle sur l'alcool. Des expressions écrites
  à la main reconnaissent 17 thèmes (distance de sécurité, vitesse, alcool, téléphone, ceinture,
  casque, piétons, enfants, signalisation, accident, sanctions…) dans la question et dans le texte
  propre de chaque passage, sans le titre. Un passage
  qui traite du sujet gagne jusqu'à 0,02 ; un passage qui n'en traite pas n'est pas cité ; si aucun
  n'en traite, la réponse est « rien trouvé » plutôt qu'une réponse à côté. Le Résumé et l'Exemple
  ne sont affichés que s'ils traitent du sujet. « Permis », présent dans la moitié des fiches, aide
  au classement sans écarter de passage ; « sanctions » dit ce que l'on veut savoir, pas de quoi
  l'on parle : un passage sur les sanctions de l'alcool ne répond pas à une question sur le
  téléphone. Gain : bonne fiche en tête pour 39 questions du domaine sur 45 sur dev au lieu de 36,
  51 sur 66 sur test au lieu de 50, avec deux fiches ajoutées (R10 accident, R11 distances de
  sécurité), et les 4 questions de non-régression trouvent la bonne fiche (détails :
  [`evaluation/README.md`](evaluation/README.md)).
- **Pas de recherche hybride BM25** : ajoutée au score, en fusion RRF ou pour reclasser les
  premiers passages, elle a toujours fait moins bien sur dev (31 à 34 bonnes fiches en tête sur
  41, contre 36). Les fiches sont courtes et emploient les mêmes mots : les mots-clés de la question
  se retrouvent partout. Le reranker cross-encoder essayé plus tôt (`mmarco-mMiniLMv2`) n'était
  meilleur que sur dev, pour 0,7 à 1 s de plus par question.
- **Passages de 100 mots au plus** : meilleurs résultats que 50 ou 150 mots ; le modèle lit jusqu'à
  512 tokens, aucun passage n'est tronqué.
- **Titres des fiches traduits en arabe et en anglais** (`titre_ar`, `titre_en` dans l'en-tête) et
  ajoutés au texte indexé : une question en arabe retrouve mieux une fiche rédigée en français
  (MRR de 0,49 à 0,62 sur les questions en arabe du jeu test). Traduire 60 titres coûte moins
  que traduire les fiches entières, qu'il faudrait tenir à jour en trois langues.
- **Résumé en arabe, dans un passage jumeau** (`resume_ar`, `nlp/chunking.py`, `rag/engine.py`) :
  chaque fiche a son Résumé en arabe (environ 60 mots, chiffres et articles repris de la fiche).
  L'ajouter au texte du Résumé français éloignait ce passage des questions en français (la
  question « vitesse maximale sur autoroute » citait alors R11) : il est indexé seul, dans un
  passage jumeau qui affiche le même extrait. Quand une question en arabe trouve le jumeau, le
  moteur cite la section française de la fiche qui traite du sujet (« حزام السلامة » → R2,
  Ceinture), et la réponse commence par le Résumé arabe réduit à ce sujet. Le français garde
  ses vecteurs : dev et test progressent aussi. Questions en lettres arabes réussies : 15/15
  sur test2 (12/15 avant), 6/7 sur test.
- **Détection de la langue sans bibliothèque** (`nlp/text.py`) : l'arabe par son alphabet,
  l'anglais en comptant ses mots grammaticaux (« the », « how », « my »…) face aux mots français.
  Les questions sont courtes, et les bibliothèques de détection sont peu fiables sur quelques mots.
- **Vocabulaire du domaine** (`nlp/text.py`) : une question sans aucun mot des démarches
  routières (permis, voiture, amende, رخصة, licence…) ni thème de conduite (ceinture, piétons,
  panneau STOP, rond-point…) reçoit « rien trouvé ». Les scores d'e5 ne
  séparent pas « Comment obtenir un passeport ? » d'une vraie question ; cette règle en écarte
  4 sur 5 sur le jeu test, pour 1 vraie question rejetée sur 66 (`RAG_DOMAIN_FILTER=false` la
  désactive). Les sigles du lexique propres à la route (ATF, PTAC, CNEH, FGAC, W18) en font
  partie : « C'est quoi l'ATF ? » était rejetée. CNIE, PV ou HT n'en font pas partie : ils ne
  disent pas qu'une question porte sur la route. Un conseil d'achat (« acheter », « choisir »,
  « meilleur… », « combien coûte un… ») sans aucun mot de démarche (permis, papiers, visite,
  occasion…) est aussi écarté : « Quel siège auto choisir ? » a un thème routier, mais les
  fiches ne donnent ni marques ni prix de produits. Limite mesurée sur test2 : une autre
  formulation (« l'assurance la moins chère », « recommande-moi un garage ») passe encore.
- **Claude, en sortie structurée** (`rag/generator.py`, SDK officiel `anthropic`) : Claude renvoie
  la réponse, les fiches utilisées (elles deviennent les sources) et s'il a pu répondre. Il peut
  ainsi écarter une question hors sujet que le seuil et le vocabulaire laissent passer
  (« Quelle voiture acheter avec 100 000 DH ? »).
  Effort `low` (reformuler quelques passages ne demande pas plus) ; un seul essai de 20 s au
  plus, pour rester sous le délai du Backend (25 s) ; repli côté serveur activé
  (`fallbacks="default"`) : si le modèle décline une requête, l'API la relance sur un autre modèle.
  Les consignes (`SYSTEM_PROMPT`) suivent les principes de la réponse extractive : réponse
  directe d'abord, langage simple, sigles expliqués, exemple tiré des seuls passages, liens des
  sources officielles en premier. Elles demandent aussi de ne jamais remplacer la réponse par des
  généralités, de ne pas prendre un passage proche du sujet pour une réponse, de n'inventer aucune
  disposition juridique, de distinguer obligations légales et conseils pratiques, et de ne citer
  que les sources qui appuient la réponse. Faute de clé d'API, elles n'ont pas été essayées sur le
  vrai modèle : les tests vérifient seulement ce qui lui est envoyé.
- **Darija et fautes de frappe : une réécriture, pas un modèle** (`nlp/rewrite.py`) : un lexique
  écrit à la main traduit les mots darija courants, en lettres latines (« tomobil », « mamnou3 »,
  « smta ») et arabes (« الطوموبيل », préfixes وال فال بال retirés). Les petits mots (« f »,
  « 3la ») ne sont traduits qu'en présence d'un autre mot darija, pour ne pas toucher au français.
  Les fautes sont corrigées vers les mots de la base (`difflib`, ressemblance de 0,8 au moins,
  4 lettres au moins) ; une forme accordée d'un mot connu (« autorisée ») n'est pas une faute.
  Le mot corrigé doit commencer par le même son (« otoroute » → autoroute, « au » = « o ») :
  « brûle », absent de la base, devenait « roule », et « brûler un feu rouge » était mal compris.
  Seul le texte cherché change : la langue de la réponse reste celle de la question, et la trace
  montre le texte réellement cherché. Limite : le lexique couvre le vocabulaire des fiches, pas
  toute la darija, et les questions darija du jeu test ont été écrites par le même auteur.
- **Recomposition par sujet** (`rag/answer.py`, `relevant_lines`) : la fiche R2 réunit vitesse,
  alcool, ceinture, casque et téléphone ; recopier ses sections entières affichait des tableaux
  hors sujet. Quand la question a un sujet, une ligne de liste ou de tableau n'est gardée que si
  elle en parle (ou, si aucune n'en parle, si elle ne parle pas d'un autre sujet) ; dans le
  Résumé, les phrases d'un autre sujet sont retirées avec leur étiquette de preuve. Le texte
  gardé n'est jamais réécrit. Une question sans sujet précis (« liste des délits ») garde tout.
  Effet mesuré : couverture des faits attendus de 61 % à 96 % sur dev, réponses plus courtes
  (médiane de 304 à 267 mots), fidélité inchangée (100 %).
- **Conseils de prévention sourcés** (`knowledge/conseils.yml`, `rag/advice.py`) : pour 7 sujets
  (téléphone, ceinture, casque, enfants, piétons, vitesse, alcool), une phrase de prévention
  chiffrée, tirée de la fiche « Road traffic injuries » de l'OMS (consultée le 20 décembre 2026)
  et suivie de son lien. Elle n'affirme rien sur le droit marocain ; elle n'est affichée que si la
  question porte sur ce sujet.
- **Trace et journaux** (`rag/engine.py`, `main.py`) : chaque étape (analyse, embedding,
  recherche, contrôle, sélection, rédaction) est mesurée avec `time.perf_counter` et n'apparaît
  dans la trace que si elle a été exécutée. La réponse porte cette trace (champ `trace` du
  contrat) et l'identifiant `X-Request-ID` reçu du Backend ; chaque question écrit une ligne JSON
  dans le journal (texte cherché, sujets, issue, scores, passages cités, durées). Il n'y a pas
  de cache de réponses : chaque question est réellement traitée.
- **Salutations reconnues par une règle** (`nlp/text.py`) plutôt que par le score : les scores e5
  sont tassés et « Bonjour » obtiendrait un score proche de celui d'une vraie question.
- **Réponse extractive mise en forme comme les fiches** (`rag/answer.py`) : on retrouve dans la
  fiche les lignes d'où vient chaque passage cité (`plain_lines` dans `nlp/text.py`) et on les
  affiche en Markdown d'origine, au lieu du texte brut des passages : tableaux, étapes numérotées
  et liens restent lisibles. D'un grand tableau, on garde l'en-tête et les lignes citées ; une
  ligne citée qui annonce une liste (« … : ») est suivie de toute la liste.
- **La réponse directe d'abord** : le Résumé de la fiche la plus proche ouvre la réponse, même
  quand la recherche ne l'a pas retenu (son score réel est alors calculé), s'il traite du sujet de
  la question. Les
  sections « Textes de référence », « Points incertains » et « Consigne » passent à la fin. Piste
  écartée : choisir dans les passages la phrase la plus proche de la question. Elle n'était juste
  qu'environ 6 fois sur 10 (« Le permis est valable 10 ans » pour une question sur l'âge minimum).
- **Fiches secondaires seulement si leur score est proche** (`MAX_SCORE_GAP` = 0,025 dans
  `rag/answer.py`), et par leur meilleur passage seulement. Les scores d'e5 sont tassés (écart
  médian de 0,01 entre les deux premières fiches) et la bonne fiche n'est pas toujours la
  première : les fiches secondaires sauvent 12 réponses sur 71 du jeu test. La règle en affiche
  moins (28 au lieu de 31 sur dev, 69 au lieu de 77 sur test) sans perdre de bonne réponse.
  Aller plus loin en perd : écart de 0,015 (55/57 sur dev) ou 2 fiches au plus (55/57 sur dev,
  60/71 sur test). Chercher plus de 5 passages n'en sauve aucune et ajoute des fiches (69 à 97
  sur test).
- **Exemples concrets** : les 24 fiches les plus demandées ont une section « Exemple », une
  situation réelle construite uniquement avec les faits de la fiche (voir
  [`knowledge/README.md`](knowledge/README.md)). Elle est affichée pour la fiche la plus proche si
  elle traite du sujet de la question, mais jamais indexée : elle n'apporte aucun fait nouveau, et ses prénoms fausseraient la recherche.
- **Sources précises, à la fin** (`rag/fiches.py`, `rag/answer.py`) : une liste « Sources » clôt
  la réponse, une ligne par fiche citée avec sa date de consultation et 2 liens au plus : ceux
  affichés dans les lignes citées d'abord, puis les sites officiels (NARSA, portails de l'État en
  .gov.ma, maroc.ma, idarati.ma, ACAPS), marqués « (officielle) ». Une source n'est citée que si sa
  fiche a servi à la réponse.
- **Lexique** (`knowledge/glossaire.yml`, `rag/glossary.py`) : 40 sigles et termes juridiques
  (ATF, PTAC, mutation, décret…) définis en français, en arabe et en anglais. Sous la réponse,
  les 3 premiers termes présents dans son contenu sont expliqués ; le texte des liens, qui cite
  les sources, n'est pas pris en compte.
- **Longueur** : la recomposition par sujet raccourcit la réponse extractive : médiane de 304 à
  267 mots sur dev, de 350 à 282 sur test (sources comprises). La réponse directe reste en tête ;
  la suite (exemple, conseil, lexique, sources) peut être lue ou non.
- **Latence** : de 6 à 15 ms par question sur le poste de développement selon sa charge, dont 8 ms pour
  l'embedding de la question. La réécriture, la recomposition et le lexique ajoutent environ 6 ms
  (8,5 → 14,5 ms, mesurés l'un après l'autre sur les 89 questions dev). C'est négligeable devant le
  trajet réseau et l'affichage : aucune optimisation n'a été ajoutée.

## Dépendances

- `requirements.txt` : dépendances directes, avec des bornes de versions. C'est le fichier à modifier.
- `requirements.lock` : généré, ne pas modifier à la main. Il fixe la version exacte et l'empreinte
  de chaque paquet, dépendances indirectes comprises ; l'image Docker l'installe avec
  `pip install --require-hashes`. Après toute modification de `requirements.txt`, le régénérer
  (sous Linux, avec Python 3.11 comme l'image) :

```bash
docker run --rm -v "$PWD:/src" -w /src python:3.11-slim sh -c \
  "pip install pip-tools && pip-compile --generate-hashes --strip-extras --no-emit-index-url --output-file=requirements.lock requirements.txt"
```

- `requirements-eval.txt` et `requirements-eval.lock` : les mêmes, pour l'image d'évaluation (RAGAS et
  MLflow). La commande est identique, avec à la fin
  `--output-file=requirements-eval.lock requirements.txt requirements-eval.txt`.

## Tester

```bash
cd ai-engine
pytest --cov=.                  # tests (faux Claude, aucun appel réseau ; tests du vrai modèle, dont la non-régression
                                #  des 8 questions et 2 questions hors base de tests/test_regression.py, ignorés s'il est absent)
ruff check . && ruff format --check .
python -m evaluation.evaluate   # qualité de la recherche avec le vrai modèle (trois jeux)
```

RAGAS et MLflow ont leur propre image Docker (`requirements-eval.txt`, étape `evaluation` du
Dockerfile) : voir [`evaluation/README.md`](evaluation/README.md#métriques-ragas).
