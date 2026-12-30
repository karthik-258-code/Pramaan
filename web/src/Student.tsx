import { useEffect, useRef, useState } from "react";
import { api, date, message, type Answer, type Me, type Option, type Source } from "./api";
import { Reader, Sheet } from "./Sheet";

type Ticket = { number: string; question: string; status: string; reply: string; office: string; created_at: string };
type Item = { key: number; question: string; answer?: Answer; error?: string };
const STATUS: Record<string, string> = { saved: "Saved, on its way to the office", delivered: "Waiting for the office", in_progress: "Office is working on it", resolved: "Answered", needs_attention: "Saved, help desk is checking delivery" };

export function Student({ me }: { me: Me }) {
  const [text, setText] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [ideas, setIdeas] = useState<string[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [reading, setReading] = useState<Source | null>(null);
  const latest = useRef<HTMLDivElement>(null);
  const loadTickets = () => api<Ticket[]>("/tickets").then(setTickets).catch(() => {});
  useEffect(() => { api<string[]>("/suggestions").then(setIdeas).catch(() => {}); loadTickets(); const t = setInterval(loadTickets, 5000); return () => clearInterval(t); }, []);
  const busy = items.length > 0 && !items[0].answer && !items[0].error;

  async function ask(question: string, option?: Option) {
    if (busy || question.trim().length < 3) return;
    const key = Date.now();
    setText("");
    setItems((all) => [{ key, question }, ...all]);
    const put = (change: Partial<Item>) => setItems((all) => all.map((i) => (i.key === key ? { ...i, ...change } : i)));
    try { put({ answer: await api<Answer>("/ask", { question, ...(option ? { programme: option.programme, batch: option.batch } : {}) }) }); } catch (e) { put({ error: message(e) }); }
    latest.current?.scrollIntoView({ block: "nearest" });
  }

  return (
    <div className="student">
      <h1>What do you need to know?</h1>
      <form className="ask" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <label htmlFor="q" className="sr">Your question</label>
        <input id="q" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Ask about fees, hostel, scholarships, buses or courses" autoComplete="off" autoFocus />
        <button className="main" disabled={busy || text.trim().length < 3}>Ask</button>
      </form>
      {items.length === 0 && <ul className="ideas" aria-label="Questions to try">{ideas.map((q) => <li key={q}><button onClick={() => ask(q)}>{q}</button></li>)}</ul>}
      <div aria-live="polite" ref={latest}>
        {items.map((i) => (
          <section key={i.key} className="item">
            <h2 className="question">{i.question}</h2>
            {i.error && <p className="error" role="alert">{i.error} <button className="link" onClick={() => ask(i.question)}>Ask again</button></p>}
            {!i.answer && !i.error && <p className="wait">Checking approved {me.campus.short_name} documents</p>}
            {i.answer && <Result a={i.answer} open={setReading} pick={(o) => ask(i.question, o)} sent={loadTickets} />}
          </section>
        ))}
      </div>
      {tickets.length > 0 && (
        <section className="mine"><h2>Sent to offices</h2>
          <ul>{tickets.map((t) => <li key={t.number}><p><strong>{t.question}</strong></p><p>{t.office}, ticket {t.number}, {date(t.created_at, true)}</p><p className={t.status === "resolved" ? "good" : ""}>{STATUS[t.status]}</p>{t.reply && <p className="reply">{t.reply}</p>}</li>)}</ul>
        </section>
      )}
      {reading && <Reader source={reading} close={() => setReading(null)} />}
    </div>
  );
}

function Result({ a, open, pick, sent }: { a: Answer; open: (s: Source) => void; pick: (o: Option) => void; sent: () => void }) {
  const cited = a.outcome === "answer" || a.outcome === "needs_human";
  const speed = a.ms < 1000 ? `${a.ms} ms` : `${(a.ms / 1000).toFixed(1)} s`;
  return (
    <>
      {a.note && <p className="note">{a.note}</p>}
      {a.conflict && <p className="note warn">Two approved documents disagree. Both are shown below, and the office has been told. Confirm with {a.office.name} before you pay or apply.</p>}
      {a.answer && <p className="answer">{a.answer}</p>}
      {a.outcome === "unavailable" && <p className="answer">{a.office.name}: {a.office.contact}</p>}
      {a.options && <div className="options">{a.options.map((o) => <button key={o.label} onClick={() => pick(o)}>{o.label}</button>)}</div>}
      <div className="sheets">
        {a.sources.map((s) => <Sheet key={s.passage_id} source={s} cited={cited} open={open} />)}
        {a.older.map((s) => <Sheet key={s.passage_id} source={s} old cited={false} open={open} />)}
      </div>
      {a.personal_removed && <p className="hint">We removed personal details from your question before searching.</p>}
      {a.outcome !== "clarify" && a.outcome !== "unavailable" && <TicketForm a={a} sent={sent} />}
      <p className="hint">{a.source === "cache" || a.source === "shared" ? "Saved answer, still valid" : a.source === "ai" ? "New answer" : "Document search"}, {speed}</p>
    </>
  );
}

function TicketForm({ a, sent }: { a: Answer; sent: () => void }) {
  const urgent = a.outcome !== "answer";
  const [shown, setShown] = useState(urgent);
  const [note, setNote] = useState("");
  const [state, setState] = useState<{ number?: string; error?: string; busy?: boolean }>({});
  if (state.number) return <p className="note ok" role="status">Sent to {a.office.name}. Your ticket is {state.number}.</p>;
  if (!shown) return <button className="link" onClick={() => setShown(true)}>This does not answer my question</button>;
  async function send() {
    setState({ busy: true });
    try { const t = await api<{ number: string }>("/tickets", { ask_id: a.id, note }); setState({ number: t.number }); sent(); } catch (e) { setState({ error: message(e) }); }
  }
  return (
    <div className="ticket">
      <label htmlFor={"n" + a.id}>Add details for {a.office.name} (optional)</label>
      <textarea id={"n" + a.id} rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
      {state.error && <p className="error" role="alert">{state.error}</p>}
      <button className={urgent ? "main" : ""} disabled={state.busy} onClick={send}>Send to {a.office.name}</button>
    </div>
  );
}
