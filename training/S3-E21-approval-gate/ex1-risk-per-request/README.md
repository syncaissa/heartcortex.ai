# Example 1: same operation, different risk

**What it shows.** In [S3-E21](../README.md), every change passes one gate, and the risk is declared by the
operation, never by the caller. A restart is **write**. A forced restart is **destructive**, because it skips saving
state: an option can only raise a risk, never lower it. A destructive action needs a person who is really present,
and a login token cannot prove that, so without a proof the answer is **403 `presence-required`**.

Your own program's HEART shows this. The Python template
([`../../../heart-templates/templates/python/heart.py`](../../../heart-templates/templates/python/heart.py)) offers
restart and shutdown when you set `HEART_LIFECYCLE=1` (API Standard 13.2 rule 3). It makes an owner key once and
shows it once. Then:

| Request | Risk | Why |
|---|---|---|
| `POST /heart/v1/lifecycle/restart` `{}` | write | a graceful restart: the product finishes or saves its work first |
| the same, with `"mode": "force"` | destructive | it skips saving state |
| `POST /heart/v1/lifecycle/shutdown` `{}` | destructive | `WAKE_SOURCES` is `["local"]`: only a person at the machine can start it again |

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- A **fresh my-heart** and port 43278 free. From
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s folder:

  ```sh
  sh start.sh ~/my-heart
  ```

## Steps

**1. Start your HEART with restart and shutdown on.** The owner key goes to `heart.log`, so you can read it there:

```sh
cd ~/my-heart
HEART_LIFECYCLE=1 python3 heart.py 2> heart.log &
sleep 1
cat heart.log
```

```text
HEART: owner key (shown once, keep it safe): LLxeeZW1…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Your key differs. The HEART keeps only its SHA-256, in `heart-lifecycle.json`, so it is never shown again.

**2. Keep the key in this terminal, and make a small helper.** Every POST that changes something needs the owner
key and an `Idempotency-Key` header (a repeat with the same key runs nothing). `post` sends both, with a new
Idempotency-Key each time:

```sh
KEY=$(sed -n 's/.*keep it safe): //p' heart.log)
API=http://127.0.0.1:43278/heart/v1
post() { curl -s -X POST -H "Authorization: Bearer $KEY" -H "Idempotency-Key: $(python3 -c 'import uuid; print(uuid.uuid4())')" -d "$2" "$API/$1"; echo; }
```

**3. A restart: write, so it runs.**

```sh
post lifecycle/restart '{}'
```

```text
{"specversion": "1.0", … "type": "heart.action", … "heartprivacy": "internal", "data": {"id": "937888d1-a9f2-4cd5-90ac-61db9c58b5ed", "operation": "POST /heart/v1/lifecycle/restart", "status": "running", "risk": "write", "physical": false, "digest": "03a95e2b59aa839a8c87e463487111477ead9ee7bdadeac34dd29d452bf6e1e8", … "initiator": {"kind": "human", "id": "owner"}, "arguments": {}, …}}
```

The program starts itself again in place. After a second or two:

```sh
tail -n 1 heart.log
curl -s -H "Authorization: Bearer $KEY" "$API/actions?limit=1"
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
{"items": [{… "type": "heart.action", … "data": {"id": "937888d1-a9f2-4cd5-90ac-61db9c58b5ed", … "status": "succeeded", "risk": "write", … "result": {"note": "restart done; running again"}}}], "nextCursor": null}
```

**4. The same restart, one option more: destructive.**

```sh
post lifecycle/restart '{"mode": "force"}'
```

```text
{"type": "https://heartcortex.ai/problems/presence-required", "title": "presence required", "status": 403, "detail": "A force restart needs a person's proof of presence. Send actionId and presence with the request (method remote-site), or do it at the device, or turn on MONITOR_APPROVALS, with the monitor on, so the owner is asked on the monitor site.", "code": "presence-required"}
```

**5. A shutdown that only a person can undo: destructive too.**

```sh
post lifecycle/shutdown '{}'
```

```text
{"type": "https://heartcortex.ai/problems/presence-required", "title": "presence required", "status": 403, "detail": "A shutdown needs a person's proof of presence. Send actionId and presence with the request (method remote-site), or do it at the device, or turn on MONITOR_APPROVALS, with the monitor on, so the owner is asked on the monitor site.", "code": "presence-required"}
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above. Your key, IDs, digests and times differ.

## What to notice

- **The caller holds the owner key, and that is not enough.** The key says which account is calling: the Action's
  `initiator` is `{"kind": "human", "id": "owner"}`. It cannot say a person is there, so a destructive request
  without a proof is refused at once, with 403 `presence-required`.
- **The risk comes from the operation and its options, not from the caller.** You never said "this is write"; the
  HEART worked it out: `"mode": "force"` turned the same restart into a destructive one.
- **Every Action carries its digest.** The restart's Action shows `digest`: the SHA-256 of exactly what it did.
  Example 2 computes it by hand.
- **Refused, not left waiting.** The template could hold the request for the owner's approval on a monitor site
  (`MONITOR_APPROVALS`). With that off, nobody would be asked, so it refuses at once instead of waiting 24 hours
  in silence.

## Stop and clean up

Going on to Example 2? Keep this terminal and the HEART running: Example 2 uses `KEY`, `API` and `post`.

Otherwise stop the HEART (job 1 in this terminal) and remove what this example made:

```sh
kill %1
rm -f heart.log heart-lifecycle.json heart-lifecycle.json.gen
```

`heart-lifecycle.json` holds the owner key's hash and the Actions; remove it and its `.gen` file together, and the
next start with `HEART_LIFECYCLE=1` makes and shows a new key. Keep `~/my-heart` for later episodes.
