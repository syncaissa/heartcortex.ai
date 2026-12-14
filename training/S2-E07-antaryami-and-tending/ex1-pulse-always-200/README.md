# Example 1: the Pulse always answers 200

**What it shows.** In [S2-E07](../README.md) the Pulse is how a HEART says "how I am now", and it has a surprise for
engineers: `GET /heart/v1/pulse` answers HTTP status **200** whenever the HEART can respond, *even when the system is
failing*. The bad news is in the body (`data.status`), not in the status code. So a Kubernetes probe that checks only
the HTTP status would never fail. The standard says probes should read the Pulse's `status` instead: readiness fails
while it is `failing`.

Here you break your own HEART's main job, see the HTTP status stay 200 while the body says `failing`, and run
[`probe.py`](probe.py), a readiness probe that reads the body.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, see [the episode README](../README.md)), and port 43278 free.

## Steps

Run every command from this folder.

**1. Make a fresh HEART** with the template, as in S1-E05:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
```

(Your own home folder is printed where this shows `~`.)

**2. Start it,** checking every 2 seconds instead of every 30 (`HEART_PULSE_SEC=2`), so you don't wait:

```sh
(cd ~/my-heart && HEART_PULSE_SEC=2 exec python3 heart.py) &
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**3. While it is healthy,** ask for the HTTP status alone, as a naive probe does, then run the probe that reads
the body:

```sh
curl -s -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:43278/heart/v1/pulse
python3 probe.py; echo "exit code $?"
```

```text
HTTP 200
HTTP 200 · status healthy · readiness passes
exit code 0
```

**4. Break the main job.** The template's demo check says the main job has stopped while a file named `fault.flag`
exists in your my-heart folder:

```sh
touch ~/my-heart/fault.flag
sleep 5
curl -s -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:43278/heart/v1/pulse
curl -s http://127.0.0.1:43278/heart/v1/pulse
python3 probe.py; echo "exit code $?"
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
HEART escalate: Main function lost
HTTP 200
{"specversion": "1.0", … "type": "heart.pulse", … "data": {"system": {…, "instance": "laptop-1"}, "status": "failing", "sequence": 3, "intervalSec": 2}}
HTTP 200 · status failing · readiness FAILS
exit code 1
{"items": [{"specversion": "1.0", … "type": "heart.arrhythmia", … "heartprivacy": "public", "data": {"id": "a2b0d159-db6b-47c8-83fe-e63ce87411dd", "code": "system.main-function-lost", "severity": "critical", "status": "escalated", "detectedAt": "2026-12-14T21:17:33Z"}}], "nextCursor": null}
```

(`HEART escalate: …` is the HEART itself telling a person, printed by the background job.)

**5. Fix it,** and probe again:

```sh
rm ~/my-heart/fault.flag
sleep 5
python3 probe.py; echo "exit code $?"
```

```text
HTTP 200 · status healthy · readiness passes
exit code 0
```

**6. Stop the HEART,** and probe once more:

```sh
kill %1
python3 probe.py; echo "exit code $?"
```

```text
no answer from http://127.0.0.1:43278: <urlopen error [Errno 111] Connection refused>
exit code 2
```

> These outputs come from a real run. That run used a test port, so its addresses showed that port; on the default
> you see 43278, as above. Your IDs, times and sequence numbers differ. `probe.py` takes another address as its
> argument, for example `python3 probe.py http://127.0.0.1:43279`.

## What to notice

- **Healthy or failing, the answer is HTTP 200.** A probe that looks only at the status code (step 4's first line)
  sees nothing wrong. The news is in `data.status`.
- **The status and the alarm agree.** The Pulse says `failing` while a `critical` alarm,
  `system.main-function-lost`, is open, and `healthy` again once it is resolved: any open critical alarm means
  `failing`, the rule from the episode.
- **Readiness reads the body.** `probe.py` fails (exit code 1) exactly while the status is `failing`. That is what a
  Kubernetes readiness probe should do with a HEART: run a command like this one, not a bare HTTP check.
- **No answer at all is a different question.** When the HEART is gone (step 6) there is no Pulse to read. Deciding
  that a silent system is `unknown` is the watcher's job, with the Flatline rule: Example 2.

## Stop and clean up

The HEART is already stopped (step 6). Check with `jobs`: nothing should be listed. Then:

```sh
rm -rf ~/my-heart
```

(Or keep it, and skip step 1 of Example 2.)
