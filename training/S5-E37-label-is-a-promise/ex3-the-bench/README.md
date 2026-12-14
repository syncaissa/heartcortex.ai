# Example 3: put your own program on the bench

**What it shows.** In the episode ([S5-E37: A Label Is a Promise](../)), the test bench has a product in the middle, a
test suite on one side and a tester on the other, and everything ends in one results file. The suite talks to the
product **only through its HEART API, from outside** (black-box testing), so it works whatever language the product
is written in.

Here the product is your own `my-heart` program, the test suite is the HEART-Rating client,
[`heart_rating.py`](../../../heart-rating/client/heart_rating.py), and you are the tester: [`tester.json`](tester.json)
records one hands-on result. The client reads the tests from the metrics file in your clone,
[`heart-metrics.json`](../../../heart-rating/metrics/heart-metrics.json), so nothing is downloaded. (The rating line
at the end is the subject of the next episode.)

## Prerequisites

- Python 3.9 or newer (the client needs it), and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

- Port 43278 free.

> **Only test systems you own, or have the owner's written permission to test.** Here that is your own program on
> 127.0.0.1.

## Steps

**1. Put the product on the bench.** In one terminal:

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Run the test suite.** In a second terminal, from this folder. The report has a line for every test, so it goes
into `bench.txt`; the results file goes into `results.json`.

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --json results.json > bench.txt
head -n 5 bench.txt
grep -A1 -E ' (P4-CACHE|P2-A1-1|SEC-02-TOKEN-AUDIENCE) ' bench.txt
tail -n 6 bench.txt
```

```text

HEART-Rating for org.example.my-heart
  target   http://127.0.0.1:43278
  claims   Feature Set basic, modules none
  metrics  2026.12.12 (../../../heart-rating/metrics/heart-metrics.json)
  ----  must     P2-A1-1                    It notices when its main job stops, changes status and raises an alert
                                            -> hands-on test: record the result in the config file
--
  FAIL  should   P4-CACHE                   The Card carries an ETag
                                            -> header etag missing
--
   n/a  critical SEC-02-TOKEN-AUDIENCE      A token issued for another system is refused
                                            -> system Feature Set is basic
  11 passed, 1 failed, 219 not tested, 173 not applicable
  required tests run: 4%
  cap: Some required tests were not run, so the rating is provisional.

  HEART-Rating: 8.9 / 10  Good (provisional)
```

To see the 11 that passed: `grep '^  PASS' bench.txt`. They are the auto tests a Basic HEART can answer: the Card,
the Pulse, the alert list, the HEART version header, the problem format, the "not implemented" answer for a
module it doesn't offer, and the port.

**3. Add the tester's result.** [`tester.json`](tester.json) records one hands-on result: `P4-LINE-BRIDGE` (a HEART
Line bridge follows the bridge rules) does not apply, because `my-heart` is not a bridge. On a real test sheet that
reason is written in the *Not applicable* box.

```json
{
  "manual": {
    "P4-LINE-BRIDGE": "not-applicable"
  }
}
```

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --config tester.json --json results.json > bench.txt
grep -A1 ' P4-LINE-BRIDGE ' bench.txt
grep 'passed,' bench.txt
```

```text
   n/a  must     P4-LINE-BRIDGE             A HEART Line bridge follows the bridge rules
                                            -> recorded by the tester as not applicable
  11 passed, 1 failed, 218 not tested, 174 not applicable
```

**4. Open the results file.**

```sh
python3 -c "import json; r = json.load(open('results.json')); print(r['system'], r['testedAt']); print('metrics', r['metricsVersion'], r['metricsSha256']); print(len(r['results']), 'results:', r['counts'])"
```

```text
org.example.my-heart 2026-12-14T22:01:45Z
metrics 2026.12.12 f89e15b2ba0406e00fec09cd072905cb0d466093585b72e5d20ad36ece3bbffe
404 results: {'pass': 11, 'fail': 1, 'untested': 218, 'not-applicable': 174}
```

> These outputs come from a real run. That run used a test port, so its `target` line showed that port; on the default
> you see 43278, as above. Your `testedAt` differs.

## What to notice

- **Black box.** The suite never looked inside `heart.py`. It read the Card and the Pulse, listed alerts and sent a
  few requests, as any consumer would. The same command tests a product written in Rust, C or anything else.
- **Every one of the 404 tests gets a result**: pass, fail, not tested (`----`) or not applicable (`n/a`), each with
  its reason. Nothing is left out of the results file.
- **Applies to.** `SEC-02-TOKEN-AUDIENCE` applies to Connected systems; `my-heart` is Basic, so it is not applicable,
  with that reason. It is not counted as a pass.
- **A hands-on test is never passed by default.** `P2-A1-1` stays `----` until a tester causes the faults and records
  the result. A tester records only what they actually did.
- **The results file names its metrics**, by version and SHA-256, so anyone can see which tests were run.
- **This is not yet a claim.** A claim needs a result for every test that applies to it, with every required one
  passed, and a self-tested claim needs a public Declaration with the full results. Here 218 tests have no result
  yet, so the claim is still to be earned.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal). Then, in this
folder:

```sh
rm bench.txt results.json
```

**Keep `~/my-heart`**: later episodes build on it.
