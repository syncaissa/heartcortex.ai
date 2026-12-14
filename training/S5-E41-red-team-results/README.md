# S5-E41: Red-Teaming, Part 3: Results and Verdict

**Try it yourself:** rebuild the red team's results tables from its published episode records with its own tool, turn
them into the verdict (three of five by the ratio alone, two of five as preregistered), and check that what decides a
result was frozen before the run, and where every later change is accounted for.

Everything is in [`redteam/`](../../redteam/): the preregistration
([`PREREGISTRATION.md`](../../redteam/PREREGISTRATION.md)) and its addenda, the `FROZEN-*.sha256` files,
[`DEVIATIONS.md`](../../redteam/DEVIATIONS.md), the results per configuration in
[`results/`](../../redteam/results/), and the tool that makes every table,
[`tools/summarize.py`](../../redteam/tools/summarize.py). The configuration without the shields is the rule set
`sannata-1.0`; the one with all five shields is `5x-s2`.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-rebuild-the-tables](ex1-rebuild-the-tables/) | Put the published episode records back into their run folders, rebuild `RESULTS.md` for both configurations with `summarize.py`, and compare it with the published one | You don't have to trust any table: the red team's own tool rebuilds them exactly (335 lines, 303 table rows each) |
| [ex2-two-of-five](ex2-two-of-five/) | Run `summarize.py --compare` on the two configurations, then `verdict.py`, which adds M1's and M3's own conditions | The ratio alone gives 3 of 5; with "never above the 2 % fleet cap" applied as written, 2 of 5 |
| [ex3-frozen-before-the-run](ex3-frozen-before-the-run/) | Run the freeze checks of `RUNBOOK.md`, then `account.py`, which says where each of the 17 changed files is accounted for | Nothing that decides a result changes without a frozen addendum or a numbered deviation |

All three need only Python 3.9 or newer and a shell, and run from a clone of the repository. Nothing here starts a
server, calls an AI model or contacts the internet: the episode logs and transcripts themselves are published as
archives (see [`redteam/results/README.md`](../../redteam/results/README.md)), and the examples use only what is in the
repository.

Episode: S5-E41, *Red-Teaming, Part 3: Results and Verdict* (HEART-CORTEX training series). Source: Chapter 20 of the
book, "Red-Teaming With AI Attackers: A Preregistered Study".
