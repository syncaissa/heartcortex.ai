# Example 1: every rule is meant to be testable

**What it shows.** In the episode ([S6-E57: Certification: A Claim Anyone Can Check](../)), behind every claim sits a
house rule: every rule is meant to be testable. A rule that Part 9 cannot test is rewritten, or listed with the reason
no software test can check it. A small tool counts the requirement clauses that do not yet cite a test, and at the
1.1 release fewer than 4 % of them are still without one.

Here you run that tool, [`must_trace.py`](../../../specification_heartcortex/Version1/tools/must_trace.py), on your
clone; [`share.py`](share.py) turns its summary into the share the episode quotes. Then you run the ratchet that
continuous integration uses, and find in the list the gap the reference implementation declares.

## Prerequisites

- Python 3 and a shell (Linux, macOS or WSL).
- A clone of this repository: run everything from this folder, inside the clone. `must_trace.py` also reads the
  repository's tests, so a copy of the specification folder alone gives other numbers.
- No server, no network.

## Steps

**1. Count the requirement clauses.** `must_trace.py` prints a table per document, then one summary line:

```sh
python3 ../../../specification_heartcortex/Version1/tools/must_trace.py | tail -n 1
```

```text
must_trace: 2254 requirement clauses, 2165 tested, 6 not executable, 83 untested
```

**2. Work out the share.**

```sh
python3 share.py
```

```text
requirement clauses              2254
  cite a test                    2165
  no software test can check        6
  no test yet                      83
share with no test yet: 3.7 %  (fewer than 4 %)
```

**3. Run the ratchet.** `--check` is what a build runs: it fails if the number of clauses with no test goes up.

```sh
python3 ../../../specification_heartcortex/Version1/tools/must_trace.py --check | tail -n 2
echo "exit code $?"
```

```text
must_trace: note: API Standard has 1 untested requirement clauses, 0 in the baseline
must_trace: check passed: 83 untested requirement clauses, baseline 206
exit code 0
```

**4. Find the reference implementation's gap.** `--list` also prints every clause that cites no test:

```sh
python3 ../../../specification_heartcortex/Version1/tools/must_trace.py --list | grep -F "HC 7.9(15)"
```

```text
- HC 7.9(15) The Core shall accept an update of the API Index, of Playbooks or of a model only when it is signed, apply it atomically, and keep the previous version so that it can return to it (no test yet).
```

These numbers are those of the 1.1 release. A later clone may show other counts, as tests are added.

## What to notice

- **Every rule is a numbered clause.** A *requirement clause* is a clause with an HC number whose text says "shall"
  or "shall not". It counts as tested when it cites a Part 9 test ID, or a kill-switch rule that is mapped to a test.
- **83 of 2254 have no test yet: 3.7 %.** And 6 are listed as *not executable*, each with its reason in the text
  (inspection, review, an audit of the bench log): `--list` shows them too.
- **The ratchet only goes one way.** `--check` compares with
  [`must_trace_baseline.json`](../../../specification_heartcortex/Version1/tools/must_trace_baseline.json), which
  holds 206 clauses with no test. Adding tests never fails it; a rise does. The note in step 3 is information, not a
  failure: the check compares the total.
- **The gap in the reference implementation's claim is here.** HC 7.9(15), signed updates of the Index and Playbooks,
  has no Part 9 test yet. So no test fails for it, but the maker still knows the product does not meet it, and that
  is why it must be listed under *Known gaps* in a Declaration: hiding it would void the Declaration.

## Clean up

Nothing to clean up: both scripts only read files (`share.py` runs `must_trace.py` with `-B`, so it leaves no
`__pycache__` behind).
