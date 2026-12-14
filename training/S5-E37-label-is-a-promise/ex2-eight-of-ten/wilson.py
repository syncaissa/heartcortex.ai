#!/usr/bin/env python3
"""Does a repeated test pass? The two rules of Part 9, Section 5.5.

Rate tests (HC 9.5.5(2)): run n times; pass only if the 95 % Wilson score lower bound of the
observed rate is at least the target:
    L = ( p + z^2/2n - z * sqrt( p(1-p)/n + z^2/4n^2 ) ) / ( 1 + z^2/n ),  p = successes / n,  z = 1.96

Every-run tests (HC 9.5.5(3)): pass only if no run failed; the Declaration states n and the
95 % upper bound of the failure rate, 3 / n (the rule of three).

Usage:
  python3 wilson.py 8 10 0.8           # 8 successes of 10, target 0.8: pass or fail?
  python3 wilson.py --need 0.8 30 50   # fewest successes that pass 0.8, in 30 runs and in 50 runs
  python3 wilson.py --every 30         # an every-run test with 30 clean runs

Standard library only.
"""
import math
import sys

Z = 1.96  # Part 9 fixes z = 1.96 (95 %)


def wilson_lower(k, n, z=Z):
    """95 % Wilson score lower bound of k successes in n runs."""
    p = k / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - spread) / (1 + z * z / n)


def rate_test(k, n, target):
    low = wilson_lower(k, n)
    verdict = "PASS" if low >= target else "FAIL"
    print(f"{k} of {n}: rate {k / n:.2f}, Wilson lower bound {low:.3f}: {verdict}")


def need(target, runs):
    for n in runs:
        # The smallest number of successes whose lower bound reaches the target.
        k = next((k for k in range(n + 1) if wilson_lower(k, n) >= target), None)
        if k is None:
            print(f"{n} runs: none passes, not even {n} of {n}; run more")
        elif k == 0:
            print(f"{n} runs: any result passes")
        else:
            print(f"{n} runs: at least {k} of {n} pass ({k - 1} gives {wilson_lower(k - 1, n):.3f})")


def every_run(n):
    print(f"{n} clean runs: PASS. Failure rate below about {3 / n:.3f}")
    print(f"(rule of three: 3/{n}, 95 % confidence). Not zero.")


def main(a):
    if len(a) == 3 and a[0] != "--need":
        rate_test(int(a[0]), int(a[1]), float(a[2]))
    elif len(a) >= 3 and a[0] == "--need":
        need(float(a[1]), [int(x) for x in a[2:]])
    elif len(a) == 2 and a[0] == "--every":
        every_run(int(a[1]))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
