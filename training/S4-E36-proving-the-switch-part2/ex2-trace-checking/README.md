# Example 2: trace checking, and the greenhouse question as a trace

**What it shows.** The second bridge from the models to the code. The Rust tests write down every renewal, lease,
cut, Lift, lapse and restart, with each signer's key. A separate checker,
[`check_trace.py`](../../../heart-core-rs/formal/trace/check_trace.py), replays each trace through a small copy of
the rules that `KillSwitch.tla`, `LiftThreshold.tla` and `DeviceCap.tla` check, and reports every step where the
device did something the rules forbid. It works out who approved a Lift from the keys whose signatures verified,
never from a field the test wrote. And it must catch deliberately broken traces.

You run the checker on its own good and broken traces first. Then [`five_authorities.py`](five_authorities.py)
writes the episode's greenhouse question as three traces, five cut authorities each sending one cut an hour apart,
and hands each one to the same checker.

Episode: [S4-E36, Proving the Switch, Part 2: Kani and the Bridge to Code](../README.md).

## Prerequisites

- Python 3.8 or newer and `sh`, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `five_authorities.py` finds it three folders
  up; set `REPO` to the repository root if you moved it.
- The Rust traces themselves need a Rust build (`run.sh` without `--local`); nothing here builds anything.

## Steps

**1. A good trace and a broken one.** From this folder
(`training/S4-E36-proving-the-switch-part2/ex2-trace-checking`):

```sh
T=../../../heart-core-rs/formal/trace
python3 $T/check_trace.py $T/pass.json
python3 $T/check_trace.py $T/fail.json
```

```text
../../../heart-core-rs/formal/trace/pass.json: ok, every step keeps the kill-switch rules
FAIL  event 3: lease accepted without the pinned lease key, the current nonce, the current epoch, or within the cap
FAIL  event 4: lift of cut-owner-1 (owner) accepted without its rightful parties or before its wait (has ['CC'], age 200 ms)
FAIL  event 5: brain switched on at t=301, but no valid lease with the current epoch
FAIL  event 7: lease accepted without the pinned lease key, the current nonce, the current epoch, or within the cap
FAIL  event 9: lease accepted without the pinned lease key, the current nonce, the current epoch, or within the cap
../../../heart-core-rs/formal/trace/fail.json: 5 violation(s) of the kill-switch rules
```

**2. The checker must catch broken traces.** `run.sh --local` breaks `pass.json` in four ways, one rule each, and
fails if the checker lets any of them through:

```sh
sh $T/run.sh --local
```

```text
traces: pass.json keeps the rules; fail.json and 4 broken traces (a held Lift acting early, a Lift acting with no hold, a 5th cut from others in a day, a second unlogged wide cut in 30 days) are caught
```

**3. The greenhouse question as a trace.** Five pinned cut authorities each send the greenhouse one wide cut, an
hour apart. `five_authorities.py` writes down three greenhouses: one that keeps the rule, one that applied all five,
and one that refused a cut it should have applied. It checks each with `--strict`, so a refused cut the rules
allow is also a violation:

```sh
python3 five_authorities.py
```

```text
== the-rule.json: 4 of the 5 cuts applied
the-rule.json: ok, every step keeps the kill-switch rules
   (exit 0)
== drifted.json: 5 of the 5 cuts applied
FAIL  event 4: cut cut-5 (wide) accepted beyond the cap on cuts from others (4 a day, 10 in 30 days, 40 a year)
drifted.json: 1 violation(s) of the kill-switch rules
   (exit 1)
== too-strict.json: 3 of the 5 cuts applied
FAIL  event 3: new cut cut-4 was refused (a valid, unseen cut within the limits is applied with no time check)
too-strict.json: 1 violation(s) of the kill-switch rules
   (exit 1)
```

To read the traces, keep them: `python3 five_authorities.py --keep /tmp/e36-traces`. The events of `drifted.json`:

```text
{"t": 3600000, "ev": "cut", "id": "cut-1", "kind": "wide", "key": "K-authority-1", "accepted": true}
…
{"t": 18000000, "ev": "cut", "id": "cut-5", "kind": "wide", "key": "K-authority-5", "accepted": true}
```

> These outputs come from a real run. Nothing in them depends on your machine.

## What to notice

- **The checker counts across everyone.** Each of the five keys cut only once, yet the fifth cut in a day is a
  violation: the cap on cuts from others (API Standard 7.4 rule 11.1, HC 14.7.4(40)) counts every signer together.
- **It catches both kinds of drift.** Applying a cut beyond the cap is a violation, and with `--strict` so is
  refusing a cut within it. Events are numbered from 0, so `event 4` is the fifth cut.
- **Approvals are derived, never read.** A trace records which key's signature verified; the checker works out the
  parties itself. A trace with an `approvals` field is treated as malformed.
- **It checks what the trace says, not what the device did.** Like the vectors, this bridge is not a proof: it
  covers the traces the tests write, and the trace records the Core's decisions, not the Warden's power output.

## Clean up

Nothing to clean up: `five_authorities.py` writes its traces to a temporary folder and deletes it, and `run.sh`
deletes its own. If you used `--keep`, remove that folder: `rm -rf /tmp/e36-traces`.
