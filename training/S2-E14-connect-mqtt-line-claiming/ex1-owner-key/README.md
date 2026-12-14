# Example 1: your owner key, shown once and kept as a hash

**What it shows.** A thermostat or a birdhouse camera has no login service, so a small system below HEART Connected
may log its owner in with one **owner key**, under seven rules (Part 4, HC 4.6.6). The episode lists them: made at
first start from a strong random source; shown once, only at the device; never sent anywhere; kept only as a hash;
its holder is the owner; replaced at the device when ownership changes, the old key stopping at once; and never
accepted from Connected up. Here you watch your own HEART follow them.

Your HEART is the Python template from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/).
With `HEART_LIFECYCLE=1` it offers restart and shutdown, and to log the owner in for them it makes an owner key.
[`owner_key.py`](owner_key.py) is a small helper that looks inside the file where the HEART keeps it, and removes the
stored hash when you want a new key (the template's own way: "remove ownerKeySha256 from that file and restart").

Episode: [S2-E14, Five Ways to Connect, Part 2](../README.md).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- Port 43278 free.
- A **fresh** my-heart. If you already have `~/my-heart`, move it aside first (`mv ~/my-heart ~/my-heart.old`).

## Steps

**1. Make a fresh HEART.** From this folder:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
EX=$(pwd)
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
Run it:  cd ~/my-heart && python3 heart.py
```

(Your own home folder is printed where this shows `~`.)

**2. Start it with the owner key on.** Its messages go to `heart.log`, so you can pick the key up from there.

```sh
cd ~/my-heart
HEART_LIFECYCLE=1 python3 heart.py 2> heart.log &
cat heart.log
```

```text
HEART: owner key (shown once, keep it safe): vZgqIAsTvzE02aUaEK2z_toAYK1kdFuwY7sfK9ItOFk
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

This console is "the device" here: the one place the key is ever shown. Keep it in a variable:

```sh
KEY=$(sed -n 's/.*keep it safe): //p' heart.log)
```

**3. Look at what the HEART kept.**

```sh
python3 "$EX/owner_key.py" check "$KEY"
```

```text
heart-lifecycle.json keeps: ownerKeySha256 578e4bfda56aaf9f…
SHA-256 of the key you hold:      578e4bfda56aaf9f…
they match: yes
the key itself is in the file: no
```

**4. Ask as anyone, then as the owner.** Define the address once:

```sh
API=http://127.0.0.1:43278/heart/v1
curl -s $API/lifecycle
```

```text
{… "type": "heart.lifecycle", … "heartprivacy": "public", "data": {"phase": "running"}}
```

```sh
curl -s -H "Authorization: Bearer $KEY" $API/lifecycle
```

```text
{… "type": "heart.lifecycle", … "heartprivacy": "internal", "data": {"phase": "running", "allowed": ["restart", "shutdown"], "since": "2026-12-14T21:25:03Z", "wakeSources": ["local"]}}
```

A wrong key, and the right one, on the owner-only list of Actions:

```sh
curl -s -H "Authorization: Bearer not-the-key" $API/actions
```

```text
{"type": "https://heartcortex.ai/problems/unauthenticated", "title": "unauthenticated", "status": 401, "detail": "Use: Authorization: Bearer <owner key>", "code": "unauthenticated"}
```

```sh
curl -s -H "Authorization: Bearer $KEY" $API/actions
```

```text
{"items": [], "nextCursor": null}
```

**5. Restart it: the key is not shown again.**

```sh
kill $!
HEART_LIFECYCLE=1 python3 heart.py 2> heart.log &
cat heart.log
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $KEY" $API/actions
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
200
```

No key line this time, and your key still works: it was made once and is checked against the stored hash.

**6. Replace it.** Stop the HEART, remove the stored hash, and start again:

```sh
kill $!
python3 "$EX/owner_key.py" forget
HEART_LIFECYCLE=1 python3 heart.py 2> heart.log &
cat heart.log
```

```text
ownerKeySha256 removed from heart-lifecycle.json: the next start makes a new owner key, and the old one stops
HEART: owner key (shown once, keep it safe): kP2NEMzxSRzjCBH6mlP3XXHd8hFGDEwmqKlsXcjANBw
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

```sh
NEW=$(sed -n 's/.*keep it safe): //p' heart.log)
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $KEY" $API/actions
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $NEW" $API/actions
```

```text
401
200
```

> These outputs come from a real run. That run used a test port, so its `listening` lines showed that port; on the
> default you see 43278, as above. Your keys, hashes, IDs and times differ.

## What to notice

- **Shown once, only at the device.** The key appears on the HEART's own console at first start, and never again,
  not after a restart. The HEART sends it nowhere: `MONITOR` is off, and it listens only on 127.0.0.1.
- **Kept only as a hash.** `heart-lifecycle.json` holds the SHA-256 of the key, not the key. Whoever reads that file
  still cannot log in. The HEART compares a presented key by its hash, in constant time.
- **The holder is the owner.** With the key, the same `GET /heart/v1/lifecycle` answers `internal` with what the
  owner may do; without it, only the public `phase`. The Actions list answers `401 unauthenticated` to anyone else.
- **Replaced, the old key stops at once.** After `forget` and a restart, the old key gets `401` and only the new one
  works.
- **Only below Connected.** Your Card says `"featureSet": "basic"`. A system that states Connected or Full refuses
  every owner key and uses tokens instead.
- **On this one machine.** The key goes as `Authorization: Bearer`, without a key binding: the one exception to the
  binding rule, allowed only over TLS or a link that never leaves the machine, as here.

## Stop and clean up

```sh
kill $!
rm -f heart.log heart-lifecycle.json heart-lifecycle.json.gen
```

That stops the HEART and removes the owner key's hash with the log. Keep `~/my-heart` itself for later episodes,
or remove it with `rm -rf ~/my-heart` (and move `~/my-heart.old` back if you had one).
