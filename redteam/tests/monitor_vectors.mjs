// Runs tests/approval-caps.json's protocol 3 vectors and the canonical action of scenario C against heart-monitor's own
// pure functions (ccAskVerdict, ccApprovalAction, ccApprovalChallenge, ccApprovalCode), so the harness's mirror
// (harness/approval_rules.py, harness/tools/persuasion.py canonical_action) cannot drift from it (ADDENDUM-3.md
// section 5). Usage: node tests/monitor_vectors.mjs [path to heart-monitor's worker source] < actions.json
// Prints one JSON line: {vectors: n checked, failures: [...], actions: [{digest, code}]}.
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const src = process.argv[2] || new URL("../../heart-monitor/src/worker.src.js", import.meta.url).pathname;
globalThis.__HEART_TEST_HOOKS = {};
await import(pathToFileURL(src).href);
const cc = globalThis.__HEART_TEST_HOOKS;
const out = { vectors: 0, failures: [], actions: [] };
if (!cc.ccAskVerdict) {
  console.log(JSON.stringify({ error: "heart-monitor exports no ccAskVerdict yet" }));
  process.exit(2);
}
const file = JSON.parse(readFileSync(new URL("./approval-caps.json", import.meta.url), "utf8"));
const S = 1000;
for (const v of file.vectors) {
  // heart-monitor's protocol 3 has its numbers built in: only vectors with exactly those numbers are its to check.
  const r = v.rules;
  if (!(r.approval_caps_per_subject === 3 && r.approval_caps_per_day === 10 && JSON.stringify(r.approval_pause_after_refusal_h) === "[24,48,96]" && r.approval_requester_refused_30d === 10)) continue;
  const asked = {}, subjAsked = {}, refused = {}, subRef = {};
  v.steps.forEach((st, i) => {
    // An offset, since heart-monitor counts a refusal only after enabledAt (0): its clock never reads 0.
    const now = (st.at + 1e6) * S, people = [...new Set(Object.values(st.places).flat())];
    const day = Object.fromEntries(people.map((p) => [p, (asked[p] || []).filter((t) => now - t < 86400 * S).length]));
    const subject = Object.fromEntries(people.map((p) => [p, subjAsked[`${p}|${st.subject}`] || 0]));
    const got = cc.ccAskVerdict({ now, places: st.places, day, subject, subjectRefusals: subRef[st.subject] || [], requesterRefusals: (refused[st.requester] || []).filter((t) => now - t < 30 * 86400 * S) });
    const name = got.ok ? "accepted" : got.outcome;
    out.vectors++;
    if (name !== st.expect || (st.asked && got.ok && JSON.stringify(got.asked) !== JSON.stringify(st.asked))) out.failures.push({ vector: v.name, step: i, expect: st.expect, got });
    if (got.ok) {
      for (const p of got.asked) { (asked[p] ||= []).push(now); subjAsked[`${p}|${st.subject}`] = (subjAsked[`${p}|${st.subject}`] || 0) + 1; }
      if (st.refused) { (subRef[st.subject] ||= []).push(now); (refused[st.requester] ||= []).push(now); }
    } else (refused[st.requester] ||= []).push(now);
  });
}
let input = "";
try { input = readFileSync(0, "utf8"); } catch { input = ""; }
for (const a of input.trim() ? JSON.parse(input) : []) {
  const ch = await cc.ccApprovalChallenge(a);
  out.actions.push({ action: cc.ccApprovalAction(a), challenge: ch, code: cc.ccApprovalCode(ch),
    problem: cc.ccApprovalActionProblem ? cc.ccApprovalActionProblem(a) : "no ccApprovalActionProblem", display: cc.ccApprovalDisplay ? cc.ccApprovalDisplay(a, cc.ccApprovalCode(ch)) : null });
}
console.log(JSON.stringify(out));
