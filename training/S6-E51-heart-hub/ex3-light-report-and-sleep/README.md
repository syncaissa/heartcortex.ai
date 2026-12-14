# Example 3: a light report, and a sensor that sleeps

**What it shows.** In [S6-E51: HEART Hub](../) a sensor too small to build envelopes sends a **light report**: plain
JSON, and the Hub fills in the rest. Its one clever rule: *the alert list is the whole truth*, so an open alert
that is missing from the list is resolved. And a battery sensor that sleeps says so first, with `sleepSec`: the
page shows it **asleep**, and the Flatline ("Not heard from") comes only after the sleep *and* a grace, the longer of
the usual Flatline time and a tenth of the sleep.

Here you are the sensor. You send its light reports by hand with `curl`, as
[`iot-examples/micropython_sensor.py`](../../../iot-examples/micropython_sensor.py) does in 83 lines on a board, to
your own Hub from Example 1, and read what the Hub keeps.

## Prerequisites

- [Example 1](../ex1-report-out-to-your-own-hub/) done, in the same terminal: your Hub running and signed in as
  `you@example.org` (`~/my-hub/me.jar`). Example 2 is not needed.
- Python 3.8 or newer, and `curl`.

## Steps

Start in this folder.

**1. A new sensor says hello,** with Example 2's stand-in device, and you keep its key for the reports. `report`
is a small shell function: it sends one light report with the device key as a bearer token, and prints the Hub's
answer and its HTTP status.

```sh
EX=$PWD
cd ~/my-hub
HUB=http://127.0.0.1:8787
python3 "$EX/../ex2-the-claim-code-is-the-proof/new_device.py" $HUB soil.json
ID=$(python3 -c 'import json; print(json.load(open("soil.json"))["id"])')
CLAIM=$(python3 -c 'import json; print(json.load(open("soil.json"))["claim"])')
KEY=$(python3 -c 'import json; print(json.load(open("soil.json"))["key"])')
report() { curl -s -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d "$1" \
  -w " %{http_code}\n" $HUB/v1/devices/$ID/report; }
```

```text
hello answered 201. Device ID 9ffa0f6d13651d81, claim code 3X6Q7-KCTQ9-DVVGF-JG95G (kept in soil.json)
```

**2. A report before it is registered, then the registration.**

```sh
report '{"status": "healthy", "alerts": []}'
curl -s -b me.jar -H "Origin: $HUB" -d id=$ID -d code=$CLAIM -d name="Soil sensor" $HUB/register \
  -o /dev/null -w "%{http_code}\n"
```

```text
{"claimed":false,"nextSec":300} 202
303
```

**3. Something is wrong: one alert.** Then the same report again at once, and the device's page as its owner sees it:

```sh
report '{"status": "degraded", "alerts": [{"code": "sensors.out-of-range", "severity": "warning"}]}'
report '{"status": "degraded", "alerts": [{"code": "sensors.out-of-range", "severity": "warning"}]}'
curl -s -b me.jar $HUB/v1/devices/$ID; echo
```

```text
{"claimed":true,"nextSec":30,"approvals":"off"} 200
{"claimed":true,"nextSec":10} 429
{"id":"9ffa0f6d13651d81","name":"Soil sensor","status":"degraded","lastSeen":"2026-12-14T22:40:22.020Z","intervalSec":30,"template":"heart/training/new-device/v1","alerts":[{"id":"50ddacad-04b7-81a7-b88e-ba07725d55ea","code":"sensors.out-of-range","severity":"warning","status":"open","detectedAt":"2026-12-14T22:40:22Z"}]}
```

**4. A field the light report doesn't have:**

```sh
report '{"status": "healthy", "alerts": [], "name": "Kitchen"}'
```

```text
{"type":"https://heartcortex.ai/problems/invalid-request","title":"invalid request","status":400,"code":"invalid-request","detail":"a light report has no field \"name\": it has status, alerts, figures, settings, results, sleepSec"} 400
```

