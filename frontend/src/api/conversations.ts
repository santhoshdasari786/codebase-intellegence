import { apiRequest, type Schemas } from './client'
import { withQuery } from './query'

export type Conversation = Schemas['Conversation']
export type Message = Schemas['Message']
export type MessagePage = Schemas['Page_Message_']
export type AnswerTrace = Schemas['AnswerTrace']

const conversation = (id: string) => `/conversations/${encodeURIComponent(id)}`
const ofRepository = (id: string) => `/repositories/${encodeURIComponent(id)}/conversations`

export function listConversations(
  repositoryId: string,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<Schemas['Page_Conversation_']> {
  return apiRequest(withQuery(ofRepository(repositoryId), { cursor }), { signal })
}

export function createConversation(repositoryId: string): Promise<Conversation> {
  return apiRequest(ofRepository(repositoryId), { method: 'POST', body: {} })
}

export function renameConversation(id: string, title: string): Promise<Conversation> {
  return apiRequest(conversation(id), { method: 'PATCH', body: { title } })
}

export function deleteConversation(id: string): Promise<void> {
  return apiRequest(conversation(id), { method: 'DELETE' })
}

/** Newest first. */
export function listMessages(
  conversationId: string,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<MessagePage> {
  return apiRequest(withQuery(`${conversation(conversationId)}/messages`, { cursor }), { signal })
}

export function getAnswerTrace(
  conversationId: string,
  messageId: string,
  signal?: AbortSignal,
): Promise<AnswerTrace> {
  const path = `${conversation(conversationId)}/messages/${encodeURIComponent(messageId)}/trace`
  return apiRequest(path, { signal })
}
