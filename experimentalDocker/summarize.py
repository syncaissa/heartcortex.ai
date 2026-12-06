#!/usr/bin/env python3
"""Combines the final runs (results/final-<machine>-<mode>-run<N>/results.json) into results/SUMMARY.md and SUMMARY.json.
SPDX-License-Identifier: Apache-2.0
Each figure is the median of the runs, with the lowest and highest in brackets.
"""
import json, pathlib, statistics, sys

HERE = pathlib.Path(__file__).resolve().parent
RES = HERE / "results"
MEASURES = [
    ("notice_sec_restart-loop", "Restart loop noticed (s)"),
    ("notice_sec_oom-killed", "Out-of-memory kill noticed (s)"),
    ("notice_sec_container-unhealthy", "Failing health check noticed (s)"),
    ("notice_sec_engine-down", "Docker stopped: noticed (s)"),
    ("pulse_ms_p50", "Pulse, median (ms)"),
    ("pulse_ms_p95", "Pulse, 95th percentile (ms)"),
    ("heart_rss_kb_idle", "dockerd with the HEART built in, memory (MB)"),
    ("heart_off_rss_kb_idle", "the same dockerd with HEART=off (MB)"),
    ("stock_rss_kb_idle", "Docker's stock dockerd (MB)"),
    ("sidecar_rss_kb_idle", "the sidecar alone (MB)"),
    ("heart_ready_sec", "Daemon answers after start (s)"),
    ("sidecar_ready_sec", "Sidecar answers after start (s)"),
    ("heart_binary_bytes", "Binary size (MB)"),
]


def fmt(vals, key):
    if not vals:
        return "-"
    if key.endswith("_kb_idle"):
        vals = [v / 1024 for v in vals]
    if key.endswith("_bytes"):
        vals = [v / 1e6 for v in vals]
    med = statistics.median(vals)
    return f"{med:.2f} ({min(vals):.2f} to {max(vals):.2f})" if len(vals) > 1 and min(vals) != max(vals) else f"{med:.2f}"


def main():
    groups = {}
    for f in sorted(RES.glob("final-*-run*/results.json")):
        _, machine, mode, _run = f.parent.name.split("-")
        groups.setdefault((machine, mode), []).append(json.loads(f.read_text()))
    if not groups:
        sys.exit("no final runs")
    out = {"groups": {}}
    cols = sorted(groups)
    lines = ["# Docker with a HEART: summary of the final runs", "",
             "Each figure is the median of the runs, with the lowest and highest in brackets. vm: a cloud virtual machine (Ubuntu 22.04.5 LTS, Linux 6.8, 2 vCPU). "
             "server: a 16-core machine with 125 GB running other applications (Ubuntu 24.04, Linux 6.8, load average about 52). Both cgroup v2, overlay2.", "",
             "| | " + " | ".join(f"{m}, {d}" for m, d in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    lines.append("| Runs, checks passed | " + " | ".join(
        f"{len(groups[c])} runs: " + ", ".join(f"{r['passed']}/{r['total']}" for r in groups[c]) for c in cols) + " |")
    for key, label in MEASURES:
        row = []
        for c in cols:
            vals = [r["measures"][key] for r in groups[c] if isinstance(r["measures"].get(key), (int, float))]
            row.append(fmt(vals, key))
        if any(x != "-" for x in row):
            lines.append(f"| {label} | " + " | ".join(row) + " |")
    rating = {c: sorted({f"{r['measures']['heart_rating']['rating']} {r['measures']['heart_rating']['label']}" for r in groups[c] if r["measures"].get("heart_rating")}) for c in cols}
    lines.append("| HEART-Rating | " + " | ".join(", ".join(rating[c]) for c in cols) + " |")
    for c in cols:
        out["groups"][f"{c[0]}-{c[1]}"] = {"runs": len(groups[c]), "passed": [r["passed"] for r in groups[c]], "total": [r["total"] for r in groups[c]],
                                          "measures": [r["measures"] for r in groups[c]]}
    lines += ["", "Memory is the resident set (VmRSS) 10 seconds after the Pulse latency test. In the sidecar columns, Docker's stock dockerd has by then pulled an image and run the fault containers, so its figure is higher than in the builtin columns, where the stock daemon is measured fresh, as the comparison for the built-in HEART. Compare the sidecar's own memory with the built-in HEART's cost (with the HEART minus HEART=off).",
              "", "Raw results: results/final-<machine>-<mode>-run<N>/results.json, results.md, e2e.txt and the daemon logs."]
    (RES / "SUMMARY.md").write_text("\n".join(lines) + "\n")
    (RES / "SUMMARY.json").write_text(json.dumps(out, indent=1) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
