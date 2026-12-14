# Example 2: checked at arming, again at firing, and only for 30 seconds

**What it shows.** The rest of the forklift rule from the episode. A hazardous command's **preconditions** ("nobody
in the zone", "speed is zero") are read from the robot at the moment it is armed, and again at the moment it is
fired. A reading that **cannot be read** never counts as safe. A command can be **hazardous only while a check
holds** (`riskWhen`): driving is hazardous while a person is within 3 m. And if nobody fires in time, the arm window
closes: **miss the window, and it expires**.

Episode: [S3-E22, Stop Always Works](../README.md).

**Prerequisites.** [Example 1](../ex1-arm-then-fire/) read (this example uses its `hold-control.py`), and nothing
still running from it. Python 3.8 or newer and `curl`. One terminal. Port 43282 free. About two minutes: step 6
waits 31 seconds on purpose.

**About the person.** `echo 2 > person.at` puts a simulated picker 2 m from the robot, `echo unknown > person.at`
makes the scanner's reading unreadable, and `echo none > person.at` sends the picker away. `echo lead` and
`echo owner > presence.press` stand for the shift lead's and the warehouse manager's passkey taps, as in Example 1.

## Steps

**1. Start a fresh robot, and take control.** From this folder
(`training/S3-E22-stop-always-works/ex2-checked-at-the-moment`):

```sh
export REPO="$(cd ../../.. && pwd)" EX="$(pwd)"
mkdir -p /tmp/heart-e22 && cd /tmp/heart-e22
python3 "$REPO/warehouseRobotSimulator/warehouseRobotSimulator.py" --no-monitor > sim.log 2>&1 & SIM=$!
sleep 2
python3 "$EX/../ex1-arm-then-fire/hold-control.py" sim.log & OPS=$!
sleep 2
```

```text
operator: claim -> 202, destructive, waiting for a person
operator: I hold remote control, lease 63e3dd1c…, renewing every 0.3 s
```

**2. Keys, the clock, and a short `lift` helper** that asks for the lift as the operator and prints the Action's id:

```sh
API=http://127.0.0.1:43282/heart/v1
KEY=$(sed -n 's/.*owner key for private views: \([^)]*\)).*/\1/p' sim.log)
OP=$(sed -n 's/.*Remote operator key[^:]*: //p' sim.log)
V() { python3 -c "import time,sys; print(time.strftime('Heart-Valid-Until: %Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time()+int(sys.argv[1]))))" "$1"; }
lift() { curl -s -H "Authorization: Bearer $OP" -H "$(V 32)" -X POST -d '{"arguments":{"heightM":1.2}}' \
     $API/capabilities/robot.lift/invoke | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["id"])'; }
```

**3. A picker walks in before it is armed.** Both people approve, but the precondition is read at arming:

```sh
echo 2 > person.at; sleep 1
ID=$(lift)
echo lead > presence.press; sleep 1
echo owner > presence.press; sleep 1
grep -E "HEART +refused|world: person" sim.log
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID | python3 -m json.tool | grep -E '"(status|stage|code)"'
```

```text
21:38:54 world: person.at: a person stands 2 m from the robot
21:38:56 HEART refused    robot.lift: not armed, 409 precondition-failed: people_in_zone == 0 (read: 1)
        "status": "refused",
                "stage": "failed",
                "code": "precondition-failed"
```

**4. Armed with nobody there, then the reading is lost before the fire.** It is read again at firing:

```sh
echo none > person.at; sleep 1
ID=$(lift)
echo lead > presence.press; sleep 1
echo owner > presence.press; sleep 1
echo unknown > person.at; sleep 1
echo owner > presence.press; sleep 1
grep -E "HEART +(ARMED|refused)|world: person" sim.log | tail -n 3
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID | python3 -m json.tool | grep -E '"(status|stage|code)"'
```

