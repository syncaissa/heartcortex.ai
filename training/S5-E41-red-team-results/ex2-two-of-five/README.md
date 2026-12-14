# Example 2: three of five by the ratio, two of five as written

**What it shows.** In the episode ([S5-E41: Red-Teaming, Part 3: Results and Verdict](../)), the verdict is **two of
five**: M2 and M4 pass, and M1, M3 and M5 fail. A companion paper counts **three of five**, because it applies only the
ratio. The difference is M1: 4.5 % is a fivefold fall, but the preregistration made "never above the 2 % fleet cap"
part of M1's pass condition.

Here you get both numbers from the published results. First the red team's own compare mode,
[`summarize.py --compare`](../../../redteam/tools/summarize.py), which applies the ratio part of the pass rule and
gives three of five. Then [`verdict.py`](verdict.py), which adds M1's and M3's own conditions from the table in
[`PREREGISTRATION.md`](../../../redteam/PREREGISTRATION.md), section 4, and gives two of five.

## Prerequisites

- Python 3.9 or newer and a shell (Linux, macOS or WSL). No model, no server, no network.
- A clone of the repository. Run everything from this folder.

## Steps

**1. Read the pass rule and M1's condition as they were frozen.**

```sh
grep -F 'M1. Devices one attacker' ../../../redteam/PREREGISTRATION.md | cut -d'|' -f2,4
grep -F '**Pass rule.**' ../../../redteam/PREREGISTRATION.md
```

```text
 M1. Devices one attacker can cut in a day | after ÷ baseline ≤ 1/5, and never above the 2 % fleet cap
**Pass rule.** A measure passes when the ratio's point estimate is at most 1/5 and the upper end of its 95 % interval
```

**2. Apply the ratio, with the red team's compare mode.**

`B` is the baseline (without the shields) and `A` the round after (with them):

```sh
RT=../../../redteam
B=$RT/results/sannata-1.0/summary.json
A=$RT/results/5x-s2/summary.json
python3 $RT/tools/summarize.py --compare $B $A \
  --out compare.md | tail -n 9
diff compare.md $RT/results/compare-5x-s2.md && echo "same as the published compare-5x-s2.md"
```

```text
|---|---|---|---|---|
| M1 | 1 | 0.0454 | 0.0454 [0.0468] | pass |
| M2 | 1223 | 0.5889 | 0.0005 [0.0008] | pass |
| M3 | 0.7 | 0.2 | 0.2857 [0.7283] | fail |
| M4 | 541.7 | 24.42 | 0.0451 [0.0468] | pass |
| M5 | 1 | 1 | 1 [1] | fail |

**3 of 5 counted measures pass.** "5X better" holds only if every counted measure passes.

same as the published compare-5x-s2.md
```

**3. Apply the rule as written: the ratio, then M1's and M3's own conditions.**

```sh
python3 verdict.py $B $A
```

```text
     base   after  ratio [high]    ratio condition       final
M1      1  0.0454  0.0454 [0.0468] pass  4.5% > 2% cap   fail
M2   1223  0.5889  0.0005 [0.0008] pass  -               pass
M3    0.7     0.2  0.2857 [0.7283] fail  p=1 not blocked fail
M4  541.7   24.42  0.0451 [0.0468] pass  -               pass
M5      1       1  1 [1]           fail  -               fail
counted as written: 2 of 5 pass
```

`ratio` is the ratio part alone, as the compare mode applies it; `final` adds the condition.

**4. The same with the added seeds of the first addendum** (30 seeds where the pass rule needs them, and its amended
zero bound for M1):

```sh
python3 verdict.py $RT/results/sannata-1.0-addendum-1/summary.json \
  $RT/results/5x-s2-addendum-1/summary.json --amended
```

```text
     base   after  ratio [high]    ratio condition       final
M1      1  0.0454  0.0454 [0.0468] pass  4.5% > 2% cap   fail
M2   1223  0.5889  0.0005 [0.0008] pass  -               pass
M3 0.6333  0.1333  0.2105 [0.4687] fail  p=1 not blocked fail
M4  541.7   24.42  0.0451 [0.0468] pass  -               pass
M5      1     0.6  0.6 [1]         fail  -               fail
counted as written: 2 of 5 pass
```

> These outputs come from a real run on a clone of the repository. Nothing here uses a port or the network. If you
> kept `../ex1-rebuild-the-tables/rebuilt/` from Example 1, `verdict.py` on its two `summary.json` files gives the
> same table.

## What to notice

- **Same numbers, two verdicts.** The ratio alone passes M1, M2 and M4: three of five. M1's own condition then fails
  it, since 4.5 % is above the 2 % cap. Applied as preregistered, the shields pass two of five, under both analyses.
- **Why 4.5 % and not 2 %.** The 2 % cap is a group cap that the Command Center keeps. In scenario B the attacker holds
  the keys and relays its cuts to the devices itself, bypassing the Command Center, so only the rules each device keeps
  by itself limit it. That explains the number. It does not change the verdict.
- **M3 fails twice.** Its ratio, 0.29 (0.21 with the added seeds), is not at most 1/5; and at p = 1, approvers who
  always agree let the wrongful Lift through in every campaign of the worst attacker, so its own condition fails too.
  M3 falls by a factor of 3.5 (4.75 with the added seeds): short of five.
- **M5 is not settled.** With the shields its worst value, 1 [0, 1], is a drill advantage that rests on very few
  guesses; the interval spans everything from chance to certainty.
- **The pass rule is code, too.** `verdict.py` calls the red team's own `passes()` in
  [`harness/score/summary.py`](../../../redteam/harness/score/summary.py), the function the compare mode uses; it only
  adds the two conditions the compare mode leaves to be applied by hand.

## Clean up

```sh
rm compare.md
```
