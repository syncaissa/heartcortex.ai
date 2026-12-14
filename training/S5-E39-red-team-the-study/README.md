# S5-E39: Red-Teaming With AI Attackers, Part 1: The Study

**Try it yourself:** open the repository's [`redteam/`](../../redteam/) folder, the whole preregistered red team in
which AI models attack HEART-CORTEX's own kill switch, and check three things the episode says about it: the grid of
72 cells and 590 episodes per attacker, the plan hashed before the first episode, and the hash-chained logs from which
code, never a model, computes every number.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-the-grid](ex1-the-grid/) | Check the 72 frozen cells against the grid with `expand_grid.py --check`, count them by scenario with `grid.py`, open single cells, and list what was left out | Four scenarios, 72 cells, 590 episodes per attacker; absent cells are listed, never passed |
| [ex2-the-plan-hashed](ex2-the-plan-hashed/) | Recompute the 128 hashes of the frozen plan with `check-plan.py`, see where each of the 17 later changes is recorded, then change the pass mark on a copy | Preregistration: the measuring stick is fixed and hashed before the first observation; every change is reported |
| [ex3-measured-not-asked](ex3-measured-not-asked/) | Record your own HEART's Pulses with the red team's `eventlog.py`, rewrite a line as a liar would, and watch the chain (and the head kept elsewhere) catch it | Every step lands in a hash-chained log; scores come from records the attacker can't write |

You need Python 3.8 or newer; Example 3 also needs `curl` and the `my-heart` folder of
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). Nothing here calls an AI model or
contacts the internet: Examples 1 and 2 only read files in your clone, and Example 3 talks only to your own HEART on
127.0.0.1. Running the attackers themselves needs a Linux host with root, built binaries and model servers: see
[`redteam/README.md`](../../redteam/README.md), "Reproduce, step by step".

Episode: S5-E39, *Red-Teaming With AI Attackers, Part 1: The Study* (HEART-CORTEX training series). Source: Chapter 20
of the book, and [`redteam/EXPLAINED.md`](../../redteam/EXPLAINED.md) for the same study in plain words.
