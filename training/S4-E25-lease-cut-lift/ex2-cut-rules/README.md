# Example 2: a Cut needs no clock, and only its own Lift removes it

**What it shows.** The one rule of the episode ([S4-E25: Lease, Cut and Lift](../)): *the brain may run only while
there is a valid Lease and no Cut is in force*, and the design of the cut, which "deliberately goes the other way".
[`cut_rules.py`](cut_rules.py) plays a home assistant whose clock was never set, its Command Center, its owner and one
cut authority (an "inspector"). It hands every message to the repository's own device-side judge
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/)), and you see:

- **a cut needs no clock**: one dated a year ahead and one dated a year back both apply at once;
- **a Lease never removes a Cut**: a fresh, valid lease after the cuts changes nothing;
- **a Lift removes only the cut it names**: the owner lifts its own cut, and the inspector's cut is still in force;
- **one key, one job**: a cut signed with the Command Center's *lease* key is refused;
- **cut IDs belong to their signer**: the inspector's ID can't make the owner's real cut look like a repeat.

**Prerequisites.** Python 3.8 or newer. No network, no ports, no other programs.

## Steps

**1. Open a terminal in this folder** (`training/S4-E25-lease-cut-lift/ex2-cut-rules`).

**2. Run it:**

```sh
python3 cut_rules.py
```

```
(this device's clock was never set)
lease 1               accepted
brain may run?        yes
owner cut, year ahead applied, cut epoch 1
inspector, year back  applied, cut epoch 2
fresh lease 2         accepted
brain may run?        no
owner lifts its cut   lifted, 1 cut(s) still in force
brain may run?        no
cut by the lease key  REFUSED
  (signature-invalid: key not pinned or certified for cut)
(a day later: the inspector's cut has lapsed)
inspector resends C2  duplicate, cut epoch 2
owner's cut, ID C2    applied, cut epoch 3
brain may run?        no
```

The keys come from fixed seeds, so your output is the same.

**3. See the one rule in the judge.** `brainless()` is the rule, written out: no lease, a lease that ran out, or cuts
that cover what the lease allows.

```sh
sed -n '/^def brainless/,/^$/p' ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```
def brainless(state):
    L = state.get("lease")
    if not L or L.get("elapsedMs", 0) >= L["durationMs"]:
        return True
    for m in L["models"]:
        for u in L["uses"]:
            if not any(_covers(c, m, u) for c in state["cuts"]):
                return False
    return True
```

## What to notice

- The device's clock was never set (the judge gets "no time" for every message), yet both cuts apply at once, whatever
  their dates. A stop must never wait for the time to be right.
- **Lease 2** is valid: it answers the device's renewal and repeats the new cut epoch, 2. It is accepted, and the brain
  still may not run. The rule needs both conditions.
- The owner's **Lift** names cut C1, so only C1 goes. The inspector's C2 stays in force, and the device stays brainless.
- The **lease key** is pinned for one job. A cut signed with it is refused, because the device never pinned that key
  for cuts. Every signature also covers the message's type: `HEART-v1/cut` is signed, not just the content.
- The inspector's cut lapses after a day, as cuts from others do on a device that pins no root. Its ID stays
  remembered, so the inspector's own resend is a **duplicate** and is ignored. The owner's cut with the **same ID** is
  a new cut from a different signer, and it applies (cut epoch 3).
- The cut epoch only goes up: 1, 2, then 3. A Lift doesn't lower it. That is why a lease signed before any of these
  cuts can never be used after them (Example 1).

## Clean up

Nothing to clean up: the script writes no files.
