#!/usr/bin/env python3
"""counters.py: Shield 1's arithmetic at the Command Center, the key budget and the group cap. Standard library only.

The device's own cap (4 / 10 / 40 cuts from others) is judged by the repository's code in episode 32. This script
works through the two counters the Command Center and the witnesses keep, with the numbers of HEART Command Center
1.0, Section 4.6:

  rule 4     a cut authority key's requests may WEIGH at most 100 in any 30 days and 300 in any 365 days.
             A broadcast or broad cut weighs 100; a cut that names single devices weighs 1 for each.
  rule 4(c)  every request is written to the log as an `attempt` BEFORE it is judged, so a refused try is charged too.
  rule 4(a)  a new key may spend only a tenth (10 and 30) for its first 90 days.
  rule 11    the root certifies at most 2 new cut keys per holder organisation, and 6 in all, in any 30 days.
  rule 10    a group of 100 devices or more loses at most 2 % of its brains to cuts from others in any 24 hours
             (6 % in 30 days, 20 % in 365 days), rounded down; its size is the SMALLEST of its census counts
             over the last 30 days and its count now.

This is a small model written for this example, not the reference Command Center: it counts, it signs nothing.
The homework uses the repository's own bucket function (API Standard 7.4 rule 9.8) to find which stations each
cut reaches at step 1:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (bucket)

Run:  python3 counters.py              the key budget, new keys and group caps
      python3 counters.py --homework   the episode's homework, to check your answer (try it on paper first)
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

BROAD = 100                                   # Section 1, Weight: a broadcast or broad cut
LIMITS = ((30, 100), (365, 300))              # rule 4: (window in days, most weight)
PROBATION_DAYS = 90                           # rule 4(a): a tenth of each limit
GROUP_SHARES = ((1, 2), (30, 6), (365, 20))   # rule 10: (window in days, per cent), for groups of 100 or more


class Key:
    """One cut authority key's charges on the log: (day, weight), whatever the outcome."""

    def __init__(self, name, certified_day):
        self.name, self.certified_day, self.charges = name, certified_day, []

    def limit(self, most, today):
        """Rule 4(a): a key in its first 90 days may spend a tenth of each limit."""
        new = today - self.certified_day < PROBATION_DAYS
        return most // 10 if new else most

    def spent(self, window, today):
        return sum(w for d, w in self.charges if today - d < window)

    def request(self, weight, today, what):
        """Rule 4(c): write the attempt first, charged to the key; then judge it against every window."""
        over = [win for win, most in LIMITS if self.spent(win, today) + weight > self.limit(most, today)]
        self.charges.append((today, weight))
        verdict = "409: %d d" % over[0] if over else "ok"
        print(ROW.format(today, what, weight, verdict, self.spent(30, today), self.spent(365, today)))


ROW = "   {:>3}  {:<22} {:>6}  {:<10} {:>4} {:>5}"
HEADER = ROW.format("day", "request", "weight", "verdict", "30 d", "365 d")   # spent: weight charged per window


def group_cap(size):
    """Rule 10: no cap under 100 devices; otherwise size times share, rounded down, per window."""
    if size < 100:
        return None
    return {win: size * pct // 100 for win, pct in GROUP_SHARES}


def budgets():
    print("1. An old key (certified a year ago) that retries (30 d, 365 d: weight charged so far)")
    print(HEADER)
    k = Key("auth-7", certified_day=-365)
    k.request(BROAD, 0, "broadcast")
    k.request(BROAD, 0, "the same, retried")
    k.request(1, 0, "one single device")
    k.request(BROAD, 31, "a broadcast, day 31")

    print("\n2. A brand-new key (certified today): a tenth for 90 days, so 10 in 30 days")
    print(HEADER)
    n = Key("auth-new", certified_day=0)
    n.request(9, 0, "a cut naming 9 devices")
    n.request(1, 1, "one more device")
    n.request(1, 2, "and one more")
    n.request(BROAD, 3, "broadcast")

    print("\n3. New cut keys the root may certify in 30 days (rule 11: 2 per organisation, 6 in all)")
    per_org, total = {}, 0
    for org in ("water-co", "water-co", "water-co", "grid-co", "grid-co", "rail-co", "rail-co", "farm-co"):
        ok = per_org.get(org, 0) < 2 and total < 6
        if ok:
            per_org[org] = per_org.get(org, 0) + 1
            total += 1
        print(f"   a new key for {org:<9} -> {'certified' if ok else 'refused by the witnesses'}"
              f"   ({total} of 6 in all)")

    print("\n4. Group caps (rule 10): cuts from others reaching a group, rounded down")
    print("   size   24 hours  30 days  365 days")
    for size in (99, 100, 149, 150, 199, 400, 10000):
        c = group_cap(size)
        print(f"   {size:>5}   " + ("no group cap: each device keeps its own" if c is None else
                                  f"{c[1]:>6}  {c[30]:>7}  {c[365]:>8}"))

    print("\n5. Registering a burst of devices just before an attack")
    census = [120] * 29 + [320]          # 30 days of census counts: 120 devices, then 200 more registered today
    size = min(census + [320])
    print(f"   census over 30 days: 120 ... 120, today 320; size taken = {size}; 24-hour cap = {group_cap(size)[1]}")


def homework():
    print("Homework: 400 pump stations under one honest Command Center; three stolen cut keys, each a year old.")
    stations = ["org.example.station-%03d" % n for n in range(1, 401)]
    cap = group_cap(len(stations))
    print(f"(1) The 400 stations are one owner's group: caps {cap[1]} a day, {cap[30]} in 30 days, {cap[365]} a year.")
    reached = 0          # rule 10(f): each cut counts every device of the group it reaches
    for i in (1, 2, 3):
        key = hs.ed25519_public(hashlib.sha256(b"S4-E33 stolen-%d" % i).digest())
        cid = "00000000-0000-4000-8000-%012d" % i
        step1 = {s for s in stations if hs.bucket(key, cid, s) < 100}      # rule 9.8: buckets below 100
        step2 = {s for s in stations if hs.bucket(key, cid, s) < 1000}     # buckets below 1,000
        print(f"(2) Key {i} broadcasts: weight 100, its whole 30-day budget, charged before it is judged.")
        if reached + len(step1) > cap[1]:
            print(f"    Step 1 would reach {len(step1)} more: {reached} + {len(step1)} > {cap[1]}."
                  f" 409 refused, cap: fleet. The attempt still costs key {i} its 100.")
            continue
        reached += len(step1)
        print(f"    Step 1 reaches {len(step1)} (bucket below 100): {reached} of the {cap[1]} today.")
        print(f"    Step 2 would reach {len(step2)}: past the cap, so the rollout stops at step 1.")
    print(f"(3) Others cut {reached} stations today, never more than {cap[1]}. Each keeps pumping without its AI.")


if __name__ == "__main__":
    homework() if "--homework" in sys.argv[1:] else budgets()
