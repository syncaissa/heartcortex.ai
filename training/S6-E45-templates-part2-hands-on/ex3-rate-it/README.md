# Example 3: rate it, and record the hands-on part you did

**What it shows.** In the episode ([S6-E45: Templates, Part 2](../)), step 7 is "rate it", and the book's line is
that a HEART that has not been tested is a promise, not a HEART. Every template that could be built scores 8.9, Good
(provisional), and fails one should test, `P4-CACHE`, because its Card carries no ETag. It stays provisional because
the hands-on tests must be done by each product maker, on their own product: a template cannot press your product's
button or pull its cable.

Here you rate your own device, through the bridge, with the HEART-Rating client
([`heart_rating.py`](../../../heart-rating/client/heart_rating.py)), and see the same result. Then you record two
hands-on tests you really did in Examples 1 and 2, and see what they change, and what they do not.

## Prerequisites

- Python 3.9 or newer (the client needs it), `curl`, and a shell (Linux, macOS or WSL).
- Your device from [Example 2](../ex2-the-real-check/), running through the bridge on port 43278, with a healthy
  `sensor.value`. If it is not running, in a terminal:

  ```sh
  cd ~/my-device
  echo 31000 > sensor.value
  sh -c 'echo $$ > main.pid; exec python3 main.py' | python3 heart_bridge.py --stdin
  ```

## Steps

**1. Rate it.** In a second terminal, from this folder. The report has a line for each of the 404 tests, so it goes
into `rating.txt`; the full report, as JSON, into `report.json`.

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --json report.json > rating.txt
grep -A1 '^  FAIL' rating.txt
tail -n 6 rating.txt
```

```text
  FAIL  should   P4-CACHE                   The Card carries an ETag
                                            -> header etag missing
  12 passed, 1 failed, 218 not tested, 173 not applicable
  required tests run: 4%
  cap: Some required tests were not run, so the rating is provisional.

  HEART-Rating: 8.9 / 10  Good (provisional)
```

**2. See the score behind the number.**

```sh
python3 -c "import json; r=json.load(open('report.json')); print('score', r['score'], '->', r['rating'], r['label'], 'provisional' if r['provisional'] else '', '(metrics', r['metricsVersion'] + ')')"
```

```text
score 9.7 -> 8.9 Good provisional (metrics 2026.12.12)
```

**3. Find two hands-on tests you have already done.**

```sh
grep -A1 -E ' (P2-A1-1|P4-LINE-BRIDGE) ' rating.txt
```

```text
  ----  must     P2-A1-1                    It notices when its main job stops, changes status and raises an alert
                                            -> hands-on test: record the result in the config file
--
  ----  must     P4-LINE-BRIDGE             A HEART Line bridge follows the bridge rules
                                            -> hands-on test: record the result in the config file
```

`P4-LINE-BRIDGE` asks for what you checked in Example 1: nothing served before a card line, each line becomes the
matching message, an alert resolved on `resolved`, `unknown` after three silent intervals, and the Card keeps the
device's template. `P2-A1-1` asks for what you did in Example 2: break the main job, and see the status change and an
alert raised. (Its full form uses the time on the product's test sheet; on a laptop this is a rehearsal.)

**4. Record them, and rate again.** Record only tests you actually did:

```sh
cat > my-hands-on.json <<'EOF'
{
  "manual": {
    "P4-LINE-BRIDGE": "pass",
    "P2-A1-1": "pass"
  }
}
EOF
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --config my-hands-on.json --json report.json > rating.txt
grep -E ' (P2-A1-1|P4-LINE-BRIDGE) ' rating.txt
tail -n 6 rating.txt
```

```text
  PASS  must     P2-A1-1                    It notices when its main job stops, changes status and raises an alert
  PASS  must     P4-LINE-BRIDGE             A HEART Line bridge follows the bridge rules
  14 passed, 1 failed, 216 not tested, 173 not applicable
  required tests run: 5%
  cap: Some required tests were not run, so the rating is provisional.

  HEART-Rating: 8.9 / 10  Good (provisional)
```

> These outputs come from a real run, against a test port; the client's output does not show the port in these
> lines. The metrics version is the one in your clone: a later version may add tests, so your counts may differ.

## What to notice

- **The template's result, on your device.** 8.9, Good, provisional, with `P4-CACHE` the only failure: the same as
  every template that could be built in the release round. A should failure blocks nothing.
- **The score is higher than the rating.** 9.7 is the share of weight passed among the tests that were run, times 10;
  then the cap applies, because required tests were not run, so the rating is at most 8.9 and marked provisional.
- **Two hands-on results moved the score, not the cap.** They passed, so the score rose a little, but 216 required
  hands-on tests are still not run. Only the product maker can do them, on the real product; until then the rating
  stays provisional.
- **A hands-on result is taken as you write it.** The client cannot check it, which is exactly why you record only
  what you did. A "pass" you did not test is the untested "tested" label the book warns about.

## Stop and clean up

Press Ctrl+C in the first terminal. Then, in this folder:

```sh
rm rating.txt report.json my-hands-on.json
rm -r ~/my-device
```
