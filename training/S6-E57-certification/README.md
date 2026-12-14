# S6-E57: Certification: A Claim Anyone Can Check

**Try it yourself:** count how many of the standard's rules still have no test, read the fault set a tester causes
with its answers fixed in advance, and write a draft Declaration for your own program, bound to its results file by a
hash.

The rules are in [Part 9, *Testing and Certification*](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md):
what you can claim (Section 2), how a test run works and the fault set (Section 5), the Declaration (Section 7) and how
results become a claim (Section 8). The counter of untested rules is the standard's own tool,
[`must_trace.py`](../../specification_heartcortex/Version1/tools/must_trace.py).

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-every-rule-testable](ex1-every-rule-testable/) | Run `must_trace.py` and `share.py`: how many requirement clauses cite a test, how many no software test can check, how many have no test yet; run the ratchet `--check`; find the reference implementation's gap in the list | Every rule is meant to be testable; fewer than 4 % of the clauses are still without a test; the gap HC 7.9(15) has no Part 9 test yet |
| [ex2-the-fault-set](ex2-the-fault-set/) | Run `faultset.py`: the 23 rows G-01 to G-23 with the cause each should give, the rows new in 1.1, and a check of every fault code against the registry | The faults a tester causes, and the expected answers fixed before the first run |
| [ex3-declare-your-heart](ex3-declare-your-heart/) | Rate a fresh `my-heart`, then run `declare.py`: a draft Declaration with the claim, counts, measured and attested, the rating, known gaps and the results hash; change one byte of the results and check again | You may claim only what you have passed; a Declaration carries the hash of its results, so a changed file shows |

Examples 1 and 2 need only Python 3 and start no server. Example 3 needs Python 3.9 or newer (for the HEART-Rating
client) and uses the `my-heart` folder of
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). All three read the files of your
clone of this repository, so run them from inside it. Nothing here contacts the internet: the template's `MONITOR` is
off, the client reads the metrics file from your clone, and no AI model is used.

Episode: S6-E57, *Certification: A Claim Anyone Can Check* (HEART-CORTEX training series). Source: the chapter
"Certification, Regulation and the Road Ahead" of the book, and
[Part 9](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md).
