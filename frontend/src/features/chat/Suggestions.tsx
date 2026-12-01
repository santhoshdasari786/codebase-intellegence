/** What a new conversation shows: how to start, and questions to start from. */
export function Suggestions({
  questions,
  onChoose,
}: {
  questions: string[]
  onChoose: (question: string) => void
}) {
  return (
    <div className="rounded-xl border border-dashed border-line bg-panel px-5 py-6">
      <p className="font-medium">Ask a question about this code.</p>
      <p className="mt-1 text-sm text-muted">
        Answers cite files and lines, and say so when the code does not support an answer.
      </p>
      {questions.length > 0 && (
        <ul className="mt-4 flex flex-wrap gap-2">
          {questions.map((text) => (
            <li key={text}>
              <button
                type="button"
                onClick={() => {
                  onChoose(text)
                }}
                className="rounded-full border border-line bg-canvas px-3 py-1.5 text-left text-sm hover:border-accent hover:bg-accent-soft"
              >
                {text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
