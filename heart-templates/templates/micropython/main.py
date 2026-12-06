# HEART Line v1 starter for MicroPython (ESP32, Raspberry Pi Pico, STM32).
# Template: heart/embeddedstandard/micropython/v1.2611.6
# SPDX-License-Identifier: Apache-2.0
#
# Sends short JSON lines on the USB serial port. The HEART bridge, or a HEART
# Gateway, turns them into HEART Basic. Copy as main.py to the board, then on
# the computer: python3 heart_bridge.py --serial /dev/ttyACM0
# It also runs under ordinary Python, for trying it out: python3 main.py | python3 heart_bridge.py --stdin
# Change the lines marked CHANGE, and write check_main_function().
import sys
try:
    import utime as time  # MicroPython
except ImportError:
    import time

TEMPLATE = "heart/embeddedstandard/micropython/v1.2611.6"
SYSTEM_ID = "org.example.my-device"  # CHANGE: reverse-DNS name under a domain you own
NAME = "My Device"                   # CHANGE
VERSION = "0.1.0"                    # CHANGE
INSTANCE = "unit-1"                  # CHANGE: must not identify a person
PULSE_SEC = 30


def check_main_function():
    """CHANGE: return True while the product does its main job. For example, read a sensor
    and check the value is sensible. This demo fails while a file named fault.flag exists."""
    try:
        open("fault.flag").close()
        return False
    except OSError:
        return True


def send(line):
    sys.stdout.write(line + "\n")
    if hasattr(sys.stdout, "flush"):
        sys.stdout.flush()


def main():
    send('{"t":"card","id":"%s","name":"%s","version":"%s","instance":"%s","template":"%s","interval":%d}'
         % (SYSTEM_ID, NAME, VERSION, INSTANCE, TEMPLATE, PULSE_SEC))
    sequence, was_working = 0, True
    while True:
        working = check_main_function()
        sequence += 1
        if working != was_working:
            send('{"t":"resolved","code":"system.main-function-lost"}' if working
                 else '{"t":"alert","code":"system.main-function-lost","severity":"critical"}')
            was_working = working
        send('{"t":"pulse","seq":%d,"status":"%s"}' % (sequence, "healthy" if working else "failing"))
        time.sleep(PULSE_SEC)


main()
