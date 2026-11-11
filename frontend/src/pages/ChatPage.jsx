import { useParams } from 'react-router';
import ChatWindow from '@/components/chat/ChatWindow';

/**
 * Page principale.
 *   /               → nouvelle conversation
 *   /c/:conversationId → conversation existante
 * La clé force un état local neuf (brouillon, erreurs) à chaque changement de conversation.
 */
export default function ChatPage() {
  const { conversationId = null } = useParams();
  return <ChatWindow key={conversationId ?? 'new'} conversationId={conversationId} />;
}
