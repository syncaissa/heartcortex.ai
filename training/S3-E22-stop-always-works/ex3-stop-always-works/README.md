# Example 3: Stop always works

**What it shows.** The episode's rule six. Stop (`POST /heart/v1/tending/stop`) takes away a system's freedom to
act on its own. Its risk is *read*, so it needs no approval and no internet, and it works at once, whoever holds
control. After it, the robot's own order runner is refused (`409 autonomy-stopped`), and only a person can turn
automation back on: that is a raise, so it is **destructive**. And Stop stops automatic action, not the machine:
the robot is not halted, it drives home, as its Card says it will when its own control ends.

Episode: [S3-E22, Stop Always Works](../README.md).

**Prerequisites.** Python 3.8 or newer and `curl`. One terminal. Port 43282 free. Nothing from Examples 1 or 2
still running. No helper script: this one is plain `curl`.

## Steps

**1. Start a fresh robot.** From this folder (`training/S3-E22-stop-always-works/ex3-stop-always-works`):

```sh
export REPO="$(cd ../../.. && pwd)"
mkdir -p /tmp/heart-e22 && cd /tmp/heart-e22
python3 "$REPO/warehouseRobotSimulator/warehouseRobotSimulator.py" --no-monitor > sim.log 2>&1 & SIM=$!
sleep 2
API=http://127.0.0.1:43282/heart/v1
LEAD=$(sed -n 's/.*Shift lead key[^:]*: //p' sim.log)
TEMP=$(sed -n 's/.*Temporary picker key[^:]*: //p' sim.log)
```

**2. Let the robot work on its own.** Its order runner asks for autonomy control at start. That is destructive and
not a person's own request, so a person approves it in the HEART app, over its digest. In this simulator, writing
the digest to `app.approve` stands for that passkey approval:

```sh
sed -n 's/.*echo \([0-9a-f]\{64\}\) > app.approve.*/\1/p' sim.log | head -n 1 > app.approve
sleep 10
grep -E "HEART control|T\+" sim.log
```

```text
21:40:53 T+00:00 robot idle at dock (0.0, 0.0) 0.0 m/s · control nobody · orders waiting 2, done 0 · battery 74.3 % · scanner clear · Wi-Fi up · HEART healthy
21:40:55 HEART control    claimed by order-runner (autonomy, 1 s lease)
```

**3. Press Stop.** First with no key at all, then as the shift lead. No approval, no control needed:

```sh
curl -s -X POST $API/tending/stop | grep detail
curl -s -H "Authorization: Bearer $LEAD" -X POST $API/tending/stop | python3 -m json.tool | grep -A7 '"data"'
sleep 1
grep -E "HEART (STOP|control) |control-lost|autonomy-stopped" sim.log
```

```text
 "detail": "Send the owner key or the operator key",
    "data": {
        "max": 1,
        "current": 1,
        "mode": "observe",
        "stoppedAt": "2026-12-14T21:41:05Z",
        "approvalTimeoutSec": 600,
        "reason": "Stop pressed by lead"
    }
21:40:55 HEART control    claimed by order-runner (autonomy, 1 s lease)
21:41:05 HEART STOP       (lead): automatic action stopped
21:41:05 HEART warning  connectivity.control-lost: Control of the robot was lost. Stop ended the robot's own control. The robot was asked to return-home: Driving back to the dock from corridor (11.5, 0.0). Nobody holds control until someone claims it again.
21:41:05 HEART control    Stop ended the robot's own control: the controller was asked to return-home (Driving back to the dock from corridor (11.5, 0.0))
21:41:05 robot: the order runner may not take control: automatic action is stopped (409 autonomy-stopped)
```

**4. Look at it as anyone, and press it again as the picker.** The public views say Stop was pressed and nobody
holds control. The temporary picker has no forklift qualification, and can still press Stop. Then watch the
robot's next status line:

```sh
curl -s $API/tending/autonomy | python3 -m json.tool | grep -A5 '"data"'
curl -s $API/authority | python3 -m json.tool | grep -A2 '"data"'
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $TEMP" -X POST $API/tending/stop
sleep 14; grep "T+" sim.log | tail -n 1
```

```text
    "data": {
        "max": 1,
        "current": 1,
        "mode": "observe",
        "stoppedAt": "2026-12-14T21:41:05Z"
    }
    "data": {
        "state": "free"
    }
200
21:41:08 T+00:15 robot returning-home at corridor (8.3, 0.0) 1.0 m/s · control nobody · STOPPED · orders waiting 2, done 0 · battery 74.3 % · scanner clear · Wi-Fi up · HEART degraded
```

**5. Start automatic action again.** That is a raise, so it is destructive and waits for a person (in this
simulator, `touch button.press` stands for the person's confirmation). Then the order runner has to ask again:

```sh
curl -s -H "Authorization: Bearer $LEAD" -X PUT -d '{"max":1}' $API/tending/autonomy | python3 -m json.tool | grep -E '"(status|risk|explanation)"'
touch button.press; sleep 10
grep -E "started again|order runner asks" sim.log | tail -n 2
```

```text
        "status": "awaiting-approval",
        "risk": "destructive",
        "explanation": "Starting automatic action again is destructive. Waiting for a person to confirm code 28A53A with proof of presence (in this simulator: touch button.press)."
21:41:20 HEART action     automatic action started again by a person
21:41:25 robot: the order runner asks to take control (autonomy, 1 s lease, renewed every 0.25 s). A person must approve in the HEART app: echo ab364838…(the full digest) > app.approve
```

> These outputs come from a real run. That run used a test port (`--port` on the simulator, and the same port in
> `API`); on the default you use 43282, as above. Your times, places, codes and digests differ.

## What to notice

- **Stop answered at once, with no approval.** One `POST`, `200`, and the order runner's lease was gone in the same
  second. Its risk is read: any key with the tending scope may press it, even the picker's. Only an anonymous caller
  is refused (`401`).
- **The mode is `observe`.** Stop took away the robot's freedom to act on its own, and `stoppedAt` says so in the
  public view. New automatic action is refused: `409 autonomy-stopped`.
- **The ceiling (`max`) stays at 1.** This robot's ceiling was already 1 before Stop, below the level two that Stop drops
  it to. What Stop changed is `stoppedAt`, and that new automatic action is refused.
- **The machine was not halted.** The robot drove back to the dock (`return-home`, its policy when its own control
  ends) and raised `connectivity.control-lost`. A machine is stopped with its own stop request
  (`POST /heart/v1/safety/stop` in this simulator), which is a different thing from Stop.
- **Turning it back on is the bigger decision.** Starting automatic action again waited for a person
  (`destructive`), and even then the order runner had to ask for control again, and wait for a person again.
- **Strict to grant, easy to remove.** Taking freedom away was one plain request; giving it back took two approvals.

## Clean up

```sh
kill $SIM
cd / && rm -rf /tmp/heart-e22
```
