// Load test with the stand-in AI. RATE = questions per second, REPEAT = share of questions that were asked before.
import http from "k6/http";
import { Counter, Rate, Trend } from "k6/metrics";

const RATE = Number(__ENV.RATE || 50), REPEAT = Number(__ENV.REPEAT || 0.7), API = __ENV.API || "http://web";
const saved = new Rate("saved_answers"), wrong = new Counter("server_errors"), degraded = new Rate("links_instead_of_answer");
const hit = new Trend("ms_saved", true), fresh = new Trend("ms_new", true);
export const options = {
  scenarios: { students: { executor: "constant-arrival-rate", rate: RATE, timeUnit: "1s", duration: __ENV.TIME || "40s", preAllocatedVUs: RATE * 3, maxVUs: RATE * 10 } },
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};
const COMMON = ["How many days of leave do I need for a mess rebate?", "What fine do I pay if I register late?", "When do classes start?", "What is the Miyapur bus fare?", "What is the MCM income limit?",
  "What is my total semester fee?", "How much is a transcript?", "Are induction plates allowed in the hostel?", "Which portal is used for course feedback?", "When does UG vacation start?"];
const PARTS = ["mess rebate", "late fee", "course drop", "bus timing", "scholarship income", "transcript charge", "hostel guest", "grade card", "attendance rule", "semester fee"];

export function setup() {
  const r = http.post(`${API}/api/session`, JSON.stringify({ person: "iith-student" }), { headers: { "Content-Type": "application/json" } });
  const cookie = r.cookies.pramaan[0].value;
  for (const q of COMMON) http.post(`${API}/api/ask`, JSON.stringify({ question: q }), { headers: { "Content-Type": "application/json", Cookie: `pramaan=${cookie}` } });
  return cookie;
}
export default function (cookie) {
  const again = Math.random() < REPEAT;
  const question = again ? COMMON[Math.floor(Math.random() * COMMON.length)] : `${PARTS[Math.floor(Math.random() * PARTS.length)]} question ${Math.random().toString(36).slice(2, 10)}`;
  const r = http.post(`${API}/api/ask`, JSON.stringify({ question }), { headers: { "Content-Type": "application/json", Cookie: `pramaan=${cookie}` }, timeout: "20s" });
  if (r.status !== 200) { wrong.add(1); return; }
  const a = r.json();
  const s = a.source === "cache" || a.source === "shared";
  saved.add(s); degraded.add(a.outcome === "links" || a.outcome === "unavailable");
  (s ? hit : fresh).add(r.timings.duration);
}
