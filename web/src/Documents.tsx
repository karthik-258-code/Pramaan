import { useEffect, useState, type FormEvent } from "react";
import { api, date, message, type Doc } from "./api";
import { Stamp } from "./Sheet";

type Row = { id: number; title: string; period: string; topics: string[]; status: string; expired: boolean; effective_from: string | null; effective_to: string | null; supersedes_id: number | null; office: string; passages: number; approved_at: string | null };
type Data = { documents: Row[]; offices: { id: string; name: string }[]; topics: string[]; log: { actor: string; action: string; detail: Record<string, unknown>; at: string }[] };
const state = (d: Row) => (d.status === "draft" ? "Draft, students cannot see it" : d.status === "superseded" ? "Replaced" : d.status === "archived" ? "Archived" : d.expired ? "Expired" : "Valid today");
const ACTIONS: Record<string, string> = { "document.published": "Published", "document.uploaded": "Uploaded", "document.archived": "Archived", "line.marked_outdated": "Marked a line as outdated", "line.restored": "Restored a line", "ticket.created": "Ticket created", "ticket.delivered": "Ticket delivered", "ticket.updated": "Ticket updated", "ticket.needs_attention": "Ticket needs attention", "demo.switch": "Demo switch used" };

export function Documents({ locked }: { locked: boolean }) {
  const [data, setData] = useState<Data | null>(null);
  const [id, setId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const load = () => api<Data>("/admin/documents").then(setData).catch((e) => setError(message(e)));
  useEffect(() => { load(); }, []);
  if (!data) return error ? <p className="error" role="alert">{error}</p> : null;
  const chosen = data.documents.find((d) => d.id === id) ?? data.documents[0];
  return (
    <div className="wide">
      <div className="head"><h1>Documents</h1>{!locked && <button onClick={() => setAdding(!adding)}>{adding ? "Close upload" : "Upload a document"}</button>}</div>
      {locked && <p className="note">On this public demo you can publish the draft fee notice. It returns to draft after 10 minutes. Uploading and editing work when you run Pramaan yourself.</p>}
      {adding && <Upload data={data} done={(n) => { setAdding(false); setId(n); load(); }} />}
      <div className="split">
        <ul className="list">{data.documents.map((d) => <li key={d.id}><button aria-current={d.id === chosen?.id} onClick={() => setId(d.id)}><strong>{d.title}</strong><span>{d.office}, {d.topics.join(", ")}</span><span className={"state " + (d.status === "approved" && !d.expired ? "resolved" : d.status)}>{state(d)}</span></button></li>)}</ul>
        {chosen && <Preview key={chosen.id + chosen.status} row={chosen} replaces={data.documents.find((d) => d.id === chosen.supersedes_id)} changed={load} locked={locked} />}
      </div>
      <section className="log"><h2>Recent changes</h2><ul>{data.log.map((l, i) => <li key={i}><span>{ACTIONS[l.action] ?? l.action}: {String(l.detail.title ?? l.detail.ticket ?? l.detail.text ?? l.detail.part ?? "")}</span><time>{date(l.at, true)}</time></li>)}</ul></section>
    </div>
  );
}

function Preview({ row, replaces, changed, locked }: { row: Row; replaces?: Row; changed: () => void; locked: boolean }) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState("");
  const [all, setAll] = useState(false);
  const load = () => api<Doc>(`/documents/${row.id}`).then(setDoc).catch((e) => setError(message(e)));
  useEffect(() => { load(); }, []);
  const run = (path: string, body: object = {}) => api(path, body).then(() => { setError(""); load(); changed(); }).catch((e) => setError(message(e)));
  const valid = row.status === "approved" && !row.expired;
  const passages = doc?.passages ?? [];
  return (
    <article className="detail">
      <header className="dochead"><div><h2>{row.title}</h2><p>{[row.period, row.effective_from && `from ${date(row.effective_from)}`, row.effective_to && `until ${date(row.effective_to)}`].filter(Boolean).join(", ")}</p></div>{row.status !== "draft" && <Stamp bad={!valid}>{valid ? "Valid today" : "No longer valid"}</Stamp>}</header>
      {row.status === "draft" && <div className="note"><p>Check that the text below matches the original. {replaces && `Publishing replaces "${replaces.title}".`} Saved answers on {row.topics.join(", ")} will refresh.</p><button className="main" onClick={() => run(`/admin/documents/${row.id}/publish`)}>Publish</button></div>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="pages">
        {(all ? passages : passages.slice(0, 12)).map((p) => (
          <section key={p.id}>
            {p.link_only && <p className="hint">Table not checked. Students get a link to this page, not the amounts.</p>}
            {p.lines.map((text, i) => { const old = p.outdated_lines.includes(i + 1); return <p key={i} className={old ? "line struck" : "line"}><span>{text}</span>{!locked && <button className="link" onClick={() => run(`/admin/passages/${p.id}/mark`, { line: i + 1, outdated: !old })}>{old ? "Restore" : "Mark outdated"}</button>}</p>; })}
          </section>
        ))}
      </div>
      <div className="row">{passages.length > 12 && !all && <button onClick={() => setAll(true)}>Show all {passages.length} sections</button>}{!locked && row.status === "approved" && <button className="danger" onClick={() => confirm(`Archive "${row.title}"? Students will stop seeing it.`) && run(`/admin/documents/${row.id}/archive`)}>Archive</button>}</div>
    </article>
  );
}

function Upload({ data, done }: { data: Data; done: (id: number) => void }) {
  const [topics, setTopics] = useState<string[]>([]);
  const [state, setState] = useState<{ busy?: boolean; error?: string }>({});
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    form.set("topics", topics.join(","));
    if (!form.get("supersedes")) form.delete("supersedes");
    setState({ busy: true });
    try { done((await api<{ id: number }>("/admin/documents", undefined, form)).id); } catch (x) { setState({ error: message(x) }); }
  }
  return (
    <form className="upload" onSubmit={send}>
      <label>File (PDF, HTML or text)<input type="file" name="file" accept=".pdf,.html,.txt" required /></label>
      <label>Title<input name="title" required minLength={3} maxLength={200} /></label>
      <label>Period<input name="period" placeholder="2026-27" maxLength={60} /></label>
      <label>Owner<select name="office">{data.offices.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>
      <label>Valid from<input type="date" name="effective_from" /></label>
      <label>Valid until<input type="date" name="effective_to" /></label>
      <label>Replaces<select name="supersedes"><option value="">Nothing</option>{data.documents.filter((d) => d.status === "approved").map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}</select></label>
      <label>Official link<input name="source_url" type="url" /></label>
      <fieldset><legend>Topics</legend>{data.topics.map((t) => <label key={t}><input type="checkbox" checked={topics.includes(t)} onChange={() => setTopics(topics.includes(t) ? topics.filter((x) => x !== t) : [...topics, t])} />{t}</label>)}</fieldset>
      {state.error && <p className="error" role="alert">{state.error}</p>}
      <button className="main" disabled={state.busy || !topics.length}>{state.busy ? "Reading the file" : "Upload as draft"}</button>
    </form>
  );
}
