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
 * | Créer un compte           | POST    | /auth/register                |
 * | Se connecter              | POST    | /auth/login                   |
 * | Statistiques (admin)      | GET     | /admin/overview               |
 * | Questions posées (admin)  | GET     | /admin/questions              |
 * | Comptes (admin)           | GET     | /admin/users                  |
 * | État des services         | GET     | /chat/health                  |
 */
const enc = encodeURIComponent;

export const ENDPOINTS = Object.freeze({
  chat: () => '/chat/message',
  conversations: () => '/conversations',
  conversation: (id) => `/conversations/${enc(id)}`,
  conversationMessages: (id) => `/conversations/${enc(id)}/messages`,
  messageFeedback: (id, messageId) => `/conversations/${enc(id)}/messages/${enc(messageId)}/feedback`,
  register: () => '/auth/register',
  login: () => '/auth/login',
  adminOverview: () => '/admin/overview',
  adminQuestions: () => '/admin/questions',
  adminUsers: () => '/admin/users',
  health: () => '/chat/health',
});
