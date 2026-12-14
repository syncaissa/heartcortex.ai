#!/usr/bin/env python3
"""Step 4 of "a first device in an afternoon": replace the template's demo check with a real one.

Usage:  python3 add-check.py ~/my-device/main.py

The new check_main_function() is the book's example for a Raspberry Pi Pico with the level sensor on ADC pin 26:
it reads ADC(26).read_u16() and returns True only for a value strictly between 0 and 65535. A reading of exactly
0 or 65535 means the sensor is open or shorted (unplugged, or a broken wire), so the main job has stopped.

On a laptop there is no machine module, so the same function reads the number from a file named sensor.value
instead: that file stands in for the sensor. Nothing else in main.py changes. Python 3 standard library only.
"""
import re
import sys

REAL_CHECK = '''def check_main_function():
    """The tank sensor's own check: True only while the level sensor gives a sensible reading.
    Fast and free of side effects: it only reads, and it never changes the product."""
    try:
        from machine import ADC          # on the board (MicroPython on a Raspberry Pi Pico)
        value = ADC(26).read_u16()       # the level sensor on ADC pin 26, 0 to 65535
    except ImportError:                  # on a laptop: the file sensor.value stands in for the sensor
        try:
            with open("sensor.value") as f:
                value = int(f.read())
        except (OSError, ValueError):
            return False                 # no reading at all: the main job cannot be done
    return 0 < value < 65535             # exactly 0 or 65535: open or shorted


'''


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 add-check.py PATH/TO/main.py")
    path = sys.argv[1]
    text = open(path).read()
    if "ADC(26)" in text:
        sys.exit(f"{path} already has the real check: leaving it as it is.")
    # The demo check runs from "def check_main_function():" up to the next top-level "def ".
    new, n = re.subn(r"^def check_main_function\(\):\n.*?(?=^def )", lambda m: REAL_CHECK, text, count=1,
                     flags=re.M | re.S)
    if n != 1:
        sys.exit(f"check_main_function() not found in {path}")
    open(path, "w").write(new)
    print(f"{path}: check_main_function() now reads the level sensor (on a laptop: the file sensor.value).")


if __name__ == "__main__":
    main()
