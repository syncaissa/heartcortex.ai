# Example 2: a button proves that someone is there, not who

**What it shows.** In the episode ([S6-E56: What 1.1 Adds, Part 4](../)), a clinician may arm their own clinical
request with the console's confirm button, but a fire that carries a button press is refused, and the button can
never approve an AI's proposal: a button proves that *someone* is at the device, not who, and it binds nothing to
the digest of a request the person didn't write. The medical rule (HC 21.5(2)) builds on a rule that is already
built, Part 6, HC 6.3.6(2)(d): `device-button` counts only on a person's own request.

No medical simulator exists, so you see that built rule on the warehouse robot simulator
([`warehouseRobotSimulator/`](../../../warehouseRobotSimulator/README.md)). At start, the robot's own order runner
(software, initiator `rule`) asks to take control. You press the robot's button for it, try a `device-button`
approval over the network, then use the button for a person's own claim, and approve the runner's claim with the
stand-in for a passkey over its digest.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43282 free (the simulator's default). If it is taken, add `--port 43283` and use that port below.

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. There is no robot.

## Steps

**1. Start the robot** in a scratch folder (its log is there, and the button is a file there). From this folder:

```sh
mkdir -p run && cd run
python3 ../../../../warehouseRobotSimulator/warehouseRobotSimulator.py --no-monitor > robot.log 2>&1 &
sleep 2; grep 'HEART waiting' robot.log
OWNER=$(grep 'owner key' robot.log | sed 's/.*private views: \(.*\))/\1/')
OP=$(grep 'Remote operator key' robot.log | awk '{print $NF}')
API=http://127.0.0.1:43282/heart/v1
```

```text
22:47:37 HEART waiting    POST /heart/v1/authority/claim {"kind": "autonomy", "leaseSec": 1.0, "reason": "Carry the warehouse orders"}: Taking autonomy control of the robot is destructive. Waiting for a person to confirm code C621E8 with proof of presence over its digest, in the HEART app (in this simulator: echo c621e8e7…ed02 > app.approve). The button never approves it.
```

**2. Press the robot's button for the order runner's request.**

```sh
touch button.press; sleep 2; grep 'button pressed' robot.log
```

```text
22:47:39 button pressed: POST /heart/v1/authority/claim was asked by the order-runner, not by a person: the button proves presence only for a person's own request. Approve it in the HEART app: echo c621e8e7…ed02 > app.approve
```

**3. Try the same over the network**: the owner approves with `presence` method `device-button`.

```sh
ID=$(curl -s -H "Authorization: Bearer $OWNER" $API/actions \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["data"]["id"])')
curl -s -H "Authorization: Bearer $OWNER" -X POST \
  -d '{"decision":"approve","presence":{"method":"device-button"}}' \
  $API/actions/$ID/decision | grep -E '"status"|"code"'
```

```text
 "status": 403,
 "code": "presence-required"
```

**4. Now a person's own request.** The remote operator claims control, and the button approves it:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $OP" -X POST \
  -d '{"kind":"remote","leaseSec":1,"reason":"my own claim"}' $API/authority/claim
touch button.press; sleep 2; grep 'HEART control' robot.log
```

```text
202
22:47:41 HEART control    claimed by operator (remote, 1 s lease)
22:47:42 HEART control    The remote control lease ran out without a renewal: the controller was asked to hold (Held position at dock (0.0, 0.0): stopped, brakes on, waiting for a new holder)
```

Nobody renews the 1-second lease here, so the robot holds at once: that is the lease doing its job.

**5. Approve the runner's claim over its digest** (`app.approve` stands for a passkey in the HEART app):

```sh
DIGEST=$(grep -o 'echo [0-9a-f]* > app.approve' robot.log | head -n 1 | awk '{print $2}')
echo $DIGEST > app.approve; sleep 2; grep 'HEART control' robot.log | tail -n 1
```

```text
22:47:43 HEART control    claimed by order-runner (autonomy, 1 s lease)
```

**6. Who approved what, and how.**

```sh
curl -s -H "Authorization: Bearer $OWNER" $API/actions | python3 -c '
import json, sys
for a in json.load(sys.stdin)["items"]:
    d = a["data"]
    print(d["initiator"]["kind"], d["initiator"]["id"], d["status"], d["decision"]["presenceMethod"])'
```

```text
human operator succeeded device-button
rule order-runner succeeded webauthn
```

> Recorded on a test port (`--port 44660`, and `API=http://127.0.0.1:44660/heart/v1`); with the default you use
> 43282. Your keys, codes, digests, IDs and times differ.

## What to notice

- **The button never approved software's request**, whether pressed on the robot (step 2) or claimed over the
  network (step 3, `403 presence-required`). The press proves that someone is at the robot, not who, and it
  carries nothing about the digest of a request that person didn't write.
- **It did approve a person's own request** (step 4): the one who asked is the one who pressed, so who and what
  are already known.
- **Another's request needs proof over its digest** (step 5): the record says `webauthn`, the passkey method.
- **The record is honest**: the decisions show `device-button` and `webauthn`, the method actually used.
- **In the clinic, 1.1 tightens this further** (HC 21.5(2), specified, not built): the button may arm only the
  clinician's own clinical request, and *firing* takes a passkey over the digest from the same operator; a fire
  with a button press is `403 presence-required`, and phone, remote-site or fleet proofs are refused even for
  arming. See [Example 1](../ex1-two-medical-profiles/), step 2.

## Stop and clean up

```sh
kill %1
cd .. && rm -rf run
```

`kill %1` stops the simulator (job 1 in this terminal). Check with `jobs`: nothing should be listed. Removing `run`
deletes its log, its `button.press` and `app.approve`, and its leftover `heart.sock`.
