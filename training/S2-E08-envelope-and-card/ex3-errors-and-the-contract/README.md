# Example 3: one error shape, one contract

**What it shows.** From episode S2-E08, *One Envelope and the Card*: every HEART error is a Problem Details object
(RFC 9457) with a stable `code` a program can switch on. And the whole contract lives in one OpenAPI file,
[`heart-api-1.0.yaml`](../../../specification_heartcortex/Version1/openapi/heart-api-1.0.yaml), where each
operation says the lowest feature set that must offer it (`x-heart-feature-set`) and, for the approval gate, how
risky it is (`x-heart-risk`). A system that does not offer an operation answers `501 not-implemented`. It never
just goes silent.

Your HEART from the Python template is a Basic system. You ask it for the Rhythm, get a 501, and then look up the
reason in the contract with [`contract.py`](contract.py), which reads the OpenAPI file as plain text (no YAML
library needed).

## Prerequisites

- Example 1 done, and your HEART still running on port 43278.

## Steps

Run everything from this folder.

**1. Which feature set does your HEART claim?** Its Card says so.

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -c 'import json, sys; print(json.load(sys.stdin)["data"]["featureSet"])'
```

```text
basic
```

**2. Ask it for the Rhythm, its event history.**

```sh
curl -s -i http://127.0.0.1:43278/heart/v1/rhythm
```

```text
HTTP/1.0 501 Not Implemented
…
Content-Type: application/problem+json
…
Heart-Version: 1.0

{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
```

**3. Ask for something that is not in the standard at all.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/no-such-thing
```

```text
{"type": "https://heartcortex.ai/problems/not-found", "title": "not found", "status": 404, "detail": "No such operation", "code": "not-found"}
```

**4. Look up the Rhythm in the contract.**

```sh
python3 contract.py /heart/v1/rhythm
```

```text
GET /heart/v1/rhythm  (getRhythm)
  x-heart-feature-set: connected   x-heart-risk: (none)
```

**5. Look at a path with two operations, and count them all.**

```sh
python3 contract.py /heart/v1/arrhythmias
python3 contract.py
```

```text
GET /heart/v1/arrhythmias  (listArrhythmias)
  x-heart-feature-set: basic   x-heart-risk: (none)
POST /heart/v1/arrhythmias  (postArrhythmias)
  x-heart-feature-set: connected   x-heart-risk: write
204 operations in heart-api-1.0.yaml
  basic              7
  connected          14
  full               2
  module-*           179
  reasoning-gateway  1
  heart-gateway      1
```

> Recorded on a test port. The `Server` and `Date` headers in step 2 differ on your machine; everything else is as
> shown.

## What to notice

- **Two errors, one shape.** Both answers are `application/problem+json` with `type`, `title`, `status`, `detail`
  and a stable `code`. A program switches on `code`, never on the wording of `detail`.
- **501 and 404 mean different things.** `rhythm` is a standard operation this Basic system does not offer (501);
  `no-such-thing` is not in the standard (404).
- **The contract explains the 501.** `getRhythm` is marked `connected`, one level above the `basic` in your Card.
- **Risk is in the contract too.** Posting an alert is marked `write`: the approval gate passes each operation at
  the risk the file gives it. The two reads carry no `x-heart-risk` line.
- **Most operations sit in optional modules** (`module-<name>`). A system that lists a module in its Card's
  `modules` offers all of that module's operations; otherwise they answer 501 too.

## Stop and clean up

Stop your HEART (it is job `%1` in this terminal: check with `jobs`):

```sh
kill %1
```

Keep `~/my-heart` for later episodes; `heart.log` in it can be deleted.
