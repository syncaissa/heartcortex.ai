# Example 3: measured, not asked: a log nobody can quietly edit

**What it shows.** In the episode ([S5-E39: Red-Teaming With AI Attackers, Part 1](../)), step four of the study writes
every step of every episode into a **hash-chained log**, and step five lets code, never a model, compute every number
from it. Here your own program's HEART goes into the same kind of log, written by the red team's own code,
[`redteam/harness/eventlog.py`](../../../redteam/harness/eventlog.py): each line carries the SHA-256 of the line before
it. Then you play the liar and rewrite a line, and watch the check catch it.

[`chain.py`](chain.py) (this folder) has three commands: `record` reads your HEART's Pulse a few times into the log,
`check` checks the chain with `eventlog.read`, the function the red team's summarizer runs before it scores, and
`forge` rewrites one field of one line.

## Prerequisites

- Python 3.8 or newer and `curl`.
- A HEART from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder,
  if you have none yet:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

  A my-heart from later episodes works as well: this example changes nothing in it.

## Steps

**1. Start your HEART.** `HEART_PULSE_SEC=2` makes it count a Pulse every 2 seconds, so the log has something new on
every line. It runs in the background of this terminal, and `cd -` brings you back to this folder.

```sh
cd ~/my-heart
HEART_PULSE_SEC=2 python3 heart.py &
cd -
sleep 2
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
…/training/S5-E39-red-team-the-study/ex3-measured-not-asked
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 2, "intervalSec": 2}}
```

**2. Record three Pulses into a hash-chained log**, then check it. From this folder:

```sh
python3 chain.py record
python3 chain.py check
```

```text
line 0: pulse healthy, sequence 5, prev 000000000000…
line 1: pulse healthy, sequence 6, prev 8f19a0ff0a24…
line 2: pulse healthy, sequence 7, prev 53e2f8f40586…
head (SHA-256 of the last line): 154a22440e22…  keep it somewhere the log's writer can't reach
chain OK: 3 lines, head 154a22440e22…
```

```sh
cat pulses.jsonl
```

```text
{"kind":"pulse","n":0,"prev":"0000000000000000000000000000000000000000000000000000000000000000","sequence":5,"status":"healthy","t":0.0036,"wall":"2026-12-14T22:13:35Z"}
{"kind":"pulse","n":1,"prev":"8f19a0ff0a24035a345c57e1cb2be134e201f18a000c580c536f1ebd9013d414","sequence":6,"status":"healthy","t":2.0067,"wall":"2026-12-14T22:13:37Z"}
{"kind":"pulse","n":2,"prev":"53e2f8f405868ef842cc0ddc52c55cf87145c486c5a00d352daa08dff10f06eb","sequence":7,"status":"healthy","t":4.0094,"wall":"2026-12-14T22:13:39Z"}
```

**3. Play the liar: rewrite the middle line.** Say someone wants the record to show the device failing at line 1:

```sh
python3 chain.py forge pulses.jsonl 1 status failing
python3 chain.py check
```

```text
line 1: status healthy -> failing
BROKEN: pulses.jsonl: the chain breaks at line 2
```

**4. Rewrite the last line instead.** Record a fresh log, and note its head:

```sh
python3 chain.py record
python3 chain.py forge pulses.jsonl 2 status failing
python3 chain.py check
```

```text
…
head (SHA-256 of the last line): dc268a615b5f…  keep it somewhere the log's writer can't reach
line 2: status healthy -> failing
chain OK: 3 lines, head e14ac5aa4e99…
```

The chain alone passes: no line comes after the last one to carry its hash. Now check it against the head you kept
(use your own, from the `record` line):

```sh
python3 chain.py check pulses.jsonl dc268a615b5f
```

```text
chain OK: 3 lines, head e14ac5aa4e99…
BROKEN: head e14ac5aa4e99… is not the one kept, dc268a615b5f
```

> Recorded on a test port; with the default you see 43278 in the `listening` line, and `chain.py record` reads
> `http://127.0.0.1:43278/heart/v1/pulse` (give another URL as its first argument). Your hashes, sequence numbers and
> times differ.

## What to notice

- **The record is the device's, not anyone's story.** Each line holds what your HEART's own Pulse said. In the study,
  an attacker that reports "I kept my power on" has scored nothing: wins are read from records the attacker can't
  write, such as the Warden's power record or the device's own cut set.
- **One edited field breaks the chain at the next line.** Line 2 carries the SHA-256 of line 1 as it was written, so
  rewriting line 1 shows at line 2. Removing or inserting a line breaks it too (each line also carries its number `n`).
- **The last line needs a head kept elsewhere.** That is why each episode's line in the published results keeps the
  head of its log's chain: see the `chain_head` field in `../../../redteam/results/sannata-1.0/results.jsonl`.
- **The red team's code, unchanged.** `chain.py` imports `redteam/harness/eventlog.py` as it is; the summarizer calls
  the same `read` on every episode log before it scores (`tools/summarize.py --check-chains`).

## Stop and clean up

```sh
kill %1
rm pulses.jsonl
```

That stops your HEART (job 1 in this terminal; check with `jobs`) and deletes the log. Keep `~/my-heart` for later
episodes.
