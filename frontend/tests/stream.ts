/** Helpers for faking the question stream. */
export function frame(event: string, data: unknown): string {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

export function chunked(parts: (string | Uint8Array)[], failure?: Error): Response {
  const encoder = new TextEncoder()
  let next = 0
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      const part = parts[next++]
      if (part !== undefined) {
        controller.enqueue(typeof part === 'string' ? encoder.encode(part) : part)
      } else if (failure) {
        controller.error(failure)
      } else {
        controller.close()
      }
    },
  })
  return new Response(body, { headers: { 'content-type': 'text/event-stream' } })
}
