# Example 1: the shared vectors, on your own program

**What it shows.** The first bridge from the models to the code. The file
[`vectors.json`](../../../specification_heartcortex/Version1/tools/killswitch/vectors.json) holds 1,296 kill-switch
vectors. Each one fixes an input, the device's configuration, its saved state before and after, and the outcome.
The Rust Core, the Python second implementation and Lean's executable judge all run them, and so do runners for the
starter templates. When two implementations give the same answer and the same saved state on every vector, a result
about one of them says something about the other, **but only on those cases**.

You run the vectors three times. First on the second implementation, which passes all 1,296. Then on your own
`heart.py`, through the template's runner
([`run_vectors_python.py`](../../../heart-templates/tools/run_vectors_python.py)): [`my_vectors.py`](my_vectors.py)
loads that runner unchanged and hands it your copy. Then you make your copy drift from the standard in one line
with [`drift.py`](drift.py), and watch the vectors catch it.

Episode: [S4-E36, Proving the Switch, Part 2: Kani and the Bridge to Code](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). The scripts find it three folders up; set
  `REPO` to the repository root if you moved them.
- A **fresh** my-heart, from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)
  (step 2 makes one).

## Steps

**1. The second implementation passes every vector.** From this folder
(`training/S4-E36-proving-the-switch-part2/ex1-shared-vectors`), about 30 seconds:

```sh
python3 ../../../specification_heartcortex/Version1/tools/killswitch/test_vectors.py
```

```text
vectors: 1296/1296 passed  (approval-action=16 b64=27 bucket=12 cut=453 head=40 jcs=39 lease=196 lift=355 merkle=31 relay=11 rotation=31 scratch=12 time=49 typed=24)
```

**2. Your own program, on the same file.** Make a fresh my-heart, then run the vectors on it (about 10 seconds):

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
python3 my_vectors.py ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
Judging the shared vectors with my-heart/heart.py

Python template, vectors.json (heart-killswitch-vectors/2): 1296 vectors
  passed 445: b64 27, cut 122, jcs 39, lease 95, lift 70, rotation 23, time 49, typed 20
  failed 0
  not applicable 851:
     388  judged by the Core 0.11 rules (protocol 2; this template's judge follows protocol 1)
     262  a root pinned (this template pins none)
      71  a Merkle log or witnessed heads (this template pins no root)
      65  a cut signed by a cut authority (this template pins only the owner's cut key)
      20  a former Command Center (this template does not move to another Command Center)
      18  a Warden or class KS-1 to KS-3 (this template is KS-0)
      17  a cut authority's cut in the state (this template pins only the owner's cut key)
       9  an ID list shorter than 4,096 that is full (this template keeps the standard's 4,096 IDs per list)
       1  root state: lapsed or wide cuts, restores, revocations or a time floor
```

**3. Make your copy drift, in one line.** Every cut moves the device's *cut epoch*, so a lease signed before the
cut names an older epoch and is refused (the rule that the TLA+ mutation `KillSwitch-NoEpoch` switches off in the
model). `drift.py` comments out the line in your `heart.py` that moves the epoch when a signed cut is applied:

```sh
python3 drift.py ~/my-heart
python3 my_vectors.py ~/my-heart | grep -E '^FAIL|^      stateAfter|^  (passed|failed)'
```

```text
Broken: line 1641 of heart.py now reads
# DRIFT brain["epoch"] += 1
FAIL  [cut] cut by the Command Center, device scope
      stateAfter differs in cutEpoch: cutEpoch: 0 != 1
FAIL  [cut] cut applied with the clock unset
      stateAfter differs in cutEpoch: cutEpoch: 0 != 1
…
  passed 402: b64 27, cut 79, jcs 39, lease 95, lift 70, rotation 23, time 49, typed 20
  failed 43
```

**4. Put it back.**

```sh
python3 drift.py ~/my-heart --undo
python3 my_vectors.py ~/my-heart | grep failed
```

```text
Put back: line 1641 of heart.py now reads
brain["epoch"] += 1                      # a lease signed before this cut names an older epoch: refused
  failed 0
```

> These outputs come from a real run. (Your own home folder is printed where this shows `~`.) The vectors come
> from fixed-seed keys, so your counts are the same.

## What to notice

- **Agreement, case by case.** Your program and the second implementation agree on all 445 vectors that apply to
  your program. That is the bridge: a result about one says something about the other on those 445 cases, and on
  no others.
- **Nothing is skipped silently.** 851 vectors don't apply to the template (it pins no root, no cut authority and
  no Warden, and follows the first set of rules), and each one is counted with its reason. A runner must never skip a
  vector without saying so.
- **One line of drift, 43 failures.** All 43 are cuts, and each one is caught by the saved state after it
  (`cutEpoch` 0 instead of 1): a vector fixes the state after the input, not only the answer.
- **The bridge is not a proof.** The lease vectors still pass, because each vector is a single step. The vectors
  catch this drift through the saved state, but they can only catch what their 1,296 cases contain.

## Clean up

`drift.py --undo` (step 4) leaves your `heart.py` as `start.sh` made it. To remove the folder:
`rm -rf ~/my-heart`. Nothing else was written.
