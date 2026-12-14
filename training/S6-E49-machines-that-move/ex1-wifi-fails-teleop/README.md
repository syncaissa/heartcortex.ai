# Example 1: the Wi-Fi fails while you drive the robot

**What it shows.** In the episode ([S6-E49: Machines That Move](../)), the book's teleoperation session on the
warehouse robot goes like this: a remote operator holds control on a half-second lease, renews it every 0.2 s and
sends a drive command about once a second, each valid for 2 s. Then the Wi-Fi fails. Half a second later the lease
ends and the robot holds. The operator's delayed drive command arrives late and is refused, `409 expired`, and a
fresh one is refused too, `409 not-control-holder`. Then the shift lead reclaims the robot at the robot.

Here you replay that session on the repository's warehouse robot simulator
([`warehouseRobotSimulator/`](../../../warehouseRobotSimulator/README.md)). A small script, [`teleop.py`](teleop.py),
plays the remote operator. It "loses the Wi-Fi" by stopping its renewals and holding back one drive command for 3 s.
Then you are the person at the robot, on its pendant.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43282 free. If it is taken, add `--port 43283` (or any free port) to the simulator, `--port 43283` to
  `teleop.py`, and use that port below.

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. There is no robot.

## Steps

**1. Start the robot** in a scratch folder. It writes its log there, and its button, pendant and other "hardware"
are files there. From this folder:

```sh
SIM="$PWD/../../../warehouseRobotSimulator/warehouseRobotSimulator.py"
HERE="$PWD"
mkdir -p ~/robot-try && cd ~/robot-try
python3 "$SIM" --no-monitor > sim.log 2>&1 &
sleep 2; grep -E "operator key|Pendant" sim.log
```

```text
22:33:45 Remote operator key (internal views; may claim remote control): 6hd6mlEbOgtMfYsyMFflReum
22:33:45 Pendant (the local interface, a person at the robot): curl --unix-socket heart.sock http://localhost/heart/v1/authority
```

Your keys differ. The robot's own order software also asks for control at start; nobody approves it here, so the
robot stays free for you.

**2. Be the remote operator, and lose the Wi-Fi.**

```sh
python3 "$HERE/teleop.py"
```

```text
claim remote control, 0.5 s lease -> 202 awaiting-approval
a person confirms the claim (button.press)
I hold control: kind remote, leaseSec 0.5, on link loss: hold
drive 1: east 0.5 m/s, valid 2 s -> 200
drive 2: east 0.5 m/s, valid 2 s -> 200
drive 3: east 0.5 m/s, valid 2 s -> 200
Wi-Fi fails just after a renewal; one drive command, valid until 22:33:52.549Z, is stuck
0.50 s later: nobody holds control
lastLoss: policy hold: Held position at corridor (1.7, 0.0)
the stuck command arrives 3.0 s after it was sent -> 409 expired
a fresh drive command -> 409 not-control-holder
a renewal -> 409 conflict
```

The script takes about 7 seconds. Your times differ, and the "0.50 s" may be a hundredth or two more.

**3. Read what the robot's HEART said.**

```sh
grep -E "HEART (warning|control)" sim.log
```

```text
22:33:47 HEART control    claimed by operator (remote, 0.5 s lease)
22:33:51 HEART warning  connectivity.control-lost: Control of the robot was lost. The remote control lease ran out without a renewal (a 0.5 s lease, 0.50 s after its last renewal). The robot was asked to hold: Held position at corridor (1.7, 0.0): stopped, brakes on, waiting for a new holder. …
22:33:51 HEART control    The remote control lease ran out without a renewal: the controller was asked to hold (…)
```

**4. Walk over to the robot, and reclaim it.** The pendant is the robot's local interface, a Unix socket in its
folder: being able to reach it is the proof that you are at the robot.

```sh
LOCAL=http://localhost/heart/v1/authority
curl -s --unix-socket heart.sock -X POST $LOCAL/reclaim | grep -A3 '"holder"'
```

```text
  "holder": {
   "kind": "local",
   "leased": false,
   "since": "2026-12-14T22:33:53.575Z"
```

Now try to take it from somewhere else, even with the owner's key:

```sh
KEY=$(grep -o 'private views: [^)]*' sim.log | cut -d' ' -f3)
curl -s -H "Authorization: Bearer $KEY" -X POST http://127.0.0.1:43282/heart/v1/authority/reclaim | grep -E '"(status|code)"'
curl -s http://127.0.0.1:43282/heart/v1/arrhythmias | grep -E '"(code|status)"'
```

```text
 "status": 403,
 "code": "capability-not-allowed"
    "code": "connectivity.control-lost",
    "status": "resolved",
```

> These outputs come from a real run. That run used a test port; on the default you see 43282, as above. Your keys,
> times and ids differ.

## What to notice

- **Control is a lease, counted on the robot's clock.** The robot did not wait for the operator to say goodbye: half
  a second after the last renewal arrived, nobody held control. That is the homework's first answer.
- **The policy was the Card's, carried out by the controller.** `onLinkLoss` for a remote holder is `hold`, and
  `lastLoss` says what the controller did. HEART only asked.
- **Late is refused.** The stuck command arrived 3 s after it was sent, past its 2 s `Heart-Valid-Until`: `409
  expired`, and nothing ran. On time, it would still have been refused, `409 not-control-holder`, because nobody
  holds control once the lease has run out.
- **The person at the machine always wins.** The pendant took control at once, which resolved the alert, and a
  reclaim from the network is `403`, whatever the key.

## Stop and clean up

```sh
curl -s --unix-socket heart.sock -X POST $LOCAL/release > /dev/null
kill %1
cd ~ && rm -rf ~/robot-try
```
