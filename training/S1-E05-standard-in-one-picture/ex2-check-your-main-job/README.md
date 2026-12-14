# Example 2: teach your HEART your program's main job

**What it shows.** A HEART's first duty is to know whether the product is doing its main job, and to notice when it
stops: with no network and no AI, raising an alert with a standard fault code and telling a person. In the episode's
picture this is the *says* layer: the Pulse goes from `healthy` to `failing`, and an Arrhythmia (the standard alert)
carries the code `system.main-function-lost`, short number H-01001 in the standard's fault-code table.

Your program needs a main job to watch. Here it is a toy: [`job.py`](job.py) writes the time into `job.txt` every
2 seconds. Your HEART's `check_main_function()` says the job works while `job.txt` was updated in the last 10 seconds:

```python
def check_main_function():
    """My main job: job.py writes the time into job.txt every 2 seconds.
    It is working while job.txt was updated in the last 10 seconds."""
    try:
        age = time.time() - os.path.getmtime("job.txt")
    except OSError:
        return False, "job.txt is missing: the job has not started."
    if age > 10:
        return False, f"job.txt was last updated {age:.0f} seconds ago: the job has stopped."
    return True, ""
```

[`add-check.py`](add-check.py) puts that function into your `heart.py` in place of the template's demo check, and
copies `job.py` next to it. (You can paste it in by hand instead: it replaces the whole `check_main_function()`.)

## Prerequisites

- Example 1 done: your HEART is in `~/my-heart`, and it is not running (port 43278 free).
- Python 3.8 or newer and `curl`.

## Steps

**1. Put the check in.** From this folder:

```sh
python3 add-check.py ~/my-heart
```

```text
check_main_function() replaced in ~/my-heart/heart.py
job.py copied to ~/my-heart
```

**2. Start the job, then the HEART.** In one terminal, in your my-heart folder. `HEART_PULSE_SEC=2` makes the HEART
check every 2 seconds instead of every 30, so you don't wait.

```sh
cd ~/my-heart
python3 job.py &
HEART_PULSE_SEC=2 python3 heart.py &
```

```text
job: writing the time into job.txt every 2 seconds
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
{"specversion": "1.0", … "type": "heart.pulse", … "data": {"system": {…, "instance": "laptop-1"}, "status": "healthy", "sequence": 2, "intervalSec": 2}}
```

**3. Break it.** Stop the job (it is job 1 in this terminal), and wait about 15 seconds:

```sh
kill %1
```

Within about 12 seconds the HEART prints, in the same terminal:

```text
HEART escalate: Main function lost
```

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "failing", "sequence": 9, "intervalSec": 2}}
{"items": [{"specversion": "1.0", … "type": "heart.arrhythmia", … "heartprivacy": "public", "data": {"id": "3d9dccdf-5fef-47ea-b5e8-6142ea193a78", "code": "system.main-function-lost", "severity": "critical", "status": "escalated", "detectedAt": "2026-12-14T19:00:10Z"}}], "nextCursor": null}
```

**4. Fix it.** Start the job again, and wait a few seconds:

```sh
python3 job.py &
curl -s http://127.0.0.1:43278/heart/v1/pulse
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
job: writing the time into job.txt every 2 seconds
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 11, "intervalSec": 2}}
{"items": [{"specversion": "1.0", … "type": "heart.arrhythmia", … "data": {"id": "3d9dccdf-5fef-47ea-b5e8-6142ea193a78", "code": "system.main-function-lost", "severity": "critical", "status": "resolved", "detectedAt": "2026-12-14T19:00:10Z", "resolvedAt": "2026-12-14T19:00:16Z"}}], "nextCursor": null}
```

> Recorded on a test port; with the default you see 43278 in the `listening` line. Your IDs and times differ.

## What to notice

- **You wrote one function, and the HEART did the rest**: counting the Pulse, changing its status, raising the alert,
  telling a person (`escalate()` prints the line; a product would send a notification), and resolving it.
- **The code is standard.** Any tool that knows the standard reads `system.main-function-lost` the same way, whatever
  product sent it: `area.problem`, here area `system`, short number H-01001.
- **One problem, one alert.** It is the same alert `id` from `escalated` to `resolved`, with `detectedAt` and
  `resolvedAt`; the HEART does not raise a new one every 2 seconds.
- **No network and no AI** were needed to notice. That is the A1 promise in the Card: the system notices; a person
  understands, decides and does.
- **Your plain words are not here.** The public alert has the code and how bad it is, but not the explanation your
  check returned. Example 3 shows who may read that.

## Stop and clean up

```sh
kill %2 %3
```

That stops the HEART (job 2) and the job (job 3). Check with `jobs`: nothing should be listed. Keep `~/my-heart`
for Example 3. Without `HEART_PULSE_SEC`, the HEART checks every 30 seconds again.
