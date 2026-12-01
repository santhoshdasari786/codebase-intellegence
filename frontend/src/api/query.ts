/** Add the values that are set to a path as its query string. */
export function withQuery(path: string, values: Record<string, string | null>): string {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(values)) {
    if (value !== null && value !== '') query.set(name, value)
  }
  return query.size > 0 ? `${path}?${query.toString()}` : path
}
