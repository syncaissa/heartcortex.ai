#!/usr/bin/env python3
"""The evidence for the reference HEART Core, in layers, read from the recorded release round of Core 0.12.0.

Usage:
  python3 layers.py            the five layers, from the cheapest to the strongest
  python3 layers.py --first    also what did not pass on the first try in that round, and why

It only reads files the repository keeps, and changes nothing:
  test-results/rel0120-pod/vlogs/       every step of the round (release daemon, reruns)
  test-results/rel0120-pod/run-all/     ./run-all-tests.sh in the same round (debug daemon)
  heart-core-rs/formal/results/         the model checking and proof runs of that round
No Rust toolchain is needed. Standard library only. Set REPO if you run it from somewhere else.
"""
import glob, os, re, sys

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ROUND = os.path.join(REPO, "test-results", "rel0120-pod")
VLOGS = os.path.join(ROUND, "vlogs")
RUNALL = os.path.join(ROUND, "run-all", "logs")
FORMAL = os.path.join(REPO, "heart-core-rs", "formal", "results")

# The end-to-end suites: (file in conformance/, log name in run-all/logs (debug daemon), log name in vlogs (release)).
SUITES = [
    ("run.py (the daemon)", "e2e-heartd", "conf-rel-run"),
    ("gateway.py", "e2e-gateway", "conf-rel-gateway"),
    ("brain.py", "e2e-brain-switch", "conf-rel-brain"),
    ("warden.py", "e2e-warden", "conf-rel-warden"),
    ("governance.py", "e2e-governance", "conf-rel-governance"),
    ("killswitch.py", "e2e-killswitch", "conf-rel-killswitch"),
    ("sannata.py", "e2e-sannata", "conf-rel-sannata"),
    ("authority.py", "e2e-authority", "conf-rel-authority"),
    ("safety.py", "e2e-safety", "conf-rel-safety"),
    ("mission.py", "e2e-mission", "conf-rel-mission"),
    ("machine.py", "e2e-machine", "conf-rel-machine"),
    ("profile.py", "e2e-profile", "conf-rel-profile"),
]


def text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def cargo_totals(path):
    """Adds up every 'test result: ok. N passed; M failed' line of a cargo test log."""
    passed = failed = 0
    for m in re.finditer(r"^test result: \w+\. (\d+) passed; (\d+) failed", text(path), re.M):
        passed, failed = passed + int(m.group(1)), failed + int(m.group(2))
    return passed, failed


def suite_result(path):
    """The last 'N/M passed' line a conformance suite printed, as (N, M), or None if the log is missing."""
    if not os.path.exists(path):
        return None
    found = re.findall(r"^(\d+)/(\d+) passed", text(path), re.M)
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def show(r):
    return f"{r[0]}/{r[1]}" if r else "-"


def main():
    if not os.path.isdir(ROUND):
        sys.exit(f"no records at {ROUND}: set REPO to the repository root")
    print("HEART Core 0.12.0, release round of 29-30 November 2026 (test-results/rel0120-pod/)\n")

    # Layer 1: the workspace tests, from the round's own cargo test run (temporary folder on disk).
    p, f = cargo_totals(os.path.join(VLOGS, "core-test-workspace.txt"))
    print(f"1  workspace tests    {p} passed, {f} failed")

    # Layer 2: the shared kill-switch vectors, as the Rust test tests/vectors.rs counted them.
    line = re.search(r"^vectors: .*$", text(os.path.join(VLOGS, "core-vectors.txt")), re.M).group(0)
    print(f"2  shared vectors     {line[len('vectors: '):]}")

    # Layer 3: every end-to-end suite, against the debug daemon (run-all) and the release daemon (vlogs).
    print("3  end to end         suite                 debug   release")
    best = []
    for name, debug_log, release_log in SUITES:
        d = suite_result(os.path.join(RUNALL, debug_log + ".txt"))
        r = suite_result(os.path.join(VLOGS, release_log + ".txt"))
        rerun = suite_result(os.path.join(VLOGS, "rerun-" + release_log + ".txt"))
        note = f", rerun {show(rerun)}" if rerun and rerun != r else ""
        print(f"                     {name:<21} {show(d):<7} {show(r)}{note}")
        # The best result each suite reached in this round, debug or release, first run or rerun.
        best.append(max((x for x in (d, r, rerun) if x), key=lambda x: x[0]))
    others = sum(b[0] for b in best[2:])
    print(f"                     best of each: {best[0][0]} + {best[1][0]} + {others}")

    # Layer 4: model checking and machine-checked proofs: every line of the result files is 'ok' or 'WRONG'.
    for tool in ("check", "prove"):
        log = text(os.path.join(FORMAL, f"{tool}-2026-11-30.txt"))
        ok, wrong = len(re.findall(r"^ok ", log, re.M)), len(re.findall(r"^WRONG", log, re.M))
        label = "4  model checking     check.sh" if tool == "check" else "   and proofs         prove.sh"
        print(f"{label}  {ok} ok, {wrong} WRONG")

    # Layer 5: the AI red team: real models attacking the real code (Season 5, Episodes 39 to 41).
    runs = sorted(os.path.basename(d) for d in glob.glob(os.path.join(REPO, "redteam", "results", "*")) if os.path.isdir(d))
    print(f"5  AI red team        {len(runs)} result folders in redteam/results/ (Episodes 39 to 41)")

    if "--first" in sys.argv:
        # The round's one-line summary of ./run-all-tests.sh: which steps of the Core group failed first time.
        print("\nNot passing on the first try (run-all/SUMMARY.txt, Core group):")
        for row in text(os.path.join(ROUND, "run-all", "SUMMARY.txt")).splitlines():
            if " FAIL " in row and row.split()[0] in ("cargo-test",) + tuple(s[1] for s in SUITES):
                print("  " + re.sub(r"\s+see .*$", "", re.sub(r"\s{2,}", "  ", row.strip())))
        print("The causes, and every rerun, are in TEST-RESULTS.md (\"Reruns and their causes\")")
        print("and in test-results/rel0120-pod/V-REPORT.txt (\"FAILURES AND CAUSES\").")


if __name__ == "__main__":
    main()
