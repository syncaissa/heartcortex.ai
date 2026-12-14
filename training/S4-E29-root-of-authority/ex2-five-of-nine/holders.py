#!/usr/bin/env python3
"""holders.py: why five of nine? Count it yourself. Standard library only.

The root key is one Ed25519 key shared among 9 key holders, any 5 of whom sign together (FROST, RFC 9591). The 9
shares are held in at least 3 independent organizations, in at least 2 jurisdictions, and no organization holds more
than 3 (HEART Command Center 1.0, HC 11.4.2(1) and (2)). A threshold signature is not a vote, so the rest is counting:
  - forging needs 5 shares; blocking needs 5 holders missing (then only 4 remain, and 4 sign nothing);
  - which organizations, together, hold enough shares to forge, or to block?

This script goes through every group of holders and every group of organizations, for the layout you give it.

Run:  python3 holders.py                          (the book's layout: A=3@1 B=3@1 C=3@2)
      python3 holders.py A=5@1 B=2@1 C=2@2        (your own: ORG=SHARES@JURISDICTION ...)
"""
import itertools, sys

K, N = 5, 9   # any 5 of 9 sign (HC 11.4.2(1))

# The layout: organization -> (shares, jurisdiction). The default is the episode's board: three organizations,
# two of them in one country, the third in another, three shares each.
args = sys.argv[1:] or ["A=3@1", "B=3@1", "C=3@2"]
orgs = {}
for a in args:
    name, rest = a.split("=")
    shares, place = rest.split("@")
    orgs["Org " + name] = (int(shares), "country " + place)

print("Layout: " + ", ".join(f"{o} {s} ({p})" for o, (s, p) in orgs.items()))

# 1. The spread rule (HC 11.4.2(2) and (2)(a)): checked before any counting.
problems = []
if sum(s for s, _ in orgs.values()) != N:
    problems.append(f"{sum(s for s, _ in orgs.values())} shares, not {N}")
if len(orgs) < 3:
    problems.append(f"{len(orgs)} organizations, fewer than 3")
if len({p for _, p in orgs.values()}) < 2:
    problems.append("one jurisdiction, fewer than 2")
problems += [f"{o} holds {s}, more than 3" for o, (s, _) in orgs.items() if s > 3]
print("Spread rule: " + ("OK (at least 3 organizations, 2 jurisdictions, at most 3 shares each)" if not problems
                         else "REFUSED (" + "; ".join(problems) + ")"))

# 2. Holders, one by one: label each share with its organization.
holders = [o for o, (s, _) in orgs.items() for _ in range(s)]
total = len(holders)


def groups(size):
    return list(itertools.combinations(range(total), size))


fours, fives = groups(K - 1), groups(K)
signs = lambda g: len(g) >= K   # a group signs when it holds at least 5 shares: one share each
print(f"Groups of 4 holders that can sign:  {sum(map(signs, fours))} of {len(fours)} (fewer than 5 shares sign nothing)")
print(f"Groups of 5 holders that can sign:  {sum(map(signs, fives))} of {len(fives)}")
fewest = min(len({holders[i] for i in g}) for g in fives)
print(f"Fewest organizations in any 5:      {fewest}")
print(f"With 4 holders missing:             {total - 4} remain, so the root still signs")


# 3. Organizations: which sets of them hold enough to forge (5 or more shares), or to block (more than 4 missing)?
def smallest(enough):
    for r in range(1, len(orgs) + 1):
        for combo in itertools.combinations(orgs, r):
            if enough(sum(orgs[o][0] for o in combo)):
                return combo
    return ()


forge = smallest(lambda s: s >= K)
block = smallest(lambda s: total - s < K)
print(f"Fewest organizations to forge:      {len(forge)} ({' + '.join(forge)})")
print(f"Fewest organizations to block:      {len(block)} ({' + '.join(block)})")
