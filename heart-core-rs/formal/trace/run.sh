#!/bin/sh
# Writes the Rust tests' event traces (crates/heart-core/tests/trace.rs) and checks every one with
# check_trace.py against the kill-switch rules; then checks that a broken trace is caught.
# Usage: formal/trace/run.sh            (from anywhere; needs cargo and python3)
#        formal/trace/run.sh --local    (only the checks of pass.json, fail.json and the broken traces
#                                        made from pass.json; needs python3 only)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/heart-traces-XXXXXX")
trap 'rm -rf "$out"' EXIT
broken="$out/broken-from-pass"; mkdir -p "$broken"   # kept apart from the Rust traces checked below

# Broken traces made from pass.json, each with one Core 0.11 rule broken: the checker must catch each.
python3 "$here/check_trace.py" "$here/pass.json" --strict >/dev/null
if python3 "$here/check_trace.py" "$here/fail.json" >/dev/null; then echo "FAIL: fail.json passed"; exit 1; fi
python3 - "$here/pass.json" "$broken" <<'PY'
import json, sys, copy
t = json.load(open(sys.argv[1]))
ev = t["events"]
def save(name, f):
    u = copy.deepcopy(t); f(u["events"]); json.dump(u, open(f"{sys.argv[2]}/{name}.json", "w"))
act = next(i for i, e in enumerate(ev) if e["ev"] == "lift" and e.get("accepted") and e["id"] == "cut-cc-1")
def early(es): es[act]["t"] = 1000                 # the held Lift acts half an hour early
save("lift-early", early)
def unheld(es): del es[act - 3]                     # no hold at all: the Lift acts at once
assert ev[act - 3]["ev"] == "hold"
save("lift-unheld", unheld)
def fifth(es): next(e for e in es if e.get("id") == "cut-auth2-4")["accepted"] = True
save("fifth-cut", fifth)                            # a 5th cut from others within a day
def second(es): next(e for e in es if e.get("id") == "cut-auth2-1")["accepted"] = True
save("second-unlogged", second)                     # a second unlogged wide cut within 30 days
PY
for b in lift-early lift-unheld fifth-cut second-unlogged; do
  if python3 "$here/check_trace.py" "$broken/$b.json" >/dev/null; then echo "FAIL: the broken trace $b passed"; exit 1; fi
done
if [ "${1:-}" = "--local" ]; then
  echo "traces: pass.json keeps the rules; fail.json and 4 broken traces (a held Lift acting early, a Lift acting with no hold, a 5th cut from others in a day, a second unlogged wide cut in 30 days) are caught"
  exit 0
fi
(cd "$root" && HEART_TRACE_DIR="$out" cargo test -q -p heart-core --test trace) >"$out/cargo.log" 2>&1 || { cat "$out/cargo.log"; exit 1; }
n=0
for f in "$out"/*.json; do
  python3 "$here/check_trace.py" "$f" --strict
  n=$((n + 1))
done
[ "$n" -ge 3 ] || { echo "expected at least 3 traces, got $n"; exit 1; }
# A deliberately broken trace: the first scenario with the owner's Lift turned into one signed by the
# Command Center's lift key alone (the keys change; the checker derives the approvals from them).
python3 - "$out/owner-and-command-center.json" "$out/broken.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
lift = next(e for e in t["events"] if e["ev"] == "lift" and e["accepted"])
lift["key"] = t["device"]["pins"]["lift"][0]
lift["ownerKey"] = ""
json.dump(t, open(sys.argv[2], "w"))
PY
# A trace that carries an approvals field is malformed: the checker never reads one.
python3 - "$out/owner-and-command-center.json" "$out/claimed.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
next(e for e in t["events"] if e["ev"] == "lift")["approvals"] = ["Owner", "CC"]
json.dump(t, open(sys.argv[2], "w"))
PY
# Without a root, a second Command Center cut within 30 days accepted (rule 11): the refused one marked accepted.
python3 - "$out/tripwire-and-key-holders.json" "$out/second.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
next(e for e in t["events"] if e["ev"] == "cut" and not e["accepted"] and e["kind"] == "ccwide")["accepted"] = True
json.dump(t, open(sys.argv[2], "w"))
PY
if python3 "$here/check_trace.py" "$out/second.json" >/dev/null; then
  echo "FAIL: a second cut within 30 days without a root passed"; exit 1
fi
if python3 "$here/check_trace.py" "$out/claimed.json" >/dev/null; then
  echo "FAIL: a trace with an approvals field passed"; exit 1
fi
# The Command Center's Lift of its own cut, held for the hour, written as acting at once (its hold removed).
python3 - "$out/owner-and-command-center.json" "$out/unheld.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))
i = next(i for i, e in enumerate(t["events"]) if e["ev"] == "hold")
held = t["events"].pop(i)
act = next(e for e in t["events"] if e["ev"] == "lift" and e["accepted"] and e["id"] == held["id"])
act["t"] = held["t"]
json.dump(t, open(sys.argv[2], "w"))
PY
if python3 "$here/check_trace.py" "$out/unheld.json" >/dev/null; then
  echo "FAIL: a Lift that skipped its hour passed"; exit 1
fi
if python3 "$here/check_trace.py" "$out/broken.json" >"$out/broken.out"; then
  echo "FAIL: the broken trace passed"; exit 1
fi
sed 's/^/  (expected) /' "$out/broken.out"
echo "traces: $n written by the Rust tests, all keep the kill-switch rules; the broken trace, a trace with approvals written in, a second no-root cut within 30 days, a Lift that skipped its hour, fail.json and 4 broken traces made from pass.json are caught"