**5. All is well again: an empty list.** Wait the ten seconds first.

```sh
sleep 10
report '{"status": "healthy", "alerts": []}'
curl -s -b me.jar $HUB/v1/devices/$ID; echo
```

```text
{"claimed":true,"nextSec":30,"approvals":"off"} 200
{"id":"9ffa0f6d13651d81","name":"Soil sensor","status":"healthy","lastSeen":"2026-12-14T22:40:32.069Z",…,"alerts":[{"id":"50ddacad-04b7-81a7-b88e-ba07725d55ea","code":"sensors.out-of-range","severity":"warning","status":"resolved","detectedAt":"2026-12-14T22:40:22Z","resolvedAt":"2026-12-14T22:40:32Z"}]}
```

**6. The sensor goes to sleep for an hour.** It says so in its report (`sleepSec: 3600`). Then look at the JSON,
and at the line the owner's page shows about the sleep:

```sh
sleep 10
report '{"status": "healthy", "alerts": [], "sleepSec": 3600}'
curl -s -b me.jar $HUB/v1/devices/$ID; echo
curl -s -b me.jar $HUB/device/$ID | grep -oE 'It said so[^<]*'
date -u
```

```text
{"claimed":true,"nextSec":3600,"approvals":"off"} 200
{"id":"9ffa0f6d13651d81","name":"Soil sensor","status":"healthy","lastSeen":"2026-12-14T22:40:42.093Z","intervalSec":30,"asleepUntil":"2026-12-14T23:40:42.093Z",…}
It said so in its last report, so it is not counted as silent before 2026-12-14 23:46 UTC.
Mon Dec 14 22:40:42 UTC 2026
```

> Recorded on test port 44510 for the Hub. With the default you see 8787. Your device ID, claim code, alert ID and
> times differ. If a report in steps 5 or 6 answers `429`, it came less than ten seconds after the last one: wait
> and send it again.

## What to notice

- **Nothing is stored before registration.** Step 2's `202` with `nextSec: 300` means "not claimed: come back in
  five minutes". The Hub kept nothing from that report.
- **The Hub fills in the rest.** You sent a fault code and a severity. The Hub made the alert's ID, its
  `detectedAt` (its own time of arrival) and its status, and took the report interval of a light report, 30 seconds.
- **At most every ten seconds.** The second report in step 3 came too soon: `429`, wait `nextSec: 10`.
- **Checked strictly.** A light report has six fields, and a `name` isn't one of them (step 4): the whole report is
  refused, so nothing private slips in beside the health.
- **The alert list is the whole truth.** In step 5 you never said "resolved". The alert was open, and it wasn't in
  the list, so the Hub resolved it, at the time the report arrived. A sleepy sensor never has to remember what it
  sent: it lists what is wrong now.
- **Asleep, then a grace.** The sensor reported at 22:40:42 and said it would sleep 3,600 s. The Hub shows it
  asleep until 23:40:42, and won't count it as silent before 23:46, six minutes later: the grace is the longer of its
  usual Flatline time (three 30-second intervals, at least 90 s) and a tenth of the sleep (360 s). Every time here is
  the Hub's own clock, when the report arrived. Nothing in the report said what time it was.
- **And then?** If no report comes by then, the page says "Not heard from", and the owner gets one email, at the
  Hub's next five-minute check. That part takes an hour to see, so it is the homework instead: work out the times for
  a sleep of 7,200 s.

## Stop and clean up

You are done with the Hub. In `~/my-hub`:

```sh
kill $(cat heart.pid) $(cat hub.pid)
rm ~/my-heart/heart-monitor.json
cd ~ && rm -rf ~/my-hub
```

That stops your HEART and the Hub, deletes the Hub's data, keys and logs (with `soil.json` and, if you did Example
2, `spare.json` and `stranger.jar`), and deletes your HEART's monitor identity, which holds this Hub's pinned key.
