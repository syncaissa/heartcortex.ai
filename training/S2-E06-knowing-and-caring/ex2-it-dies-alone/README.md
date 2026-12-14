# Example 2: a sidecar dies alone

**What it shows.** [S2-E06](../README.md) explains why a HEART runs *beside* the product, as a sidecar, and not
linked into it as a library or far away as a cloud service. A library shares the product's crashes, and a crash in
the product silences the very part that should report it. A sidecar reads the product, and if it dies, it dies
alone. Here the product and its HEART are two separate processes, and you crash each in turn.

The product is the toy job from S1-E05 Example 2: `job.py` writes the time into `job.txt` every 2 seconds. Its
[`add-check.py`](../../S1-E05-standard-in-one-picture/ex2-check-your-main-job/add-check.py) gives your HEART a
`check_main_function()` that *reads* `job.txt`: the job works while the file was updated in the last 10 seconds.
The HEART never writes to the product. No new script is needed in this example.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, see [the episode README](../README.md)), and port 43278 free.

## Steps

**1. Make a fresh HEART and give it the job check.** From this folder:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
python3 ../../S1-E05-standard-in-one-picture/ex2-check-your-main-job/add-check.py ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
check_main_function() replaced in ~/my-heart/heart.py
job.py copied to ~/my-heart
```

(Your own home folder is printed where this shows `~`.)

**2. Start the product, then its HEART beside it,** as two processes. `JOB` and `HEART` keep their process IDs:

```sh
cd ~/my-heart
python3 job.py & JOB=$!
HEART_PULSE_SEC=2 python3 heart.py & HEART=$!
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
job: writing the time into job.txt every 2 seconds
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 2, "intervalSec": 2}}
```

**3. Crash the HEART.** `kill -9` ends it at once, as a crash would, with no chance to tidy up:

```sh
kill -9 $HEART
curl -s http://127.0.0.1:43278/heart/v1/pulse; echo "curl exit $?"
cat job.txt; sleep 4; cat job.txt
```

```text
… Killed                  HEART_PULSE_SEC=2 python3 heart.py
curl exit 7
2026-12-14T21:14:18Z
2026-12-14T21:14:22Z
```

Nobody answers on port 43278 (`curl` exit 7: could not connect), but the product carries on: `job.txt` keeps
being updated.

**4. Start the HEART again.** It picks up its picture of the product from scratch:

```sh
HEART_PULSE_SEC=2 python3 heart.py & HEART=$!
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 2, "intervalSec": 2}}
```

**5. Now crash the product,** and wait about 15 seconds:

```sh
kill -9 $JOB
```

```text
… Killed                  python3 job.py
HEART escalate: Main function lost
```

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "failing", "sequence": 9, "intervalSec": 2}}
{"items": [{"specversion": "1.0", … "type": "heart.arrhythmia", … "data": {"id": "b658c9e4-…", "code": "system.main-function-lost", "severity": "critical", "status": "escalated", "detectedAt": "2026-12-14T21:14:36Z"}}], "nextCursor": null}
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above. Your IDs, times, `sequence` numbers and the shell's job messages differ.

## What to notice

- **If the HEART dies, it dies alone.** In step 3 the HEART was gone and the product didn't notice: it has no code
  of the HEART inside it, and it doesn't depend on it.
- **A product crash doesn't silence the reporter.** In step 5 the product was gone, and the HEART, still running
  beside it, saw it within a few checks and raised the standard alert. Linked in as a library, it would have died
  with the product and said nothing.
- **It only reads.** The HEART learns about the job by reading `job.txt`; it never writes to the product.
- **From outside, a silent HEART is visible too.** In step 3 no Pulse came. A monitor that sees no Pulse for three
  intervals calls that a Flatline (next episode).
- **No network was needed** for any of it: both processes ran on your machine, on 127.0.0.1.

## Stop and clean up

```sh
kill $HEART
cd - && rm -rf ~/my-heart
```

That stops the HEART (the job is already gone) and removes the folder. Check with `jobs`: nothing should be listed.
