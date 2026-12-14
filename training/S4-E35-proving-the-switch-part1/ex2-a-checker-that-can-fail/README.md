# Example 2: a checker that cannot fail proves nothing

**What it shows.** Every check in the repository is kept honest by a twin that must fail. You look at three of them:
the toy switch and its broken twin, the kept example of a prover bug, and the kill-switch trace checker, which you
then feed two broken traces of your own, made with [`break_trace.py`](break_trace.py).

Episode: [S4-E35, Proving the Switch, Part 1](../README.md).

## Prerequisites

- Python 3.8 or newer, and `sh`. No proof tools: the TLAPS results are read from the repository's run of record.
- The repository cloned; you run everything from this folder.

## Steps

**1. The toy switch and its twin.** The toy's first theorem is "a lease never removes a cut". The twin changes the
step that renews a lease, so that renewing clears every cut:

```sh
grep -n "Renew *==" ../../../heart-core-rs/formal/proofs/tlaps/ToolCheck*.tla
```

```text
../../../heart-core-rs/formal/proofs/tlaps/ToolCheck.tla:12:Renew   == lease' = TRUE /\ UNCHANGED cuts
../../../heart-core-rs/formal/proofs/tlaps/ToolCheck_Broken.tla:6:Renew == lease' = TRUE /\ cuts' = {}
```

**2. What the proof run recorded.** The same proof must fail on the twin, and a tiny false lemma that the
automatic prover Zenon wrongly "proves" is kept as a test, `ZenonBug.tla`, which must be caught:

```sh
grep -hE "ToolCheck|ZenonBug" ../../../heart-core-rs/formal/results/prove-2026-11-30.txt
```

```text
ok    tlaps ToolCheck: All 7 obligations proved, every Zenon proof checked by Isabelle (0 s)
ok    tlaps ToolCheck_Broken: 1/1 obligation failed (at LeaseKeepsCuts (line 9)) (6 s)
ok    tlaps ZenonBug: Isabelle rejected a Zenon proof (1 s)
ok    rocq ToolCheck: 2 theorems checked, none admitted (0 s)
```

`ok` means *the expected result*: for the twin and for ZenonBug, the expected result is a failure.

**3. Run the trace checker's own self-test.** [`check_trace.py`](../../../heart-core-rs/formal/trace/check_trace.py)
replays what a device did, event by event, through the kill-switch rules. Its self-test checks a good trace, a bad
one, and four traces it breaks on purpose. Python only:

```sh
sh ../../../heart-core-rs/formal/trace/run.sh --local
python3 ../../../heart-core-rs/formal/trace/check_trace.py ../../../heart-core-rs/formal/trace/pass.json
```

```text
traces: pass.json keeps the rules; fail.json and 4 broken traces (a held Lift acting early, a Lift acting with no hold, a 5th cut from others in a day, a second unlogged wide cut in 30 days) are caught
../../../heart-core-rs/formal/trace/pass.json: ok, every step keeps the kill-switch rules
```

**4. Break the device cap yourself.** In `pass.json` a fifth cut from others in one day arrives and is refused.
Make a copy where the device obeys it, and check the copy:

```sh
python3 break_trace.py fifth fifth.json
python3 ../../../heart-core-rs/formal/trace/check_trace.py fifth.json
```

```text
wrote fifth.json: the 5th cut from others in one day, refused in pass.json, is now obeyed
FAIL  event 26: cut cut-auth2-4 (wide) accepted beyond the cap on cuts from others (4 a day, 10 in 30 days, 40 a year)
fifth.json: 1 violation(s) of the kill-switch rules
```

**5. Break it the other way.** Now the device refuses the owner's own cut, which the cap must never do:

```sh
python3 break_trace.py owner owner.json
python3 ../../../heart-core-rs/formal/trace/check_trace.py owner.json
```

```text
wrote owner.json: the owner's own cut, obeyed in pass.json, is now refused
FAIL  event 27: new cut cut-owner-1 was refused (a valid, unseen cut within the limits is applied with no time check)
owner.json: 1 violation(s) of the kill-switch rules
```

Both broken traces exit with code 1 (`echo $?` shows it).

## What to notice

- **Every check has a twin that must fail.** A typo can make a check pass for free; a twin that fails shows the
  check can see the very rule it is about.
- **The provers are checked too.** Zenon can return a "proof" of a false step, so every Zenon proof is checked
  again by Isabelle, and the kept example makes sure a tool update cannot hide the bug again.
- **One changed event, one violation, at the right place.** The checker names the event and the rule: obeying a
  fifth cut breaks the cap; refusing the owner breaks "never the owner's".
- **This checker is about traces, not models.** The TLA+ models check the protocol; `check_trace.py` checks
  that a run of the code follows it. That bridge to code is the next episode.

## Clean up

```sh
rm -f fifth.json owner.json
```
