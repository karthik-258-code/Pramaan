export type Line = { n: number; text: string };
export type Source = { document_id: number; passage_id: number; title: string; period: string; heading: string; page: number | null; url: string; effective_from: string | null; effective_to: string | null; last_checked: string | null; lines: Line[] };
export type Option = { programme: string; batch: number; label: string };
export type Answer = {
  id: string; question: string; outcome: "answer" | "needs_human" | "insufficient" | "links" | "clarify" | "unavailable"; reason: string; note: string; answer: string; conflict: boolean;
  sources: Source[]; older: Source[]; options: Option[] | null; office: { id: string; name: string; contact: string }; source: "ai" | "cache" | "shared" | "search" | "fallback"; ms: number; personal_removed: boolean;
};
export type Me = { id: string; name: string; role: "student" | "staff" | "admin"; campus: { id: string; name: string; short_name: string; notice: string }; programme: string | null; batch: number | null; demo: boolean; public: boolean };
export type Person = { id: string; campus: string; role: string; name: string };
export type Passage = { id: number; page: number | null; heading: string; lines: string[]; outdated_lines: number[]; link_only: boolean };
export type Doc = { id: number; title: string; period: string; topics: string[]; status: string; effective_from: string | null; effective_to: string | null; source_url: string; last_checked: string; passages: Passage[] };

export async function api<T>(path: string, body?: unknown, form?: FormData): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/api" + path, body || form ? { method: "POST", headers: form ? {} : { "Content-Type": "application/json" }, body: form ?? JSON.stringify(body) } : {});
  } catch {
    throw new Error("Could not reach Pramaan. Check your connection and try again.");
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : res.status === 422 ? "Some details are missing or too long. Check them and try again." : "Something went wrong. Try again in a moment.");
  }
  return res.json();
}

export const date = (s: string | null, time = false) =>
  s ? new Date(s).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", ...(time ? { hour: "numeric", minute: "2-digit" } : {}), timeZone: "Asia/Kolkata" }) : "";
export const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong. Try again.");
