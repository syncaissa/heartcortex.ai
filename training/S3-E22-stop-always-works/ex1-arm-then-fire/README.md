# Example 1: a pallet lift, armed by two people and fired by the second

**What it shows.** The episode's forklift rule: a **hazardous** request is never carried out in one step. Approval
does not run it; it **arms** it, for a short window (30 seconds here), and then the same person, or with two
approvers the second one, **fires** it with fresh proof of presence over the same digest. You run the book's
warehouse robot simulator (`../../../warehouseRobotSimulator/`) and lift a pallet the way the episode describes:
asked by the remote operator, approved by the shift lead and the warehouse manager, refused to the first approver,
and fired by the second.

Episode: [S3-E22, Stop Always Works](../README.md).

**Prerequisites.** Python 3.8 or newer and `curl`, on Linux, macOS or WSL. One terminal. Port 43282 free.

One small helper in this folder, standard library only: [`hold-control.py`](hold-control.py). Only the robot's
control holder may ask it to move or lift, so the helper takes remote control as the operator (a person confirms
it, with the simulator's button), and keeps renewing its 1-second lease until you stop it.

**About the people.** The simulator prints one key per person. In it, `echo lead > presence.press` stands for the
shift lead's passkey tap on their own phone, and `echo owner > presence.press` for the warehouse manager's. A key
alone is a login, not a person: it can ask, but it cannot approve or fire.

## Steps

**1. Start the robot, and take control.** Open the terminal in this folder
(`training/S3-E22-stop-always-works/ex1-arm-then-fire`). Note where the repository and this folder are, then work in
a scratch folder, so the simulator's log and "button" files stay out of the repository:

```sh
export REPO="$(cd ../../.. && pwd)" EX="$(pwd)"
mkdir -p /tmp/heart-e22 && cd /tmp/heart-e22
python3 "$REPO/warehouseRobotSimulator/warehouseRobotSimulator.py" --no-monitor > sim.log 2>&1 & SIM=$!
sleep 2
python3 "$EX/hold-control.py" sim.log & OPS=$!
sleep 2
```

```text
operator: claim -> 202, destructive, waiting for a person
operator: I hold remote control, lease d5f1ab37…, renewing every 0.3 s
```

(The robot's own order runner also asks for control at start, in `sim.log`. Nobody approves it here, so it waits.)

**2. Keep the keys and a clock in variables.** Every command that moves the robot carries `Heart-Valid-Until`. For
a hazardous one it may be up to 32 seconds ahead: 2 seconds, plus the 30-second arm window. `V 32` prints that header.

```sh
API=http://127.0.0.1:43282/heart/v1
KEY=$(sed -n 's/.*owner key for private views: \([^)]*\)).*/\1/p' sim.log)
OP=$(sed -n 's/.*Remote operator key[^:]*: //p' sim.log)
LEAD=$(sed -n 's/.*Shift lead key[^:]*: //p' sim.log)
V() { python3 -c "import time,sys; print(time.strftime('Heart-Valid-Until: %Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time()+int(sys.argv[1]))))" "$1"; }
```

**3. Ask for the lift, and arm it.** Paste steps 3 and 4 without a long pause: the request is valid for 32 seconds.
The operator asks; then the shift lead and the warehouse manager approve, each with their own proof of presence.

```sh
curl -s -H "Authorization: Bearer $OP" -H "$(V 32)" -X POST -d '{"arguments":{"heightM":1.2}}' \
     $API/capabilities/robot.lift/invoke > lift.json
ID=$(python3 -c 'import json; print(json.load(open("lift.json"))["data"]["id"])')
python3 -m json.tool lift.json | grep -E '"(status|risk|physical|explanation)"'
echo lead > presence.press; sleep 1
echo owner > presence.press; sleep 1
grep -E "HEART +(approval|ARMED)" sim.log
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID | python3 -m json.tool | grep -E '"(status|armedUntil)"'
```

```text
        "status": "awaiting-approval",
        "risk": "hazardous",
        "physical": true,
        "explanation": "Hazardous: it could hurt a person. Two different people with the forklift qualification, not the one who asked, approve code D7A5AE with proof of presence. That arms it for 30 s; the second approver then fires it with fresh proof (in this simulator: echo <name> > presence.press, with name owner, operator, lead or temp)."
21:38:04 HEART approval   robot.lift: lead approved with proof of presence (1 of 2). Waiting for a second, different person
21:38:05 HEART approval   robot.lift: owner approved with proof of presence (2 of 2: two different people)
21:38:05 HEART ARMED      robot.lift {"heightM": 1.2}: armed for 30 s. Would send {"to": "lift controller", "heightM": 1.2, "move": "raise"}. Only owner may fire it, with fresh proof: POST /heart/v1/actions/770360d5-…/execute (simulator: echo owner > presence.press)
        "status": "armed",
        "armedUntil": "2026-12-14T21:38:35.885Z",
```

**4. Fire it.** The first approver tries; the manager's key alone tries; then the manager fires it with fresh proof.

```sh
curl -s -H "Authorization: Bearer $LEAD" -X POST -d '{}' $API/actions/$ID/execute | grep detail
curl -s -H "Authorization: Bearer $KEY" -X POST -d '{}' $API/actions/$ID/execute | grep detail
echo owner > presence.press; sleep 1
grep -E "HEART +(refused|FIRED)" sim.log
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID | python3 -m json.tool | grep -E '"(status|stage)"'
```

```text
 "detail": "Only the person who armed it may fire it (with two approvals, the second approver)",
 "detail": "Firing needs fresh proof of presence for this Action's digest (in this simulator: echo owner > presence.press)",
21:38:06 HEART refused    firing robot.lift by lead: 403 capability-not-allowed (only owner, who armed it, may fire it)
21:38:06 HEART FIRED      robot.lift {"heightM": 1.2} by owner, with fresh proof of presence
        "status": "succeeded",
                "stage": "accepted",
                "stage": "started",
                "stage": "completed",
```

**5. See the pallet up.**

```sh
sleep 5; curl -s -H "Authorization: Bearer $KEY" $API/properties | python3 -m json.tool | grep -A2 lift_height_m
```

```text
                "name": "org.heartaispec.demo.warehouse-robot.lift_height_m",
                "privacy": "internal",
                "value": 1.2,
```

> These outputs come from a real run. That run used a test port (`--port` on the simulator, and the same port in
> `API`, which `hold-control.py` also reads); on the default you use 43282, as above. Your times, codes, IDs and
> lease differ.

## What to notice

- **Approval armed it; it did not run it.** After two approvals the Action is `armed`, with `armedUntil` 30 seconds
  ahead and `wouldSend` saying exactly what the lift controller will get. Nothing moved until the fire.
- **Two different people, and the second one fires.** The shift lead's fire is refused (`403
  capability-not-allowed`). The two approvals had to come from two people, neither of them the operator who asked.
- **The fire needs fresh proof over the same digest.** The manager's key alone gets `403`: firing is a second
  proof of presence, not a click.
- **Stages are recorded.** `accepted` when it was armed, `started` when it was sent, `completed` when the lift was
  at its height.

## Clean up

```sh
kill $OPS; sleep 1; kill $SIM
cd / && rm -rf /tmp/heart-e22
```

`hold-control.py` prints `operator: control released` as it stops. Example 2 starts again from a fresh robot.
