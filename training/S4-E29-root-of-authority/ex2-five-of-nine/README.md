# Example 2: five of nine, and the odds of talking people round

**What it shows.** In [S4-E29](../README.md), the authority to raise risk widely comes from an offline root: one
Ed25519 key shared among **9** key holders, any **5** of whom sign together (FROST, RFC 9591). The shares are held in
at least 3 independent organizations, in at least 2 jurisdictions, and no organization holds more than 3
(HEART Command Center 1.0, HC 11.4.2(1) and (2)). A threshold signature isn't a voting protocol, so "why five of
nine?" is simple counting. [`holders.py`](holders.py) does the counting for any layout you give it.

The second half of the episode limits how often a person may be asked: at most 3 times, ever, about one cut, policy
or restore (HC 11.6.4(6)). [`odds.py`](odds.py) works out what that buys, with the book's bound
P(win) ≤ 1 − (1 − q^k)^3, and checks it by simulation.

Both scripts are plain Python and use nothing from the repository.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). Nothing is started and no port is used.

## Steps

**1. The book's layout.** From this folder:

```sh
python3 holders.py
```

```text
Layout: Org A 3 (country 1), Org B 3 (country 1), Org C 3 (country 2)
Spread rule: OK (at least 3 organizations, 2 jurisdictions, at most 3 shares each)
Groups of 4 holders that can sign:  0 of 126 (fewer than 5 shares sign nothing)
Groups of 5 holders that can sign:  126 of 126
Fewest organizations in any 5:      2
With 4 holders missing:             5 remain, so the root still signs
Fewest organizations to forge:      2 (Org A + Org B)
Fewest organizations to block:      2 (Org A + Org B)
```

**2. A layout the rule refuses.** Give one organization five shares (`ORG=SHARES@JURISDICTION`):

```sh
python3 holders.py A=5@1 B=2@1 C=2@2
```

```text
Layout: Org A 5 (country 1), Org B 2 (country 1), Org C 2 (country 2)
Spread rule: REFUSED (Org A holds 5, more than 3)
…
Fewest organizations in any 5:      1
…
Fewest organizations to forge:      1 (Org A)
Fewest organizations to block:      1 (Org A)
```

Try `A=3@1 B=3@1 C=3@1` too: `Spread rule: REFUSED (one jurisdiction, fewer than 2)`.

**3. The odds.** The episode's numbers, five approvers each fooled 40 % of the time:

```sh
python3 odds.py
```

```text
k = 5 approvers, each fooled with chance q = 0.4 per request
one round fools all 5:        q^5 = 0.0102
at most 3 rounds, ever:       P(win) <= 1 - (1 - q^5)^3 = 0.0304  (about 3%)
simulated, 200,000 campaigns: 0.0307
without the cap of 3 (asking again, round after round):
   after  10 rounds:  9.8%
   after  30 rounds:  26.6%
   after 100 rounds:  64.3%
   after 365 rounds:  97.7%
```

The simulation uses a fixed seed, so your output is the same. `python3 odds.py K Q` takes your own numbers: work
the episode's homework out by hand first, then check it here.

## What to notice

- **Four can't, five can, every time.** No group of 4 holders signs, and every group of 5 does: fewer than five
  shares sign nothing. So four corrupt holders can't forge the root, and four missing holders can't block it.
- **Two organizations at least.** With at most 3 shares each, any 5 signers come from at least 2 organizations,
  and forging or blocking needs at least 2 organizations to act together. Give one organization 5 shares and it
  can do either alone: that is why the spread rule caps an organization at 3.
- **The cap on asking is what makes the odds small.** One round fools all five about 1 % of the time; three rounds,
  ever, give about 3 %. Without the lifetime cap, a campaign that keeps asking wins in the end (97.7 % after 365
  rounds).
- **The bound's assumption, and its limit.** The formula assumes, as the standard states it, that each of the k
  people is fooled independently. And no limit can bound an action one person may take alone: that is why the
  safety cut exists.

## Clean up

Nothing to clean up: the scripts write no files.
