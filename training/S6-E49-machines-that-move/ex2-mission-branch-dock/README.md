# Example 2: a pallet mission, and a picker who walks in

**What it shows.** In the episode ([S6-E49: Machines That Move](../)), planned work becomes a mission: the book's
pallet order ORD-0015 goes to aisle 3, lifts the pallet and goes to the dock. The whole plan is checked, simulated on
the machine's twin and approved once. But the lift is hazardous, so it still waits for two people to arm and fire it,
and its precondition "nobody in the zone" is read live. If a picker walks in, the precondition fails and the mission
follows `branch:dock`: the robot goes back without the pallet.

Here you run that mission on the repository's warehouse robot simulator
([`warehouseRobotSimulator/`](../../../warehouseRobotSimulator/README.md)). [`mission.py`](mission.py) prints the
book's listing, with an `endsBy` 10 minutes from now.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43282 free. If it is taken, add `--port 43283` (or any free port) to the simulator and use that port below.
- If you did Example 1, stop its simulator first.

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. There is no robot.

## Steps

**1. Start the robot** in a scratch folder (its button, its people and its log are files there). From this folder:

```sh
SIM="$PWD/../../../warehouseRobotSimulator/warehouseRobotSimulator.py"
HERE="$PWD"
mkdir -p ~/robot-try && cd ~/robot-try
python3 "$SIM" --no-monitor > sim.log 2>&1 &
sleep 2
OP=$(sed -n 's/.*Remote operator key[^:]*: //p' sim.log)
O="Authorization: Bearer $OP"
API=http://127.0.0.1:43282/heart/v1
```

**2. Upload the plan, and approve it once.** The remote operator uploads it. One destructive Action covers every
step, through one digest; a person confirms it with the robot's button.

```sh
python3 "$HERE/mission.py" > m.json
curl -s -H "$O" -X POST -d @m.json $API/missions | grep -E '"(status|risk|explanation)"'
touch button.press; sleep 1
M=$(curl -s -H "$O" $API/missions | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["data"]["id"])')
curl -s $API/missions/$M | grep '"status"'
```

```text
  "status": "awaiting-approval",
  "risk": "destructive",
  "explanation": "A mission is a whole plan (3 steps, risk hazardous): one approval covers every step, and it is destructive. Waiting for a person to confirm code FE827D with proof of presence (in this simulator: touch button.press)."
  "status": "approved"
```

**3. Simulate it first, then start it.**

```sh
curl -s -H "$O" -X POST $API/missions/$M/start | grep -E '"(code|detail)"'
curl -s -H "$O" -X POST $API/missions/$M/simulate | grep -E '"note"'
curl -s -H "$O" -X POST $API/missions/$M/start | grep -E '"current"'
```

```text
 "detail": "This mission says simulateFirst: simulate it first (POST /heart/v1/missions/034dc8c0-…/simulate)",
 "code": "conflict"
     "note": "drives 14.0 m to aisle-3",
     "note": "raises the lift 1.6 m to 1.6 m. Hazardous: it waits for two people with the forklift qualification, then is armed and fired",
     "note": "drives 14.0 m to dock",
  "current": "aisle",
```

The twin touched nothing. Now the mission holds control itself, and the robot drives to aisle 3 without asking again.
Wait for it (about 15 seconds):

```sh
until grep -q "step aisle done" sim.log; do sleep 1; done
grep -E "HEART (mission|control)" sim.log | cut -c1-120
```

```text
22:34:38 HEART mission    a person approved the whole plan once: ORD-0015: a pallet from aisle 3 to the dock (3 steps, r
22:34:39 HEART control    the mission 'ORD-0015: a pallet from aisle 3 to the dock' takes control (autonomy, a lease to 
22:34:39 HEART mission    'ORD-0015: a pallet from aisle 3 to the dock' STARTED by operator: steps aisle (robot.goto) ->
22:34:39 HEART mission    step aisle: robot.goto {"to": "aisle-3"} -> sent to the controller
22:34:53 HEART mission    step aisle done (robot.goto {"to": "aisle-3"})
```

**4. A picker walks in, and two people approve the lift.** `person.at` puts a simulated person 2 m from the robot.
`presence.press` is a named person's proof of presence: first the shift lead, then the warehouse manager (`owner`).

```sh
echo 2 > person.at; sleep 1
echo lead > presence.press; sleep 1
echo owner > presence.press; sleep 1
grep -E "HEART (approval|refused|mission)" sim.log | tail -n 6 | cut -c1-140
```

```text
22:34:54 HEART approval   robot.lift: lead approved with proof of presence (1 of 2). Waiting for a second, different person
22:34:55 HEART approval   robot.lift: owner approved with proof of presence (2 of 2: two different people)
22:34:55 HEART refused    robot.lift: not armed, 409 precondition-failed: people_in_zone == 0 (read: 1)
22:34:56 HEART mission    step lift FAILED: precondition-failed: people_in_zone == 0 (read: 1). Not armed. onFailure: branch:dock
22:34:56 HEART mission    the mission branches to step dock
22:34:56 HEART mission    step dock: robot.goto {"to": "dock"} -> sent to the controller
```

**5. The picker walks on; the robot reaches the dock.**

```sh
echo none > person.at
until grep -q "COMPLETED" sim.log; do sleep 1; done
grep COMPLETED sim.log
curl -s -H "$O" $API/missions/$M | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]; print(d["status"], [(s["id"], s["status"]) for s in d["steps"]])'
curl -s $API/missions/$M | grep -A2 '"data"'
```

```text
22:35:10 HEART mission    'ORD-0015: a pallet from aisle 3 to the dock' COMPLETED: aisle done, lift failed, dock done
completed [('aisle', 'done'), ('lift', 'failed'), ('dock', 'done')]
 "data": {
  "status": "completed"
 }
```

> These outputs come from a real run. That run used a test port; on the default you see 43282, as above. Your keys,
> codes, times and ids differ.

## What to notice

- **One approval for the plan, but not for the lift.** The button approved the whole plan, and the drive to aisle 3
  needed nobody. The lift is hazardous: it waited for two different people with the forklift qualification.
- **Preconditions are read live.** Both people approved, but when the lift would have been armed, the scanner saw a
  person in the zone: `409 precondition-failed`, and nothing was armed or sent.
- **The mission followed its plan for failure.** `onFailure: branch:dock` sent the robot back without the pallet.
  The mission *completed*, with the lift step marked failed, so there is no fault.
- **Outsiders see only the status.** Without a key, `GET /heart/v1/missions/{id}` gives `completed` and nothing else.
- While the picker stood near, the robot's own safety scanner slowed it to 0.3 m/s. That is the controller's own
  safety function, outside HEART.

## Stop and clean up

```sh
kill %1
cd ~ && rm -rf ~/robot-try
```

The simulator saves missions in `warehouse-robot-missions.json` in its folder, so a running mission would go on after
a restart; deleting the folder forgets them.
