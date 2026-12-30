import { useEffect, useState } from "react";
import { api, date, message } from "./api";

type T = { id: number; number: string; kind: string; question: string; note: string; reason: string; evidence: { title: string; lines: string[] }[]; department_id: string; routed_by: string; status: string; reply: string; created_at: string; office: string };
const STATUS: Record<string, string> = { saved: "Waiting for delivery", delivered: "New", in_progress: "In progress", resolved: "Resolved", needs_attention: "Delivery failed" };
const REASON: Record<string, string> = { insufficient: "No approved document answers this", older_only: "Only an outdated document mentions this", needs_human: "Needs a staff decision", conflict: "Approved documents disagree", ai_unavailable: "Asked while written answers were paused", check_failed: "Written answer could not be confirmed", unchecked_table: "Fee table not checked yet", student_request: "Student said the answer did not help" };

export function Staff() {
  const [data, setData] = useState<{ tickets: T[]; offices: { id: string; name: string }[] }>({ tickets: [], offices: [] });
  const [office, setOffice] = useState("");
  const [id, setId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const load = () => api<typeof data>("/staff/tickets").then((d) => { setData(d); setError(""); }).catch((e) => setError(message(e)));
  useEffect(() => { load(); const t = setInterval(load, 4000); return () => clearInterval(t); }, []);
  const list = data.tickets.filter((t) => !office || t.department_id === office);
  const chosen = list.find((t) => t.id === id) ?? list[0];
  return (
    <div className="wide">
      <div className="head"><h1>Inbox</h1><label>Office <select value={office} onChange={(e) => setOffice(e.target.value)}><option value="">All offices</option>{data.offices.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label></div>
      {error && <p className="error" role="alert">{error}</p>}
      {list.length === 0 ? <p className="note">No tickets here. Questions that documents cannot answer will arrive on this page.</p> : (
        <div className="split">
          <ul className="list">{list.map((t) => <li key={t.id}><button aria-current={t.id === chosen?.id} onClick={() => setId(t.id)}><strong>{t.question}</strong><span>{t.office}, {date(t.created_at, true)}</span><span className={"state " + t.status}>{STATUS[t.status]}</span></button></li>)}</ul>
          {chosen && <Detail key={chosen.id} t={chosen} offices={data.offices} changed={load} />}
        </div>
      )}
    </div>
  );
}

function Detail({ t, offices, changed }: { t: T; offices: { id: string; name: string }[]; changed: () => void }) {
  const [reply, setReply] = useState(t.reply);
  const [error, setError] = useState("");
  const save = (body: object) => api(`/staff/tickets/${t.id}`, body).then(() => { setError(""); changed(); }).catch((e) => setError(message(e)));
  return (
    <article className="detail">
      <h2>{t.question}</h2>
      <p>Ticket {t.number}. {REASON[t.reason] ?? t.reason}. Routed by {t.routed_by}.</p>
      {t.note && <><h3>Details added</h3><p>{t.note}</p></>}
      <h3>Documents already checked</h3>
      {t.evidence.length === 0 ? <p>No matching approved document.</p> : t.evidence.map((e, i) => <blockquote key={i}><strong>{e.title}</strong>{e.lines.map((l, j) => <p key={j}>{l}</p>)}</blockquote>)}
      <label>Office <select value={t.department_id} onChange={(e) => save({ office: e.target.value })}>{offices.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
      <label htmlFor="reply">{t.kind === "question" ? "Reply to the student" : "What was fixed"}</label>
      <textarea id="reply" rows={4} maxLength={2000} value={reply} onChange={(e) => setReply(e.target.value)} />
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="main" disabled={!reply.trim()} onClick={() => save({ status: "resolved", reply })}>{t.status === "resolved" ? "Update reply" : "Resolve"}</button>{t.status !== "resolved" && t.status !== "in_progress" && <button onClick={() => save({ status: "in_progress" })}>Start work</button>}</div>
    </article>
  );
}
