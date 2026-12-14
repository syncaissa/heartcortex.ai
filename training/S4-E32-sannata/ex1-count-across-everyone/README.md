# Example 1: one cap that counts everyone together

**What it shows.** The episode's principle: *count across everyone, not per key*. A pump station has pinned its
owner's key and twenty **cut authorities**, each allowed to cut this one pump. Each key may cut it alone. No root
is pinned, so every authority's cut is **provisional**: it lapses 24 hours after the pump heard it, and one key gets
one such cut in 30 days (API Standard 7.4 rule 10.5). A limit per key alone would still let twenty keys cut twenty
times. So the pump also counts **cuts from others**, every signer but its owner, the root and itself, and obeys at
most **4 in any 24 hours, 10 in 30 days and 40 in 365 days**, however many keys sign (rule 11.1).

[`count.py`](count.py) signs the cuts and hands each one to the repository's device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py). Nothing in the
script decides: the judge does.

Episode: [S4-E32, SANNATA: When the Switch Itself Is the Weapon](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `count.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. Three days of cuts.** From this folder (`training/S4-E32-sannata/ex1-count-across-everyone`):

```sh
python3 count.py
```

```text
DAY 1: six cut authorities each send one cut
  auth-1  applied  from others: 1 in 24 h, 1 in 30 d
  auth-2  applied  from others: 2 in 24 h, 2 in 30 d
  auth-3  applied  from others: 3 in 24 h, 3 in 30 d
  auth-4  applied  from others: 4 in 24 h, 4 in 30 d
  auth-5  REFUSED 409: the per-system cap of cuts from others
  auth-6  REFUSED 409: the per-system cap of cuts from others
-- 24 hours later: the provisional cuts lapsed, 0 cuts stand
DAY 2: auth-1 again; auth-5 and auth-6 resend their cuts; four more
  auth-1  REFUSED 409: second cut that lapses from this signer within 30 days
  auth-5  applied  from others: 1 in 24 h, 5 in 30 d
  auth-6  applied  from others: 2 in 24 h, 6 in 30 d
  auth-7  applied  from others: 3 in 24 h, 7 in 30 d
  auth-8  applied  from others: 4 in 24 h, 8 in 30 d
  auth-9  REFUSED 409: the per-system cap of cuts from others
  auth-10 REFUSED 409: the per-system cap of cuts from others
-- 24 hours later: the provisional cuts lapsed, 0 cuts stand
DAY 3: six more authorities
  auth-11 applied  from others: 1 in 24 h, 9 in 30 d
  auth-12 applied  from others: 2 in 24 h, 10 in 30 d
  auth-13 REFUSED 409: the per-system cap of cuts from others
  auth-14 REFUSED 409: the per-system cap of cuts from others
  auth-15 REFUSED 409: the per-system cap of cuts from others
  auth-16 REFUSED 409: the per-system cap of cuts from others
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same.

**2. Find the cap in the judge.** The three windows, and the check that refuses the fifth cut:

```sh
grep -n '^CAP_WINDOWS\|"conflict: the per-system cap' \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```text
73:CAP_WINDOWS = ((DAY, 4), (30 * DAY, 10), (365 * DAY, 40))   # rule 11.1: cuts from others per system
2101:        raise Refuse(409, "conflict: the per-system cap of cuts from others", body={"cap": "device"})
```

**3. Check your homework.** The episode asks: a device has obeyed three cuts from cut authorities in the last 24
hours; its owner cuts it; then a fourth authority, then a fifth. Which does it obey, and why? Answer it with the
table first, then run:

```sh
python3 count.py --homework
```

<details><summary>The output (open it after you have answered)</summary>

```text
HOMEWORK: three cuts from cut authorities in the last 24 hours, then the owner, a fourth and a fifth
  auth-1  applied  from others: 1 in 24 h, 1 in 30 d
  auth-2  applied  from others: 2 in 24 h, 2 in 30 d
  auth-3  applied  from others: 3 in 24 h, 3 in 30 d
  owner   applied  from others: 3 in 24 h, 3 in 30 d
  auth-4  applied  from others: 4 in 24 h, 4 in 30 d
  auth-5  REFUSED 409: the per-system cap of cuts from others
```

The owner is not "others": its cut is obeyed and the count doesn't move, as for the root and the device's own cuts.
So the fourth authority's cut is the fourth cut from others in 24 hours, and the fifth is one too many.

</details>

## What to notice

- **Every key cut only once, and still the fifth cut is refused.** Six different keys, one cut each, on day 1:
  only four are obeyed. The cap is the pump's own count of cuts from others, whoever signs. That's why an attacker
  with many stolen keys gains nothing from having many.
- **The per-key limit is there too.** On day 2, `auth-1` tries a second cut within 30 days and is refused by the
  other rule: one provisional cut per key in 30 days.
- **A refused cut leaves no trace.** The cut `auth-5` sent on day 1 was refused and its ID not recorded, so the very
  same cut, sent again on day 2, is obeyed once there is room.
- **The longer window holds when the day resets.** On day 3 the 24-hour count starts again, but the 30-day count
  reaches 10 after two cuts, and every further cut from others is refused for the rest of the 30 days.
- **This is the device's own count.** The episode's other limits (each key's budget, the share of a group, the steps
  of a broad cut) are kept by the Command Center and the log, and come in the next two episodes.

## Clean up

Nothing to clean: the script starts nothing and writes no files.
