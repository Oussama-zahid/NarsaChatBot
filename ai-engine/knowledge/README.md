# Base de connaissances du NARSA Chatbot

Démarches routières au Maroc : permis de conduire, carte grise, contrôle technique,
Code de la route et services de la NARSA. Ces fiches sont la **seule source** que le
moteur RAG a le droit d'utiliser pour répondre. Les sources ont été consultées le
**17 décembre 2026**, sauf celles des fiches ajoutées depuis, qui indiquent leur propre date
(`consulte_le` : 20 décembre 2026 pour R10, R11 et R12).

## Organisation

| Dossier | Fiches | Contenu |
|---|---|---|
| `permis-obtention/` | P1 à P9 | Catégories, auto-école, examens, délivrance du premier permis |
| `permis-gestion/` | G1 à G10 | Renouvellement, duplicata, échange, permis international, points, retrait |
| `immatriculation/` | I0 à I6 | Carte grise : première immatriculation, import, mutation, duplicata, plaques |
| `controle-technique/` | C1 à C8 | Visite technique, centres, tarifs, sanctions, réformes |
| `code-de-la-route/` | R1 à R12 | Règles de conduite, infractions, amendes, radars, fourrière, assurance, accident, distances de sécurité, signalisation (panneau STOP, feux, lignes continues) |
| `narsa/` | N1 à N8 | La NARSA, agences, contacts, services en ligne, paiement, procuration |
| `registre-contradictions.md` | — | Points où les sources divergent ou ne sont qu'annoncés |
| `glossaire.yml` | — | Lexique des sigles et termes juridiques, en français, arabe et anglais (non indexé) |
| `conseils.yml` | — | Conseils de prévention chiffrés de l'OMS, par sujet, en français, arabe et anglais (non indexé) |

Chaque dossier contient aussi un `00-presentation.md` qui résume le domaine. Les présentations
et le registre ont un identifiant en toutes lettres (`presentation-immatriculation`,
`registre-contradictions`), qui ne peut pas entrer en conflit avec celui d'une fiche :
deux documents ne doivent jamais partager le même `id` (l'AI Engine refuse alors de démarrer).

Une fiche = un fichier `<ID>-<titre>.md`. L'en-tête YAML porte les métadonnées
qu'il faut conserver avec chaque passage indexé, pour pouvoir citer la source :

```yaml
---
id: "P1"                     # identifiant stable, à citer dans les réponses
titre: "Catégories du permis et âges minimums"
titre_ar: "أصناف الرخصة والأعمار الدنيا"      # facultatif : titre traduit en arabe
titre_en: "Licence categories and minimum ages"  # facultatif : titre traduit en anglais
resume_ar: "تضم رخصة السياقة المغربية 9 أصناف…"  # facultatif : Résumé de la fiche en arabe
domaine: "permis-obtention"
type: "fiche"                # fiche | presentation | registre
consulte_le: "2026-12-17"    # date de consultation des sources
sources:                     # URL citées dans la fiche
  - "https://www.narsa.ma/fr/permis-de-conduire"
---
```

Les fiches sont rédigées en français. `titre_ar` et `titre_en` sont ajoutés au texte indexé
(jamais affichés) pour qu'une question posée en arabe ou en anglais retrouve la bonne fiche :
sur le jeu de questions de réglage, la bonne fiche arrive en tête pour 3 questions en arabe
sur 4, contre 1 sans ces titres (voir `evaluation/README.md`).

`resume_ar` (version 0.9.0, les 54 fiches) est le Résumé de la fiche en arabe : traduction non
officielle, rédigée pour le projet, qui reprend tels quels les chiffres, montants et articles de
la fiche française, et qui peut citer des règles d'autres sections (R2 : ceinture, enfants,
casque, téléphone). Il est indexé dans un passage jumeau du Résumé, et affiché en tête d'une
réponse en arabe, réduit aux phrases qui parlent du sujet de la question, avec la mention
« ترجمة غير رسمية » (traduction non officielle). Le détail suit en français.

Le corps de chaque fiche suit la même grille : résumé, conditions, pièces à fournir,
étapes, frais, délais, lieu de la démarche, textes de référence, sources et points
incertains. Quand une information est absente des sources, la fiche indique
« non trouvé » et ne la complète jamais par déduction.

Une section facultative « **Exemple.** », placée avant les textes de référence, décrit une
situation réelle (« Karim présente sa voiture au centre… »). Elle est construite
**uniquement avec les faits de la fiche** : aucun montant, délai ou règle qui n'y figure pas
déjà, et rien de ce que la fiche signale comme incertain. Le chatbot l'affiche quand la fiche
est la plus proche de la question et que l'exemple traite du sujet demandé ; elle n'est pas
indexée, pour que ses prénoms et ses situations n'influencent pas la recherche. 24 fiches en ont
une : C1, C4, C5, C7, G1, G3, G5, G7, G9, I1, I3, I4, I5, R2, R3, R4, R5, R7, R10, R11, R12, P1,
P4 et N5.

## Niveaux de preuve : ce que le chatbot a le droit d'affirmer

Chaque fait porte une étiquette. Le prompt du moteur RAG doit appliquer ces consignes.

