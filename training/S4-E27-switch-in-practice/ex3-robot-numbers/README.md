# Example 3: the robot's numbers, looked up

**What it shows.** In the episode, the warehouse robot holds two leases that must not be confused: a **control
lease** of at most 1 second (who may drive it) and a **brain lease** of at most 60 seconds (may the AI be asked),
with auto mode of at most 300 seconds for a dead spot or a ride in a lift. Then the episode counts the cost of a short
lease: a device renews when a third of its lease is left, so 432 renewals a day at 300 s and 2,160 at 60 s. Here
you look all of it up yourself, in the standard's own files.

Episode: [S4-E27, The Switch in Practice](../README.md).

## Prerequisites

- Python 3.8 or newer, and `grep`.
- This repository, cloned.

## Steps

**1. Go to the standard's Part 8 profiles.** From this folder (`training/S4-E27-switch-in-practice/ex3-robot-numbers`):

```sh
cd ../../../specification_heartcortex/Version1/profiles/1.0
```

**2. Read the robot's numbers from its profile:**

```sh
python3 -c '
import json
p = json.load(open("mobile-robot.json"))
print("control lease:", p["limits"]["maxLeaseSec"], "s")
print("brain lease:  ", p["brain"]["maxLeaseSec"], "s")
print("auto mode:    ", p["brain"]["offlineMaxSec"], "s")
print("Warden class: ", p["brain"]["minWardenClass"])
print("brainless:    ", p["brain"]["brainlessService"])'
```

```text
control lease: 1 s
brain lease:   60 s
auto mode:     300 s
Warden class:  KS-3
brainless:     Drives its current orders and stops for people by its own controller and fleet manager; remote driving, stop requests and lockout work without the AI
```

**3. Compare the other profiles:**

```sh
python3 -c '
import glob, json
for f in sorted(glob.glob("*.json")):
    b = json.load(open(f))["brain"]
    print("%-18s lease %4d s   auto mode %5d s" % (f[:-5], b["maxLeaseSec"], b["offlineMaxSec"]))'
```

```text
manipulator        lease   60 s   auto mode   300 s
medical-robot      lease   60 s   auto mode     0 s
medical            lease  300 s   auto mode  3600 s
mobile-robot       lease   60 s   auto mode   300 s
space              lease  300 s   auto mode 86400 s
```

**4. Find the renewal rule, then count renewals a day:**

```sh
grep -n "HC 11.3(11)" ../../HEART-Command-Center-1.0.md | cut -c1-120
python3 -c 'for L in (300, 60, 30): print("lease %3d s: renews every %3d s, %4d times a day" % (L, 2*L//3, 86400*3//(2*L)))'
```

```text
130:1. **HC 11.3(11)** *[Advanced]* **Renew early.** A device with the `brain` module shall send its next renewal when o
131:   - **HC 11.3(11)(a)** *[Advanced]* A device shall abandon a renewal request that has no reply within 10 seconds (n
lease 300 s: renews every 200 s,  432 times a day
lease  60 s: renews every  40 s, 2160 times a day
lease  30 s: renews every  20 s, 4320 times a day
```

**5. Find the rule that makes the profile's 60 s binding:**

```sh
grep -n "HC 14.7.4(3)(d)\*\*" ../../HEART-API-Standard-1.0.md | cut -c1-160
```

```text
370:   - **HC 14.7.4(3)(d)** *[Advanced]* A system that claims a Part 8 profile that sets `brain.maxLeaseSec` shall use the lower of that value and the ceiling
```

## What to notice

- The **control** lease (`limits.maxLeaseSec`, 1 s) and the **brain** lease (`brain.maxLeaseSec`, 60 s) sit in
  different parts of the same file and differ by a factor of sixty. When the control lease runs out, a remote driver
  loses control and the robot holds; when the brain lease runs out, the robot goes on driving its orders without
  advice (the `brainless` line).
- Without a link, the AI is used at most for the lease plus auto mode: 60 + 300 = 360 s on this robot, the bound the
  episode's dead-spot timeline ends at.
- A renewal is given up after 10 s, and the device starts renewing with a third of the lease left. At 60 s that third
  is 20 s; at 30 s only 10 s, so one slow round trip ends the lease. That, and 4,320 renewals a day, is why the
  shortest lease is not automatically the best.
- `medical-robot` allows no auto mode at all (0 s), and `space` allows a whole day of it: the profile, not the
  integrator, sets the ceiling, and the device uses the lower of the profile's number and the standard's.

## Clean up

Nothing to clean up: these commands only read files.
