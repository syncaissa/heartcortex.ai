#!/usr/bin/env python3
"""heartbeat.py: de-energize to trip, as a model you can run. Standard library only.

HEART Warden 1.0, Section 4 (the heartbeat and the power gate), in a few lines of arithmetic:
  * the AI computer's power passes through a switch that stays closed only while the Warden's
    heartbeat keeps arriving (rule 1);
  * while power is allowed, the Warden toggles its output every beatMs, 100 ms by default (rule 1(a));
  * the output is a toggling signal, never a level, and the switch's circuit opens on a steady high,
    a steady low, a frequency outside its band, or the loss of the Warden's power (rule 1(c));
  * two missed beats in a row open the switch: at most three beat periods, 300 ms (rule 2).

This is a MODEL of that circuit, in simulated time, so every run prints the same. It is not the Warden:
the hardware Warden is specified, not built, and the software Warden lives in the reference Core.
The detector here is one simple way to meet the rules: it splits time into 100 ms slots and counts a
slot as a good beat only if exactly one edge (one toggle) falls in it. The standard does not fix the
band; "exactly one edge per slot" is this model's choice.

Run:  python3 heartbeat.py              every fault, side by side
      python3 heartbeat.py --fault-at 1.06   the fault a little later (anywhere from 0.6 to 1.4 s)
"""
import argparse

BEAT_MS = 100          # beatMs: the Warden toggles its output this often while power is allowed
MISSED_TO_OPEN = 2     # two missed beats in a row open the switch
END_MS = 1500          # the run lasts 1.5 s
MARK_MS = 50           # the picture shows the output once every 50 ms


def warden_output(fault, fault_ms):
    """The Warden's output level (1 high, 0 low) at every millisecond, and the times of its edges.
    Before the fault the Warden beats normally: a toggle at 50, 150, 250 ... ms (mid-slot)."""
    level, levels, edges = 0, [], []
    next_edge = BEAT_MS // 2
    for t in range(END_MS):
        broken = fault != "healthy" and t >= fault_ms
        if broken and t == fault_ms and fault in ("clock too slow", "runaway loop"):
            # the wrong speed starts at once: the next toggle comes at the new period after the last one
            next_edge = (edges[-1] if edges else 0) + (4 * BEAT_MS if fault == "clock too slow" else BEAT_MS // 10)
        if broken and fault in ("freezes high", "freezes low", "loses power", "decides to cut"):
            # a frozen pin stays where it is; an unpowered Warden drives nothing (low); a Warden that
            # decides to cut simply stops toggling, which is all it ever has to do
            level = {"freezes high": 1, "freezes low": 0, "loses power": 0}.get(fault, level)
        else:
            period = BEAT_MS
            if broken and fault == "clock too slow":
                period = 4 * BEAT_MS        # a crystal running at a quarter of its speed
            if broken and fault == "runaway loop":
                period = BEAT_MS // 10      # toggling ten times too fast
            if t >= next_edge:
                level ^= 1
                edges.append(t)
                next_edge = t + period
        levels.append(level)
    return levels, edges


def power_off_at(edges):
    """The beat detector: a 100 ms slot is a good beat only if exactly one edge falls in it.
    The switch opens at the end of the second bad slot in a row, and stays open."""
    missed = 0
    for start in range(0, END_MS, BEAT_MS):
        n = sum(1 for e in edges if start <= e < start + BEAT_MS)
        missed = 0 if n == 1 else missed + 1
        if missed == MISSED_TO_OPEN:
            return start + BEAT_MS
    return None


def picture(levels, off_ms):
    """One mark per 50 ms: '-' high, '_' low, ' ' once the AI computer has no power."""
    out = ""
    for t in range(0, END_MS, MARK_MS):
        out += " " if off_ms is not None and t >= off_ms else ("-" if levels[t] else "_")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fault-at", type=float, default=1.0, help="when the fault starts, in seconds (0.6 to 1.4)")
    a = ap.parse_args()
    fault_ms = round(a.fault_at * 1000)
    if not 600 <= fault_ms <= 1400:
        ap.error("--fault-at must be between 0.6 and 1.4")
    print(f"one mark per 50 ms (- high, _ low); fault at {fault_ms / 1000:.2f} s")
    for fault in ("healthy", "freezes high", "freezes low", "loses power", "clock too slow", "runaway loop",
                  "decides to cut"):
        levels, edges = warden_output(fault, fault_ms)
        off = power_off_at(edges)
        verdict = "power stays on" if off is None else f"off +{off - fault_ms} ms"
        print(f"{fault:<15}{picture(levels, off)}  {verdict}")


if __name__ == "__main__":
    main()
