# Example 1: removed, not null

**What it shows.** From episode S3-E17, *The Valve: Privacy as Structure*, rule two of the Valve: a field above the
caller's clearance is **removed entirely**, never set to null or blanked. You read the dog collar simulator's
properties as anyone and as the owner. Its `distance_from_home_m` is `private`: the owner sees it, and anyone else
gets a list in which it simply does not exist. Then you see what a "null it out" filter would have told a stranger,
and how rule five refuses a caller outright when a whole stream is above its clearance.

The simulator is [`../../../dogCollarSimulator/dogCollarSimulator.py`](../../../dogCollarSimulator/dogCollarSimulator.py),
one Python file. [`props.py`](props.py) summarises a property list (standard library only).

## Prerequisites

- Python 3.8 or newer and `curl` (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43281 free (the collar's default HEART port). Nothing contacts the internet: `--no-monitor` keeps it local.

## Steps

Run everything from this folder, in one terminal.

**1. Start the collar** at 09:00 simulated time, when the dog rests at home. It prints its owner key once.

```sh
python3 ../../../dogCollarSimulator/dogCollarSimulator.py --no-monitor --clock 09:00 > collar.log 2>&1 &
sleep 3
grep "owner key" collar.log
```

```text
21:26:34 HEART API on http://127.0.0.1:43281/heart/v1/pulse  (owner key for private views: jUxsWWv2jUEu01kfG2dlmbNt)
```

**2. Keep the key and the address in two variables.**

```sh
KEY=$(sed -n 's/.*private views: \(.*\))$/\1/p' collar.log)
A=http://127.0.0.1:43281/heart/v1
```

**3. Read the properties twice:** as anyone, and as the owner.

```sh
curl -s $A/properties > anyone.json
curl -s -H "Authorization: Bearer $KEY" $A/properties > owner.json
python3 props.py anyone.json
python3 props.py owner.json
```

```text
2 properties: 2 public
distance_from_home_m: not in this view (not available to you)
22 properties: 2 public, 11 internal, 9 private
distance_from_home_m: 4 m (private)
```

**4. Look for the name itself** in the two answers.

```sh
grep -c distance_from_home anyone.json owner.json
```

```text
anyone.json:0
owner.json:1
```

**5. See what the wrong design would have sent.** A filter that keeps every name and only blanks the value:

```sh
python3 props.py --nulled owner.json
```

```text
a null-blanking filter would still send 20 hidden names, with value null:
  battery_hours_left, collar_temp, gnss_state, gnss_satellites
  gnss_hdop, uplink, uplink_rssi, report_interval_s
  reports_queued, accel_dynamic, led_mode, lost_mode
  activity, position_east_m, position_north_m, position_source
  position_age_s, distance_from_home_m, in_safe_zone, home_base_in_range
so anyone learns that this device tracks where it is, and how far from home.
```

**6. Ask for a stream that is private as a whole.** The collar's Card shares its Rhythm (where the dog has been)
only at `private`, so a caller below that is refused, whatever it asks for:

```sh
curl -s $A/rhythm
```

```text
{
 "type": "https://heartcortex.ai/problems/insufficient-clearance",
 "title": "insufficient clearance",
 "status": 403,
 "detail": "Where the dog is and has been, and the owner's changes, are private: send the owner key",
 "code": "insufficient-clearance"
}
```

With the owner key the same request answers `200` with `{"items": [...]}` (empty while the dog has had a quiet morning).

> Recorded with `--port 44170` on a test machine; with the default you see 43281. Your key, times, battery and
> distance differ.

## What to notice

- **Same collar, two views, and the private one leaves no trace.** Anyone gets 2 properties; the owner gets 22.
  `distance_from_home_m` is not null or `"hidden"` in the public answer: the name is not there at all.
- **A null still speaks.** Step 5 is what a stranger would learn from the names alone: that this collar knows a
  position, a distance from home and whether the dog is in its safe zone. Removing says nothing.
- **Missing means "not available to you"**, never zero, false or empty. `props.py` says so, instead of guessing.
- **Rule five works per stream.** For the Rhythm the Card's `shares` level is `private`: below it, the caller gets
  `403 insufficient-clearance` and no view at all. Where a stream is shared lower, the caller gets the view its
  clearance allows.

## Stop and clean up

```sh
kill %1
rm -f collar.log anyone.json owner.json
```

(`%1` is the collar, the only job in this terminal: check with `jobs`.)
