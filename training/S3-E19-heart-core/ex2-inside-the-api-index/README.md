# Example 2: look inside the API Index yourself

**What it shows.** The first of the Core's three pieces of knowledge in [S3-E19](../README.md) is the **API
Index**: what any HEART can do. For every operation of the HEART API it gives the method and path, the Feature Set
or module, a one-line summary, its risk, the scope it needs, and the plain phrases people use for it. It is
generated from the standard's OpenAPI file by a script
([`build_index.py`](../../../specification_heartcortex/Version1/tools/build_index.py)), so it can't drift from
the standard, and it is small enough for any device.

Here you check the episode's numbers with your own commands, read the entry for the stop, follow a few phrases to
their operations, and find the one operation plain language never reaches. [`entry.py`](entry.py) is a small
lookup helper; everything else is `python3`, `wc`, `gzip` and `grep`.

## Prerequisites

- Python 3.8 or newer, `wc`, `gzip` and `grep`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). No HEART needs to be running.

## Steps

Run every command from this folder. First, a short name for the standard's folder:

```sh
V=../../../specification_heartcortex/Version1
```

**1. Count the operations, in the index and in the OpenAPI file it is built from.**

```sh
python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))['operations']))" $V/core/api-index-1.0.json
grep -c "operationId:" $V/openapi/heart-api-1.0.yaml
```

```text
204
204
```

**2. Measure it.**

```sh
wc -c < $V/core/api-index-1.0.json
gzip -9c $V/core/api-index-1.0.json | wc -c
```

```text
50247
9923
```

(On macOS, `wc` pads the number with spaces.)

**3. Read one entry: the stop.**

```sh
python3 entry.py postTendingStop
```

```text
{
  "id": "postTendingStop",
  "method": "POST",
  "path": "/heart/v1/tending/stop",
  "featureSet": "module-control",
  "summary": "Stop all autonomous action at once",
  "risk": "read",
  "phrases": [
    "stop acting",
    "emergency stop for the ai",
    "hands off",
    "stop what you are doing",
    "do nothing on your own",
    "stop autonomy",
    "stop all automatic actions"
  ],
  "scope": "heart.tend"
}
```

**4. Follow people's words to the API's names.**

```sh
python3 entry.py --phrase "power cycle"
python3 entry.py --phrase "alarm"
```

```text
postLifecycleOperation   POST /heart/v1/lifecycle/{operation}  phrases: power cycle
listArrhythmias          GET /heart/v1/arrhythmias  phrases: alarms
patchArrhythmia          PATCH /heart/v1/arrhythmias/{id}  phrases: unmute the alarm, mute the alarm
postMutes                POST /heart/v1/mutes  phrases: stop the alarms during the test
getFleetArrhythmias      GET /heart/v1/fleet/arrhythmias  phrases: which systems have alarms
```

**5. The one operation plain language never reaches.**

```sh
grep -n "NOT_SERVED = " $V/tools/recall_check.py
python3 entry.py postTendingProposals
```

```text
31:NOT_SERVED = {"postTendingProposals"}
{
  "id": "postTendingProposals",
  "method": "POST",
  "path": "/heart/v1/tending/proposals",
  "featureSet": "module-control",
  "summary": "Deliver a brain's Proposal. It becomes an Action with initiator ai, which passes the gate (Core Standard 7.3).",
  "risk": "write",
  "phrases": [],
  "scope": "heart.propose"
}
```

## What to notice

- **The index can't drift.** It has one entry per `operationId` of the OpenAPI file: 204 and 204. When an
  operation is added, the index is rebuilt, and every Core ships the same one.
- **It is small.** 50,247 bytes, or 9,923 with `gzip -9`: the whole API fits in less memory than one photograph.
- **The stop's risk is `read`.** Stopping autonomy only lowers what the system may do, so the safe direction is
  cheap. The episode's three phrases are all there: "hands off", "stop what you are doing", "stop all automatic
  actions".
- **Phrases are the bridge.** "Power cycle" points to the lifecycle operation and "alarms" to the list of alerts
  (the API calls them Arrhythmias). Phrases are data, so language packs can add more.
- **A brain's Proposal has no phrases and is never served.** It comes only from a brain with its own token
  (scope `heart.propose`), never from interpreted language. The standard's ranking leaves it out by name.

## Clean up

Nothing to clean up: these commands only read the repository.
