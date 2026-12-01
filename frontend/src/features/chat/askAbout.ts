/** What another screen can ask the chat to start with. */
export interface AskAbout {
  endpointId: string
  label: string
  question: string
}

export function readAskAbout(state: unknown): AskAbout | null {
  if (typeof state !== 'object' || state === null || !('endpointId' in state)) return null
  // Set only by the endpoint screen of this app.
  return state as AskAbout
}
