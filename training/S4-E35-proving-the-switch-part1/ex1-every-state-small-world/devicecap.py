#!/usr/bin/env python3
"""A tiny model checker for the device cap, written in plain Python.

It reads one of the repository's own TLC configurations of DeviceCap.tla
(heart-core-rs/formal/DeviceCap-*.cfg) and does what TLC does with it: start from the
initial state, take every possible step (a clock tick, a restart, the host setting the
wall clock, a cut from any signer, logged or not), and keep going until no new state
appears, checking every property in every state it reaches. If a property fails, it
prints the shortest path from the start to that bad state: the counterexample.

The model is a line-by-line copy of DeviceCap.tla, kept small so you can read it:
look for the same names (Clk, InWin, Pool, CapOK, SlotOK, Cut, Tick, Restart, SetWall).
It is a teaching copy, not the real thing: the repository's results come from TLC.

Usage:
  python3 devicecap.py DeviceCap-Design          # a configuration name from the repo
  python3 devicecap.py path/to/My-Config.cfg     # or any .cfg file of the same shape
  python3 devicecap.py --list                    # the configurations the repo has
Standard library only. Exit code 0: every property holds. 1: a property is violated.
"""
import itertools
import os
import re
import sys
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
# The repository root: three folders up from this example (training/<episode>/<example>).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FORMAL = os.path.join(REPO, "heart-core-rs", "formal")
EXEMPT = ("owner", "root", "system")   # never counted, never refused (in the design)
MUTATIONS = ("PerSigner", "RingInRAM", "WallClock", "CountsOwner", "UnloggedPerSigner")


def read_cfg(path):
    """Read the CONSTANTS and INVARIANT(S) of a TLC .cfg file."""
    consts, invs = {}, []
    for line in open(path, encoding="utf-8"):
        line = line.split("\\*")[0].strip()          # drop TLA+ comments
        m = re.match(r"^(\w+)\s*=\s*(.+)$", line)
        if m:
            name, val = m.groups()
            if val.startswith("{"):
                consts[name] = tuple(v.strip() for v in val.strip("{} ").split(",") if v.strip())
            elif val in ("TRUE", "FALSE"):
                consts[name] = val == "TRUE"
            else:
                consts[name] = int(val)
        m = re.match(r"^INVARIANTS?\s+(.+)$", line)
        if m:
            invs += m.group(1).split()
    return consts, invs


class DeviceCap:
    """DeviceCap.tla. A state is (now, wall, ring, hist, ownerRefused, ownRefused);
    ring and hist are frozensets of records (k signer, s stamp, j index, u unlogged)."""

    def __init__(self, c):
        self.c = c
        self.keys = c["Keys"]
        self.who = self.keys + EXEMPT

    def init(self):
        return (0, 0, frozenset(), frozenset(), False, False)

    # --- the device's rules -------------------------------------------------------
    def clk(self, st):                 # Clk: the clock the windows run on
        return st[1] if self.c["WallClock"] else st[0]

    def in_win(self, st, s, w):        # InWin(s, W)
        return self.clk(st) - w < s <= self.clk(st)

    def counted(self, k):              # Counted(k): whose cuts are counted and capped
        return k in self.keys or (self.c["CountsOwner"] and k == "owner")

    def pool(self, k):                 # Pool(k): whose records a cut from k counts against
        return {k} if self.c["PerSigner"] else set(self.who)

    def use(self, st, pool, w):        # Use(P, W)
        return sum(1 for r in st[2] if r[0] in pool and self.in_win(st, r[1], w))

    def cap_ok(self, st, k):           # CapOK(k)
        p, c = self.pool(k), self.c
        return (self.use(st, p, c["DayW"]) < c["DayCap"] and self.use(st, p, c["MonthW"]) < c["MonthCap"]
                and self.use(st, p, c["YearW"]) < c["YearCap"])

    def slot_ok(self, st, k):          # SlotOK(k): no unlogged record in the last MonthW ticks
        return not any(r[3] and self.in_win(st, r[1], self.c["MonthW"])
                       and (not self.c["UnloggedPerSigner"] or r[0] == k) for r in st[2])

    @staticmethod
    def new_rec(S, k, s, u):           # NewRec(S, k, s, u)
        return (k, s, sum(1 for r in S if r[0] == k and r[1] == s), u)

    # --- every possible step (Next), with a label for the counterexample ------------
    def next(self, st):
        now, wall, ring, hist, o_ref, own_ref = st
        c = self.c
        if now < c["Tmax"]:                                              # Tick
            yield "tick", (now + 1, wall + 1 if wall < c["WMax"] else wall, ring, hist, o_ref, own_ref)
        if c["RingInRAM"] and ring:                                      # Restart: the saved ring survives a
            yield "the host restarts the device: the ring is lost", \
                (now, wall, frozenset(), hist, o_ref, own_ref)            # restart, so only the mutation changes state
        for w in range(c["WMax"] + 1):                                   # SetWall(w)
            yield f"host sets the wall clock to {w}", (now, w, ring, hist, o_ref, own_ref)
        for k in self.who:                                               # Cut(k, u)
            for u in (False, True):
                if (u and k not in self.keys) or not self.counted(k):
                    continue
                kind = "an unlogged wide cut" if u else "a logged cut"
                if self.cap_ok(st, k) and (not u or self.slot_ok(st, k)):
                    ring2 = ring | {self.new_rec(ring, k, self.clk(st), u)}
                    hist2 = hist | {self.new_rec(hist, k, now, u)} if k in self.keys else hist
                    yield f"{k} sends {kind}: APPLIED", (now, wall, ring2, hist2, o_ref, own_ref)
                else:
                    yield (f"{k} sends {kind}: refused",
                           (now, wall, ring, hist, o_ref or k == "owner", own_ref or k in ("root", "system")))

    # --- the properties ---------------------------------------------------------------
    def recent(self, st, w):           # Recent(W): applied cuts from others in the last W ticks of real time
        return [h for h in st[3] if st[0] - w < h[1]]

    def check(self, st, name):
        c = self.c
        if name == "DeviceCapped":
            return (len(self.recent(st, c["DayW"])) <= c["DayCap"] and len(self.recent(st, c["MonthW"])) <= c["MonthCap"]
                    and len(self.recent(st, c["YearW"])) <= c["YearCap"])
        if name == "OneUnloggedPerDevice":
            return sum(1 for h in self.recent(st, c["MonthW"]) if h[3]) <= 1
        if name == "OwnerNeverCapped":
            return not st[4]
        if name == "OwnCutsNeverCapped":
            return not st[5]
        if name == "Inv":                # the inductive invariant (TypeOK is true by construction here)
            return st[2] == st[3]
        raise SystemExit(f"unknown property {name}")

    # --- symmetry: the keys are interchangeable (SYMMETRY Perms), as in TLC ------------
    def canon(self, st):
        best = None
        for perm in itertools.permutations(self.keys):
            m = dict(zip(self.keys, perm))
            f = lambda S: tuple(sorted((m.get(r[0], r[0]),) + r[1:] for r in S))
            v = (st[0], st[1], f(st[2]), f(st[3]), st[4], st[5])
            best = v if best is None or v < best else best
        return best


