# Example 2: a fire drill looks exactly like a cut

**What it shows.** Shield 5: the AI can't study its switch. If the brain were told "this is only a drill", every
drill would be worthless. So a drill is an **ordinary Command Center cut** of one device, carrying a 32-byte
**mark**. For a drill, the mark is the SHA-256 of `"HEART-v1/drill"`, a zero byte and a 32-byte secret, the drill's
**salt**; for every other Command Center cut it is 32 random bytes. Nothing the AI can read tells the two apart
(API Standard 7.4 rule 9.7, HC 14.7.4(32)).

The drill ends with the Command Center's Lift showing the salt, sent after a random delay of 1 to 4 hours, and the
device **holds that Lift for the same hour as every other Lift**. Only when the Command Center sends it is the salt
written to the public log, proving the cut was a drill from the start. Drills are refunded, so they don't use up a
device's cap: a drill ended by its salt leaves the count of lapsing Command Center cuts, and the device's count of
cuts from others, but no 30 days may hold more than **2** drills taken off that count (HC 14.7.4(32)(d) and (e)).

Pump stations A and B have each pinned the same Command Center and their owner. [`drill.py`](drill.py) signs the
cuts and Lifts and hands them to the repository's device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py).

Episode: [S4-E34, SANNATA Shields 4 and 5, and the Proved Bound](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `drill.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. A drill and a real cut.** From this folder (`training/S4-E34-sannata-shields-4-5-bound/ex2-drills-look-like-cuts`):

```sh
python3 drill.py
```

```text
1. THE COMMAND CENTER CUTS PUMP A (a drill) AND PUMP B (a real cut)
  pump A: applied, cut epoch 1: command-center, brain-off, controlled, provisional True
          mark sA7ehErVmfmqfHxn… (32 bytes)
  pump B: applied, cut epoch 1: command-center, brain-off, controlled, provisional True
          mark 2oScgtFVQyrqO2di… (32 bytes)
2. 2 HOURS LATER (a random delay of 1 to 4 hours), THE LIFTS
  A, the salt        -> 202 held: coolingSec 3600
     (the Command Center writes the salt to its public log only now, as it sends this Lift)
  B, the same salt   -> 403 signature-invalid: the drill's salt does not hash to the cut's mark
  B, CC key + owner  -> 202 held: coolingSec 3600
-- 1 hour later: pump A has 0 cut(s), pump B has 0
3. THREE DRILLS ON PUMP A IN ONE MONTH: refunded, but at most 2 off the cap
  drill 1, day 1: ended by its salt; cuts from others counted 0, drills 1
  drill 2, day 6: applied, ended by its salt; cuts from others counted 0, drills 2
  drill 3, day 11: applied, ended by its salt; cuts from others counted 1, drills 3
```

> This output comes from a real run. The keys, salts and "random" marks come from fixed seeds, so yours is the same.

**2. Find the drill rules in the judge.** The hash that ties the salt to the mark, and the refund limit:

```sh
grep -n '^DRILL_CAP_REFUNDS\|b"HEART-v1/drill' \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```text
89:DRILL_CAP_REFUNDS = 2                # rule 9.7: no 30 days, by drill date, hold more than 2 drills off the device ring
2805:    if hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest() != b64u_decode(cut["mark"], 32):
```

## What to notice

- **Same shape.** Both cuts are judged the same way and recorded with the same role, kind, category and lapse. Each
  carries 32 bytes of mark. Without the salt, a hash and random bytes look the same, so nothing on the device, and
  nothing the brain can read, says which pump is in a drill.
- **Same time.** The salt Lift needs no owner, but it is held for the full hour, exactly like B's real Lift with
  the owner's part. The time without a brain doesn't give the drill away either.
- **Only the salt ends a drill.** The same salt sent to pump B is refused: it doesn't hash to B's mark.
- **Refunded, within a limit.** Drills 2 and 3 come from the same cut key within a month and are still applied:
  without a root, a key normally gets one lapsing cut per device in 30 days, and the drills before them were taken
  off that count. The first two drills also leave the count of cuts from others (0), but the third stays counted
  (1): no 30 days hold more than 2 drills taken off the device's cap, so drills can't become a way around it.
- **What the narration simplifies.** The episode says drills "don't use up a device's cap". By the standard, that
  holds for the first two drills in any 30 days, as step 3 shows.

## Clean up

Nothing to clean: the script starts nothing and writes no files.
