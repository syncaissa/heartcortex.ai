# Example 3: the Action operations follow the Actions

**What it shows.** Rule four, the one that surprises people: any operation that changes something can create an
**Action**, in any Feature Set. So a system that offers such an operation must also offer the three Action
operations, whatever its Feature Set: list the Actions (`GET /heart/v1/actions`), read one
(`GET /heart/v1/actions/{id}`), and decide on one (`POST /heart/v1/actions/{id}/decision`). In Example 2 your Basic
HEART answered 501 to them. Here you turn on one module, `lifecycle` (restart and shutdown), and they appear, while
the Feature Set stays `basic`. Episode: [S2-E11, Three Feature Sets and Modules](../).

## Prerequisites

- Python 3.8 or newer and `curl`.
- The HEART from Example 1 in `~/my-heart-e11` (do Example 1's step 1 if you don't have it), and the same terminal.

## Steps

**1. Restart your HEART with the module on.** Stop the one from Examples 1 and 2 first (`kill %1`; skip it if none
is running). With `HEART_LIFECYCLE=1`
the template offers the `lifecycle` module, and at its first start it makes an owner key and prints it once. From
this folder:

```sh
kill %1; sleep 1
(cd ~/my-heart-e11 && HEART_LIFECYCLE=1 exec python3 heart.py 2> heart.log) &
sleep 1
cat ~/my-heart-e11/heart.log
python3 ../ex1-two-fields-in-the-card/card-fields.py
```

```text
HEART: owner key (shown once, keep it safe): kflqhU7rYaYsucu5…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
system:       org.example.my-heart
featureSet:   basic  -> Card, Pulse, Arrhythmias, Minimum Tending, Valve
modules:      lifecycle
autonomy:     level A1 (not the Feature Set)
```

Your key is different.

**2. List the Actions.** The operations are there now. They are for the owner, so without the key the answer is
401, and with it an empty list:

```sh
KEY=$(sed -n 's/.*keep it safe): //p' ~/my-heart-e11/heart.log)
API=http://127.0.0.1:43278/heart/v1
curl -s $API/actions; echo
curl -s -H "Authorization: Bearer $KEY" $API/actions; echo
```

```text
{"type": "https://heartcortex.ai/problems/unauthenticated", "title": "unauthenticated", "status": 401, "detail": "Use: Authorization: Bearer <owner key>", "code": "unauthenticated"}
{"items": [], "nextCursor": null}
```

**3. Change something: restart.** A restart is an operation that changes something, so it creates an Action. Every
changing POST needs an `Idempotency-Key`:

```sh
curl -s -X POST -H "Authorization: Bearer $KEY" -H "Idempotency-Key: restart-0001" \
  -H "Content-Type: application/json" -d '{}' $API/lifecycle/restart; echo
```

```text
{"specversion": "1.0", … "type": "heart.action", … "heartprivacy": "internal", "data": {"id": "f8097a5b-ddde-4e18-91c6-65c9367713d0", "operation": "POST /heart/v1/lifecycle/restart", "status": "running", "risk": "write", … "initiator": {"kind": "human", "id": "owner"}, …}}
```

**4. List it, read it, decide on it.** The three Action operations, after the restart:

```sh
sleep 2
ID=$(curl -s -H "Authorization: Bearer $KEY" $API/actions | python3 -c "import json,sys; print(json.load(sys.stdin)['items'][0]['data']['id'])")
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID; echo
curl -s -X POST -H "Authorization: Bearer $KEY" -H "Idempotency-Key: decide-0001" \
  -H "Content-Type: application/json" -d '{"decision": "deny"}' $API/actions/$ID/decision; echo
```

```text
{"specversion": "1.0", … "type": "heart.action", … "data": {"id": "f8097a5b-ddde-4e18-91c6-65c9367713d0", "operation": "POST /heart/v1/lifecycle/restart", "status": "succeeded", … "result": {"note": "restart done; running again"}}}
{"type": "https://heartcortex.ai/problems/conflict", "title": "conflict", "status": 409, "detail": "This Action is succeeded: it cannot be decided now", "code": "conflict"}
```

> Recorded on a test port; with the default you see 43278. Your IDs, key and times differ.

## What to notice

- **The Feature Set did not change.** The Card still says `basic`; only `modules` gained `lifecycle`. The Action
  operations came with the first operation that changes something, not with a bigger Feature Set.
- **All three answer.** List, read and decide: the decision is refused with 409 here only because this Action has
  already finished. A restart that must wait for a person would sit at `awaiting-approval`, and the owner could deny
  or cancel it with the same call.
- **A module is all or nothing.** The template offers the whole `lifecycle` module or none of it; with it off, every
  one of these paths answers 501 (Example 2).

## Stop and clean up

```sh
kill %%
rm -rf ~/my-heart-e11
```

That stops the HEART (`%%` is the job you started last) and removes the folder, with its owner key file `heart-lifecycle.json`.
