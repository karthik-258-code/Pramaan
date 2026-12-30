import { useEffect, useState } from "react";
import { api, date, message } from "./api";

type Ops = {
  redis: boolean; database: boolean; worker: boolean; demo: boolean; ai_mode: string; switches: Record<string, boolean>;
  hour?: { questions: number; cached: number; p50: number | null; p95: number | null }; outcomes?: { outcome: string; reason: string; n: number }[]; tickets?: { status: string; n: number }[];
  jobs?: { kind: string; status: string; attempts: number; last_error: string }[]; ai?: { model: string; calls: number; failed: number; p50: number; cost: number }[]; log?: { actor: string; action: string; detail: Record<string, unknown>; at: string }[];
};
const PARTS: Record<string, [string, string]> = {
  ai_primary: ["Main AI model", "The backup model takes over."], ai_all: ["All AI models", "Students get saved answers or links to the right documents."],
  meaning_search: ["Search by meaning", "Search continues by keyword."], ticket_routing: ["Ticket routing", "Tickets are saved and retried."],
};
const OUTCOME: Record<string, string> = { answer: "Cited answer", needs_human: "Rule shown, staff decide", insufficient: "No approved answer", links: "Document links", clarify: "Asked for programme", unavailable: "Office contact" };

export function Operations() {
  const [o, setO] = useState<Ops | null>(null);
  const [error, setError] = useState("");
  const load = () => api<Ops>("/ops").then((x) => { setO(x); setError(""); }).catch((e) => setError(message(e)));
  useEffect(() => { load(); const t = setInterval(load, 2000); return () => clearInterval(t); }, []);
  if (!o) return error ? <p className="error" role="alert">{error}</p> : null;
  const total = o.outcomes?.reduce((n, x) => n + x.n, 0) || 1;
  const h = o.hour;
  return (
    <div className="wide ops">
      <h1>Operations</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="health">{([["Database", o.database], ["Cache", o.redis], ["Background worker", o.worker], ["AI", !o.switches.ai_all]] as const).map(([n, ok]) => <li key={n} className={ok ? "" : "down"}>{n}: {ok ? "working" : "down"}</li>)}</ul>
      {o.ai_mode === "standin" && <p className="note warn">A stand-in AI is running for load tests. Answers here are not real.</p>}
      {o.demo && <section><h2>Break something</h2><p>For the demo only. Each switch turns itself back on after 30 minutes.</p>
        <ul className="switches">{Object.entries(PARTS).map(([k, [name, effect]]) => <li key={k} className={o.switches[k] ? "down" : ""}><div><strong>{name}</strong><p>{o.switches[k] ? effect : "Working"}</p></div><button onClick={() => api("/ops/switch", { name: k, broken: !o.switches[k] }).then(load).catch((e) => setError(message(e)))}>{o.switches[k] ? "Restore" : "Break"}</button></li>)}</ul></section>}
      {h && <section><h2>Last hour</h2>
        <p className="sum">{h.questions} questions. {h.questions ? Math.round((h.cached / h.questions) * 100) : 0}% used a saved answer. Half were answered within {h.p50 ?? 0} ms, and 95% within {h.p95 ?? 0} ms.</p>
        <table><thead><tr><th>Result</th><th>Questions</th><th>Share</th></tr></thead><tbody>{o.outcomes?.map((x) => <tr key={x.outcome + x.reason}><td>{OUTCOME[x.outcome]}{x.reason === "ai_unavailable" ? " (AI paused)" : x.reason === "check_failed" ? " (check failed)" : x.reason === "unchecked_table" ? " (unchecked table)" : x.reason === "older_only" ? " (outdated document found)" : ""}</td><td>{x.n}</td><td><span className="bar" style={{ width: `${(x.n / total) * 100}%` }} /></td></tr>)}</tbody></table>
        {!!o.ai?.length && <table><thead><tr><th>AI model</th><th>Calls</th><th>Failed</th><th>Usual time</th><th>Cost</th></tr></thead><tbody>{o.ai.map((x) => <tr key={x.model}><td>{x.model.split("/")[1]}</td><td>{x.calls}</td><td>{x.failed}</td><td>{x.p50} ms</td><td>${x.cost.toFixed(4)}</td></tr>)}</tbody></table>}</section>}
      {!!o.jobs?.length && <section><h2>Waiting jobs</h2><ul className="plain">{o.jobs.map((j, i) => <li key={i}>{j.kind === "deliver_ticket" ? "Deliver a ticket" : "Refresh saved answers"}: {j.status === "dead" ? "stopped, needs attention" : `attempt ${j.attempts}`}{j.last_error && `. ${j.last_error}`}</li>)}</ul></section>}
      <section className="log"><h2>Audit log</h2><ul>{o.log?.map((l, i) => <li key={i}><span>{l.action} {String(l.detail.outcome ?? l.detail.ticket ?? l.detail.title ?? l.detail.part ?? "")}</span><time>{date(l.at, true)}</time></li>)}</ul></section>
    </div>
  );
}
