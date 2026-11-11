/**
 * Réponses SIMULÉES du chatbot (mode démo uniquement).
 * Contenu indicatif et volontairement général : il ne remplace pas
 * les informations officielles et sera remplacé par les réponses de l'AI Engine.
 */

const OFFICIAL_NOTE =
  '> Les pièces exactes, les frais et les délais peuvent évoluer : vérifiez-les toujours auprès des services officiels.';

const NARSA_PORTAL = {
  title: 'Portail de la NARSA',
  url: 'https://www.narsa.ma',
  excerpt: 'Source d’exemple utilisée en mode démo.',
};

const RESPONSES = [
  {
    keywords: ['permis', 'conduire', 'auto-école', 'auto ecole', 'examen'],
    content: `## Obtenir votre permis de conduire

Voici les **grandes étapes** généralement suivies :

1. **Inscription dans une auto-école agréée** — elle vous accompagne dans la constitution du dossier.
2. **Formation théorique** au code de la route.
3. **Examen théorique**.
4. **Formation pratique** à la conduite.
5. **Examen pratique**, puis délivrance du permis.

**Conseils :**
- Préparez vos pièces d’identité et photos à l’avance.
- Conservez les récépissés remis à chaque étape.

${OFFICIAL_NOTE}`,
    sources: [
      NARSA_PORTAL,
      { title: 'Guide du candidat au permis (document fictif)', url: null, excerpt: 'Étapes de la formation et de l’examen.' },
    ],
  },
  {
    keywords: ['carte grise', 'immatriculation', 'mutation', 'renouveler', 'renouvellement'],
    content: `## Renouveler votre carte grise

La démarche se déroule généralement ainsi :

1. **Rassembler les documents** : ancienne carte grise, pièce d’identité et justificatifs demandés.
2. **Déposer la demande** auprès du centre compétent.
3. **Régler les frais** éventuels.
4. **Retirer le nouveau document** une fois la demande traitée.

| Situation | Document principal |
|-----------|--------------------|
| Renouvellement | Ancienne carte grise |
| Changement de propriétaire | Contrat de vente |
| Perte | Déclaration de perte |

${OFFICIAL_NOTE}`,
    sources: [NARSA_PORTAL],
  },
  {
    keywords: ['contrôle technique', 'controle technique', 'visite technique', 'contrôle'],
    content: `## Passer le contrôle technique

1. **Choisir un centre de contrôle agréé** et, si possible, prendre rendez-vous.
2. **Se présenter avec le véhicule** et ses documents (carte grise, assurance…).
3. **Contrôle des points de sécurité** : freinage, éclairage, direction, pneumatiques, pollution…
4. **Remise du procès-verbal** : favorable, ou avec contre-visite si des défauts sont relevés.

En cas de contre-visite, les réparations doivent être effectuées **dans le délai indiqué** sur le procès-verbal.

${OFFICIAL_NOTE}`,
    sources: [NARSA_PORTAL, { title: 'Liste des points de contrôle (document fictif)', url: null, excerpt: null }],
  },
  {
    keywords: ['véhicule', 'vehicule', 'consulter', 'informations', 'historique'],
    content: `## Consulter les informations de votre véhicule

Selon les services disponibles, vous pouvez généralement :

- consulter les **informations administratives** du véhicule à partir de son numéro d’immatriculation ;
- vérifier la **validité du contrôle technique** ;
- suivre l’**état d’avancement** d’une démarche en cours.

Munissez-vous de votre **carte grise** : la plupart des services demandent des informations qui y figurent.

${OFFICIAL_NOTE}`,
    sources: [NARSA_PORTAL],
  },
  {
    keywords: ['document', 'pièce', 'piece', 'démarche', 'demarche', 'administratif', 'dossier'],
    content: `## Documents fréquemment demandés

La liste varie selon la démarche, mais on retrouve souvent :

- une **pièce d’identité** en cours de validité ;
- un **justificatif de domicile** récent ;
- des **photos d’identité** conformes ;
- le **formulaire de demande** dûment rempli ;
- les **documents liés au véhicule** (carte grise, attestation d’assurance…).

Précisez-moi la démarche concernée et je vous indiquerai les pièces spécifiques.

${OFFICIAL_NOTE}`,
    sources: [NARSA_PORTAL],
  },
];

const FALLBACK = {
  content: `Merci pour votre question.

Je suis l’**assistant NARSA** (mode démo). Je peux vous renseigner notamment sur :

- le **permis de conduire** ;
- la **carte grise** et l’immatriculation ;
- le **contrôle technique** ;
- les **documents** nécessaires à vos démarches.

Pourriez-vous préciser votre demande ?`,
  sources: [],
};

const normalize = (text) =>
  text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '');

/** Choisit la réponse dont les mots-clés correspondent le mieux à la question. */
export function findMockResponse(question) {
  const q = normalize(question);
  let best = null;
  let bestScore = 0;
  for (const response of RESPONSES) {
    const score = response.keywords.reduce((acc, k) => (q.includes(normalize(k)) ? acc + k.length : acc), 0);
    if (score > bestScore) {
      best = response;
      bestScore = score;
    }
  }
  return best ?? FALLBACK;
}

/**
 * Mots-clés de test pour simuler les erreurs en mode démo :
 *   #erreur  → erreur serveur (500)
 *   #timeout → délai dépassé
 *   #reseau  → serveur injoignable
 */
export function findMockFailure(question) {
  const q = normalize(question);
  if (q.includes('#timeout')) return 'timeout';
  if (q.includes('#reseau')) return 'network';
  if (q.includes('#erreur')) return 'server';
  return null;
}
