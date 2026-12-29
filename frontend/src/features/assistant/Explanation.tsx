import { useMutation, useQuery } from '@tanstack/react-query'
import { api, explain, unwrap, type Alert, type Session } from '../../shared/api/client'

/** An explanation from a language model. Every sentence names the facts behind it, and nothing here changes the alert. */
export function Explanation({ alert, session }: { alert: Alert; session: Session }) {
  const { data: assistant } = useQuery({
    queryKey: ['assistant'],
    staleTime: Infinity,
    queryFn: async () => unwrap(await api.GET('/assistant')),
  })
  const ask = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST('/alerts/{id}/explanation', {
          params: { path: { id: alert.id }, header: { 'X-CSRF-Token': session.csrf_token } },
        }),
      ),
  })
  if (!assistant?.enabled) return null
  const result = ask.data

  const statements = (items: { text: string; facts: string[] }[]) => (
    <ul>
      {items.map((item) => (
        <li key={item.text}>
          {item.text}
          <span className="muted">
            Based on:{' '}
            {item.facts.map((id) => result?.facts.find((fact) => fact.id === id)?.label ?? id).join(', ')}
          </span>
        </li>
      ))}
    </ul>
  )

  return (
    <section className="assistant" aria-labelledby="assistant-title">
      <h3 id="assistant-title">AI analyst</h3>
      <div aria-live="polite">
        {!result && (
          <p className="muted">
            {assistant.leaves_computer
              ? `Sends the details of this alert to ${assistant.model} at ${assistant.destination}.`
              : `Uses ${assistant.model}, which runs on this computer. Nothing is sent elsewhere.`}
          </p>
        )}
        {ask.isPending && <p>Reading the evidence. This can take a minute.</p>}
        {result && (
          <>
            <p className="muted">Written by {result.model}. It can be wrong, so check the evidence.</p>
            {result.suspicious && (
              <p className="error">
                This alert contains text that tries to give instructions to an AI. That text was withheld from the model,
                and it may be part of the attack.
              </p>
            )}
            <h4>What happened</h4>
            {statements(result.findings)}
            {result.checks.length > 0 && (
              <>
                <h4>What to check next</h4>
                {statements(result.checks)}
              </>
            )}
            {result.removed > 0 && (
              <p className="muted">
                {result.removed === 1 ? '1 statement was' : `${result.removed} statements were`} removed, because the
                evidence did not support {result.removed === 1 ? 'it' : 'them'} or a rule was broken.
              </p>
            )}
            <details>
              <summary>What the model was given</summary>
              <dl>
                {result.facts.map((fact) => (
                  <div key={fact.id} className="fact">
                    <dt>{fact.label}</dt>
                    <dd>{fact.value}</dd>
                  </div>
                ))}
              </dl>
            </details>
          </>
        )}
      </div>
      {!result && !ask.isPending && (
        <button type="button" onClick={() => ask.mutate()}>
          Explain this alert
        </button>
      )}
      <p role="alert" className="error">
        {ask.error && explain(ask.error)}
      </p>
    </section>
  )
}