| Étiquette | Ce qu'elle signifie | Consigne pour le chatbot |
|---|---|---|
| **[Officiel]** | Affirmé par un site de la NARSA, un portail de l'État ou un texte consolidé du ministère de la Justice (traduit de l'arabe quand c'est indiqué) | Affirmer, avec la source et la date |
| **[Texte reproduit]** | Loi, décret, arrêté ou cahier des charges lu dans une reproduction privée (maroctl.com), non vérifié au Bulletin officiel | Affirmer en citant le texte ; pour les montants, signaler qu'ils sont « à vérifier » |
| **[Secondaire]** | Presse ou guide privé seul | Présenter comme indicatif et renvoyer vers la NARSA |
| **[Annoncé]** | Projet, annonce, ou texte adopté en Conseil de gouvernement dont la publication au BO n'a pas été vérifiée | Ne jamais présenter comme une règle en vigueur |
| **[Contradictoire]** | Des sources divergent | Donner les deux versions et orienter vers Ask NARSA |

Deux règles complètent ce tableau :

- toute réponse sur un montant, un délai ou une réforme récente renvoie à la page
  khadamatnarsa.ma de la procédure ou à Ask NARSA ;
- le chatbot ne déduit jamais le montant d'une démarche à partir de celui d'une autre :
  les droits diffèrent d'une procédure à l'autre.

## Sources

1. **Officielles** : les fiches de procédure de [Khadamat NARSA](https://khadamatnarsa.ma/fr),
   [narsa.ma](https://www.narsa.ma/fr), les portails de l'État (maroc.ma, finances.gov.ma,
   acaps.ma) et les textes consolidés du portail Adala du ministère de la Justice.
2. **Textes reproduits** : textes réglementaires lus sur maroctl.com. Ils concordaient
   avec le texte arabe officiel partout où ils ont été recoupés.
3. **Secondaires** : presse marocaine et guides privés (demarchesmaroc.com, wandaloo.com,
   lesmre.com, Wikipédia).

Textes de référence les plus cités :

| Document | Statut |
|---|---|
| Loi 52-05 portant Code de la route, consolidée au 11/08/2016 (portail Adala, en arabe) | Officiel, traduit de l'arabe |
| Décret 2-10-311 relatif au permis, consolidé au 29/01/2018 (portail Adala, en arabe) | Officiel, traduit de l'arabe |
| Loi 103-14 portant création de la NARSA (portail Adala) | Officiel |
| Loi 17-99, Code des assurances consolidé (ACAPS) | Officiel |

Les liens complets figurent dans les fiches qui citent ces textes.

## Limites connues

1. **Ancienneté des textes.** Le texte consolidé de la loi 52-05 s'arrête au 11 août 2016 ;
   aucune loi modificative publiée depuis n'a été trouvée.
2. **Pages khadamatnarsa.ma non datées.** Elles ont été lues en résumé : chaque montant
   doit être revérifié sur la page avant la mise en production.
3. **Sources non consultées directement** : le Bulletin officiel (sgg.gov.ma), les fiches
   routières d'idarati.ma et le site e-rokhsati.narsa.gov.ma.

Vérifications à faire avant la mise en production :

1. lire au BO l'arrêté 640.26 et les décrets 2.24.655 et 2.25.145 ;
2. relever directement, avec leur date, les montants des pages khadamatnarsa.ma ;
3. ouvrir e-rokhsati.narsa.gov.ma et infractionsroutieres.narsa.gov.ma depuis le Maroc ;
4. relever à la main les fiches routières d'idarati.ma.

## Lexique

Sous chaque réponse, le chatbot explique les sigles et termes juridiques qu'elle contient
(ATF, PTAC, mutation, décret…). Ils sont définis dans `glossaire.yml`, dont l'en-tête décrit
le format. Ajouter un terme quand une fiche en emploie un nouveau.

## Conseils de prévention

Quand une question porte sur un comportement à risque (téléphone, ceinture, casque, enfants,
piétons, vitesse, alcool), le chatbot ajoute une phrase de prévention définie dans
`conseils.yml`, suivie du lien de sa source. Toutes viennent de la fiche d'information de l'OMS
« Road traffic injuries » (consultée le 20 décembre 2026) : chiffres de risque (téléphone :
risque d'accident multiplié par 4 environ ; ceinture : jusqu'à 50 % de décès en moins…). Elles
n'affirment rien sur le droit marocain, qui reste dans les fiches. Ajouter un conseil seulement
avec une source vérifiée, et le thème correspondant de `nlp/intent.py`.

## Mettre à jour une fiche

1. Modifier le fichier de la fiche, en gardant la grille et les étiquettes de preuve.
2. Mettre à jour `consulte_le` et la liste `sources` de l'en-tête. Si le titre change,
   mettre aussi à jour `titre_ar` et `titre_en` (un test vérifie que chaque fiche les a).
   Si un chiffre, un montant ou un article du Résumé change, corriger aussi `resume_ar`.
3. Si le changement lève ou crée une divergence, mettre à jour `registre-contradictions.md`.
4. Reconstruire l'index du moteur RAG : les embeddings sont générés à partir de ce
   dossier et ne sont pas versionnés (voir `docs/PROJECT_ARCHITECTURE.md`).

Ne jamais changer l'`id` d'une fiche : les réponses du chatbot et les tests d'évaluation
s'y réfèrent.
