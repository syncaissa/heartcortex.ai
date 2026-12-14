# S5-E37: A Label Is a Promise: Claims and Tests

**Try it yourself:** read the official tests the way a tester does, check for yourself why eight of ten does not pass
a target of 0.8, and put your own program on a test bench that talks to it only through its HEART API.

Part 9 of HEART-CORTEX, *Testing and Certification*, lists every test in its Section 6. The HEART-Rating metrics file,
[`heart-metrics.json`](../../heart-rating/metrics/heart-metrics.json), holds the same IDs with the same weights, and
the HEART-Rating client, [`heart_rating.py`](../../heart-rating/client/heart_rating.py), runs them from outside.
These examples use all three.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-read-a-test](ex1-read-a-test/) | Run `lookup.py`: count the 404 tests by group and weight, then read single tests (an ID, a weight, an "applies to", a kind and a "pass if") | Tests, IDs and weights; P6, the group that holds the kill-switch tests, is about half of them, most of those critical |
| [ex2-eight-of-ten](ex2-eight-of-ten/) | Run `wilson.py`: 8 of 10 against a target of 0.8, the fewest successes that pass in 30, 50 and 100 runs, and the rule of three for 30 clean runs | A rate test passes on the 95 % Wilson lower bound, not the observed rate; clean runs bound the failure rate, they never show zero |
| [ex3-the-bench](ex3-the-bench/) | Run the test suite against a fresh `my-heart`, add a tester's result, and open the results file | Black-box testing through the API; every test gets a result; a hands-on test is never passed by default |

Examples 1 and 2 need only Python 3.8 or newer and start no server. Example 3 needs Python 3.9 or newer (for the
client) and uses the `my-heart` folder of
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). Nothing here contacts the
internet: the template's `MONITOR` is off, the client reads the metrics file from your clone, and no AI model is used.

Episode: S5-E37, *A Label Is a Promise: Claims and Tests* (HEART-CORTEX training series). Source: Chapter 19 of the
book, and [Part 9](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md).
