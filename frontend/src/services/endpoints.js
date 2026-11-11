/**
 * Endpoints du Backend — SEUL endroit où les chemins d'URL sont définis.
 *
 * ⚠ Propositions initiales : à aligner sur le contrat définitif du Backend.
 *
 * | Fonctionnalité            | Méthode | Chemin                        |
 * |---------------------------|---------|-------------------------------|
 * | Envoyer un message        | POST    | /chat                         |
 * | Lister les conversations  | GET     | /conversations                |
 * | Créer une conversation    | POST    | /conversations                |
 * | Messages d'une conversation | GET   | /conversations/:id/messages   |
 * | Supprimer une conversation| DELETE  | /conversations/:id            |
 */
const enc = encodeURIComponent;

export const ENDPOINTS = Object.freeze({
  chat: () => '/chat',
  conversations: () => '/conversations',
  conversation: (id) => `/conversations/${enc(id)}`,
  conversationMessages: (id) => `/conversations/${enc(id)}/messages`,
});
