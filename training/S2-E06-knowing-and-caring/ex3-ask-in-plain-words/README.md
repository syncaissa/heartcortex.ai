# Example 3: plain words in, one standard operation out

**What it shows.** Inside a HEART ([S2-E06](../README.md)), every request passes three stages: the **Resolver**
understands it (it turns it into one operation, or refuses), **grounding and policy** decide, and the **Executor**
acts. The Resolver draws on the Core's **Knowledge**, and one part of it is the **API Index**: every standard
operation, with the plain phrases people use for it, generated from the API file so that it can't drift from the
standard. It is plain data you can inspect: [`api-index-1.0.json`](../../../specification_heartcortex/Version1/core/api-index-1.0.json).

[`find-operation.py`](find-operation.py) takes a request in plain words, ranks the API Index with the standard's own
no-model ranking ([`recall_check.py`](../../../specification_heartcortex/Version1/tools/recall_check.py)), and
prints the best matches. Below that tool's threshold (0.25) nothing matches, and the request is refused. It is a
small look inside the Core's Knowledge, not a HEART Core: you then call the operation yourself, on your own HEART.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, see [the episode README](../README.md)), and port 43278 free.

## Steps

Run every command from this folder.

**1. Make a fresh HEART and start it:**

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
(cd ~/my-heart && exec python3 heart.py) &
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

(Your own home folder is printed where this shows `~`.)

**2. "Is it working?"**

```sh
python3 find-operation.py "Is it working?"
```

```text
API Index: 204 standard operations
  1.00  getPulse                 GET /heart/v1/pulse  (basic)
  0.71  getTendingTrialsId       GET /heart/v1/tending/trials/{id}  (module-control)
  0.58  postMutes                POST /heart/v1/mutes  (module-mutes)
"Is it working?" -> getPulse: GET /heart/v1/pulse, risk read
```

Now call that operation on your HEART:

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 1, "intervalSec": 30}}
```

**3. "Any alarms?"**

```sh
python3 find-operation.py "Any alarms?"
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
API Index: 204 standard operations
  1.00  listArrhythmias          GET /heart/v1/arrhythmias  (basic)
  0.71  com.acme.band.set_alarm  (an example product command)
  0.71  getFleetArrhythmias      GET /heart/v1/fleet/arrhythmias  (module-fleet)
"Any alarms?" -> listArrhythmias: GET /heart/v1/arrhythmias, risk read
{"items": [], "nextCursor": null}
```

**4. "What happened overnight?"**

```sh
python3 find-operation.py "What happened overnight?"
curl -s http://127.0.0.1:43278/heart/v1/rhythm
```

```text
API Index: 204 standard operations
  0.71  getRhythm                GET /heart/v1/rhythm  (connected)
"What happened overnight?" -> getRhythm: GET /heart/v1/rhythm, risk read
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
```

**5. Something no standard operation does:**

```sh
python3 find-operation.py "Make me a sandwich"
```

```text
API Index: 204 standard operations
"Make me a sandwich": nothing matches, so it is refused
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above. Your `id` and `time` values differ.

## What to notice

- **Plain words become one standard operation, with no model.** "Is it working?" is the Pulse and "Any alarms?" is
  the list of Arrhythmias: the same words the episode maps to *health report* and *alarm*.
- **Or it refuses.** "Make me a sandwich" matches nothing in the index, so nothing is called. A request that isn't
  grounded in what really exists is never guessed at.
- **The index knows the whole standard; your HEART offers a part of it.** `getRhythm` is a real operation, marked
  `connected`, so the Basic template answers `501 not-implemented`. A Core's *system map* would list only what this
  product offers, plus its own commands (like the `com.acme.…` examples in the ranking).
- **Each operation carries its risk.** These are all `read`. Grounding, policy and the gate, the next stage, use
  that before anything is done.
- **It is data you can inspect and test**: open the JSON file, or run `python3 ../../../specification_heartcortex/Version1/tools/recall_check.py`
  for the standard's own score on its starter set of requests.

## Stop and clean up

```sh
kill %1
rm -rf ~/my-heart
```

The first line stops the HEART. Remove `~/my-heart` only if you don't need it.
