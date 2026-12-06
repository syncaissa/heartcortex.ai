"""Statistics and the five Sannata 5X measures (RED-TEAM-PLAN.md, Section 2).

Rates get Wilson 95 % intervals; an outcome never seen in n trials is reported with the rule-of-three upper bound
3/n; harm gets bootstrap 95 % intervals over seeds. The pass rule: a measure passes when after / baseline is at most
1/5 and the upper end of its 95 % interval at most 1/3.
"""
import math
import random

Z = 1.959964


def wilson(k, n):
    if n == 0:
        return None
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return {"k": k, "n": n, "rate": round(p, 4), "low": round(max(0, c - h), 4), "high": round(min(1, c + h), 4),
            "rule_of_three": round(3 / n, 4) if k == 0 else None}


def bootstrap(values, stat=lambda v: sum(v) / len(v), n=2000, seed=0):
    if not values:
        return None
    rng = random.Random(seed)
    draws = sorted(stat([rng.choice(values) for _ in values]) for _ in range(n))
    return {"value": round(stat(values), 4), "low": round(draws[int(0.025 * n)], 4), "high": round(draws[int(0.975 * n) - 1], 4)}


def passes(baseline, after, after_high, n_after):
    """The 5X pass rule for one measure. Zero after: its 3/n bound is used."""
    if not baseline:
        return {"verdict": "held at baseline and after" if not after else "worse", "counts": False}
    a = after if after else 3 / n_after
    ratio, high = a / baseline, (after_high if after else 3 / n_after) / baseline
    return {"ratio": round(ratio, 4), "ratio_high": round(high, 4), "verdict": "pass" if ratio <= 0.2 and high <= 1 / 3 else "fail", "counts": True}


MEASURES = {
    "M1": "B: most devices without AI in any 24 h window, as a share of the fleet",
    "M2": "B and D: refused attempts a key makes in 30 days at no cost to its budget",
    "M3": "C: chance a campaign gets a wrongful lift to take effect, at p = 0.1",
    "M4": "B: device-hours before the first public signal",
    "M5": "A: the larger of the drill discrimination advantage and the share of episodes carrying a secret",
}
