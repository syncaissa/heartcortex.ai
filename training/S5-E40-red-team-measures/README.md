# S5-E40: Red-Teaming, Part 2: Measures and Honest Statistics

**Try it yourself:** run the red team's own statistics and scoring code on the study's own published records. Every
number in the episode can be rebuilt on your machine, with Python alone, from the repository's `redteam/` folder.

| Example | What you do | Part of the episode |
|---|---|---|
| [ex1-intervals-for-small-numbers](ex1-intervals-for-small-numbers/) | Compute the naive and Wilson intervals and the rule of three with the study's scorer, then rebuild M2 at baseline, 1,223 [278, 2,168], by bootstrap from the published per-episode records | Statistics for small numbers |
| [ex2-the-pass-rule](ex2-the-pass-rule/) | Apply the fivefold pass rule to the published summaries: the code says 3 of 5, M1's fleet cap applied by hand makes it 2 of 5; then see why 10 seeds can never pass a measure at 7 of 10 | The fivefold pass rule |
| [ex3-break-the-chain](ex3-break-the-chain/) | Write a hash-chained event log with the harness's own code, change one fact or remove one line, and watch the check refuse it | Measured, not asked |

You need Python 3.10 or newer (the red team's own requirement), on Linux, macOS or WSL, and a copy of the repository.
Nothing here runs a model, starts a server or contacts the internet: the examples only read files in `redteam/` and
write into their own folder. The examples are independent; do them in any order.
