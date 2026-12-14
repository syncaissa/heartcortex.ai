# Example 2: write the real check, then unplug the sensor

**What it shows.** In the episode ([S6-E45: Templates, Part 2](../)), step 4 replaces the template's demo check with
the product's own test. The book's example is a Raspberry Pi Pico with the level sensor on ADC pin 26: read
`ADC(26).read_u16()` and return `True` only for a value strictly between 0 and 65535. A reading of exactly 0 or 65535
means the sensor is open or shorted. The check must be fast and free of side effects: it runs every interval, and it
must never change the product.

[`add-check.py`](add-check.py) writes that check into your `main.py`. On the board it reads the ADC. On a laptop
there is no `machine` module, so the same function reads the number from a file named `sensor.value`, which stands in
for the sensor. Then you "unplug" it, and see that the decision is made by the device's own code.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). No board is needed.
- The `~/my-device` folder from [Example 1](../ex1-first-device-on-the-laptop/), with its bridge stopped and no
  `fault.flag`. Or make a fresh one, from this folder:

  ```sh
  PULSE_SEC=5 sh ../ex1-first-device-on-the-laptop/get-template.sh ~/my-device
  ```

- Port 43278 free.

## Steps

**1. Write the real check.** From this folder:

```sh
python3 add-check.py ~/my-device/main.py
grep -n -A13 '^def check_main_function' ~/my-device/main.py
```

```text
~/my-device/main.py: check_main_function() now reads the level sensor (on a laptop: the file sensor.value).
24:def check_main_function():
25-    """The tank sensor's own check: True only while the level sensor gives a sensible reading.
26-    Fast and free of side effects: it only reads, and it never changes the product."""
27-    try:
28-        from machine import ADC          # on the board (MicroPython on a Raspberry Pi Pico)
29-        value = ADC(26).read_u16()       # the level sensor on ADC pin 26, 0 to 65535
30-    except ImportError:                  # on a laptop: the file sensor.value stands in for the sensor
31-        try:
32-            with open("sensor.value") as f:
33-                value = int(f.read())
34-        except (OSError, ValueError):
35-            return False                 # no reading at all: the main job cannot be done
36-    return 0 < value < 65535             # exactly 0 or 65535: open or shorted
37-
```

(Your own home folder is printed where this shows `~`.) Nothing else in `main.py` changes.

**2. Plug in the "sensor" and start the device.** In the first terminal:

```sh
cd ~/my-device
echo 31000 > sensor.value
sh -c 'echo $$ > main.pid; exec python3 main.py' | python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

In a second terminal:

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
```

```text
        "status": "healthy",
```

**3. Unplug it.** An open input reads 0:

```sh
cd ~/my-device
echo 0 > sensor.value
sleep 6
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"code"|"severity"|"status"'
```

The first terminal shows `HEART escalate: system.main-function-lost on org.example.tank-sensor`, and:

```text
        "status": "failing",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
```

**4. Plug it back in, then short it.**

```sh
echo 31000 > sensor.value
sleep 6
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
echo 65535 > sensor.value
sleep 6
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"code"|"status"'
```

```text
        "status": "healthy",
        "status": "failing",
                "code": "system.main-function-lost",
                "status": "escalated",
                "code": "system.main-function-lost",
                "status": "resolved",
```

The newest alert comes first: the short is a new, open alert; the unplugging of step 3 is resolved. The first
terminal shows a second `HEART escalate` line.

**5. Leave it healthy** for [Example 3](../ex3-rate-it/):

```sh
echo 31000 > sensor.value
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above.

## What to notice

- **One function changed, and the device's main job is now real.** The demo's `fault.flag` is gone; the check reads
  the sensor the product depends on. Both a broken wire (0) and a short (65535) count as "the main job has stopped".
- **The check only looks.** It reads one value and returns. It never retries, resets or writes anything: a check with
  side effects is one of the book's common mistakes.
- **The decision is made by the device, not the bridge.** The bridge only relays the `alert` and `resolved` lines
  that `main.py` sent. On a board (step 5 of the book: copy the file to the board as `main.py`, then
  `stty -F /dev/ttyACM0 115200 raw` and `python3 heart_bridge.py --serial /dev/ttyACM0`) the same code reads
  `ADC(26)`, and unplugging the real sensor is decided on the board. That part was not run here: this example has no
  board.

## Stop and clean up

Keep the device running if you go on to [Example 3](../ex3-rate-it/). Otherwise press Ctrl+C in the first terminal,
and, if you are done with it:

```sh
rm -r ~/my-device
```
