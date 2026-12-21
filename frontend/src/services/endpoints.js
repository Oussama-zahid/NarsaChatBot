/**
 * Endpoints du Backend — SEUL endroit où les chemins d'URL sont définis.
 *
 * Alignés sur le Backend FastAPI (voir backend/README.md).
 *
 * | Fonctionnalité            | Méthode | Chemin                        |
 * |---------------------------|---------|-------------------------------|
 * | Envoyer un message        | POST    | /chat/message                 |
 * | Lister les conversations  | GET     | /conversations                |
 * | Créer une conversation    | POST    | /conversations                |
 * | Messages d'une conversation | GET   | /conversations/:id/messages   |
 * | Supprimer une conversation| DELETE  | /conversations/:id            |
 * | Avis sur une réponse      | PUT     | /conversations/:id/messages/:messageId/feedback |
 */
const enc = encodeURIComponent;

export const ENDPOINTS = Object.freeze({
  chat: () => '/chat/message',
  conversations: () => '/conversations',
  conversation: (id) => `/conversations/${enc(id)}`,
  conversationMessages: (id) => `/conversations/${enc(id)}/messages`,
  messageFeedback: (id, messageId) => `/conversations/${enc(id)}/messages/${enc(messageId)}/feedback`,
});
