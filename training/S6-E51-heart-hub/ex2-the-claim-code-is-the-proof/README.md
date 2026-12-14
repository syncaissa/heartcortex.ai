# Example 2: the claim code is the proof

**What it shows.** In [S6-E51: HEART Hub](../) five rules bind every monitor site when an owner registers a device.
Here you play the stranger, against your own Hub from Example 1, and watch two of them hold:

- **Five tries an hour** (HC 13.4(2)): after five wrong claim codes for one device, the site refuses every code for
  that device for an hour, *the right one included*.
- **Nothing given away** (HC 13.4(3)): a wrong code, and an attempt on a device that already has an owner, get the
  same answer. A second account that types your device's real claim code learns nothing.

[`new_device.py`](new_device.py) is a tiny stand-in device for the spare: it makes the three random values (a 64-bit
device ID, a 100-bit claim code, a 256-bit device key) from the operating system's cryptographic random source,
says hello with only the ID and two SHA-256 hashes, and keeps the values in a file only you can read. It does what
[`iot-examples/micropython_sensor.py`](../../../iot-examples/micropython_sensor.py) does at its first start, with
the standard library only.

## Prerequisites

- [Example 1](../ex1-report-out-to-your-own-hub/) done, in the same terminal: your Hub running, signed in as
  `you@example.org` (`~/my-hub/me.jar`), and your HEART registered (its values are in `~/my-heart/heart-monitor.json`).
- Python 3.8 or newer, and `curl`.

## Steps

Start in this folder.

**1. A spare device says hello.** Nobody has registered it yet.

```sh
EX=$PWD
cd ~/my-hub
HUB=http://127.0.0.1:8787
python3 "$EX/new_device.py" $HUB spare.json
SPARE=$(python3 -c 'import json; print(json.load(open("spare.json"))["id"])')
SPARE_CLAIM=$(python3 -c 'import json; print(json.load(open("spare.json"))["claim"])')
```

```text
hello answered 201. Device ID 06862e5f6efd139a, claim code Y7A0K-60J4X-VRZ53-RGWHR (kept in spare.json)
```

**2. Five wrong claim codes.** `grep` picks the site's message out of the page it sends back, and `uniq -c` counts
the identical answers.

```sh
for i in 1 2 3 4 5; do
  curl -s -b me.jar -H "Origin: $HUB" -d id=$SPARE -d code=AAAAA-AAAAA-AAAAA-AAAAA $HUB/register \
    | grep -oE '(That device|Too many)[^.]*'
done | uniq -c
```

```text
      5 That device ID and claim code do not match a device waiting to be registered
```

**3. Now the right code.** It is refused too:

```sh
curl -s -b me.jar -H "Origin: $HUB" -d id=$SPARE -d code=$SPARE_CLAIM $HUB/register \
  | grep -oE '(That device|Too many)[^.]*'
```

```text
Too many wrong codes for this device
```

The full message says "Try again in an hour." After that hour, the right code registers it.

**4. A stranger signs in,** as a second account, with its own cookie file:

```sh
curl -s -c stranger.jar -H "Origin: $HUB" -d email=stranger@example.org $HUB/login -o /dev/null
sleep 1
CODE=$(sed -n 's/^--- email to stranger@example.org: \([0-9]\{6\}\) .*/\1/p' hub.log | tail -n 1)
curl -s -c stranger.jar -b stranger.jar -H "Origin: $HUB" -d email=stranger@example.org -d code=$CODE \
  $HUB/login/verify -o /dev/null -w "%{http_code}\n"
```

```text
303
```

**5. The stranger tries your device, with its real claim code,** then a device ID that doesn't exist, then your
device's page:

```sh
MON=~/my-heart/heart-monitor.json
ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' $MON)
CLAIM=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["claimCode"])' $MON)
curl -s -b stranger.jar -H "Origin: $HUB" -d id=$ID -d code=$CLAIM $HUB/register \
  | grep -oE '(That device|Too many)[^.]*'
curl -s -b stranger.jar -H "Origin: $HUB" -d id=0123456789abcdef -d code=$CLAIM $HUB/register \
  | grep -oE '(That device|Too many)[^.]*'
curl -s -b stranger.jar $HUB/v1/devices/$ID; echo
```

```text
That device ID and claim code do not match a device waiting to be registered
That device ID and claim code do not match a device waiting to be registered
{"type":"https://heartcortex.ai/problems/not-found","title":"not found","status":404,"code":"not-found","detail":"No such device"}
```

> Recorded on test port 44510 for the Hub. With the default you see 8787. Your device IDs, claim codes and sign-in
> codes differ.

## What to notice

- **Even the right code is refused,** once five wrong ones have been tried. A stranger who never saw the device gets
  five guesses an hour at 100 random bits: no realistic hope. The owner, who holds the device, just waits an hour.
- **One answer for every "no".** A wrong code (step 2), the real code for a device that already has an owner, and a
  device that doesn't exist (step 5) all get the same sentence. So a stranger can't learn whether a device exists, or
  that someone owns it.
- **One owner.** Your HEART still belongs to `you@example.org`. To the stranger its page doesn't exist, even though
  the stranger typed its real claim code.
- **Only hashes left the spare.** `new_device.py` sent the ID and two SHA-256 hashes. The Hub compares the hash of
  what you type with the one from the hello; it never stores, shows or sends a claim code.

## Stop and clean up

Going on to Example 3? Leave everything running and stay in `~/my-hub`. Otherwise, clean up as at the end of
[Example 1](../ex1-report-out-to-your-own-hub/#stop-and-clean-up): that also deletes `spare.json` and
`stranger.jar`, which are in `~/my-hub`.
