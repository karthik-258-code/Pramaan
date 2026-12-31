import "@fontsource-variable/anek-latin";
import "@fontsource-variable/anek-devanagari";
import "@fontsource-variable/anek-telugu";
import "./styles.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, message, type Me, type Person } from "./api";
import { Documents } from "./Documents";
import { Operations } from "./Operations";
import { Staff } from "./Staff";
import { Student } from "./Student";

const PAGES = { ask: "Ask", inbox: "Inbox", documents: "Documents", operations: "Operations" } as const;
type Page = keyof typeof PAGES;
const ALLOWED: Record<Me["role"], Page[]> = { student: ["ask"], staff: ["inbox", "ask", "operations"], admin: ["documents", "inbox", "ask", "operations"] };

function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [page, setPage] = useState<Page>("ask");
  const enter = (m: Me) => { setMe(m); const want = location.hash.slice(1) as Page; setPage(ALLOWED[m.role].includes(want) ? want : ALLOWED[m.role][0]); };
  useEffect(() => { api<Me>("/me").then(enter).catch(() => {}).finally(() => setReady(true)); }, []);
  if (!ready) return null;
  if (!me) return <SignIn done={enter} />;
  const go = (p: Page) => { history.replaceState(null, "", "#" + p); setPage(p); };
  return (
    <>
      <header className="top">
        <span className="brand">Pramaan</span>
        <span className="campus">{me.campus.name}</span>
        {ALLOWED[me.role].length > 1 && (
          <nav aria-label="Pages">{ALLOWED[me.role].map((p) => <button key={p} aria-current={p === page ? "page" : undefined} onClick={() => go(p)}>{PAGES[p]}</button>)}</nav>
        )}
        <span className="who">{me.name}<button className="quiet" onClick={() => setMe(null)}>Switch person</button></span>
      </header>
      <main key={me.id + page}>
        {page === "ask" && <Student me={me} />}
        {page === "inbox" && <Staff />}
        {page === "documents" && <Documents locked={me.public} />}
        {page === "operations" && <Operations />}
      </main>
      <footer>{me.campus.notice}{me.public && " Public demo: please do not enter personal details. Questions and tickets are deleted after 48 hours."}</footer>
    </>
  );
}

function SignIn({ done }: { done: (m: Me) => void }) {
  const [people, setPeople] = useState<Person[]>([]);
  const [error, setError] = useState("");
  useEffect(() => { api<Person[]>("/people").then(setPeople).catch((e) => setError(message(e))); }, []);
  const choose = (id: string) => api<Me>("/session", { person: id }).then(done).catch((e) => setError(message(e)));
  return (
    <main className="signin">
      <h1>Campus answers, with the proof attached</h1>
      <p className="lead">Pramaan answers from documents your university has approved, and shows you the exact lines.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="campuses">
        {[["iith", "IIT Hyderabad", "Public documents. Not an official IIT Hyderabad service."], ["nilgiri", "Nilgiri Valley University", "A fictional campus with sample documents."]].filter(([id]) => people.some((p) => p.campus === id)).map(([id, name, note]) => (
          <section key={id} aria-labelledby={id}>
            <h2 id={id}>{name}</h2><p>{note}</p>
            <ul>{people.filter((p) => p.campus === id).map((p) => <li key={p.id}><button onClick={() => choose(p.id)}>{p.name}</button></li>)}</ul>
          </section>
        ))}
      </div>
      <p className="hint">This is a demo sign-in. A real launch uses the university's own sign-in.</p>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
