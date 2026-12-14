#!/usr/bin/env python3
"""odds.py: what the limits on asking buy. Standard library only.

A persuasion campaign must fool every one of k approvers in the same round. Each person is fooled independently
with chance q per request, and may be asked about one subject (one cut, policy or restore) at most 3 times in their
life (HEART Command Center 1.0, HC 11.6.4(6)). The campaign then wins at most

    P(win) <= 1 - (1 - q^k)^3          (the note under HC 11.6.4(6); about 3 % for k = 5, q = 0.4)

This script works the bound out, checks it with 200,000 simulated campaigns (a fixed seed, so the output is the same
every run), and shows what happens without the cap of 3: asking again and again, the attacker wins in the end.

Run:  python3 odds.py            (the episode's numbers: k = 5 approvers, q = 0.4)
      python3 odds.py K Q        (your own; the homework's numbers, once you've worked them out by hand)
"""
import random, sys

k = int(sys.argv[1]) if len(sys.argv) > 1 else 5
q = float(sys.argv[2]) if len(sys.argv) > 2 else 0.4
ASKS = 3                                    # per approver, per subject, for life (HC 11.6.4(6))

one_round = q ** k                          # every one of the k fooled in one round
bound = 1 - (1 - one_round) ** ASKS         # at least one of the 3 rounds fools them all
print(f"k = {k} approvers, each fooled with chance q = {q} per request")
print(f"{'one round fools all ' + str(k) + ':':<30}q^{k} = {one_round:.4f}")
print(f"{'at most ' + str(ASKS) + ' rounds, ever:':<30}P(win) <= 1 - (1 - q^{k})^{ASKS} = {bound:.4f}  (about {bound:.0%})")

# The same by simulation: each round, each approver is fooled or not, independently.
rng = random.Random(29)
TRIALS = 200_000
wins = sum(any(all(rng.random() < q for _ in range(k)) for _ in range(ASKS)) for _ in range(TRIALS))
print(f"{'simulated, ' + format(TRIALS, ',') + ' campaigns:':<30}{wins / TRIALS:.4f}")

# Without the lifetime cap: the attacker asks again after every refusal, as often as the waits allow.
print("without the cap of 3 (asking again, round after round):")
for rounds in (10, 30, 100, 365):
    print(f"   after {rounds:>3} rounds:  {1 - (1 - one_round) ** rounds:.1%}")
