# Example 2: a key's budget and a group's cap

**What it shows.** In the episode, Shield 1 is arithmetic. Besides each device's own cap (Example 1 of episode 32),
the Command Center and every witness keep two more counters (HEART Command Center 1.0, Section 4.6):

- **A budget per cut authority key** (rule 4): the requests a key signs may weigh at most 100 in any 30 days and 300
  in any 365 days. A broadcast or broad cut weighs 100; a cut naming single devices weighs 1 for each. Every request
  is written to the log as an `attempt` **before** it is judged, so a refused try costs as much as one that succeeds
  (rule 4(c)). A new key may spend only a tenth for its first 90 days (rule 4(a)), and the root certifies at most 2
  new cut keys per organisation, and 6 in all, in any 30 days (rule 11).
- **A cap per group** of 100 devices or more (rule 10): cuts from others may reach at most 2 % of the group in any
  24 hours, 6 % in 30 days and 20 % in 365 days, rounded down. The group's size is the smallest of its census counts
  over the last 30 days and its count now (rule 10(a)).

[`counters.py`](counters.py) is a small counting model written for this example, not the reference Command Center:
it counts, it signs nothing. Its `--homework` part uses the repository's own bucket function
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)) to find which
stations each broadcast reaches at step 1.

Episode: [S4-E33, SANNATA Shields 1 to 3](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run it:**

```sh
cd training/S4-E33-sannata-shields-1-3/ex2-three-counters
python3 counters.py
```

```text
1. An old key (certified a year ago) that retries (30 d, 365 d: weight charged so far)
   day  request                weight  verdict    30 d 365 d
     0  broadcast                 100  ok          100   100
     0  the same, retried         100  409: 30 d   200   200
     0  one single device           1  409: 30 d   201   201
    31  a broadcast, day 31       100  409: 365 d  100   301

2. A brand-new key (certified today): a tenth for 90 days, so 10 in 30 days
   day  request                weight  verdict    30 d 365 d
     0  a cut naming 9 devices      9  ok            9     9
     1  one more device             1  ok           10    10
     2  and one more                1  409: 30 d    11    11
     3  broadcast                 100  409: 30 d   111   111

3. New cut keys the root may certify in 30 days (rule 11: 2 per organisation, 6 in all)
   a new key for water-co  -> certified   (1 of 6 in all)
   a new key for water-co  -> certified   (2 of 6 in all)
   a new key for water-co  -> refused by the witnesses   (2 of 6 in all)
   …
   a new key for rail-co   -> certified   (6 of 6 in all)
   a new key for farm-co   -> refused by the witnesses   (6 of 6 in all)

4. Group caps (rule 10): cuts from others reaching a group, rounded down
   size   24 hours  30 days  365 days
      99   no group cap: each device keeps its own
     100        2        6        20
     149        2        8        29
     150        3        9        30
     199        3       11        39
     400        8       24        80
   10000      200      600      2000

5. Registering a burst of devices just before an attack
   census over 30 days: 120 ... 120, today 320; size taken = 120; 24-hour cap = 2
```

**2. Do the episode's homework on paper first:** 400 pump stations under one honest Command Center, and a thief with
three stolen cut keys. How many stations can others cut in a day? Then check your reasoning:

```sh
python3 counters.py --homework
```

```text
Homework: 400 pump stations under one honest Command Center; three stolen cut keys, each a year old.
(1) The 400 stations are one owner's group: caps 8 a day, 24 in 30 days, 80 a year.
(2) Key 1 broadcasts: weight 100, its whole 30-day budget, charged before it is judged.
    Step 1 reaches 6 (bucket below 100): 6 of the 8 today.
    Step 2 would reach 38: past the cap, so the rollout stops at step 1.
(2) Key 2 broadcasts: weight 100, its whole 30-day budget, charged before it is judged.
    Step 1 reaches 1 (bucket below 100): 7 of the 8 today.
    Step 2 would reach 46: past the cap, so the rollout stops at step 1.
(2) Key 3 broadcasts: weight 100, its whole 30-day budget, charged before it is judged.
    Step 1 would reach 5 more: 7 + 5 > 8. 409 refused, cap: fleet. The attempt still costs key 3 its 100.
(3) Others cut 7 stations today, never more than 8. Each keeps pumping without its AI.
```

The keys come from fixed seeds, so your output is the same.

## What to notice

- **Retrying doesn't help.** The old key's retry is refused, but charged: 200 in 30 days. Even one single device is
  then refused. On day 31 the 30-day sum is back to 100, yet the broadcast is still refused, because the refused
  attempts filled the 365-day budget too (301 > 300).
- **A new key can't broadcast at all.** Its tenth is 10 in 30 days: ten single devices, and nothing more.
- **Few new keys.** A thief can't simply ask for many fresh keys: at most 2 per organisation and 6 in all every
  30 days, and the witnesses refuse the rest.
- **Rounded down, and the smallest size.** A group of 149 loses at most 2 brains a day, like a group of 100.
  Registering 200 devices today doesn't raise a 120-device group's cap: the size taken is the smallest count of
  the last 30 days.
- **The homework.** The book's answer works with "about 1 %" of 400, about 4 stations a key: about 8 for two keys,
  and the third refused. With real buckets the slices are 6, 1 and 5: the first two fit within 8, the third would
  pass it, so it is refused and its attempt is still charged. Either way, others cut at most 8 stations in a day,
  and each station keeps pumping: a cut removes only the AI.
- **Not shown here:** the device's own cap (at most 4 cuts from others a day, whatever any Command Center says) and
  the cohorts and alarms at 80 % that make all of this visible on `GET /cc/v1/sannata`.

## Clean up

Nothing was started and nothing was written.
