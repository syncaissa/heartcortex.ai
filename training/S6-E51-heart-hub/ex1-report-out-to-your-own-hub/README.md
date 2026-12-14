# Example 1: report out to your own Hub

**What it shows.** In [S6-E51: HEART Hub](../) the device reports *outward* to a monitor site, and its owner watches
it there. The public site is heartcortex.ai, but its code is open and anyone may run their own. Here you run your own
Hub on your own machine (the book's "Way A": `ownMonitorServer/server.mjs`, the same Worker file as the public site,
on Node), point your own program's HEART at it, and see the episode's rules hold:

- the hello carries only hashes: the Hub's data file has the **hash** of your claim code, and not the code;
- nothing is shown before you register the device with its claim code;
- once registered, the page is **private**: signed out, it looks exactly like a device that doesn't exist.

Nothing leaves your machine. The Hub listens on `127.0.0.1` only, prints its sign-in emails on its own console, and
your HEART talks to it over loopback.

## Prerequisites

- Python 3.8 or newer, `curl`, and **Node 20 or newer** (`node --version`). Nothing is installed: no packages, no
  database.
- The repository cloned (see [the training README](../../README.md)).
- A fresh HEART from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) (step 1
  below makes it). If you already have `~/my-heart` from earlier episodes, give `start.sh` and the steps below a new
  folder, such as `~/my-heart-e51`, instead.
- Ports 8787 (the Hub) and 43278 (your HEART) free.

## Steps

Run the steps in one terminal, starting in this folder. The Hub and your HEART run in the background of that
terminal, and their output goes to `hub.log` and `heart.log` in a new folder, `~/my-hub`.

**1. Make a fresh HEART.**

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in …/my-heart/heart.py. Its CHANGE lines now read:
…
```

**2. Start your own Hub,** with its data (and its secrets) in `~/my-hub/data`, not inside the repository. The
`--port` is written out because the server otherwise takes a `PORT` variable from your environment, if one is set:

```sh
REPO=$(cd ../../.. && pwd)
mkdir -p ~/my-hub && cd ~/my-hub
node "$REPO/ownMonitorServer/server.mjs" --port 8787 --data ~/my-hub/data > hub.log 2>&1 &
echo $! > hub.pid
sleep 2; cat hub.log
```

```text
HEART Monitor on http://127.0.0.1:8787  (listening on 127.0.0.1:8787, data in …/my-hub/data, email: console)
Point devices at it: HEART_MONITOR_URL=http://127.0.0.1:8787 (Python templates), CONFIG_HEART_MONITOR_URL (ESP32), --monitor-url (simulators)
```

You can also open `http://127.0.0.1:8787/monitor` in a browser: it is the same site as heartcortex.ai/monitor. The
steps below use `curl` instead, so you can see each answer.

**3. Sign in as the owner.** The Hub emails a six-digit code; with `--email console` (the default) the "email" is
printed in `hub.log`. The `Origin` header is there because the site checks that every form comes from the site
itself. The cookie goes in `me.jar`.

```sh
HUB=http://127.0.0.1:8787
curl -s -c me.jar -H "Origin: $HUB" -d email=you@example.org $HUB/login -o /dev/null
sleep 1; grep "is your HEART Hub code" hub.log
CODE=$(sed -n 's/^--- email to you@example.org: \([0-9]\{6\}\) .*/\1/p' hub.log | tail -n 1)
curl -s -c me.jar -b me.jar -H "Origin: $HUB" -d email=you@example.org -d code=$CODE \
  $HUB/login/verify -o /dev/null -w "%{http_code}\n"
```

```text
--- email to you@example.org: 116674 is your HEART Hub code
303
```

`303` is the redirect to your devices: you are signed in.

