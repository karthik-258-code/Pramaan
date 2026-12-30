import { useEffect, useRef, useState } from "react";
import { api, date, message, type Doc, type Source } from "./api";

export function Stamp({ bad, children }: { bad?: boolean; children: string }) {
  return <span className={bad ? "stamp bad" : "stamp"}>{children}</span>;
}

/** One source, shown as a sheet with the exact lines highlighted. */
export function Sheet({ source: s, old, cited, open }: { source: Source; old?: boolean; cited: boolean; open: (s: Source) => void }) {
  const from = old ? (s.effective_to ? `Valid until ${date(s.effective_to)}` : "Replaced by a newer version") : s.effective_from ? `In force since ${date(s.effective_from)}` : `Checked ${date(s.last_checked)}`;
  return (
    <article className="sheet">
      <header>
        <div><h3>{s.title}</h3><p>{[s.period, s.page && `page ${s.page}`, from].filter(Boolean).join(", ")}</p></div>
        <Stamp bad={old}>{old ? "No longer valid" : "Valid today"}</Stamp>
      </header>
      <blockquote>{s.lines.map((l) => <p key={l.n}>{cited ? <mark>{l.text}</mark> : l.text}</p>)}</blockquote>
      <div className="row">
        <button className="link" onClick={() => open(s)}>Read in the document</button>
        {s.url && <a href={s.url} target="_blank" rel="noreferrer">Open the official source</a>}
      </div>
    </article>
  );
}

export function Reader({ source, close }: { source: Source; close: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { box.current?.showModal(); api<Doc>(`/documents/${source.document_id}`).then(setDoc).catch((e) => setError(message(e))); }, [source]);
  useEffect(() => { if (doc) document.getElementById(`p${source.passage_id}`)?.scrollIntoView({ block: "center" }); }, [doc, source]);
  const cited = new Set(source.lines.map((l) => l.n));
  return (
    <dialog ref={box} className="reader" onClose={close} aria-label={source.title}>
      <header><div><h2>{source.title}</h2><p>{source.period}</p></div><button onClick={() => box.current?.close()}>Close</button></header>
      {error && <p className="error">{error}</p>}
      <div className="pages">
        {doc?.passages.map((p) => (
          <section key={p.id} id={`p${p.id}`}>
            {p.lines.map((text, i) => {
              const old = p.outdated_lines.includes(i + 1);
              return <p key={i} className={old ? "struck" : ""}>{p.id === source.passage_id && cited.has(i + 1) ? <mark>{text}</mark> : text}{old && <em> Marked as outdated</em>}</p>;
            })}
          </section>
        ))}
      </div>
    </dialog>
  );
}
