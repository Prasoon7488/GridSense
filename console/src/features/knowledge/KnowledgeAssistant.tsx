import { useState, type FormEvent } from "react";
import { askKnowledge } from "../../api/knowledge";

export function KnowledgeAssistant() {
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const [answer, setAnswer] = useState<Awaited<ReturnType<typeof askKnowledge>> | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending || question.trim().length < 3) return;
    setPending(true);
    setFailed(false);
    setAnswer(null);
    try {
      setAnswer(await askKnowledge(question.trim()));
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return <>
    <form onSubmit={submit}>
      <label htmlFor="question">Ask about a procedure or standard</label>
      <textarea id="question" rows={3} required minLength={3} maxLength={2000}
        placeholder="What should an operator do after a feeder trip?"
        value={question} readOnly={pending} onChange={event => {
          setQuestion(event.target.value);
          setAnswer(null);
          setFailed(false);
        }} />
      <button disabled={pending || question.trim().length < 3}>Ask question</button>
    </form>
    <div aria-live="polite">
      {pending && <p>Searching the operating documents…</p>}
      {failed && <p role="alert">The Knowledge service is unavailable. Please try again.</p>}
      {answer && <section><h2>{answer.refused ? "Insufficient evidence" : "Answer"}</h2>
        <p className="answer">{answer.answer}</p>
        {answer.reason && <p>{answer.reason}</p>}
        {answer.citations.length > 0 && <><h3>Sources</h3><ol>{answer.citations.map((source, index) =>
          <li key={index}><strong>{source.document}</strong>
            {source.version && source.version !== "unknown" && <> · Version {source.version}</>}
            {" · Page "}{source.page}<br />{source.section}
            <blockquote>{source.snippet}</blockquote></li>)}</ol></>}
      </section>}
    </div>
  </>;
}
