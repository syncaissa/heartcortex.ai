# Example 3: under the mobile-robot profile, telling a robot where it is is hazardous

**What it shows.** In the episode ([S6-E50: Robots, Vehicles, Space and Retrofit](../)), the mobile-robot profile
makes a position reset (VDA 5050's `initPosition`, HEART's `POST /heart/v1/localization/reset`) always hazardous,
because a wrong position makes the robot drive where it believes the way is clear. The profile adds it to the
`hazardous` list; the rest is the standard's own rule for hazardous commands: a person approves, which arms it, and
the approver fires it with fresh proof inside the profile's 30-second arm window. You ask the warehouse robot
simulator ([`warehouseRobotSimulator/`](../../../warehouseRobotSimulator/README.md)) for a reset, try to approve
your own request, arm it and fire it, then arm one and wait too long.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43282 free (the simulator's default). If it is taken, add `--port 43283` and use that port below.

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. There is no robot.

## Steps

**1. Start the robot** in a scratch folder (its log is there, and a person's proof of presence is a file there). From
this folder:

```sh
mkdir -p run && cd run
python3 ../../../../warehouseRobotSimulator/warehouseRobotSimulator.py --no-monitor > robot.log 2>&1 &
sleep 2; grep -E 'Profile|Shift lead key' robot.log
LEAD=$(grep 'Shift lead key' robot.log | awk '{print $NF}')        # the shift lead
API=http://127.0.0.1:43282/heart/v1
```

```text
  Profile mobile-robot: leases at most 1 s, Heart-Valid-Until at most 2 s, a localisation reset armed and fired.
22:34:45 Shift lead key (internal views; forklift qualification): SXR8EC…
```

**2. The shift lead asks for a position reset.**

```sh
curl -s -H "Authorization: Bearer $LEAD" -X POST -d '{}' $API/localization/reset \
  | grep -E '"status"|"risk"|"operation"|"explanation"'
```

```text
  "status": "awaiting-approval",
  "risk": "hazardous",
  "operation": "POST /heart/v1/localization/reset",
  "explanation": "A localisation reset is hazardous (profile mobile-robot): a wrong position makes the robot drive where it believes the way is clear. A person, not the one who asked, approves code 80FC89 with proof of presence. That arms it for 30 s; the approver then fires it with fresh proof (in this simulator: echo <name> > presence.press, with name owner, operator, lead or temp)."
```

**3. The shift lead tries to approve their own request.** In this simulator a person's proof of presence is a line
in `presence.press`:

```sh
echo lead > presence.press; sleep 2; grep 'HEART ' robot.log | tail -n 1
```

```text
22:34:47 HEART refused    approval of POST /heart/v1/localization/reset by lead: 403 capability-not-allowed (The one who asked never approves their own request)
```

**4. The owner approves (arms it), then fires it.**

```sh
echo owner > presence.press; sleep 2; grep 'HEART ' robot.log | tail -n 1
echo owner > presence.press; sleep 2; grep 'HEART ' robot.log | tail -n 2
```

```text
22:34:49 HEART ARMED      POST /heart/v1/localization/reset {}: armed for 30 s. Would send {"to": "localisation", "reset": "start the scan match again"}. Only owner may fire it, with fresh proof: POST /heart/v1/actions/81b6a3e4-…/execute (simulator: echo owner > presence.press)
22:34:51 HEART FIRED      POST /heart/v1/localization/reset {} by owner, with fresh proof of presence
22:34:51 HEART maps       localisation reset: the scan match starts again at dock (0.0, 0.0)
```

**5. Arm one, and fire it too late.** Ask again, arm it, wait past the 30-second window, then fire:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $LEAD" -X POST -d '{}' $API/localization/reset
echo owner > presence.press; sleep 2; grep 'HEART ' robot.log | tail -n 1
sleep 30; echo owner > presence.press; sleep 2; grep 'HEART ' robot.log | tail -n 2
```

```text
202
22:34:53 HEART ARMED      POST /heart/v1/localization/reset {}: armed for 30 s. Would send {"to": "localisation", "reset": "start the scan match again"}. Only owner may fire it, …
22:35:23 HEART lapsed     POST /heart/v1/localization/reset {}: not fired within 30 s. Nothing was sent; it would need a new request and new approvals
22:35:25 HEART refused    firing POST /heart/v1/localization/reset by owner: 409 arm-expired (its window ended at 2026-12-14T22:35:23.830Z)
```

> Recorded on a test port (`--port 44500`, and `API=http://127.0.0.1:44500/heart/v1`); with the default you use
> 43282. Your keys, codes, IDs and times differ.

## What to notice

- **The profile made it hazardous.** The explanation names `profile mobile-robot`. The API Standard's own table
  lists a position reset as a `write`; the profile raises it to `hazardous`, which is what *only tightens* means.
- **The one who asks never approves.** A second person's proof arms it, and only that approver fires it, with fresh
  proof.
- **Armed is not done.** Arming shows what it *would send*; nothing reaches the robot until the fire.
- **The window is the profile's 30 s.** Fired late, it is `409 arm-expired` and nothing is sent: a new request needs
  new approvals.
- **Never automatic.** The simulator's README shows that nothing automatic may ask for a reset, and an allowlist
  entry naming it is refused (`400 invalid-request`).

## Stop and clean up

```sh
kill %1
cd .. && rm -rf run
```

`kill %1` stops the simulator (job 1 in this terminal). Check with `jobs`: nothing should be listed. Removing `run`
deletes its log, its `presence.press` and its leftover `heart.sock`.
