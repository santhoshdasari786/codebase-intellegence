export interface LineRange {
  start: number
  end: number
}

export function lineText({ start, end }: LineRange): string {
  return start === end ? `line ${start}` : `lines ${start} to ${end}`
}