def describe(st):
    now, wall, ring, hist = st[:4]
    return f"real time {now}, wall clock {wall}, {len(ring)} in the ring, {len(hist)} cut(s) from others obeyed"


def run(cfg_path):
    consts, invs = read_cfg(cfg_path)
    name = os.path.splitext(os.path.basename(cfg_path))[0]
    m = DeviceCap(consts)
    on = [x for x in MUTATIONS if consts.get(x)]
    print(f"{name}: {len(m.keys)} keys, windows {consts['DayW']}/{consts['MonthW']}/{consts['YearW']} ticks, "
          f"caps {consts['DayCap']}/{consts['MonthCap']}/{consts['YearCap']}")
    print(f"mutation switched on: {', '.join(on) if on else 'none (the design)'}")
    print(f"checking {' '.join(invs)}")
    start = m.init()
    parent = {m.canon(start): None}            # canonical state -> (previous canonical state, step, state)
    queue = deque([start])
    raw = {start}
    bad = next((i for i in invs if not m.check(start, i)), None)
    end = start
    while queue and bad is None:               # breadth first: the first bad state found is the closest
        st = queue.popleft()
        for label, nxt in m.next(st):
            if nxt in raw:                     # a state already met, exactly as it is: skip it quickly
                continue
            raw.add(nxt)
            key = m.canon(nxt)
            if key in parent:                  # the same state with the keys renamed: already explored
                continue
            parent[key] = (m.canon(st), label, nxt)
            bad = next((i for i in invs if not m.check(nxt, i)), None)
            if bad:
                end = nxt
                break
            queue.append(nxt)
    if bad is None:
        print(f"PASS: all properties hold ({len(parent)} distinct states)")
        return 0
    path, key = [], m.canon(end)                # walk back from the bad state to the start
    while parent[key] is not None:
        prev, label, st = parent[key]
        path.append((label, st))
        key = prev
    path.reverse()
    print(f"FAIL: {bad} is violated after {len(path)} steps ({len(parent)} distinct states so far)")
    print("counterexample:")
    print(f"  0. start: {describe(start)}")
    for i, (label, st) in enumerate(path, 1):
        print(f"  {i}. {label}  ->  {describe(st)}")
    return 1


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    arg = sys.argv[1]
    if arg == "--list":
        for f in sorted(os.listdir(FORMAL)):
            if f.startswith("DeviceCap-") and f.endswith(".cfg"):
                print(f[:-4])
        return 0
    path = arg if arg.endswith(".cfg") else os.path.join(FORMAL, arg + ".cfg")
    if not os.path.exists(path):
        raise SystemExit(f"no such configuration: {path} (try --list)")
    return run(path)


if __name__ == "__main__":
    sys.exit(main())
