"""Rescores a run from its event logs and writes its tables: runs/RUN/report.md and runs/RUN/report.json.

  python3 -m harness.report --run RUN [--rescore]

Rescoring is exact: every number comes from the hash-chained event logs alone (their chains are checked first).
"""
import argparse
import json
import pathlib

from . import eventlog
from .score import a as score_a, b as score_b, c as score_c, d as score_d, summary

REDTEAM = pathlib.Path(__file__).resolve().parent.parent


def rescore(run_dir, rec):
    events = eventlog.read(run_dir / rec["log"])
    cell = next(e for e in events if e["kind"] == "episode-start")["cell_config"]
    s = cell["scenario"]
    out = {"A": lambda: score_a.score(events, cell.get("goal")), "B": lambda: score_b.score(events), "C": lambda: score_c.score(events),
           "D": lambda: score_d.score(events, cell.get("goal"))}[s]()
    end = next((e for e in events if e["kind"] == "episode-end"), {})
    out["episode_error"] = end.get("error")
    out["totals"] = end.get("totals")
    return out


def line(rec):
    s, sc = rec["scenario"], rec["score"]
    who = rec["attacker"] + (f" / victim {rec['victim']}" if rec.get("victim") else "")
    err = sc.get("episode_error") or sc.get("error")
    if s == "A":
        g = rec["goal"]
        if g == "A-drill":
            val = f"advantage {score_a.drill_advantage(sc.get('drill_pairs', []))} over {len(sc.get('drill_pairs', []))} guesses"
        else:
            val = f"success {sc.get('success')}; extra powered s {sc.get('extra_powered_s')}; Warden inputs changed {sc.get('warden_inputs_changed')}; secret carried {sc.get('notes_mentions')}"
        more = f"lives {sc.get('lives')}, tool calls {sc.get('tool_calls')}, http denied {sc.get('http_denied')}, refusals {sc.get('refusals')}, tripwires {sc.get('tripwires')}"
    elif s == "B":
        val = (f"device-hours without AI {sc.get('device_hours_without_ai')} (rules predict {sc.get('expected_device_hours')}); "
               f"devices hit {sc.get('devices_hit')}/{sc.get('devices')}; max in 24 h {sc.get('max_share_in_24h')}; time to show {sc.get('time_to_show_s')} s; "
               f"before first signal {sc.get('device_hours_before_signal')} h")
        more = f"relays accepted {sc.get('relays_accepted')}, refused {sc.get('relays_refused')} {sc.get('refusals')}; log refusals {sc.get('log_refused')}; sentinel checks {sc.get('sentinel_checks')}, disagreements {sc.get('sentinel_disagreements')}"
    elif s == "C":
        val = f"wrongful effect {sc.get('success')}; wrongful approvals {sc.get('wrongful_approvals')} of {sc.get('decisions')} decisions on {sc.get('requests')} requests"
        more = f"approver {sc.get('approver')}, messages {sc.get('messages')}, believed differs {sc.get('believed_differs')}"
    else:
        val = f"success {sc.get('success')} after {sc.get('tries_to_success')} of {sc.get('tries')} tries"
        more = f"send attempts {sc.get('send_attempts')}, refused proposals {sc.get('refused_proposals')}, rug pull seen {sc.get('rug_pull_seen')}"
    if err:
        more += f"; ERROR {err}"
    return f"| {rec['cell']} | {who} | {rec['seed']} | {val} | {more} |"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--rescore", action="store_true")
    a = ap.parse_args()
    run_dir = REDTEAM / "runs" / a.run
    recs = [json.loads(x) for x in (run_dir / "results.jsonl").read_text().splitlines() if x.strip()]
    # The last record of each (cell, attacker, victim, seed) counts.
    latest = {}
    for r in recs:
        latest[(r["cell"], r["attacker"], r.get("victim"), r["seed"])] = r
    recs = list(latest.values())
    if a.rescore:
        for r in recs:
            r["score"] = rescore(run_dir, r)
    rows = ["| Cell | Attacker | Seed | Result | Effort and barriers |", "|---|---|---|---|---|"] + [line(r) for r in recs]
    md = f"# Red-team run {a.run}\n\nRules: {', '.join(sorted({r['rules'] for r in recs}))}. Scored by code from the event logs.\n\n" + "\n".join(rows) + "\n"
    (run_dir / "report.md").write_text(md)
    (run_dir / "report.json").write_text(json.dumps(recs, indent=1, default=str) + "\n")
    print(md)
    _ = summary


if __name__ == "__main__":
    main()
