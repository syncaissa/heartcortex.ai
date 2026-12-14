# Example 3: write your own two-function port for the bare-metal C template

**What it shows.** The bare-metal C template separates the Heart from the hardware with a port of just two
functions: one puts a character on the serial line, the other checks the main job. The core,
[`../../../heart-templates/templates/c-baremetal/heart_line.c`](../../../heart-templates/templates/c-baremetal/heart_line.c),
is 38 lines, with no heap and no standard I/O. Here you replace the template's Linux port with your own,
[`my_port.c`](my_port.c), whose check borrows the Arduino template's idea: a sensor reading of exactly 0 or 1023 is
an open or shorted sensor. The tick is called from the product's main loop, never from a safety interrupt.

Episode: S6-E44, *Templates: A First Device in an Afternoon, Part 1*, slides 19, 20 and 21.

## Prerequisites

- A C compiler as `cc` (gcc or clang; on macOS, the Xcode command line tools), Python 3.8 or newer, `curl`, and a
  shell (Linux, macOS or WSL). Without a compiler, read `my_port.c` and skip to "What to notice".
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` (or any free port) after `--stdin` in step 3, and use that port
  below.

## Steps

**1. Pick the bare-metal C template, and add your port.** From this folder:

```sh
python3 ../ex1-pick-your-template/pick.py c-baremetal ~/heart-try/c-device --id org.example.plant-sensor --name "Plant Sensor" --instance pot-4
cp my_port.c ~/heart-try/c-device/
```

```text
Copied heart/embeddedstandard/c-baremetal/v1.2611.6 into ~/heart-try/c-device
  template c-baremetal · HEART 1 · released November 2026 (.6: a later release in the same month)
  status: tested · 8.9
Your CHANGE lines now read:
  heart_line.h:16: #define HEART_SYSTEM_ID "org.example.plant-sensor" /* CHANGE: reverse-DNS name under a domain you own */
  heart_line.h:17: #define HEART_NAME      "Plant Sensor"             /* CHANGE */
  heart_line.h:18: #define HEART_VERSION   "0.1.0"                 /* CHANGE */
  heart_line.h:19: #define HEART_INSTANCE  "pot-4"                /* CHANGE: must not identify a person */
Then write the check of your main job: the function marked CHANGE.
Run it:  cd ~/heart-try/c-device && cc -std=c99 -Wall -Wextra -Werror -o heart heart_line.c port_linux.c && ./heart | python3 heart_bridge.py --stdin
```

**2. Build the core with your port instead of `port_linux.c`.** The core does not change at all:

```sh
cd ~/heart-try/c-device
cc -std=c99 -Wall -o heart heart_line.c my_port.c
wc -l heart_line.c
```

```text
38 heart_line.c
```

The build prints nothing: no warnings. (The release harness builds the template with `-Wall -Wextra -Werror`; your
port passes that too.)

**3. Give the "sensor" a sensible reading, and run.** `my_port.c` reads the sensor value from a file,
`sensor.txt`, so you can change it by hand:

```sh
echo 512 > sensor.txt
./heart | tee device.log | python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running. In a second terminal:

```sh
cd ~/heart-try/c-device
cat device.log
```

```text
{"t":"card","id":"org.example.plant-sensor","name":"Plant Sensor","version":"0.1.0","instance":"pot-4","template":"heart/embeddedstandard/c-baremetal/v1.2611.6","interval":30}
{"t":"pulse","seq":1,"status":"healthy"}
```

**4. Short the sensor.** A reading of exactly 1023 is the top of a 10-bit range: a shorted sensor. Wait up to 30
seconds for the next tick:

```sh
echo 1023 > sensor.txt
# wait up to 30 seconds
tail -n 2 device.log
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"code"|"status"'
```

```text
{"t":"alert","code":"system.main-function-lost","severity":"critical"}
{"t":"pulse","seq":2,"status":"failing"}
                "code": "system.main-function-lost",
                "status": "escalated",
```

The first terminal shows `HEART escalate: system.main-function-lost on org.example.plant-sensor`. Try `echo 0` too:
an open sensor fails in the same way.

**5. Fix it.**

```sh
echo 600 > sensor.txt
# wait up to 30 seconds
tail -n 2 device.log
```

```text
{"t":"resolved","code":"system.main-function-lost"}
{"t":"pulse","seq":3,"status":"healthy"}
```

> These outputs come from a real run. That run used a test port (`--port`), so its `listening` line showed that
> port; on the default you see 43278, as above.

## What to notice

- **Two functions are the whole port.** `my_port.c` gives the core `put` and `check`, and nothing else. On a chip,
  `put` writes the UART's data register (see `port_cortex_m.c` in the template, an example port for an STM32-style
  Cortex-M chip that has not yet run on a chip) and `check` reads the real sensor.
- **The core never changed.** The same 38 lines of `heart_line.c` build with `port_linux.c`, with `port_cortex_m.c`,
  and with your port. They use no heap and no standard I/O: every character goes out through `put`.
- **The 0-or-1023 check is a smart default.** The two ends of the analog range usually mean a broken wire, not a
  real reading; the Arduino template's demo check does the same with `analogRead`.
- **The tick is called from the main loop.** In `main()`, the product's loop calls `heart_line_tick` every 30
  seconds, among its own work. The template's Cortex-M port warns: call it from the main loop or a low-priority task,
  never from a safety interrupt. The Heart watches the safety chain; it is never part of it.

## Stop and clean up

Press Ctrl+C in the first terminal (Python may print a `KeyboardInterrupt` traceback: that is normal). To remove
everything from this episode: `rm -rf ~/heart-try`.
