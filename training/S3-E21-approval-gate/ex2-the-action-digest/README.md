# Example 2: the Action digest, by hand

**What it shows.** In [S3-E21](../README.md), a person's proof of presence is bound to an **Action digest**: a
SHA-256 over the canonical JSON (RFC 8785) of five fields, `system`, `id`, `operation`, `arguments` and `physical`.
The client may choose the Action's ID (`actionId`, a UUID) in advance, so it knows the digest before it sends the
request. An ID that was already used is refused with 409, so a proof can never cover a second action. And a proof
for any other digest, such as one from a screen that hid `"mode": "force"`, is refused.

[`digest.py`](digest.py) computes the digest from the five fields. It takes `SYSTEM_ID` and the canonical-JSON
function `canonical()` from your own `heart.py`, so it hashes exactly the bytes your HEART hashes. It never sends
anything.

## Prerequisites

- [Example 1](../ex1-risk-per-request/) done, in **the same terminal**: your HEART is running with
  `HEART_LIFECYCLE=1`, and `KEY`, `API` and `post` are set.
- Run the commands below from this folder.

## Steps

**1. Choose an Action ID, and compute the digest of a plain restart.**

```sh
ID=$(python3 -c 'import uuid; print(uuid.uuid4())')
python3 digest.py ~/my-heart "$ID" '{}'
```

```text
{"arguments":{},"id":"41b1edf0-9e9f-4dc6-9e4e-dc7844665ed6","operation":"POST /heart/v1/lifecycle/restart","physical":false,"system":"org.example.my-heart"}
82a7d7fd7dfe9396e59ca785a4009ae84c9b2861831294f57756510ce4573a7e
```

The first line is the canonical JSON: keys sorted, no spaces, so the same action always gives the same bytes. The
second is its SHA-256.

**2. Send the restart with that ID.** The HEART computes the same digest:

```sh
post lifecycle/restart "{\"actionId\": \"$ID\"}"
```

```text
{"specversion": "1.0", … "type": "heart.action", … "data": {"id": "41b1edf0-9e9f-4dc6-9e4e-dc7844665ed6", "operation": "POST /heart/v1/lifecycle/restart", "status": "running", "risk": "write", "physical": false, "digest": "82a7d7fd7dfe9396e59ca785a4009ae84c9b2861831294f57756510ce4573a7e", …}}
```

**3. Use the same ID again,** here for a different request. Wait a second or two for the restart, then:

```sh
post lifecycle/shutdown "{\"actionId\": \"$ID\"}"
```

```text
{"type": "https://heartcortex.ai/problems/conflict", "title": "conflict", "status": 409, "detail": "This actionId was already used", "code": "conflict"}
```

**4. A screen that hides the force.** Take a new ID. Compute the digest of what a misleading approval screen would
show (a plain restart), and of what will really happen (a forced one):

```sh
ID2=$(python3 -c 'import uuid; print(uuid.uuid4())')
SHOWN=$(python3 digest.py ~/my-heart "$ID2" '{}' | tail -n 1)
REAL=$(python3 digest.py ~/my-heart "$ID2" '{"mode": "force"}' | tail -n 1)
echo "$SHOWN"; echo "$REAL"
```

```text
773784d5489bf6c22a861caed757364329333dea0bc394bbe9b2a13e417f4004
6b986cc7a1d9d4f4eaea908e2b4ee6ad98ebb0de6e9e5511cfbbd48260d4faa5
```

Now send the forced restart with a proof (`presence`) for the shown digest. `"proof": "none"` stands in for a real
signature: the HEART checks the digest first, so it never gets that far.

```sh
BODY="{\"mode\": \"force\", \"actionId\": \"$ID2\", \"presence\": {\"method\": \"remote-site\", \"digest\": \"$SHOWN\", \"proof\": \"none\"}}"
post lifecycle/restart "$BODY"
```

```text
{"type": "https://heartcortex.ai/problems/presence-invalid", "title": "presence invalid", "status": 403, "detail": "The proof is for another digest. The digest covers the system, actionId, operation, arguments and physical.", "code": "presence-invalid"}
```

**5. The right digest, but a fenced method.** The same request, with the real digest:

```sh
BODY="{\"mode\": \"force\", \"actionId\": \"$ID2\", \"presence\": {\"method\": \"remote-site\", \"digest\": \"$REAL\", \"proof\": \"none\"}}"
post lifecycle/restart "$BODY"
```

```text
{"type": "https://heartcortex.ai/problems/presence-invalid", "title": "presence invalid", "status": 403, "detail": "This device does not accept remote-site proofs for this Action: the owner has not turned them on here.", "code": "presence-invalid"}
```

> Recorded on a test port. Your IDs and digests differ: they depend on the IDs you chose.

## What to notice

- **Five fields, one hash.** Change any one, the ID, the arguments, or `--physical` (try
  `python3 digest.py ~/my-heart "$ID" '{}' --physical`), and the digest is completely different.
- **Your digest and the HEART's agree** (step 2), because both hash the same canonical bytes. That is what lets a
  client, an approval screen and an authenticator all sign or check the same thing.
- **The client chose the ID**, so it knew the digest before it sent the request: a person's own risky request,
  with its proof, can be done in a single call.
- **An ID is used once** (step 3): a proof for one Action can never cover a second one, even a different request
  (here a shutdown).
- **A proof is for exactly what will happen** (step 4). Hiding `"mode": "force"` from the screen gives another
  digest, so the proof is refused.
- **Weaker methods are fenced** (step 5). `remote-site` (a monitor site with an emailed code) proves the inbox and
  trusts the site, so this device accepts it only if the owner turned it on here (`MONITOR_APPROVALS`). Ask with
  `"method": "webauthn"` and it says it cannot check that method: the template checks remote-site proofs only.

## Stop and clean up

Stop the HEART (job 1 in this terminal) and remove what Examples 1 and 2 made:

```sh
kill %1
cd ~/my-heart && rm -f heart.log heart-lifecycle.json heart-lifecycle.json.gen
```

Keep `~/my-heart` for later episodes.
