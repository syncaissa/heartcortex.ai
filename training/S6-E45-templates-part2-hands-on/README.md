# S6-E45: Templates, Part 2: Build and Test Your First Device

**Try it yourself:** build the episode's first device on your laptop, from the MicroPython template and the HEART
bridge; give it a real check of its one analog sensor and unplug the sensor; then rate it with the HEART-Rating client
and record the hands-on tests you actually did.

The templates are in [`heart-templates/templates/`](../../heart-templates/templates/): the device template
[`micropython/main.py`](../../heart-templates/templates/micropython/main.py) and the bridge
[`bridge/heart_bridge.py`](../../heart-templates/templates/bridge/heart_bridge.py). The manual is
[`heart-templates/README.md`](../../heart-templates/README.md).

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-first-device-on-the-laptop](ex1-first-device-on-the-laptop/) | Copy the template and the bridge with `get-template.sh`, pipe one into the other, read the Card and Pulse, see `503` before a card line and `501`/`404` after; `touch fault.flag`, delete it, then stop the template | Steps 1 to 3; what the bridge answers; the Flatline rule: three silent intervals and the Pulse says `unknown` |
| [ex2-the-real-check](ex2-the-real-check/) | Replace the demo check with the book's ADC check using `add-check.py` (on a laptop a file stands in for the sensor); unplug the sensor, plug it back, short it | Step 4: a fast check with no side effects, true only strictly between 0 and 65535; the decision is the device's |
| [ex3-rate-it](ex3-rate-it/) | Rate the device through the bridge; record two hands-on tests you did in Examples 1 and 2, and rate again | Step 7: 8.9, Good (provisional), failing only `P4-CACHE`; hands-on tests are the product maker's job |

Do them in order: each one starts where the last one stopped, in a folder of its own, `~/my-device`. These
examples don't change your `my-heart` folder: this episode's device is a MicroPython template, a different program from
the Python template.

You need Python 3.8 or newer (3.9 for Example 3's rating client) and `curl`, on Linux, macOS or WSL. No board is
needed: `main.py` runs under ordinary Python. Nothing here contacts the internet, and no AI model is used.

> **Only test systems you own, or have the owner's written permission to test.** Here that is your own device on
> 127.0.0.1.

Episode: S6-E45, *Templates, Part 2: Build and Test Your First Device* (HEART-CORTEX training series). Source:
Chapter 22 of the book, and [`heart-templates/README.md`](../../heart-templates/README.md).