**4. Start your HEART, reporting to your Hub.** `HEART_MONITOR_URL` turns the template's monitor on and points it
at your Hub (the template's `MONITOR` line stays `False`). At its first start it makes its three random values,
keeps them in `~/my-heart/heart-monitor.json`, and says hello.

```sh
(cd ~/my-heart && HEART_MONITOR_URL=$HUB exec python3 heart.py) > heart.log 2>&1 &
echo $! > heart.pid
sleep 3; cat heart.log
```

```text
HEART Monitor: register this device at http://127.0.0.1:8787/register?id=9f56fe879428bd3f with claim code XVD2E-X0RWP-TTHCQ-E2KF1
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**5. What did the Hub keep from the hello?** Read the device ID and the claim code from the device's own file, look
for the claim code in the Hub's data file, and compare its SHA-256 (of `heart-claim:` and the code) with what the
Hub stored. Then ask the Hub about the device, before anyone has registered it.

```sh
MON=~/my-heart/heart-monitor.json
ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' $MON)
CLAIM=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["claimCode"])' $MON)
grep -c "$CLAIM" data/monitor.json
python3 -c 'import hashlib,sys; print(hashlib.sha256(("heart-claim:"+sys.argv[1]).encode()).hexdigest())' "$CLAIM"
grep -o '"claim_hash":"[0-9a-f]*"' data/monitor.json
curl -s $HUB/v1/devices/$ID; echo
```

```text
0
894f5b7240c4f8494516e899c70c8d305f508e58242976c90bc4e9efcde77c6f
"claim_hash":"894f5b7240c4f8494516e899c70c8d305f508e58242976c90bc4e9efcde77c6f"
{"type":"https://heartcortex.ai/problems/not-found","title":"not found","status":404,"code":"not-found","detail":"No such device"}
```

**6. Register it,** with the device ID and the claim code, as you would type them on the "Register a device" page:

```sh
curl -s -b me.jar -H "Origin: $HUB" -d id=$ID -d code=$CLAIM -d name="My HEART" $HUB/register \
  -o /dev/null -w "%{http_code} %{redirect_url}\n"
```

```text
303 http://127.0.0.1:8787/device/9f56fe879428bd3f
```

**7. Restart your HEART, and look at its page.** Before you registered it, the Hub answered each report with
`202` and `nextSec: 300` (nothing stored, come back in five minutes). Restarting makes it say hello and report at
once. It keeps the same three values: there is no new "register" line.

```sh
kill $(cat heart.pid); sleep 1
(cd ~/my-heart && HEART_MONITOR_URL=$HUB exec python3 heart.py) > heart.log 2>&1 &
echo $! > heart.pid
sleep 3; cat heart.log
curl -s -b me.jar $HUB/v1/devices/$ID; echo
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
{"id":"9f56fe879428bd3f","name":"My HEART","status":"healthy","lastSeen":"2026-12-14T22:39:58.565Z","intervalSec":30,"template":"heart/embeddedstandard/python/v1.2611.6","alerts":[]}
```

**8. Signed out, the page is not there.** The same question without your cookie, then for a device ID nobody has:

```sh
curl -s $HUB/v1/devices/$ID; echo
curl -s $HUB/v1/devices/0123456789abcdef; echo
```

```text
{"type":"https://heartcortex.ai/problems/not-found","title":"not found","status":404,"code":"not-found","detail":"No such device"}
{"type":"https://heartcortex.ai/problems/not-found","title":"not found","status":404,"code":"not-found","detail":"No such device"}
```

> Recorded on test ports, 44510 for the Hub (`--port 44510`) and 44610 for the HEART (`PORT=44610` for
> `start.sh`). With the defaults you see 8787 and 43278, as above. Your device ID, claim code, sign-in code, hash
> and times differ, and the two lines of `heart.log` in step 4 may come in either order.

## What to notice

- **The device opened every connection.** Your HEART called the Hub (hello, then reports); the Hub never called your
  HEART, and it doesn't even know its port. That is the reversed direction of the episode: it works from behind any
  router.
- **The site never sees either secret.** The claim code is nowhere in the Hub's data file: only its SHA-256 is
  (`claim_hash`), and the device key is kept the same way (`key_hash`). A stolen data file can't be used to register
  the device or to report as it.
- **Holding the device is the proof.** The claim code came from the device's own console (step 4). Nothing else
  would have registered it.
- **An unshared page and a missing one look the same.** Step 8's two answers are identical, so a stranger can't even
  learn that your device exists.
- **The template's own rule.** Your HEART refuses a monitor site without `https://`, except on the same machine
  (`127.0.0.1`), because each report carries its key. For devices on a network, put HTTPS in front of your Hub, as
  [`ownMonitorServer/README.md`](../../../ownMonitorServer/README.md) shows.

## Stop and clean up

Going on to Example 2? Leave everything running and stay in `~/my-hub`. Otherwise:

```sh
kill $(cat heart.pid) $(cat hub.pid)
rm ~/my-heart/heart-monitor.json
cd ~ && rm -rf ~/my-hub
```

That stops your HEART and the Hub, deletes the Hub's data, keys and logs, and deletes your HEART's monitor identity.
Delete that file whenever you stop using a Hub: it also holds this Hub's public key, pinned at the first hello, and
a decision signed by any other Hub would fail your HEART's check.