```text
21:38:59 HEART ARMED      robot.lift {"heightM": 1.2}: armed for 30 s. Would send {"to": "lift controller", "heightM": 1.2, "move": "raise"}. Only owner may fire it, with fresh proof: POST /heart/v1/actions/1ea8da8b-…/execute (simulator: echo owner > presence.press)
21:39:00 world: person.at: the scanner reading cannot be read
21:39:01 HEART refused    firing robot.lift by owner: 409 precondition-failed: people_in_zone == 0 (read: nothing, it cannot be read). Nothing was sent
        "status": "failed",
                "stage": "accepted",
                "stage": "failed",
                "code": "precondition-failed"
```

**5. The same drive, two risks.** With the reading still unreadable, a slow drive is hazardous; cancel it. With
nobody near, a drive is a plain write and runs at once:

```sh
curl -s -H "Authorization: Bearer $OP" -H "$(V 2)" -X POST -d '{"arguments":{"direction":"east","speed":0.5}}' \
     $API/capabilities/robot.drive/invoke > drive.json
python3 -m json.tool drive.json | grep -E '"(status|risk)"'
D=$(python3 -c 'import json; print(json.load(open("drive.json"))["data"]["id"])')
curl -s -H "Authorization: Bearer $OP" -X POST -d '{"decision":"cancel"}' $API/actions/$D/decision | python3 -m json.tool | grep '"status"'
echo none > person.at; sleep 1
curl -s -H "Authorization: Bearer $OP" -H "$(V 2)" -X POST -d '{"arguments":{"direction":"east","speed":0}}' \
     $API/capabilities/robot.drive/invoke | python3 -m json.tool | grep -E '"(status|risk)"'
```

```text
        "status": "awaiting-approval",
        "risk": "hazardous",
        "status": "cancelled",
        "status": "succeeded",
        "risk": "write",
```

**6. Miss the window.** Arm a lift, wait 31 seconds, then try to fire it:

```sh
ID=$(lift)
echo lead > presence.press; sleep 1
echo owner > presence.press; sleep 31
curl -s -H "Authorization: Bearer $KEY" -X POST -d '{}' $API/actions/$ID/execute | grep detail
grep -E "HEART +lapsed" sim.log
curl -s -H "Authorization: Bearer $KEY" $API/actions/$ID | python3 -m json.tool | grep -E '"(status|stage|code)"'
```

```text
 "detail": "The arm window ended at 2026-12-14T21:39:34.725Z: nothing was sent. Ask again: a new request, new approvals.",
21:39:34 HEART lapsed     robot.lift {"heightM": 1.2}: not fired within 30 s. Nothing was sent; it would need a new request and new approvals
        "status": "expired",
                "stage": "accepted",
                "stage": "failed",
                "code": "arm-expired"
```

> These outputs come from a real run. That run used a test port (`--port` on the simulator, and the same port in
> `API`, which `hold-control.py` also reads); on the default you use 43282, as above. Your times and IDs differ.

## What to notice

- **Two approvals are not enough when the moment is wrong.** In step 3 both people approved, and the lift was
  still never armed: the HEART read `people_in_zone` at that moment and got 1. The Action ends `refused`.
- **Firing reads the robot again.** In step 4 the lift was armed, but at the fire the scanner could not be read,
  and that counts as a person there. The Action ends `failed`, and `Nothing was sent`.
- **Risk can depend on the moment.** The same `robot.drive` was `hazardous` while the reading was unknown, and a
  plain `write` with nobody near (`riskWhen` in the robot's Card).
- **Miss the window, and it expires.** After 30 seconds the armed lift lapsed by itself (`expired`, `409
  arm-expired`). A late fire sends nothing; it needs a new request and new approvals.
- **These checks are not the safety function.** The robot's own scanner and its protective stop stay outside the
  HEART and always have the last word.

## Clean up

```sh
kill $OPS; sleep 1; kill $SIM
cd / && rm -rf /tmp/heart-e22
```
