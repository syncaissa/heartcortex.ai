# Example 2: a lease, as the Warden checks it

**What it shows.** In the episode ([S4-E30: The HEART Warden](../)), the Warden judges every lease by itself, with
its own pinned keys, its own nonce and its own clock, and the host that carries the lease supplies nothing. Here a
farm robot of class KS-2 (its model runs on board) gets seven leases. [`warden_lease.py`](warden_lease.py) hands
each one to the repository's own device-side judge, the second implementation of the kill switch checks in
[`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/),
set up with a Warden's pins: class KS-2 and the Warden's own key. You see:

- a lease must **name this Warden**: one that names none, or another robot's Warden, is refused;
- it must answer a **nonce the Warden put in its own signed status**, at most 600 s before, and only once;
- it is counted for **at most 300 s** on KS-2, although the Command Center and the product profile ask for an hour;
- it runs out on the **Warden's own counter**, whatever the host's clock says;
- a **forged** lease is refused and counted, and nothing else changes: remote input never tampers.

The script decides nothing itself. The verdicts and their wording come from the judge.

> The judge is the standard's executable check of these rules, not Warden firmware. The hardware Warden is
> specified, not built. S4-E25's Example 1 showed the lease checks every device makes; this one adds the Warden's.

**Prerequisites.** Python 3.8 or newer. No network, no ports, no other programs.

## Steps

**1. Open a terminal in this folder** (`training/S4-E30-the-warden/ex2-the-warden-checks-the-lease`).

**2. Run it:**

```sh
python3 warden_lease.py
```

```
Warden status: nonce 2bakRw…, class KS-2
names no Warden   REFUSED: lease for another Warden
names robot 2's   REFUSED: lease for another Warden
forged signature  REFUSED: lease signature (forgery)
asks 3600 s       ACCEPTED, counted 300 s
same lease again  REFUSED: nonce used before
nonce 601 s old   REFUSED: nonce not sent in the last 600 s
host clock frozen at 10:00:00; the Warden's counter runs:
after 200 s       on, 100 s left
after 300 s       off: lease ran out on the monotonic clock
Warden status: forged.lease = 1; nothing else changed
next honest lease ACCEPTED, counted 300 s
```

The keys and nonces come from fixed seeds, so your output is the same. (A real Warden draws a new random nonce for
every status it signs, and never holds the Command Center's private keys.)

**3. Find the Warden's checks in the judge:**

```sh
grep -n "lease for another Warden\|def lease_ceiling\|KS-2\|nonce not sent\|ran out on the monotonic" \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```
2903:def lease_ceiling(pins):
2904:    hard = 300 if pins.get("physical") or pins.get("class") in ("KS-2", "KS-3") else 3600
2975:            deny("lease for another Warden")
3042:        deny("nonce not sent in the last 600 s")
3143:        raise Refuse(409, "lease ran out on the monotonic clock")
```

`accept_lease()` takes a `now_ms` for a synchronised wall clock. The script passes `0` every time: the Warden takes
no time from the host. The lease is counted only by `tick()`, the Warden's own monotonic counter.

## What to notice

- **"Lease for another Warden"** covers both a lease that names no Warden and one that names another robot's. A lease
  is bound to one Warden's key, so it can't be moved to another machine (HEART Warden 1.0, Section 5 rule 2).
- **The nonce comes from the Warden's own signed status**, not from the host. A nonce 601 s old is refused, and a used
  one can't be used again, so no lease can be signed in advance (Section 5 rule 3).
- **300 s, not 3,600 s.** The product profile allowed an hour and the robot is not even marked physical here: the
  class alone brings the cap to 300 s (Section 5 rule 5).
- **The frozen host clock changes nothing.** After 300 s on the Warden's counter the lease has run out and the Warden
  stops beating. A host that lies about the time can't lengthen a lease (Section 5 rule 6).
- **The forgery left one trace: a count.** The Warden's memory is otherwise exactly as before, and the next honest
  lease is accepted. If forged messages could trigger the tamper response, anyone on the network could destroy a
  machine's AI by sending junk (Section 10 rule 2).

## Clean up

Nothing to clean up: the script writes no files.
