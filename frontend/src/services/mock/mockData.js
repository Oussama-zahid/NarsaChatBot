/**
 * Jeu de données initial du mode démo.
 * Les dates sont relatives à « maintenant » pour illustrer les groupes de la sidebar
 * (Aujourd'hui, Hier, 7 derniers jours, Plus anciennes).
 */
import { findMockResponse } from './mockResponses';
import { minutesAgo } from './mockUtils';

const SEED = [
  { id: 'conv_demo_1', title: 'Renouvellement de la carte grise', question: 'Comment renouveler ma carte grise ?', minutes: 35 },
  { id: 'conv_demo_2', title: 'Étapes du permis de conduire', question: 'Quelles sont les étapes pour obtenir le permis de conduire ?', minutes: 60 * 26 },
  { id: 'conv_demo_3', title: 'Contrôle technique du véhicule', question: 'Comment se déroule le contrôle technique ?', minutes: 60 * 24 * 3 },
  { id: 'conv_demo_4', title: 'Documents pour une démarche', question: 'Quels documents sont nécessaires pour une démarche administrative ?', minutes: 60 * 24 * 12 },
  { id: 'conv_demo_5', title: 'Informations sur mon véhicule', question: 'Comment consulter les informations relatives à mon véhicule ?', minutes: 60 * 24 * 40 },
];

export function createSeed(now = new Date()) {
  const conversations = [];
  const messages = {};

  for (const item of SEED) {
    const askedAt = minutesAgo(now, item.minutes + 1);
    const answeredAt = minutesAgo(now, item.minutes);
    const response = findMockResponse(item.question);

    conversations.push({ id: item.id, title: item.title, createdAt: askedAt, updatedAt: answeredAt });
    messages[item.id] = [
      { id: `${item.id}_m1`, role: 'user', content: item.question, createdAt: askedAt, sources: [] },
      { id: `${item.id}_m2`, role: 'assistant', content: response.content, createdAt: answeredAt, sources: response.sources },
    ];
  }

  return { version: 1, conversations, messages };
}
