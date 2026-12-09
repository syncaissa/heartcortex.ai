#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Template: heart/embeddedstandard/greenhouse-simulator/v1.2611.2
"""greenhouseSimulator.py: a simulated greenhouse irrigation system with a HEART inside, that reports to HEART Monitor.

A DEMONSTRATION ONLY. It waters no real plants and drives no real pump. Its numbers are plausible, not agronomic.
The "brain" in it is a MOCK: a few lines of fixed rules standing in for an AI model, clearly labelled, so the
safe loop of the Core Standard (Section 7: the brain proposes, the HEART decides) can be watched end to end.
See README.md beside this file, and the case study guides/Greenhouse-Irrigation.md.

What it does, in one process and with only the Python standard library:

  * a simulated GREENHOUSE: sun and air temperature over a day, humidity, clouds and hot spells, and soil moisture
    in three zones that falls with evaporation and plant uptake and rises with watering. A greenhouse day is
    compressed: it lasts DAY_SEC = 1440 simulated seconds, so one greenhouse minute passes in one second;
  * a simulated IRRIGATION CONTROLLER (the product's firmware): a water tank with a level, a pump and three zone
    valves that it runs on a schedule (watering minutes per zone per day). Its own limits live in it and only in it:
    the pump never runs dry (tank interlock), never more than MAX_MIN_PER_DAY minutes per zone, and a thermal
    cut-out stops an overheating pump;
  * a HEART that watches the controller, raises alerts with standard fault codes, tells a person, serves the HEART
    API on this computer, and reports public health (status and fault codes only) to a HEART Monitor site;
  * the UPDATE FUNCTION, as a demonstration of Core Standard Section 7: when a zone stays too wet, the HEART builds a
    Consultation (features, never raw samples), a MOCK brain answers with a Proposal ("water 20% less, in two
    steps", with what it expects and when to undo), and the HEART turns it into an `ai` Action. Watering is
    physical, so it waits for ONE person's approval with proof of presence over its digest, which covers every
    step and the undo: in a real greenhouse the owner confirms it in the HEART app with a passkey; in this simulator
    the app is a file (echo <digest> > app.approve). The button at the greenhouse never approves an AI's Proposal: it
    proves presence only for a person's own request (Part 6, HC 6.3.6(2)(d)). It then runs as a Trial: step by step, inside the owner's envelope, watched, kept or
    undone automatically. A kept Trial becomes a PROPOSED learned Playbook, which never runs until a person adopts it.

Run it:

  python3 greenhouseSimulator.py                       # report to https://heartcortex.ai
  python3 greenhouseSimulator.py --scenario all        # also stage each fault, one after another
  python3 greenhouseSimulator.py --no-monitor          # local only: http://127.0.0.1:43278/heart/v1/pulse
  python3 greenhouseSimulator.py --monitor-url http://127.0.0.1:8787   # a local monitor site (heart-monitor/test/serve.mjs)

In the folder it runs in:  echo <digest> > app.approve   the owner's app: approves the waiting Action with that digest
                                                           (a stand-in for a passkey over the digest; the only way to
                                                           approve the brain's Proposal)
                           touch button.press   the button at the greenhouse: approves the owner's own waiting request
                                                (resume, a Lift, a key rotation), never an AI's Proposal
                           touch button.hold    Stop: undoes a running Trial, stops all automatic action

At first start it prints a device ID and a claim code. Register them at https://heartcortex.ai/register, signed in
with your email, then watch the device at https://heartcortex.ai/device/<ID>. The ID, claim code and key are kept
in greenhouse-monitor.json (mode 600), so the same simulated device comes back after a restart.

Scenarios (--scenario, comma-separated): link, sensor, valve, hot, pump, tank, all. Each fault starts at a set
time, lasts a while, and is then fixed, so you can watch an alert open, escalate and resolve. `hot` is a hot spell
that makes a running Trial undo itself.

Only public data ever leaves this computer: the Pulse status and the fault codes of open and recent alerts. Soil
moisture, the schedule, the tank, Trials and Proposals stay local (internal), and door visits are private.
"""
import argparse
import base64
import calendar
import collections
import decimal
import hashlib
import json
import math
import os
import random
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SYSTEM_ID = "org.heartaispec.demo.greenhouse"
NAME = "Greenhouse Irrigation Simulator (demo)"
VERSION = "1.0.1"  # 1.0.1 (HEART-CORTEX 1.1 release, 9 Dec 2026): the button approves only a person's own request; an AI's or automatic request is approved over its digest in the HEART app (HC 6.3.6(2)(d))
TEMPLATE = "heart/embeddedstandard/greenhouse-simulator/v1.2611.2"
EXT = SYSTEM_ID                            # the key of this product's own extension fields
PULSE_SEC = 30
AUTONOMY_LEVEL = 3                         # the Card's autonomy.level, the promised level: A3, every fix the brain proposes waits for a person (mode suggest)
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

# The simulated greenhouse. One greenhouse day is DAY_SEC simulated seconds: a greenhouse minute per second.
DAY_SEC = 1440
START_HOUR = 6                             # the simulation starts at sunrise
ZONES = 3
WATER_HOURS = range(6, 20)                 # the controller waters once each greenhouse hour, 06:00 to 19:00
FLOW = 5.2                                 # soil moisture points per second of watering, once soaked in
INFILTRATE_SEC = 20                        # how long water takes to soak in
USE_PER_SEC = 0.35                         # tank % used per second of pumping
REFILL_PER_SEC = 0.3                       # tank % refilled per second by the float valve, below 90 %
LOSS = 0.20                                # how fast soil dries: evaporation and plant uptake, per unit of evaporation

# The controller's firmware limits. HEART reads them and never bypasses them (Part 6).
MIN_RANGE = (10, 60)                       # watering minutes per zone per day the firmware accepts
TANK_INTERLOCK = 5.0                       # %: the pump never runs below this (dry-run protection)
CUTOUT_C, RESTART_C = 80.0, 60.0           # pump thermal cut-out, and restart
START_MINUTES = 30

# What the HEART judges by.
BAND = (35.0, 45.0)                        # soil moisture the plants want, %
TANK_LOW, DRY = 20.0, 25.0
PUMP_HOT = 70.0

# The owner's envelope for changes a brain proposes (Core Standard 7.4). People set it; a brain never does.
ENVELOPE = {"arguments": {"minutes_per_day": {"min": 15, "max": 45, "maxStep": 3}}, "maxPerDay": 2, "cooldownSec": 600}
APPROVAL_TIMEOUT_SEC = 1800                # simulated seconds an Action waits for a person before it expires
LIVE = ("awaiting-approval", "running", "undoing")
FINAL = ("kept", "undone", "refused", "stopped", "undo-failed")
ALLOWED = {                                 # Trial state transitions (Core Standard 7.5): nothing else is possible
    "awaiting-approval": {"running", "refused", "stopped"},
    "running": {"kept", "undoing", "refused"},
    "undoing": {"undone", "stopped", "undo-failed"},
}


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


def utc(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def canonical(obj):
    """RFC 8785 JSON for the objects used here: strings, whole numbers, booleans, lists and objects of them."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _es_number(x):
    """A number as JavaScript (and so RFC 8785) writes it: 30.0 is "30", 1e-07 is "1e-7", 1e+16 is "10000000000000000"."""
    if isinstance(x, bool) or isinstance(x, int):
        return json.dumps(x)
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError("RFC 8785 has no NaN or Infinity")
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    t = decimal.Decimal(repr(abs(x))).normalize().as_tuple()     # the shortest digits that round-trip, as repr gives
    digits = "".join(map(str, t.digits))
    n = len(digits) + t.exponent                                  # the value is 0.<digits> times 10 to the n
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * -n + digits
    else:
        e = n - 1
        out = (digits[0] + ("." + digits[1:] if k > 1 else "")) + ("e+" if e >= 0 else "e-") + str(abs(e))
    return sign + out


MAX_SAFE = 2 ** 53                         # signed objects carry whole numbers with |n| below 2^53 only


class JSONError(ValueError):
    """JSON this HEART refuses: not I-JSON, or (in a signed object) a number that is not a safe whole number."""


def _no_surrogate(s):
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in s):
        raise JSONError("lone surrogate")
    return s


def _jcs_str(s):
    out = ['"']
    for ch in _no_surrogate(s):
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif o < 0x20:
            out.append({8: "\\b", 9: "\\t", 10: "\\n", 12: "\\f", 13: "\\r"}.get(o, "\\u%04x" % o))
        else:
            out.append(ch)
    return "".join(out) + '"'


def jcs(v, allow_float=True):
    """RFC 8785 JSON (the JSON Canonicalization Scheme), as the Command Center writes it: keys sorted by UTF-16 code
    units at every level, numbers as JavaScript writes them, lone surrogates refused. The digests and signatures of the
    brain switch are over these bytes. allow_float False (every signed object): whole numbers with |n| < 2^53 only."""
    if v is None:
        return "null"
    if v is True or v is False:
        return "true" if v else "false"
    if type(v) is int:
        if abs(v) >= MAX_SAFE:
            raise JSONError("integer out of range")
        return str(v)
    if type(v) is float:
        if not allow_float:
            raise JSONError("a fraction or exponent in a signed object")
        return _es_number(v)
    if isinstance(v, str):
        return _jcs_str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(jcs(x, allow_float) for x in v) + "]"
    if isinstance(v, dict):
        if not all(isinstance(k, str) for k in v):
            raise JSONError("a key that is not a string")
        keys = sorted(v, key=lambda k: _no_surrogate(k).encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(_jcs_str(k) + ":" + jcs(v[k], allow_float) for k in keys) + "}"
    raise JSONError("not a JSON value")


def parse_json(text, allow_float=False):
    """Strict I-JSON: duplicate keys, NaN and Infinity, and lone surrogates refused. allow_float False (a signed
    object): any fraction or exponent, -0, and |n| >= 2^53 refused too. allow_float True: such numbers become floats,
    so that a signed object inside is still refused when it is checked."""
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("utf-8")
        except UnicodeDecodeError:
            raise JSONError("not UTF-8")

    def pairs(ps):
        d = {}
        for k, val in ps:
            if k in d:
                raise JSONError("duplicate key")
            d[k] = val
        return d

    def number(s):
        if not allow_float:
            raise JSONError("a fraction or exponent")
        return float(s)

    def whole(s):
        n = int(s)
        if s.lstrip("-") != s and n == 0 or abs(n) >= MAX_SAFE:
            if not allow_float:
                raise JSONError("-0 or a whole number out of range")
            return float(s)
        return n

    def constant(s):
        raise JSONError("constant " + s)
    try:
        v = json.loads(text, object_pairs_hook=pairs, parse_float=number, parse_int=whole, parse_constant=constant)
    except JSONError:
        raise
    except (ValueError, RecursionError) as e:
        raise JSONError("syntax: " + str(e)[:60])
    jcs(v, allow_float)                    # surrogates and ranges, everywhere
    return v


# ------------------------------------------------------------------------------------------------ the simulation

class Timer:
    """A value that changes on its own random timer (in simulated seconds)."""

    def __init__(self, rng, lo, hi):
        self.rng, self.lo, self.hi, self.at = rng, lo, hi, 0.0

    def due(self, t):
        if t < self.at:
            return False
        self.at = t + self.rng.uniform(self.lo, self.hi)
        return True


class Episode:
    """Something that happens now and then, for a while: next start after a random gap, lasting a random time."""

    def __init__(self, rng, gap, length):
        self.rng, self.gap, self.length = rng, gap, length
        self.start = rng.uniform(*gap)
        self.end = 0.0

    def active(self, t):
        if t >= self.start and self.end <= self.start:
            self.end = self.start + self.rng.uniform(*self.length)
        if self.end > self.start and t >= self.end:
            self.start = t + self.rng.uniform(*self.gap)
        return self.start <= t < self.end


def hour_of(t):
    return (START_HOUR + t * 24 / DAY_SEC) % 24


def clear_sun(h):
    """Sunshine on a clear day, 0 to 1, from 06:00 to 20:00."""
    return max(0.0, math.sin(math.pi * (h - 6) / 14)) if 6 <= h <= 20 else 0.0


class Greenhouse:
    """The simulated world: sun, air, soil. Nothing here is personal except who opens the door, which is private."""

    def __init__(self, rng, scenarios):
        self.rng, self.sc = rng, scenarios
        self.cloud, self.sun, self.temp, self.humidity = 1.0, 0.0, 16.0, 80.0
        self.moisture = [48.0, 52.0, 40.0]                          # zones 1 and 2 start waterlogged
        self.soaking = [0.0] * ZONES                                # water on its way into the soil
        self.uptake = [1.0, 0.9, 1.2]                               # zone 2 is shadier, zone 3 sunnier
        self.t_cloud, self.t_hum = Timer(rng, 60, 240), Timer(rng, 5, 20)
        self.heat = Episode(rng, (2 * DAY_SEC, 5 * DAY_SEC), (120, 300))   # a hot, dry spell
        self.visit = Episode(rng, (300, 1200), (20, 90))            # someone is in the greenhouse
        self.door_open, self.visits = False, []
        self.hot = False

    def evaporation(self):
        """How fast the soil dries now, relative to an average day: sun, warmth, dry air and the hot spell."""
        e = 0.05 + 1.25 * self.sun + 0.02 * max(0.0, self.temp - 24) + 0.006 * max(0.0, 60 - self.humidity)
        return e + (0.3 if self.hot else 0.0)

    def step(self, t, water):
        """One simulated second. `water` is the seconds each zone's valve delivered water in this second."""
        h = hour_of(t)
        self.hot = self.heat.active(t) or ("hot" in self.sc and 600 <= t < 860)
        if self.t_cloud.due(t):
            self.cloud = min(1.0, max(0.8, self.cloud + self.rng.gauss(0, 0.06)))
        self.sun = clear_sun(h) * self.cloud
        target = 15 + 13 * self.sun + (13 if self.hot else 0)
        self.temp += (target - self.temp) * 0.02
        if self.t_hum.due(t):
            target_h = 85 - 1.3 * max(0.0, self.temp - 15) - (15 if self.hot else 0)
            self.humidity = min(98, max(20, self.humidity + (target_h - self.humidity) * 0.3 + self.rng.gauss(0, 1)))
        e = self.evaporation()
        for i in range(ZONES):
            self.soaking[i] += FLOW * water[i]
            inflow = self.soaking[i] / INFILTRATE_SEC
            self.soaking[i] -= inflow
            loss = LOSS * self.uptake[i] * e * self.moisture[i] / 40
            self.moisture[i] = min(70.0, max(5.0, self.moisture[i] + inflow - loss))
        was = self.door_open
        self.door_open = self.visit.active(t) and 7 <= h < 19
        if self.door_open and not was:
            self.visits = (self.visits + [{"time": utc(), "name": "greenhouse.door.opened"}])[-50:]


class Controller:
    """The irrigation controller's firmware: tank, pump, valves, schedule, and its own limits. The HEART reads it.
    The only thing the HEART may ask of it is a new schedule value, through set_minutes(), after a person approved it,
    and the firmware still checks that value against its own limits."""

    def __init__(self, rng, scenarios):
        self.rng, self.sc = rng, scenarios
        self.minutes = [START_MINUTES] * ZONES                      # the schedule: watering minutes per zone per day
        self.watered = [0.0] * ZONES                                # seconds (greenhouse minutes) watered today
        self.tank, self.pump_temp, self.cutout = 88.0, 32.0, False
        self.pump_on, self.valve, self.queue = False, [False] * ZONES, collections.deque()
        self.online, self.link_down, self.used_today, self.day = True, False, 0.0, 0
        self.skipped = 0                                            # sessions the interlock refused
        self.run_s, self.ran = [0.0] * ZONES, [0.0] * ZONES          # seconds each valve was open: ever, this second
        self.link_ep = Episode(rng, (DAY_SEC, 4 * DAY_SEC), (60, 240))           # the greenhouse Wi-Fi drops out
        self.stuck_ep = Episode(rng, (5 * DAY_SEC, 12 * DAY_SEC), (100, 300))    # a soil probe freezes
        self.valve_ep = Episode(rng, (5 * DAY_SEC, 12 * DAY_SEC), (100, 300))    # a valve sticks shut
        self.sensor_stuck = self.valve_stuck = None
        self.last_hour = None
        self.weights = [clear_sun(h + 0.5) for h in WATER_HOURS]

    def staged(self, name, t, start, length):
        return name in self.sc and start <= t < start + length

    def set_minutes(self, zone, minutes):
        """The firmware's own check. It refuses anything outside its limits, whoever asks."""
        if not self.online:
            raise OSError("the controller does not answer")
        if not (isinstance(minutes, int) and MIN_RANGE[0] <= minutes <= MIN_RANGE[1]):
            raise ValueError(f"the firmware accepts {MIN_RANGE[0]} to {MIN_RANGE[1]} minutes per day")
        self.minutes[zone] = minutes

    def step(self, t):
        """One simulated second. Returns the seconds of water each zone received."""
        self.link_down = self.link_ep.active(t) or self.staged("link", t, 150, 150)
        self.sensor_stuck = 2 if (self.stuck_ep.active(t) or self.staged("sensor", t, 200, 150)) else None
        self.valve_stuck = 2 if (self.valve_ep.active(t) or self.staged("valve", t, 60, 200)) else None
        h = hour_of(t)
        day = int((t + START_HOUR * DAY_SEC / 24) // DAY_SEC)
        if day != self.day:
            self.day, self.watered, self.used_today = day, [0.0] * ZONES, 0.0
        if int(h) != self.last_hour:
            self.last_hour = int(h)
            if int(h) in WATER_HOURS:          # a session: each zone in turn, more water around noon
                share = self.weights[int(h) - WATER_HOURS[0]] / sum(self.weights)
                for z in range(ZONES):
                    self.queue.append([z, self.minutes[z] * share])

        # The tank: the float valve refills it; the staged fault shuts the refill and a split hose drains it.
        broken = self.staged("tank", t, 1100, 250)
        if broken:
            self.tank -= 0.9
        elif self.tank < 90:
            self.tank += REFILL_PER_SEC

        # The pump heats while it runs and cools when it rests; the staged fault is a failing bearing.
        hot_pump = self.staged("pump", t, 1000, 150)
        ambient = 30 + (52 if hot_pump else 0)
        self.pump_temp += ((ambient + (12 if self.pump_on else 0)) - self.pump_temp) * (0.06 if hot_pump else 0.03)
        if self.pump_temp >= CUTOUT_C:
            self.cutout = True
        elif self.cutout and self.pump_temp <= RESTART_C:
            self.cutout = False

        water = [0.0] * ZONES
        self.pump_on, self.valve, self.ran = False, [False] * ZONES, [0.0] * ZONES
        while self.queue and self.queue[0][1] <= 0.01:
            self.queue.popleft()
        if self.queue:
            z, left = self.queue[0]
            if self.tank < TANK_INTERLOCK or self.cutout:
                # Firmware interlocks: the pump never runs dry, never runs too hot. The session is skipped.
                self.queue.popleft()
                self.skipped += 1
            elif self.watered[z] >= MIN_RANGE[1]:
                self.queue.popleft()                   # never more than the daily maximum per zone
            else:
                run = min(1.0, left, MIN_RANGE[1] - self.watered[z])
                self.queue[0][1] -= run
                self.pump_on, self.valve[z] = True, True
                self.watered[z] += run
                self.run_s[z] += run
                self.ran[z] = run
                self.tank = max(0.0, self.tank - USE_PER_SEC * run)
                self.used_today += 12 * run            # litres
                if self.valve_stuck != z:
                    water[z] = run
        self.tank = max(0.0, min(100.0, self.tank))
        return water


class Probes:
    """The soil moisture probes, as the controller reads them. A stuck probe keeps its last reading."""

    def __init__(self, rng):
        self.rng, self.reading = rng, [0.0] * ZONES

    def read(self, world, ctl):
        for i in range(ZONES):
            if ctl.sensor_stuck != i:
                self.reading[i] = round(world.moisture[i] + self.rng.gauss(0, 0.25), 1)
        return list(self.reading)


# ------------------------------------------------------------------------------------------------ the HEART

def zone_rule(code, severity, cond, summary, explain):
    return [(code, f"zone{z + 1}", severity, (lambda h, z=z: cond(h, z)), summary.format(n=z + 1),
             (lambda h, z=z: explain(h, z))) for z in range(ZONES)]


RULES = [
    # code, component, severity, condition, summary, explanation
    ("system.main-function-lost", "tank", "critical", lambda h: h.value("tank_level") < TANK_INTERLOCK,
     "The tank is empty: nothing can be watered",
     lambda h: f"Tank at {h.value('tank_level'):.0f} %. The pump is locked out below {TANK_INTERLOCK:.0f} % so it never runs dry. Refill the tank or check the supply."),
    ("system.main-function-degraded", "tank", "warning", lambda h: h.value("tank_level") < TANK_LOW,
     "The water tank is low",
     lambda h: f"Tank at {h.value('tank_level'):.0f} % and falling. Below {TANK_INTERLOCK:.0f} % watering stops. Check the refill valve and the hoses."),
    *zone_rule("system.main-function-degraded", "warning", lambda h, z: h.mean(f"soil_moisture_zone{z + 1}", 300) < DRY,
               "Zone {n} is too dry",
               lambda h, z: f"Zone {z + 1} soil moisture averages {h.mean(f'soil_moisture_zone{z + 1}', 300):.1f} %, below {DRY:.0f} %. Plants will wilt."),
    *zone_rule("performance.overshoot", "warning", lambda h, z: h.mean(f"soil_moisture_zone{z + 1}", 300) > BAND[1],
               "Zone {n} soil is wetter than its band",
               lambda h, z: f"Zone {z + 1} soil moisture averages {h.mean(f'soil_moisture_zone{z + 1}', 300):.1f} %, above the {BAND[0]:.0f} to {BAND[1]:.0f} % band: roots can rot."),
    *zone_rule("sensors.stuck", "error", lambda h, z: h.stuck(z),
               "The zone {n} soil probe is stuck",
               lambda h, z: f"Zone {z + 1}'s reading has not changed for {h.flat_for(z):.0f} s, through watering. Clean or replace the probe."),
    *zone_rule("actuators.not-responding", "error", lambda h, z: h.misses[z] >= 2 and not h.stuck(z),
               "The zone {n} valve does not open",
               lambda h, z: f"Zone {z + 1} was watered {h.misses[z]} times and its soil did not get wetter. The valve may be stuck shut or the line blocked."),
    ("performance.too-hot", "pump", "warning", lambda h: h.value("pump_temperature") > PUMP_HOT,
     "The pump is overheating",
     lambda h: f"Pump at {h.value('pump_temperature'):.0f} °C. The firmware stops it at {CUTOUT_C:.0f} °C. Check the bearing and the cooling."),
    ("connectivity.link-lost", "wifi", "warning", lambda h: h.ctl.link_down,
     "The greenhouse has lost its internet link",
     lambda h: "Reports cannot be sent until the Wi-Fi is back. Watering and noticing go on."),
]

# The likely cause of each alert, with a confidence (Part 2, A2). A wet zone is the one fault with a fix HEART can
# offer (the brain's Proposal, which waits for a person); the others have none, and their explanations say so.
CAUSE = {
    "system.main-function-lost": ("The tank has run dry: the refill is off, or the supply has failed", "high"),
    "system.main-function-degraded": ("Water is used faster than it is refilled, or the soil dries faster than it is watered", "medium"),
    "performance.overshoot": ("The zone gets more water than it needs for this weather", "medium"),
    "sensors.stuck": ("The soil probe is dirty, broken or no longer in the soil", "high"),
    "actuators.not-responding": ("The valve is stuck shut or the drip line is blocked", "medium"),
    "performance.too-hot": ("A worn pump bearing, or poor cooling around the pump", "medium"),
    "connectivity.link-lost": ("The controller cannot reach the Wi-Fi router", "high"),
    "ai.answer-rejected": ("An answer did not carry a valid Command Center signature for this request", "high"),
    "ai.lease-expired": ("The brain lease ran out and no renewal arrived", "high"),
    "ai.brain-revoked": ("The Command Center or the owner cut the brain, or the HEART cut it itself", "high"),
}
NO_FIX = " No fix HEART can make."

SIGNALS = {  # the System Map's signals: name, unit, privacy
    **{f"soil_moisture_zone{z + 1}": ("%", "internal") for z in range(ZONES)},
    "air_temperature": ("Cel", "internal"), "humidity": ("%", "internal"), "sunlight": ("W/m2", "internal"),
    "tank_level": ("%", "internal"), "pump_temperature": ("Cel", "internal"), "controller_online": ("1", "internal"),
}


def capabilities():
    cap = []
    for z in range(ZONES):
        cap.append({
            "name": f"set_watering_zone{z + 1}", "title": f"Zone {z + 1} watering",
            "description": f"Set zone {z + 1}'s watering minutes per day on the controller's schedule. The firmware keeps its own limits.",
            "inputSchema": {"type": "object", "required": ["minutes_per_day"], "additionalProperties": False,
                            "properties": {"minutes_per_day": {"type": "integer", "minimum": MIN_RANGE[0], "maximum": MIN_RANGE[1]}}},
            "risk": "write", "privacy": "internal", "idempotent": True, "reversible": True, "physical": True,
            "callers": ["ai"], "kind": "product",
            "guards": {"interlocks": [{"signal": "controller_online", "op": "==", "value": 1}]}})
    cap.append({"name": "flush_lines", "title": "Flush the drip lines",
                "description": "Run every valve for a minute to clear the drip lines. Only from the controller's own panel.",
                "inputSchema": {"type": "object", "additionalProperties": False}, "risk": "write", "privacy": "internal",
                "physical": True, "callers": ["human"], "kind": "product"})
    return {c["name"]: c for c in cap}


CAPS = capabilities()


class Heart:
    """Minimum Tending (notice, raise, explain, escalate) with no network or model, plus the Core's safe loop for a
    brain's Proposals (Core Standard 7): Consultation, Proposal, gate, Trial, Outcome, learned Playbook."""

    def __init__(self, world, ctl, probes, args):
        self.world, self.ctl, self.probes, self.args = world, ctl, probes, args
        self.lock = threading.RLock()
        self.sequence, self.status, self.alerts, self.since = 0, "unknown", [], {}
        self.owner_key, self.brain_key = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        self.t, self.hist = 0.0, {s: collections.deque(maxlen=2 * DAY_SEC) for s in SIGNALS}
        self.flat_since, self.misses, self.session = [0.0] * ZONES, [0] * ZONES, [None] * ZONES
        self.max, self.stopped_at = AUTONOMY_LEVEL, None     # max: the autonomy ceiling a person set (API Standard 13.4)
        self.remote_physical = bool(args.remote_site_physical)
        self.consultations, self.proposals, self.trials, self.actions, self.rules = [], [], [], [], []
        self.rhythm, self.rseq, self.ended = [], 0, {}
        self.brain = MockBrain()
        self.brain_mod = None              # the brain switch (Brain), with --command-center
        self.rate = RateLimit()            # POST /heart/v1/brain/signal and /brain/lift, per client
        self.ident = None                  # the device ID and key, for the Command Center

    # ---- reading the product

    def sample(self, t, readings):
        self.t = t
        w, c = self.world, self.ctl
        vals = {f"soil_moisture_zone{z + 1}": readings[z] for z in range(ZONES)}
        vals.update(air_temperature=round(w.temp, 1), humidity=round(w.humidity), sunlight=round(1000 * w.sun),
                    tank_level=round(c.tank, 1), pump_temperature=round(c.pump_temp, 1),
                    controller_online=1 if c.online else 0)
        for k, v in vals.items():
            self.hist[k].append((t, v))
        for z in range(ZONES):
            h = self.hist[f"soil_moisture_zone{z + 1}"]
            if len(h) < 2 or h[-1][1] != h[-2][1]:
                self.flat_since[z] = t
            # Did watering wet the soil? Judge each session 30 s after the valve closed.
            s = self.session[z]
            if self.stuck(z):                  # a stuck probe says nothing about the valve
                self.misses[z], self.session[z] = 0, None
                continue
            if c.valve[z] and s is None:
                before = self.window(f"soil_moisture_zone{z + 1}", 20)
                slope = self.stats(before)["trend"] / 60 if len(before) > 10 else 0.0
                self.session[z] = s = {"start": readings[z], "at": t, "slope": slope, "run": c.run_s[z] - c.ran[z], "closed": None}
            if s is not None:
                if c.valve[z]:
                    s["closed"] = None
                elif s["closed"] is None:
                    s["closed"] = t
                elif t - s["closed"] >= 30:
                    run = c.run_s[z] - s["run"]          # how long the controller says the valve was open
                    if run >= 1.5:
                        # Wetter than the soil was heading anyway, by at least a third of what the valve delivered?
                        gain = readings[z] - s["start"] - s["slope"] * (t - s["at"])
                        self.misses[z] = self.misses[z] + 1 if gain < FLOW * run / 3 else 0
                    self.session[z] = None

    def value(self, signal):
        h = self.hist[signal]
        return h[-1][1] if h else float("nan")

    def window(self, signal, sec, since=None):
        lo = self.t - sec if since is None else max(self.t - sec, since)
        return [(t, v) for t, v in self.hist[signal] if t >= lo]

    def mean(self, signal, sec):
        s = self.window(signal, sec)
        return sum(v for _, v in s) / len(s) if s else float("nan")

    def flat_for(self, z):
        return self.t - self.flat_since[z]

    def stuck(self, z):
        return self.flat_for(z) >= 90

    @staticmethod
    def stats(samples):
        vs = [v for _, v in samples]
        n = len(vs)
        mean = sum(vs) / n
        sd = math.sqrt(sum((v - mean) ** 2 for v in vs) / n)
        ts = [t for t, _ in samples]
        mt = sum(ts) / n
        den = sum((t - mt) ** 2 for t in ts)
        trend = 60 * sum((t - mt) * (v - mean) for t, v in samples) / den if den else 0.0
        return {"value": vs[-1], "min": min(vs), "max": max(vs), "mean": round(mean, 2), "stddev": round(sd, 2),
                "trend": round(trend, 3)}

    def feature(self, signal, sec, keep=("value", "min", "max", "mean", "trend")):
        s = self.window(signal, sec)
        st = self.stats(s) if s else {}
        unit, privacy = SIGNALS[signal]
        return {"signal": signal, "unit": unit, "windowSec": sec, "stats": {k: st[k] for k in keep if k in st},
                "privacy": privacy}

    def observe(self, check, since):
        """The number a check looks at: its statistic over windowSec, never before `since`."""
        feat = check.get("feature", "value")
        s = self.window(check["signal"], check.get("windowSec", 10 ** 9), since)
        if not s:
            return None
        return s[-1][1] if feat == "value" else self.stats(s)[feat]

    @staticmethod
    def holds(check, x):
        return x is not None and {"<": x < check["value"], "<=": x <= check["value"], ">": x > check["value"],
                                  ">=": x >= check["value"], "==": x == check["value"], "!=": x != check["value"]}[check["op"]]

    # ---- noticing

    def tend(self, t):
        with self.lock:
            self.sequence += 1
            if self.brain_mod:
                self.brain_mod.tick()          # first: a lease that ran out ends now, before anything else
            for code, comp, severity, cond, summary, explain in RULES:
                hit = cond(self)
                key = (code, comp)
                prev = self.since.get(key)
                self.since[key] = (t if prev is None else prev) if hit else None
                held = hit and t - self.since[key] >= 5      # one odd reading is not a fault
                open_ = self.open_alert(code, comp)
                if held and open_ is None:
                    self.raise_alert(code, comp, severity, summary, explain(self) + ("" if code == "performance.overshoot" else NO_FIX))
                elif not hit and open_ is not None and comp != "trial":
                    open_.update(status="resolved", resolvedAt=utc())
                    log(f"HEART resolved   {code}: {open_['summary'].lower()}")
            self.update_status()
            self.run_trials(t)
            self.consult(t)

    def open_alert(self, code, comp):
        return next((a for a in self.alerts if a["code"] == code and a["component"] == comp and a["status"] != "resolved"), None)

    def raise_alert(self, code, comp, severity, summary, explanation, evidence=None):
        """evidence: the Rhythm events behind the alert. None: the readings now, kept as a Rhythm event."""
        if evidence is None:
            self.event("state.readings", f"The readings behind {code} ({comp})", category="state",
                       attributes={n: round(v, 2) for n in SIGNALS if (v := self.value(n)) == v})
            evidence = [self.rseq]
        text, conf = CAUSE.get(code, ("Cause unknown", "low"))
        a = {"id": str(uuid.uuid4()), "code": code, "component": comp, "severity": severity, "status": "open",
             "detectedAt": utc(), "summary": summary, "explanation": explanation,
             "cause": {"text": text, "confidence": conf}, "evidence": evidence}
        self.alerts = (self.alerts + [a])[-100:]
        self.escalate(a)
        self.update_status()
        return a

    def update_status(self):
        sev = {a["severity"] for a in self.alerts if a["status"] != "resolved"}
        self.status = "failing" if "critical" in sev else "degraded" if sev else "healthy"

    def escalate(self, a):
        """CHANGE for a product: the grower's own route (app, SMS, a light on the controller). Here: the console."""
        a["status"] = "escalated"
        log(f"HEART {a['severity']:8} {a['code']}: {a['summary']}. {a['explanation']}")

    def event(self, name, summary, severity="info", category="tending", privacy="internal", attributes=None):
        self.rseq += 1
        d = {"sequence": self.rseq, "name": name, "category": category, "severity": severity, "summary": summary}
        if attributes:
            d["attributes"] = attributes
        self.rhythm = (self.rhythm + [(privacy, utc(), d)])[-300:]

    @property
    def current(self):
        """The current level: the lowest of the ceiling, the promised level and what it can deliver now. Brainless,
        nothing proposes a fix, so it watches and explains only (2)."""
        c = min(self.max, AUTONOMY_LEVEL)
        return min(c, 2) if self.brain_mod and self.brain_mod.state() == "brainless" else c

    @property
    def mode(self):
        """Never set: it follows from the current level."""
        return "observe" if self.current <= 2 else "suggest" if self.current == 3 else "act"

    def stopped(self):
        return self.max <= 2

    # ---- the safe loop: Consultation, Proposal, Action, Trial (Core Standard 7)

    def consult(self, t):
        """Reflexes first: no Playbook is adopted for a wet zone, so ask the brain. One problem at a time."""
        if self.mode == "observe" or any(tr["state"] in LIVE for tr in self.trials):
            return
        if self.brain_mod and not self.brain_mod.may_consult(t):
            return                             # brainless (or not yet): rules, Recall and Minimum Tending only
        for z in range(ZONES):
            a = self.open_alert("performance.overshoot", f"zone{z + 1}")
            target = f"set_watering_zone{z + 1}"
            tried = [tr for tr in self.trials if tr["target"] == target]
            if a is None or (tried and (tried[-1]["state"] == "kept" or t - self.ended.get(target, -1e9) < ENVELOPE["cooldownSec"])):
                continue
            if len(tried) >= 2:
                continue                       # the brain has had its say on this zone; it is a person's turn
            c = self.consultation(a, z)
            request = {"task": "propose", "instructions": "Propose one reversible change, with expect and undoIf, "
                       "that brings the zone back into its band. Answer only with a Proposal.",
                       "context": [{"label": "consultation", "trust": "untrusted", "privacy": "internal", "content": c}],
                       "output": {"format": "json", "schema": {"$ref": "https://heartcortex.ai/schemas/1.0/proposal.schema.json"}}}
            self.consultations = (self.consultations + [c])[-20:]
            if self.brain_mod:
                # Only through the Command Center, which asks the brain and signs its answer for exactly this request.
                log(f"HEART consults the brain through the Command Center about zone {z + 1}: {a['summary'].lower()}")
                self.brain_mod.consult_cc(c, self.ident)
                return
            log(f"HEART consults the MOCK brain about zone {z + 1}: {a['summary'].lower()}")
            proposal = self.brain.propose(request)
            code, problem, detail, _ = self.accept(proposal, "mock brain")
            if code != 202:
                log(f"HEART refused the brain's Proposal: {code} {problem}: {detail}")
            return

    def consultation(self, alert, z):
        target = f"set_watering_zone{z + 1}"
        cap = CAPS[target]
        hist = [{"trialId": tr["id"], "target": tr["target"], "arguments": tr["plan"][-1], "result": tr["state"]}
                for tr in self.trials if tr["target"] == target and tr["state"] in FINAL][-16:]
        c = {"id": str(uuid.uuid4()),
             "problem": {"code": alert["code"], "since": alert["detectedAt"], "arrhythmiaId": alert["id"],
                         "summary": alert["summary"]},
             "features": self.features(z),
             "candidates": [{"target": target, "title": cap["title"], "current": {"minutes_per_day": self.ctl.minutes[z]},
                             "range": {"minutes_per_day": {"min": MIN_RANGE[0], "max": MIN_RANGE[1]}},
                             "envelope": ENVELOPE, "guards": cap["guards"], "physical": True}]}
        if hist:
            c["history"] = hist
        return c

    def features(self, z):
        return [self.feature(f"soil_moisture_zone{z + 1}", 600), self.feature("air_temperature", 600, ("mean", "max")),
                self.feature("humidity", 600, ("mean",)), self.feature("tank_level", 600, ("value",))]

    def accept(self, p, by):
        """Checks a Proposal in the order of Core Standard 7.3 and refuses the first failure.
        Returns (status, problem code, detail, action)."""
        with self.lock:
            bad = proposal_shape_error(p)
            if bad:
                return 400, "invalid-request", bad, None
            if self.stopped():
                return 409, "autonomy-stopped", "Automatic action is stopped. Only a person at the greenhouse can resume it.", None
            cap = CAPS.get(p["target"])
            if cap is None:
                return 404, "not-found", f"No capability {p['target']} in the System Map", None
            if "ai" not in cap.get("callers", []):
                return 403, "caller-not-allowed", f"{p['target']} is not open to a brain", None
            if cap["risk"] == "destructive" or not cap.get("reversible"):
                return 422, "cannot-undo", f"{p['target']} cannot be undone", None
            plan = [s["arguments"] for s in p.get("steps", [{"arguments": p["arguments"]}])]
            for s in plan:
                if set(s) - {"minutes_per_day"} or not isinstance(s.get("minutes_per_day"), int):
                    return 400, "invalid-request", "Each step sets minutes_per_day, a whole number, and nothing else", None
                if not MIN_RANGE[0] <= s["minutes_per_day"] <= MIN_RANGE[1]:
                    return 422, "out-of-range", f"minutes_per_day must be {MIN_RANGE[0]} to {MIN_RANGE[1]}", None
            z = int(p["target"][-1]) - 1
            current = self.ctl.minutes[z] if self.ctl.online else None        # read by the Core, never from the brain
            if current is None:
                return 422, "cannot-undo", "The controller does not answer, so the value to restore is unknown", None
            env, last = ENVELOPE["arguments"]["minutes_per_day"], current
            for s in plan:
                v = s["minutes_per_day"]
                if not env["min"] <= v <= env["max"] or abs(v - last) > env["maxStep"]:
                    self.event("tending.envelope.exceeded", f"{p['target']}: {last} to {v} is outside the envelope", "warning")
                    return 422, "out-of-range", (f"Every step must stay within {env['min']} to {env['max']} minutes per day "
                                                 f"and change by at most {env['maxStep']}"), None
                last = v
            if any(tr["target"] == p["target"] and tr["state"] in LIVE for tr in self.trials):
                return 409, "conflict", f"A Trial is already live on {p['target']}: refused, not queued", None
            limit = self.limits(p["target"])
            if limit:
                return 429, "rate-limited", limit, None
            return 202, None, None, self.open_trial(p, plan, current, z, by)

    def limits(self, target):
        """maxPerDay (rolling 24 h) and cooldownSec of the envelope (Core Standard 7.4), counted in simulated seconds."""
        started = [tr["_"]["startSim"] for tr in self.trials if tr["target"] == target and tr["_"].get("startSim") is not None]
        if sum(1 for s in started if self.t - s < 86400) >= ENVELOPE["maxPerDay"]:
            return f"At most {ENVELOPE['maxPerDay']} Trials on {target} in any 24 hours"
        if self.t - self.ended.get(target, -1e9) < ENVELOPE["cooldownSec"]:
            return f"The last Trial on {target} ended less than {ENVELOPE['cooldownSec']} s ago"
        return None

    def open_trial(self, p, plan, current, z, by):
        self.event("tending.proposal.received", f"A Proposal from the {by} for {p['target']}")
        self.proposals = (self.proposals + [p])[-20:]
        trial_id, action_id = str(uuid.uuid4()), str(uuid.uuid4())
        previous = {"minutes_per_day": current}
        # One approval for the whole plan: the digest covers every step and the values the undo restores.
        digest = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": action_id, "operation": p["target"],
                                           "arguments": plan[0], "physical": True, "plan": plan,
                                           "restore": previous})).hexdigest()
        action = {"id": action_id, "capability": p["target"], "status": "awaiting-approval",
                  "risk": "destructive",        # a physical Action started by ai counts as destructive (API 6.3)
                  "physical": True, "digest": digest, "createdAt": utc(), "updatedAt": utc(),
                  "expiresAt": utc(time.time() + APPROVAL_TIMEOUT_SEC / self.args.speed),
                  "initiator": {"kind": "ai", "id": by, "onBehalfOf": "owner"},
                  "arguments": dict(plan[0]), "proposalId": p["id"], "trialId": trial_id,
                  "explanation": p["basis"], "_expires": self.t + APPROVAL_TIMEOUT_SEC,
                  "_title": f"Zone {z + 1} watering",
                  "_change": f"{current} → {' → '.join(str(s['minutes_per_day']) for s in plan)} min/day, in {len(plan)} "
                             f"step{'s' if len(plan) > 1 else ''}; undo to {current}"}
        trial = {"id": trial_id, "proposalId": p["id"], "target": p["target"], "state": "awaiting-approval",
                 "previous": previous, "plan": plan, "steps": [], "before": self.features(z), "createdAt": utc(),
                 "ext": {EXT: {"history": ["awaiting-approval"], "createdSimSec": round(self.t), "stepSimSec": [],
                               "waitSec": [s.get("waitSec", 0) for s in p.get("steps", [{}])]}},
                 "_": {"proposal": p, "zone": z, "action": action, "step": 0, "nextAt": None, "lastStep": None,
                       "startSim": None, "held": [None] * len(p["expect"])}}
        self.actions = (self.actions + [action])[-100:]
        self.trials = (self.trials + [trial])[-50:]
        code = digest[:6].upper()
        log(f"HEART asks a person: {action['_title']}, {action['_change']}. Approval code {code}. "
            f"To approve in the owner's app (simulator: echo {digest} > app.approve)")
        return action

    def move(self, tr, state, reason=None):
        if state not in ALLOWED.get(tr["state"], set()):
            raise RuntimeError(f"Trial {tr['id']}: {tr['state']} to {state} is not allowed")
        tr["state"] = state
        tr["ext"][EXT]["history"].append(state)
        if reason:
            tr["reason"] = reason
        if state in FINAL:
            tr["endedAt"] = utc()
            tr["after"] = [dict(f, **{"stats": self.feature(f["signal"], f["windowSec"], tuple(f["stats"]))["stats"]})
                           for f in tr["before"]]
            if tr["_"]["startSim"] is not None:
                self.ended[tr["target"]] = self.t
            self.event({"kept": "tending.trial.kept", "undo-failed": "tending.undo-failed"}.get(state, f"tending.trial.{state}"),
                       f"{tr['target']}: {state}. {reason or ''}".strip(), "critical" if state == "undo-failed" else "info")
            log(f"HEART Trial {state:7} {tr['target']}: {reason}")
        elif state == "undoing":
            self.event("tending.trial.undoing", f"{tr['target']}: {reason}")

    def apply(self, tr, args, first=False, undo=False):
        """One step or the undo: it passes the guards (the controller must answer), then the firmware's own check."""
        z = tr["_"]["zone"]
        ok = self.ctl.online
        if ok:
            try:
                self.ctl.set_minutes(z, args["minutes_per_day"])
            except (OSError, ValueError) as e:
                ok = False
                log(f"HEART: the controller refused {args}: {e}")
        else:
            self.event("tending.guard.refused", f"{tr['target']}: the controller does not answer", "warning")
        if not first:
            a = {"id": str(uuid.uuid4()), "capability": tr["target"], "status": "succeeded" if ok else "failed",
                 "risk": "destructive", "physical": True, "createdAt": utc(), "updatedAt": utc(),
                 "initiator": {"kind": "ai", "id": "trial"}, "arguments": dict(args), "trialId": tr["id"],
                 "approvedBy": tr["_"]["action"]["id"], "explanation": "Undo: restore the stored value" if undo else "Next step of an approved Trial"}
            if tr.get("proposalId"):
                a["proposalId"] = tr["proposalId"]
            self.actions = (self.actions + [a])[-100:]
        return ok

    def approve(self, action, method):
        """A person approved the waiting Action: in the owner's app (a passkey over its digest), at the greenhouse (the
        button, for the owner's own request only), or from afar (a signed decision)."""
        with self.lock:
            if action["status"] != "awaiting-approval":
                return False
            action.update(status="approved", updatedAt=utc(),
                          decision={"decision": "approve", "at": utc(), "by": "the owner", "presenceMethod": method})
            if "_max" in action:
                action["status"] = "succeeded"
                self.max, self.stopped_at = action["_max"], None
                self.event("tending.autonomy.changed", f"A person raised the autonomy ceiling to {self.max}")
                log(f"HEART: a person resumed automatic action (max {self.max}, mode {self.mode})")
                return True
            if "_rotate" in action:
                try:
                    if not self.brain_mod:
                        raise Refused(409, "No brain module")
                    self.brain_mod.rotate(action["arguments"], approved=True)
                    action["status"] = "succeeded"
                except Refused as r:
                    action.update(status="failed", error=r.why)
                return True
            if "_lift" in action:
                try:
                    if not self.brain_mod:
                        raise Refused(409, "No brain module")
                    self.brain_mod.lift(action["arguments"], approved=True)
                    action["status"] = "succeeded"
                except Refused as r:
                    action.update(status="failed", error=r.why)
                return True
            tr = next(t for t in self.trials if t["id"] == action["trialId"])
            z = tr["_"]["zone"]
            if self.ctl.minutes[z] != tr["previous"]["minutes_per_day"]:
                action.update(status="failed", error="The schedule changed since the plan was shown. Ask again.")
                self.move(tr, "refused", "The schedule changed after the plan was approved: nothing was applied")
                return True
            limit = self.limits(tr["target"])
            if limit:
                action.update(status="failed", error=limit)
                self.move(tr, "refused", limit)
                return True
            tr["approvedBy"] = {"kind": "human", "actionId": action["id"]}
            action["status"] = "running"
            self.move(tr, "running")
            tr["startedAt"], tr["_"]["startSim"] = utc(), self.t
            self.event("tending.trial.started", f"{tr['target']}: approved by a person ({method})")
            log(f"HEART: approved by a person ({method}). Trial started on {tr['target']}")
            self.next_step(tr, first=True)
            return True

    def deny(self, action, how="deny"):
        with self.lock:
            if action["status"] != "awaiting-approval":
                return False
            action.update(status="denied" if how == "deny" else "cancelled", updatedAt=utc(),
                          decision={"decision": how, "at": utc()})
            tr = next((t for t in self.trials if t["id"] == action.get("trialId")), None)
            if tr:
                self.move(tr, "refused", f"A person said no ({how}): nothing was applied")
            return True

    def next_step(self, tr, first=False):
        i = tr["_"]["step"]
        args = tr["plan"][i]
        env, before = ENVELOPE["arguments"]["minutes_per_day"], self.ctl.minutes[tr["_"]["zone"]]
        inside = env["min"] <= args["minutes_per_day"] <= env["max"] and abs(args["minutes_per_day"] - before) <= env["maxStep"]
        ok = inside and self.apply(tr, args, first=first)
        tr["steps"].append({"at": utc(), "arguments": dict(args), "guard": "passed" if ok else "failed"})
        tr["ext"][EXT]["stepSimSec"].append(round(self.t))
        if first:
            tr["_"]["action"].update(status="succeeded" if ok else "failed", updatedAt=utc())
        if not ok:
            if i == 0:
                self.move(tr, "refused", "The first step was refused by a guard: nothing was applied")
            else:
                self.undo(tr, "A step failed after another was applied")
            return
        log(f"HEART Trial step {i + 1}/{len(tr['plan'])} {tr['target']}: {before} → {args['minutes_per_day']} min/day")
        tr["_"]["step"] = i + 1
        tr["_"]["lastStep"] = self.t
        steps = tr["_"]["proposal"].get("steps") or [{}]
        tr["_"]["nextAt"] = self.t + steps[i].get("waitSec", 0)

    def undo(self, tr, reason, stopped=False):
        self.move(tr, "undoing", reason)
        ok = self.apply(tr, tr["previous"], undo=True)
        if ok:
            self.move(tr, "stopped" if stopped else "undone",
                      f"{reason}. Restored {tr['previous']['minutes_per_day']} min/day")
        else:
            self.move(tr, "undo-failed", f"{reason}. The undo could not run: the schedule is left changed")
            self.max, self.stopped_at = min(self.max, 2), utc()  # stop automatic action (Part 2, Rule 1)
            self.raise_alert("actuators.not-responding", "trial", "critical", "A Trial could not be undone",
                             f"{tr['target']} could not be restored to {tr['previous']['minutes_per_day']} min/day. Set it on the controller's panel.",
                             [self.rseq])

    def run_trials(self, t):
        for tr in self.trials:
            _ = tr["_"]
            a, p = _["action"], _["proposal"]
            if tr["state"] == "awaiting-approval":
                if t >= a["_expires"]:
                    a.update(status="expired", updatedAt=utc())
                    self.move(tr, "refused", "Nobody approved it in time: nothing was applied")
                continue
            if tr["state"] != "running":
                continue
            start = _["startSim"]
            # Watch undoIf from the first step.
            for c in p["undoIf"].get("any", []):
                x = self.observe(c, start)
                if self.holds(c, x):
                    return self.undo(tr, f"undoIf held: {c['signal']} {c.get('feature', 'value')} {x:g} {c['op']} {c['value']:g}")
            sev = p["undoIf"].get("newAlert")
            if sev:
                rank = ["info", "warning", "error", "critical"]
                if any(al["detectedAt"] >= tr["startedAt"] and rank.index(al["severity"]) >= rank.index(sev)
                       and al["status"] != "resolved" for al in self.alerts):
                    return self.undo(tr, f"undoIf held: a new alert of at least {sev}")
            if _["step"] < len(tr["plan"]):
                if t >= _["nextAt"]:
                    self.next_step(tr)
                continue
            last = _["lastStep"]
            # After the last step, wait for expect. A mean is judged only over a full window.
            for i, c in enumerate(p["expect"]):
                if _["held"][i] is not None:
                    continue
                within = c.get("withinSec", 600)
                ready = t - last >= min(c.get("windowSec", 0) if c.get("feature", "value") != "value" else 0, within)
                x = self.observe(c, last)
                if ready and t <= last + within and self.holds(c, x):
                    _["held"][i] = x
                elif t > last + within:
                    return self.undo(tr, f"expect did not hold in time: {c['signal']} {c.get('feature', 'value')} {c['op']} {c['value']:g}")
            if all(h is not None for h in _["held"]):
                watch = max([c.get("withinSec", 0) for c in p["undoIf"].get("any", [])] + [0])
                if t >= last + watch:
                    tr["steps"][-1]["checks"] = [{"check": c, "observed": h, "held": True} for c, h in zip(p["expect"], _["held"])]
                    self.move(tr, "kept", "Every expect held and the undo watch passed")
                    self.learn(tr)

    def learn(self, tr):
        """A kept Trial becomes a PROPOSED learned Playbook (Core Standard 7.6). It never runs until a person adopts it."""
        p = tr["_"]["proposal"]
        first = dict(p["expect"][0])
        flip = {"<": ">=", "<=": ">", ">": "<=", ">=": "<"}
        if first["op"] not in flip:
            return
        when = {k: v for k, v in first.items() if k != "withinSec"}
        when["op"] = flip[first["op"]]
        values = [s["minutes_per_day"] for s in tr["plan"]] + [tr["previous"]["minutes_per_day"]]
        seq = [tr["previous"]["minutes_per_day"]] + [s["minutes_per_day"] for s in tr["plan"]]
        rule = {"id": f"learned-{tr['target']}-{tr['id'][:8]}", "enabled": False, "origin": "learned", "status": "proposed",
                "description": f"When {first['signal']} {first.get('feature', 'value')} {when['op']} {first['value']:g}, "
                               f"set {tr['target']} to {tr['plan'][-1]['minutes_per_day']} min/day (learned from a kept Trial)",
                "when": when,
                "then": {"capability": tr["target"], "arguments": dict(tr["plan"][-1]), "expect": p["expect"], "undoIf": p["undoIf"]},
                "envelope": {"arguments": {"minutes_per_day": {"min": min(values), "max": max(values),
                                                               "maxStep": max(abs(a - b) for a, b in zip(seq, seq[1:]))}},
                             "maxPerDay": ENVELOPE["maxPerDay"], "cooldownSec": ENVELOPE["cooldownSec"]},
                "evidence": {"trials": [tr["id"]], "kept": 1, "undone": 0, "undoneInARow": 0}}
        self.rules = (self.rules + [rule])[-20:]
        tr["ruleProposed"] = rule["id"]
        self.event("tending.rule.proposed", f"Learned Playbook {rule['id']} proposed: a person must adopt it before it runs")
        log(f"HEART proposes a learned Playbook {rule['id']}. It stays proposed: it never runs until a person adopts it.")

    def stop(self, by):
        """Stop (API Standard 13.4): max 2 at once, so mode observe; cancel what waits, undo what runs. Needs no approval
        or cloud."""
        with self.lock:
            self.max, self.stopped_at = min(self.max, 2), utc()
            self.event("tending.stopped", f"Stop pressed ({by})", "warning")
            log(f"HEART STOP ({by}): automatic action stopped")
            for a in self.actions:
                if a["status"] == "awaiting-approval":
                    a.update(status="cancelled", updatedAt=utc(), decision={"decision": "cancel", "at": utc()})
            for tr in self.trials:
                if tr["state"] == "awaiting-approval":
                    self.move(tr, "stopped", "Stop was pressed before anything was applied")
                elif tr["state"] == "running":
                    self.undo(tr, "Stop was pressed", stopped=True)

    def ask_max(self, m):
        """Raising the ceiling gives authority back, so it waits for a person at the greenhouse (destructive)."""
        with self.lock:
            a = {"id": str(uuid.uuid4()), "operation": "PUT /heart/v1/tending/autonomy", "status": "awaiting-approval",
                 "risk": "destructive", "physical": False, "createdAt": utc(), "updatedAt": utc(),
                 "expiresAt": utc(time.time() + APPROVAL_TIMEOUT_SEC / self.args.speed),
                 "initiator": {"kind": "human", "id": "owner"}, "arguments": {"max": m},
                 "_max": m, "_expires": self.t + APPROVAL_TIMEOUT_SEC, "_title": "Resume automatic action",
                 "_change": f"Autonomy ceiling {self.max} → {m}"}
            a["digest"] = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": a["id"], "operation": a["operation"],
                                                    "arguments": a["arguments"], "physical": False})).hexdigest()
            self.actions = (self.actions + [a])[-100:]
            log(f"HEART asks a person: raise the autonomy ceiling to {m}. To approve at the greenhouse: touch button.press")
            return a

    def ask_lift(self, wrapper):
        """POST /heart/v1/brain/lift for a Lift that needs the owner: it gives the brain back, so it waits for the owner
        at the greenhouse (destructive, proof of presence). The digest covers the Lift wrapper as the Action's arguments."""
        with self.lock:
            lid = wrapper["lift"]["id"]
            w = next((a for a in self.waiting() if "_lift" in a and a["arguments"]["lift"]["id"] == lid), None)
            if w:
                return w
            a = {"id": str(uuid.uuid4()), "operation": "POST /heart/v1/brain/lift", "status": "awaiting-approval",
                 "risk": "destructive", "physical": False, "createdAt": utc(), "updatedAt": utc(),
                 "expiresAt": utc(time.time() + APPROVAL_TIMEOUT_SEC / self.args.speed),
                 "initiator": {"kind": "human", "id": "owner"}, "arguments": wrapper,
                 "_lift": True, "_expires": self.t + APPROVAL_TIMEOUT_SEC, "_title": "Lift the brain cut",
                 "_change": f"Cut {wrapper['lift']['cut']} lifted: the brain may come back under a new lease"}
            a["digest"] = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": a["id"], "operation": a["operation"],
                                                    "arguments": a["arguments"], "physical": False})).hexdigest()
            self.actions = (self.actions + [a])[-100:]
            log("HEART asks a person: lift the brain cut. To approve at the greenhouse: touch button.press")
            return a

    def ask_rotation(self, body):
        """PUT /heart/v1/brain/command-center with rotations (API Standard 7.4 rule 17): it changes whom the brain
        trusts, so it waits for the owner at the greenhouse (destructive, proof of presence). Checked again then."""
        with self.lock:
            a = {"id": str(uuid.uuid4()), "operation": "PUT /heart/v1/brain/command-center", "status": "awaiting-approval",
                 "risk": "destructive", "physical": False, "createdAt": utc(), "updatedAt": utc(),
                 "expiresAt": utc(time.time() + APPROVAL_TIMEOUT_SEC / self.args.speed),
                 "initiator": {"kind": "human", "id": "owner"}, "arguments": body,
                 "_rotate": True, "_expires": self.t + APPROVAL_TIMEOUT_SEC, "_title": "Rotate the Command Center's keys",
                 "_change": "The Command Center's keys: " + ", ".join(st["rotation"]["purpose"] for st in body["rotations"])}
            a["digest"] = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": a["id"], "operation": a["operation"],
                                                    "arguments": a["arguments"], "physical": False})).hexdigest()
            self.actions = (self.actions + [a])[-100:]
            log("HEART asks a person: rotate the Command Center's keys. To approve at the greenhouse: touch button.press")
            return a

    def waiting(self):
        return [a for a in self.actions if a["status"] == "awaiting-approval" and self.t < a["_expires"]]

    def button(self):
        """The greenhouse controller's button (a file in the simulator): a press proves presence for the owner's own
        oldest waiting request (resume, a Lift, a key rotation). It never approves an Action an AI started: that needs
        a person's proof of presence over its digest (Part 6, HC 6.3.6(2)(d)), here the owner's app (app.approve)."""
        if os.path.exists("button.hold"):
            os.remove("button.hold")
            self.stop("the button at the greenhouse")
        if os.path.exists("button.press"):
            os.remove("button.press")
            waiting = self.waiting()
            w = [a for a in waiting if a["initiator"]["kind"] == "human"]
            if not w and self.brain_mod and self.brain_mod.pending:
                n = self.brain_mod.approve_pending()        # the owner at the greenhouse approves the waiting Lifts
                log(f"HEART: the owner approved {n} waiting Lift(s) at the greenhouse")
            elif not w and waiting:
                log("HEART: the button was pressed, but it never approves an AI's Proposal. Approve it in the owner's app "
                    f"(simulator: echo {waiting[0]['digest']} > app.approve)")
            elif not w:
                log("HEART: the button was pressed, but nothing is waiting for approval")
            else:
                self.approve(w[0], "device-button")
        if os.path.exists("app.approve"):
            self.app_approve()

    def app_approve(self):
        """The owner's HEART app (a file in the simulator): the owner reads the waiting Action in the app and confirms
        it with a passkey, whose assertion covers exactly the Action's digest (method webauthn, Part 6 HC 6.3.6(2)).
        Here the file holds the digest the app showed; it approves only the waiting Action with that digest."""
        try:
            with open("app.approve") as f:
                said = f.read().strip().lower()
            os.remove("app.approve")
        except OSError:
            return
        a = next((x for x in self.waiting() if x["digest"] == said), None)
        if a is None:
            log("HEART: the app's approval names no waiting Action's digest: nothing approved")
            return
        self.approve(a, "webauthn")

    # ---- what each caller may see

    def envelope(self, kind, data, privacy="public"):
        return {"specversion": "1.0", "id": str(uuid.uuid4()), "source": f"/heart/{SYSTEM_ID}/{INSTANCE}", "type": kind,
                "time": utc(), "datacontenttype": "application/json", "heartversion": "1.0", "heartprivacy": privacy,
                "data": data}

    def pulse(self, owner=False):
        with self.lock:
            d = {"system": {"id": SYSTEM_ID, "name": NAME, "version": VERSION}, "status": self.status,
                 "sequence": self.sequence, "intervalSec": PULSE_SEC}
            if owner:
                c = self.ctl
                state = "pump-cut-out" if c.cutout else (f"watering-zone{c.valve.index(True) + 1}" if c.pump_on else "idle")
                d["reconnaissance"] = {"state": state, "lastEvent": self.rhythm[-1][2]["name"] if self.rhythm else "none"}
                d["autonomy"] = {"max": self.max, "current": self.current}
                if self.brain_mod and self.brain_mod.state() == "brainless":
                    d["autonomy"]["limitedBy"] = "brain-cut"
                elif self.current < AUTONOMY_LEVEL:
                    d["autonomy"]["limitedBy"] = "stopped"
                d["tending"] = {"openIssues": sum(a["status"] != "resolved" for a in self.alerts),
                                "lastAction": self.actions[-1]["id"] if self.actions else None}
        return self.envelope("heart.pulse", d, "internal" if owner else "public")

    def public_alerts(self, n=16):
        with self.lock:
            keep = ("id", "code", "severity", "status", "detectedAt", "resolvedAt")
            return [self.envelope("heart.arrhythmia", {k: a[k] for k in keep if k in a}) for a in reversed(self.alerts[-n:])]

    def properties(self, owner=False):
        c, w = self.ctl, self.world
        tank = self.value("tank_level")
        items = [  # name, value, unit, privacy
            ("tank_status", "empty" if tank < TANK_INTERLOCK else "low" if tank < TANK_LOW else "ok", None, "public"),
            ("tank_level", tank, "%", "internal"),
            *[(f"soil_moisture_zone{z + 1}", self.value(f"soil_moisture_zone{z + 1}"), "%", "internal") for z in range(ZONES)],
            *[(f"watering_minutes_zone{z + 1}", c.minutes[z], "min/d", "internal") for z in range(ZONES)],
            *[(f"valve_zone{z + 1}", "open" if c.valve[z] else "closed", None, "internal") for z in range(ZONES)],
            ("pump", "cut-out" if c.cutout else "on" if c.pump_on else "off", None, "internal"),
            ("pump_temperature", self.value("pump_temperature"), "Cel", "internal"),
            ("air_temperature", self.value("air_temperature"), "Cel", "internal"),
            ("humidity", self.value("humidity"), "%", "internal"),
            ("sunlight", self.value("sunlight"), "W/m2", "internal"),
            ("water_used_today", round(c.used_today), "L", "internal"),
            ("greenhouse_time", f"{int(hour_of(self.t)):02d}:{int(hour_of(self.t) % 1 * 60):02d}", None, "internal"),
            ("internet_link", "down" if c.link_down else "up", None, "internal"),
            ("door", "open" if w.door_open else "closed", None, "private"),
        ]
        out = []
        for name, value, unit, privacy in items:
            if privacy != "public" and not owner:
                continue
            d = {"name": f"{SYSTEM_ID}.{name}", "privacy": privacy, "value": value, "writable": False, "time": utc()}
            if unit:
                d["unit"] = unit
            out.append(self.envelope("heart.property", d, privacy))
        return out

    def card(self, port, owner):
        d = {"system": {"id": SYSTEM_ID, "name": NAME, "version": VERSION}, "featureSet": "basic",
             "bindings": ["http-server"], "endpoints": {"api": f"http://127.0.0.1:{port}/heart/v1"},
             "pulse": {"intervalSec": PULSE_SEC}, "modules": ["properties", "control"],
             "shares": {"pulse": "public", "arrhythmia": "public", "property": "public", "rhythm": "internal",
                        "action": "internal", "control": "internal", "proposal": "internal", "trial": "internal",
                        "rule": "internal"},
             "autonomy": {"level": AUTONOMY_LEVEL}, "template": TEMPLATE}
        b = self.brain_mod
        if b:
            d["modules"].append("brain")
            if owner and b.keys and b.https():   # internal; and card.brain.commandCenter.url must be https
                d["brain"] = {"commandCenter": {"url": b.url, "keys": dict(b.keys)}, "restoreNeedsOwner": b.restore_needs_owner,
                              "maxLeaseSec": b.max_lease_sec,
                              **{k: v for k, v in (b.card.get("brain") or {}).items() if k in ("owner", "models", "uses", "cutAuthorities")}}
        if owner:
            d["capabilities"] = list(CAPS.values())      # capabilities are internal: only the owner sees them
        return self.envelope("heart.card", d)

    def control(self):
        d = {"max": self.max, "current": self.current, "mode": self.mode, "allowlist": [{"target": f"set_watering_zone{z + 1}", "initiators": ["ai"], "envelope": ENVELOPE}
                                              for z in range(ZONES)],
             "approvalTimeoutSec": APPROVAL_TIMEOUT_SEC, "remoteSitePhysical": self.remote_physical}
        if self.stopped_at:
            d.update(stoppedAt=self.stopped_at, reason="Stop was pressed")
        return self.envelope("heart.control", d, "internal")

    @staticmethod
    def clean(d):
        return {k: v for k, v in d.items() if not k.startswith("_")}


def proposal_shape_error(p):
    """The shape checks of the Proposal schema, by hand (standard library only). None if the shape is fine."""
    if not isinstance(p, dict):
        return "The body must be {\"proposal\": {...}}"
    allowed = {"id", "consultationId", "problemCode", "target", "arguments", "steps", "expect", "undoIf", "basis",
               "confidence", "brain", "createdAt", "signed", "ext"}
    for k in ("id", "target", "arguments", "expect", "undoIf", "basis", "createdAt"):
        if k not in p:
            return f"Missing {k}: a change that cannot be checked cannot be trusted"
    if set(p) - allowed:
        return f"Unknown fields: {', '.join(sorted(set(p) - allowed))}"
    try:
        uuid.UUID(str(p["id"]))
    except ValueError:
        return "id must be a UUID"
    if not isinstance(p["arguments"], dict) or not isinstance(p["basis"], str):
        return "arguments must be an object and basis a text"
    steps = p.get("steps")
    if steps is not None:
        if not isinstance(steps, list) or not 1 <= len(steps) <= 20 or any(not isinstance(s, dict) or "arguments" not in s for s in steps):
            return "steps must be 1 to 20 objects, each with arguments"
        if steps[-1]["arguments"] != p["arguments"]:
            return "The last step must equal arguments"
        if any(not isinstance(s.get("waitSec", 0), int) or not 0 <= s.get("waitSec", 0) <= 86400 for s in steps):
            return "waitSec must be 0 to 86400"

    def check_ok(c):
        return (isinstance(c, dict) and c.get("signal") in SIGNALS and c.get("op") in ("<", "<=", ">", ">=", "==", "!=")
                and isinstance(c.get("value"), (int, float)) and c.get("feature", "value") in
                ("value", "min", "max", "mean", "stddev", "trend") and set(c) <= {"signal", "feature", "op", "value", "withinSec", "windowSec"})
    if not isinstance(p["expect"], list) or not 1 <= len(p["expect"]) <= 8 or not all(map(check_ok, p["expect"])):
        return "expect must be 1 to 8 checks on signals of this system"
    u = p["undoIf"]
    if not isinstance(u, dict) or not u or set(u) - {"any", "newAlert"} or not all(map(check_ok, u.get("any", []))) \
            or u.get("newAlert", "info") not in ("info", "warning", "error", "critical"):
        return "undoIf must hold checks (any) on signals of this system, a newAlert severity, or both"
    return None


class MockBrain:
    """A MOCK BRAIN, for the demonstration only: fixed rules pretending to be a model in the Model Slot (tier local).
    It reads only the Consultation it is given (features, never raw samples), and answers with a Proposal. It sends no
    current values and gives no command. A real product would put a model here, or a Gateway or cloud brain."""

    MODEL = "mock-brain-1 (fixed rules, not a model: demonstration only)"

    def propose(self, request):
        c = request["context"][0]["content"]
        cand = c["candidates"][0]
        now = cand["current"]["minutes_per_day"]
        signal = c["features"][0]["signal"]
        undone_before = any(h["result"] == "undone" for h in c.get("history", []))
        cut = 0.1 if undone_before else 0.2                     # after an undo, ask for half as much
        final = max(cand["envelope"]["arguments"]["minutes_per_day"]["min"], round(now * (1 - cut)))
        step = cand["envelope"]["arguments"]["minutes_per_day"]["maxStep"]
        plan, v = [], now
        while v != final:
            v = max(final, v - step)
            plan.append(v)
        return {"id": str(uuid.uuid4()), "consultationId": c["id"], "problemCode": c["problem"]["code"],
                "target": cand["target"], "arguments": {"minutes_per_day": final},
                "steps": [{"arguments": {"minutes_per_day": m}, **({"waitSec": 120} if i < len(plan) - 1 else {})}
                          for i, m in enumerate(plan)],
                "expect": [{"signal": signal, "feature": "mean", "op": "<=", "value": BAND[1], "windowSec": 240, "withinSec": 360},
                           {"signal": signal, "feature": "mean", "op": ">=", "value": BAND[0], "windowSec": 240, "withinSec": 360}],
                "undoIf": {"any": [{"signal": signal, "feature": "value", "op": "<", "value": 30, "withinSec": 360}]},
                "basis": (f"The soil has averaged {c['features'][0]['stats'].get('mean', 0):.0f} % over the last "
                          f"{c['features'][0]['windowSec'] // 60} minutes, above the {BAND[0]:.0f} to {BAND[1]:.0f} % band, "
                          f"with {now} minutes of watering a day. Water {round(cut * 100)} % less ({now} → {final} min/day), "
                          f"in steps of at most {step}, and undo if the soil falls below 30 %."),
                "confidence": "medium", "brain": {"tier": "local", "model": self.MODEL}, "createdAt": utc()}


# ------------------------------------------------------------------------------------------------ Ed25519 (RFC 8032)
# Copied from heart-templates/templates/python/heart.py: checks the monitor site's signed approval decisions.

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _x_from_y(y, sign):
    xx = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P:
        x = x * _SQRT_M1 % _P
    if (x * x - xx) % _P or (x == 0 and sign):
        return None
    return _P - x if x & 1 != sign else x


def _point(b):
    y = int.from_bytes(b, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _x_from_y(y, sign) if y < _P else None
    return None if x is None else (x, y, 1, x * y % _P)


def _add(p, q):
    a = (p[1] - p[0]) * (q[1] - q[0]) % _P
    b = (p[1] + p[0]) * (q[1] + q[0]) % _P
    c, d = 2 * p[3] * q[3] * _D % _P, 2 * p[2] * q[2] % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _times(n, p):
    q = (0, 1, 1, 0)
    while n:
        if n & 1:
            q = _add(q, p)
        p, n = _add(p, p), n >> 1
    return q


_BY = 4 * pow(5, _P - 2, _P) % _P
_BASE = (_x_from_y(_BY, 0), _BY, 1, _x_from_y(_BY, 0) * _BY % _P)


def _small_order(p):
    """A point of order 1, 2, 4 or 8: eight times it is the neutral point. Such keys and R values are refused."""
    q = _times(8, p)
    return q[0] % _P == 0 and (q[1] - q[2]) % _P == 0


def ed25519_verify(public_key, message, signature):
    """Strict: canonical encodings, S < L, small-order A and R refused, the cofactorless equation. True only if `signature` (64 bytes) is a valid Ed25519 signature of `message` by `public_key` (32 bytes)."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    a, r, s = _point(public_key), _point(signature[:32]), int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= _L or _small_order(a) or _small_order(r):
        return False
    h = int.from_bytes(hashlib.sha512(signature[:32] + public_key + message).digest(), "little") % _L
    left, right = _times(s, _BASE), _add(r, _times(h, a))
    return (left[0] * right[2] - right[0] * left[2]) % _P == 0 and (left[1] * right[2] - right[1] * left[2]) % _P == 0


def b64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def decision_ok(d, site_key, now_sec=None):
    """The remote-site checks of API Standard 6.3: the pinned site key signed exactly these four fields, and recently."""
    try:
        fields = {k: d[k] for k in ("actionId", "at", "decision", "digest")}
        if not all(isinstance(v, str) for v in fields.values()) or not site_key:
            return False
        # Signed with the decision key, as "HEART-v1/decision", a zero byte and the RFC 8785 JSON (one key, one job).
        if not ed25519_verify(b64url(site_key), b"HEART-v1/decision\0" + canonical(fields), b64url(d["signature"])):
            return False
        age = (now_sec if now_sec is not None else time.time()) - calendar.timegm(time.strptime(fields["at"], "%Y-%m-%dT%H:%M:%SZ"))
        return -60 <= age <= 300
    except (KeyError, TypeError, ValueError):
        return False


# ------------------------------------------------------------------------------------------------ the brain switch
# Module brain (API Standard 7.4, Core Standard 7.8, HEART Command Center 1.0, decision D36). Turned on with
# --command-center. The HEART then consults a brain ONLY through its Command Center, and only while it holds an
# unexpired brain lease signed with the key it pinned at its first hello. Every answer must be signed for a request
# this HEART sent, under the current lease, by a model the lease names. The judge follows API Standard 7.4 as the
# independent reference judge does (specification_heartcortex/Version1/tools/killswitch/heart_switch.py); run_vectors.py
# beside this file runs the shared test vectors against it. This greenhouse pins the Command Center's keys and the
# cut authorities of its configuration (card.brain.cutAuthorities: the owner's keys, with by "owner", and others, each
# with its `scopes`; absent: this device only); it pins no root and no Warden (class KS-0, stated as `class` in its
# hello and every renewal). Without a root a lease's answerCertificate is accepted in the wrapper and ignored, and a
# cut that carries a certificate is refused. It judges by the Core 0.11 rules (protocol 2, API Standard 7.4 rules
# 3.5, 9.7, 9.8, 11.1 and 13.1) and says so in every renewal (protocol 2). Its own cuts are `controlled`. Every length limit on a string
# is in UTF-8 bytes. Its clock is synchronised only when it reads at or after this program's build time and, when
# HEART_CLOCK_SYNCED_FILE names a file, that file exists (a time source set the clock since boot); without that
# setting it cannot tell, and the build time alone decides. Everything here runs under heart.lock.

BRAIN_USES = ("explain", "serve", "propose", "plan", "chat")
CONFIG_USES = ("explain", "propose", "plan")   # card.brain.uses: what this greenhouse asks a brain for
BRAIN_KINDS = ("brain-off", "revoke-model", "revoke-use", "autonomy-stop")
KEY_JOBS = ("lease", "cut", "lift", "answer", "decision")
SIGNAL_BY = ("command-center", "cut-authority", "owner", "root")
LIFT_BY = ("owner", "command-center", "key-holders", "root", "cut-authority")
CATEGORIES = ("soft", "controlled", "hard")
OWN_WHY = ("self-cut", "offline-ended", "moving", "state-rollback", "memory-full")
OWNER_ALWAYS = ("self-cut", "state-rollback", "memory-full")   # lifted by the lift key AND the owner, whatever restoreNeedsOwner says
TIMER_OR_MOVE = ("offline-ended", "moving")        # its own cuts that a timer or the owner's move made: no cooling-off
MAX_LEASE_SEC = 300                        # card.brain.maxLeaseSec
NONCE_MS = 600_000                         # a lease answers a renewal sent at most this long ago (600 s included)
ISSUED_AHEAD_MS = 300_000                  # rule 3.3: issuedAt at most 5 minutes ahead of a synchronised clock
SEEN_MAX = 4096                            # remembered IDs per signer, and Lift IDs: the 4,096 newest of each
CUT_SLOTS = 256                            # the cut table (brain.schema.json cuts, maxItems 256); its last place is kept
#                                            for the system's own memory-full cut (API Standard 7.4 rule 9.4)
REPLAY_WINDOW_MS = 30 * 86_400_000         # rule 9.4: a list shorter than 4,096 pushes out an ID only once it is this old
TRIPWIRE_WAIT_MS, HOLDERS_WAIT_MS = 3_600_000, 86_400_000
DAY_CUT_MS = 86_400_000                    # no root: a Command Center cut lapses a day after it was heard (API 7.4 rule 10.5)
LIMIT_WINDOW_MS = 30 * 86_400_000          # ... and each signer key gets one such cut in 30 days; a further one is 409
# Protocol 2 (Core 0.11): the per-system cap of cuts from others (rule 11.1), the cooling-off of a complete Lift
# (rule 13.1), broad cuts in steps (rule 9.8), drills by mark (rule 9.7) and the lease policy (rule 3.5)
PROTOCOL = 2                               # sent in every renewal: this greenhouse judges by these rules
CAP_WINDOWS = ((86_400_000, 4, "day"), (30 * 86_400_000, 10, "month"), (365 * 86_400_000, 40, "year"))
CAP_KEEP_MS = 365 * 86_400_000             # a ring record leaves after the longest window
COOLING_MS = 3_600_000                     # a complete Lift waits an hour on the monotonic clock, then acts
HELD_MAX = 16                              # at most 16 Lifts held at once; a 17th is 409
REFUND_WINDOW_MS = 86_400_000              # at most one drill refund in 24 hours
POLICY_MAX_MS = 30 * 86_400_000            # a lease policy ends at most 30 days after a person approved it
STEP1_BUCKET = 100                         # step 1 of a broad cut reaches buckets below 100 of 10,000
TEST_CLOCK_FILE = os.environ.get("HEART_TEST_CLOCK_FILE", "")   # tests only: whole ms added to the monotonic clock
REJECTIONS_PER_HOUR, REFUSALS_PER_HOUR = 3, 10
CC_TIMEOUT_SEC = 10                        # every call to the Command Center gives up after 10 s (Command Center 3.1)
GATEWAY_MODEL = {"id": "mock/greenhouse", "version": "1"}
CLOCK_SET_AFTER = 1767225600               # 2026-01-01T00:00:00Z: this program's build time; a clock before it is not set
CLOCK_SYNCED_FILE = os.environ.get("HEART_CLOCK_SYNCED_FILE", "")   # optional: a file whose existence means a time
#   source this computer trusts (NTP/NTS, GNSS) has set the clock since boot, such as /run/systemd/timesync/synchronized
RATE_PER_MIN = 30                          # POST /brain/signal and /brain/lift, per client and route, per minute
STATE_LOCK = threading.Lock()              # the private state file: identity, pinned keys, and the saved cut set

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_SYSTEM = re.compile(r"[a-z0-9]+(\.[a-z0-9-]+)+")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_SCOPE = re.compile(r"all|device:[A-Za-z0-9._:-]{1,128}|owner:[A-Za-z0-9._@-]{1,128}|fleet:[A-Za-z0-9._-]{1,64}"
                    r"|profile:[a-z][a-z0-9-]{1,40}|maker:[A-Za-z0-9._-]{1,64}"
                    r"|model:[A-Za-z0-9._/-]{1,128}(@[A-Za-z0-9._-]{1,64})?|use:(explain|serve|propose|plan|chat)")
_B64KEY = re.compile(r"[A-Za-z0-9_-]{43}")
_B64SIG = re.compile(r"[A-Za-z0-9_-]{86}")
_NONCE = re.compile(r"[A-Za-z0-9_-]{22,86}")
_ENVELOPE = re.compile(r"[a-z0-9][a-z0-9-]*")
_TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?Z")


class Refused(Exception):
    """A refusal by the brain switch: an HTTP status, why, and whether it is a forgery (rule 20): a signature on the
    object itself that does not verify under a key this greenhouse pinned. Every other refusal is an error."""
    CODES = {400: "invalid-request", 403: "signature-invalid", 404: "not-found", 409: "conflict", 202: "pending"}

    def __init__(self, status, why, forgery=False, keep=False, code=None, body=None):
        super().__init__(why)
        self.status, self.why, self.forgery = status, why, forgery
        self.keep = keep                   # the refusal recorded memory-full: what it changed stays
        self.code = code or self.CODES[status]
        self.body = body                   # members the answer carries, such as {"cap": "device"}

    def problem(self):
        return self.status, self.code, self.why


def _bad(why):
    raise Refused(400, why)


def _deny(why, forgery=False):
    raise Refused(403, why, forgery)


def clock_synchronised(wall_ms, source_set, build_ms=CLOCK_SET_AFTER * 1000):
    """API Standard 7.4 rule 17: the clock is synchronised only when a time source this system trusts has set it since
    boot (source_set) AND it reads at or after the build time. source_set None: this computer cannot tell (no
    HEART_CLOCK_SYNCED_FILE), and the build time alone decides, the fallback the standard allows."""
    return wall_ms >= build_ms and source_set is not False


def time_source_set():
    """True or False from HEART_CLOCK_SYNCED_FILE (a file under /run is gone after a reboot); None when not given."""
    return os.path.exists(CLOCK_SYNCED_FILE) if CLOCK_SYNCED_FILE else None


_SHIFT = [0]


def monotonic_ms():
    """This computer's monotonic clock in ms. HEART_TEST_CLOCK_FILE (tests only) names a file whose whole number of ms
    is added, so a test can let an hour or a day pass; the shift never goes back."""
    if TEST_CLOCK_FILE:
        try:
            with open(TEST_CLOCK_FILE) as f:
                _SHIFT[0] = max(_SHIFT[0], int(f.read().strip() or 0))
        except (OSError, ValueError):
            pass
    return int(time.monotonic() * 1000) + _SHIFT[0]


def synchronised_ms():
    """The wall clock in ms when it is synchronised, else 0: an unsynchronised clock judges no time (rules 3.3, 9.1)."""
    t = int(time.time() * 1000)
    return t if clock_synchronised(t, time_source_set()) else 0


def _days_from_civil(y, m, d):
    """Days from 1970-01-01 to a date of the proleptic Gregorian calendar."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468


def parse_time_ns(s):
    """Strict RFC 3339 UTC: upper-case T and Z, 0 to 9 fraction digits, a real calendar date, no leap second, years 1970 to 9999.
    Nanoseconds since 1970; ValueError otherwise."""
    m = _TIME.fullmatch(s) if isinstance(s, str) else None
    if not m:
        raise ValueError("not an RFC 3339 UTC time")
    y, mo, d, h, mi, sec = (int(m.group(i)) for i in range(1, 7))
    if y < 1970:
        raise ValueError("before 1970-01-01T00:00:00Z")
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    if not 1 <= mo <= 12 or not 1 <= d <= [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]:
        raise ValueError("not a calendar date")
    if h > 23 or mi > 59 or sec > 59:
        raise ValueError("not a time of day")
    secs = _days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + sec
    return secs * 1_000_000_000 + int((m.group(7) or "").ljust(9, "0"))


def _time(v, field):
    try:
        return parse_time_ns(v)
    except ValueError as e:
        _bad(f"{field}: {e}")


def sha256_hex(text):
    return hashlib.sha256(text.encode()).hexdigest()


TYPED = ("lease", "cut", "lift", "answer", "rotation")


def typed(kind, obj):
    """The bytes every brain-switch signature covers: "HEART-v1/<type>", a zero byte, the RFC 8785 JSON (API Standard
    7.4 rule 17), whole numbers only. The object must carry the type it is signed as."""
    if kind not in TYPED or not isinstance(obj, dict) or obj.get("type") != kind:
        raise JSONError("the object does not carry the type it is signed as")
    return b"HEART-v1/" + kind.encode() + b"\0" + jcs(obj, allow_float=False).encode()


def b64_strict(s, size=None):
    """Canonical base64url without padding (zero trailing bits, no other alphabet): the bytes, or None."""
    if not isinstance(s, str) or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for c in s) \
            or len(s) % 4 == 1:
        return None
    try:
        raw = b64url(s)
    except ValueError:
        return None
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode() != s or (size is not None and len(raw) != size):
        return None
    return raw


def signed_by(key, kind, obj, signature):
    """True only if `signature` is the Ed25519 signature by `key` of the object, typed `kind` (strict)."""
    k, sig = b64_strict(key, 32), b64_strict(signature, 64)
    if k is None or sig is None:
        return False
    try:
        return ed25519_verify(k, typed(kind, obj), sig)
    except (TypeError, ValueError):
        return False


# ---- the shapes of signed messages (brain-signal, brain-lift, brain-lease schemas): anything else is 400

def _obj(v, field, required, optional=()):
    if not isinstance(v, dict):
        _bad(field + ": not an object")
    missing = [k for k in required if k not in v]
    if missing:
        _bad(f"{field}: missing {missing[0]}")
    unknown = set(v) - set(required) - set(optional)
    if unknown:
        _bad(f"{field}: unknown member {sorted(unknown)[0]}")
    return v


def _int(v, field, lo=0, hi=MAX_SAFE - 1):
    if type(v) is not int or not lo <= v <= hi:
        _bad(field + ": not a whole number in range")
    return v


def utf8_len(v):
    """Every length limit on a string is in UTF-8 bytes (API Standard 7.4 rule 17), never in characters."""
    return len(v.encode("utf-8", "surrogatepass"))


def _str(v, field, pattern=None, maxlen=None):
    if not isinstance(v, str) or (maxlen is not None and utf8_len(v) > maxlen) or (pattern is not None and not pattern.fullmatch(v)):
        _bad(field + ": not a string of the right form")
    return v


def _bool(v, field):
    if type(v) is not bool:
        _bad(field + ": not true or false")
    return v


def _enum(v, field, values):
    if not isinstance(v, str) or v not in values:
        _bad(field + ": not one of " + ", ".join(values))
    return v


def _key(v, field):
    if b64_strict(_str(v, field, _B64KEY), 32) is None:
        _bad(field + ": not a canonical base64url key")
    return v


def _b32(v, field):
    if b64_strict(_str(v, field, _B64KEY), 32) is None:
        _bad(field + ": not 32 bytes in canonical base64url")
    return v


def _sig(v, field):
    if b64_strict(_str(v, field, _B64SIG), 64) is None:
        _bad(field + ": not a canonical base64url signature")
    return v


def _model(v, field):
    _obj(v, field, ("id", "version"), ("sha256", "local"))
    if not _str(v["id"], field + ".id", maxlen=200) or not _str(v["version"], field + ".version", maxlen=100):
        _bad(field + ": empty")
    if "sha256" in v:
        _str(v["sha256"], field + ".sha256", _HEX64)
    if "local" in v:
        _bool(v["local"], field + ".local")
    return v


def _uses(v, field, minimum=1):
    if not isinstance(v, list) or len(v) < minimum:
        _bad(field + ": not a list of uses")
    for u in v:
        _enum(u, field, BRAIN_USES)
    if len(set(v)) != len(v):
        _bad(field + ": a use named twice")
    return v


def _whole_numbers(o, field):
    try:
        jcs(o, allow_float=False)
    except ValueError as e:
        _bad(f"{field}: {e}")


def validate_cut(w):
    """A Cut wrapper {signal, signature, log?, certificate?}: the signal, or 400."""
    _obj(w, "cut", ("signal", "signature"), ("log", "certificate", "rollout"))
    s = _obj(w["signal"], "signal", ("type", "id", "kind", "scope", "at"),
             ("system", "model", "use", "reason", "by", "key", "broadcast", "cut", "stage", "confirms", "drill", "trip", "mark"))
    if s["type"] != "cut":
        _bad("signal.type must be cut")
    _str(s["id"], "signal.id", _UUID)
    _enum(s["kind"], "signal.kind", BRAIN_KINDS)
    _str(s["scope"], "signal.scope", _SCOPE, 200)
    _time(s["at"], "signal.at")
    if "system" in s:
        _str(s["system"], "signal.system", _SYSTEM, 200)
    if "model" in s:
        _model(s["model"], "signal.model")
    if "use" in s:
        _enum(s["use"], "signal.use", BRAIN_USES)
    if "reason" in s:
        _str(s["reason"], "signal.reason", maxlen=500)
    if "by" in s:
        _enum(s["by"], "signal.by", SIGNAL_BY)
    if "key" in s:
        _key(s["key"], "signal.key")
    if "cut" in s:
        _enum(s["cut"], "signal.cut", CATEGORIES)
    if "stage" in s:
        _enum(s["stage"], "signal.stage", ("unconfirmed", "confirmed"))
    if "confirms" in s:
        _str(s["confirms"], "signal.confirms", _UUID)
    for f in ("drill", "trip"):
        if f in s:
            _bool(s[f], "signal." + f)
    if "mark" in s:                        # 32 bytes (rule 9.7): kept with the cut, never a reason to refuse it
        _b32(s["mark"], "signal.mark")
    if "rollout" in w and not isinstance(w["rollout"], dict):
        _bad("rollout: not an object")
    if s["kind"] == "revoke-model" and "model" not in s:
        _bad("a revoke-model cut names its model")
    if s["kind"] == "revoke-use" and "use" not in s:
        _bad("a revoke-use cut names its use")
    if "broadcast" in s:
        na = _time(_obj(s["broadcast"], "signal.broadcast", ("notAfter",))["notAfter"], "broadcast.notAfter")
        if "system" in s:
            _bad("a broadcast names no system")
        if s["kind"] != "brain-off":
            _bad("a broadcast is a brain-off")
        at = parse_time_ns(s["at"])
        if na < at or na - at > 7 * 86_400_000_000_000:
            _bad("broadcast.notAfter must lie within 7 days after at")
    elif "system" not in s:
        _bad("a cut names its system, or is a broadcast")
    _sig(w["signature"], "signature")
    _whole_numbers(s, "signal")
    return s


def validate_lift(w):
    """A Lift wrapper {lift, signature?, ownerSignature?, restore?, certificate?, actionId?, presence?}: the Lift, or 400."""
    _obj(w, "lift", ("lift",), ("signature", "restore", "actionId", "presence", "ownerSignature", "certificate"))
    L = _obj(w["lift"], "lift.lift", ("type", "id", "cut", "scope", "epoch", "by", "at"), ("system", "holders", "review", "drill"))
    if L["type"] != "lift":
        _bad("lift.type must be lift")
    _str(L["id"], "lift.id", _UUID)
    _str(L["cut"], "lift.cut", _UUID)
    _str(L["scope"], "lift.scope", _SCOPE, 200)
    _int(L["epoch"], "lift.epoch")
    _enum(L["by"], "lift.by", LIFT_BY)
    _time(L["at"], "lift.at")
    if "system" in L:
        _str(L["system"], "lift.system", _SYSTEM, 200)
    if "holders" in L:
        if not isinstance(L["holders"], list) or len(L["holders"]) > 16:
            _bad("lift.holders: at most 16 names")
        for h in L["holders"]:
            _str(h, "lift.holders[]", maxlen=200)
    if "drill" in L:                       # a drill's salt (rule 9.7)
        _b32(L["drill"], "lift.drill")
    if "review" in L:
        _str(L["review"], "lift.review", _HEX64)
    for f in ("signature", "ownerSignature"):
        if f in w:
            _sig(w[f], f)
    if "actionId" in w:
        _str(w["actionId"], "actionId", _UUID)
    if "presence" in w and "actionId" not in w:
        _bad("presence comes with an actionId")
    if "restore" in w:
        r = _obj(w["restore"], "restore", ("restore", "signature", "log"), ("liftLog",))
        R = _obj(r["restore"], "restore.restore", ("type", "id", "cut", "scope", "at", "notBefore", "notAfter", "epoch", "review"))
        if R["type"] != "restore":
            _bad("restore.type must be restore")
        _str(R["id"], "restore.id", _UUID)
        _str(R["cut"], "restore.cut", _UUID)
        _str(R["scope"], "restore.scope", _SCOPE, 200)
        for f in ("at", "notBefore", "notAfter"):
            _time(R[f], "restore." + f)
        _int(R["epoch"], "restore.epoch")
        _str(R["review"], "restore.review", _HEX64)
        _sig(r["signature"], "restore.signature")
        _whole_numbers(R, "restore")
    _whole_numbers(L, "lift")
    return L


def validate_lease(w):
    """A Lease wrapper {lease, signature, certificate?, answerCertificate?}: the lease, or 400. The certificates belong
    to a root, which this greenhouse does not pin."""
    _obj(w, "lease", ("lease", "signature"), ("certificate", "answerCertificate"))
    L = _obj(w["lease"], "lease.lease", ("type", "system", "lease", "nonce", "cutEpoch", "models", "uses", "issuedAt", "expiresAt"),
             ("countersign", "offline", "warden", "scope", "policy"))
    if L["type"] != "lease":
        _bad("lease.type must be lease")
    _str(L["system"], "lease.system", _SYSTEM, 200)
    _str(L["lease"], "lease.lease", _UUID)
    if len(b64_strict(_str(L["nonce"], "lease.nonce", _NONCE)) or b"") < 16:
        _bad("lease.nonce: 128 bits or more, canonical base64url")
    _int(L["cutEpoch"], "lease.cutEpoch")
    if not isinstance(L["models"], list) or not 1 <= len(L["models"]) <= 16:
        _bad("lease.models: 1 to 16 models")
    for m in L["models"]:
        _model(m, "lease.models[]")
    _uses(L["uses"], "lease.uses")
    _time(L["issuedAt"], "lease.issuedAt")
    _time(L["expiresAt"], "lease.expiresAt")
    if "countersign" in L:
        if not isinstance(L["countersign"], dict):
            _bad("lease.countersign")
        for u, v in L["countersign"].items():
            _enum(u, "lease.countersign use", BRAIN_USES)
            _enum(v, "lease.countersign value", ("answer", "lease"))
    if "offline" in L:
        o = _obj(L["offline"], "lease.offline", ("maxSec", "uses"), ("stepDown", "envelope"))
        _int(o["maxSec"], "lease.offline.maxSec", 0, 86400)
        _uses(o["uses"], "lease.offline.uses", 0)
        if "envelope" in o:                # a name (API Standard 7.4 rule 19.4)
            _str(o["envelope"], "lease.offline.envelope", _ENVELOPE)
    if "warden" in L:
        _key(L["warden"], "lease.warden")
    if "scope" in L:
        _str(L["scope"], "lease.scope", _SCOPE, 200)
    if "policy" in L:                      # the lease policy a person approved (rule 3.5)
        po = _obj(L["policy"], "lease.policy", ("id", "approvedAt", "expiresAt"))
        _str(po["id"], "policy.id", _UUID)
        _time(po["approvedAt"], "policy.approvedAt")
        _time(po["expiresAt"], "policy.expiresAt")
    _sig(w["signature"], "signature")
    _whole_numbers(L, "lease")
    return L


# ---- scopes and facts (rule 9.2): the facts come from the configuration (the Card) only

def scope_matches(scope, facts):
    """Do the system's own facts fall inside the scope? A missing fact matches nothing."""
    if scope == "all":
        return True
    kind, _, val = scope.partition(":")
    if kind == "device":
        return val == facts["system"]
    if kind in ("owner", "maker"):
        return facts[kind] is not None and val == facts[kind]
    if kind in ("fleet", "profile", "use"):
        return val in facts[{"fleet": "fleets", "profile": "profiles", "use": "uses"}[kind]]
    if kind == "model":
        mid, at, ver = val.partition("@")
        return any(m["id"] == mid and (not at or m["version"] in (None, ver)) for m in facts["models"])
    return False


def model_allowed(facts, model):
    """A model {id, version} lies within the configured models (no configured version: every version)."""
    return any(m["id"] == model["id"] and m["version"] in (None, model["version"]) for m in facts["models"])


def is_broad(scope):
    return not (scope.startswith("device:") or scope.startswith("owner:"))


def scope_within(inner, outer):
    """A scope lies within another when equal, when the outer is all, or when model:<id> covers model:<id>@<version>."""
    return outer == "all" or inner == outer or (outer.startswith("model:") and "@" not in outer and inner.startswith(outer + "@"))


def bucket(signer_key, cut_id, system):
    """API Standard 7.4 rule 9.8: this system's bucket, 0 to 9,999, for one broad cut: SHA-256 of "HEART-v1/bucket", a
    zero byte, the signer's 32 key bytes, the cut's ID, a zero byte and the system ID; the first four bytes, big-endian,
    modulo 10,000."""
    h = hashlib.sha256(b"HEART-v1/bucket\x00" + signer_key + cut_id.encode() + b"\x00" + system.encode()).digest()
    return int.from_bytes(h[:4], "big") % 10_000


def covers(c, model, use):
    """Does this cut take this model for this use?"""
    if c["kind"] == "brain-off":
        return True
    if c["kind"] == "revoke-model":
        return bool(c.get("model")) and c["model"]["id"] == model["id"] and c["model"]["version"] == model["version"]
    return c["kind"] == "revoke-use" and c.get("use") == use


# ---- the private state file: written atomically, its generation kept in a second file (rule 9.3)

def _write_atomic(path, text):
    """Writes a new file, flushes it to the disk, renames it over the old one."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    try:
        d = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    except OSError:
        pass


def kept_generation(path):
    """The generation last written, kept outside the state file (in <state file>.gen): a number, None when there is
    no such file, -1 when it cannot be read."""
    try:
        with open(path + ".gen") as f:
            g = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return -1
    return g if type(g) is int and g >= 0 else -1


def update_state(path, fn):
    """Reads the private state file, lets fn change it, raises its generation, writes it atomically (mode 0600), and
    then raises the kept generation. The generation only ever rises."""
    with STATE_LOCK:
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        fn(data)
        g = data.get("generation")
        gen = max(g if type(g) is int else 0, kept_generation(path) or 0) + 1
        data["generation"] = gen
        _write_atomic(path, json.dumps(data))
        _write_atomic(path + ".gen", json.dumps(gen))


def state_rollback(path):
    """Why the saved state is a rollback (API Standard 7.4 rule 9.3), or None: a state whose generation is below the
    kept one, a missing or unreadable state while a generation is kept, or a state without its kept generation.
    Deleting both files is a fresh device (the KS-0 limit). Read before anything writes the state."""
    kept = kept_generation(path)
    try:
        with open(path) as f:
            data = json.load(f)
        state = data if isinstance(data, dict) else "unreadable"
    except FileNotFoundError:
        state = None
    except (OSError, ValueError):
        state = "unreadable"
    if kept == -1:
        return "its kept generation cannot be read"
    if kept is None:
        return "a state file without its kept generation" if state is not None else None
    if state is None:
        return "the state file is missing" if kept > 0 else None
    if state == "unreadable":
        return "the state file cannot be read"
    g = state.get("generation")
    if type(g) is not int or g < kept:
        return "the state file is older than the generation last written"
    return None


class RateLimit:
    """At most `per_min` requests a minute per client and route; beyond that 429 rate-limited with Retry-After. A limit
    never applies across clients, so one client's flood cannot block another's cut."""

    def __init__(self, per_min=RATE_PER_MIN):
        self.per_min, self.seen, self.lock = per_min, {}, threading.Lock()

    def wait(self, client, route, now=None):
        """0 when the request may go on (it is counted); otherwise the seconds to wait."""
        now = time.monotonic() if now is None else now
        with self.lock:
            if len(self.seen) > 4096:
                self.seen = {k: q for k, q in self.seen.items() if q and now - q[-1] < 60}
            q = self.seen.setdefault((client, route), collections.deque())
            while q and now - q[0] >= 60:
                q.popleft()
            if len(q) >= self.per_min:
                return max(1, math.ceil(60 - (now - q[0])))
            q.append(now)
            return 0


ROTATION_OVERLAP_SEC, ROTATION_OVERLAP_MAX_SEC = 600, 3600   # key rotation (API Standard 7.4 rule 17)


def counted(fn):
    """Every refusal is counted (API Standard 7.4 rule 20): a forgery (a bad signature under a pinned key) or an error.
    Counted and logged, never more: no count cuts the brain or stops the greenhouse. The Command Center reads the
    counts and alerts the owner and its operators; it never cuts, holds leases or raises a tripwire because of them."""
    def wrap(self, *a, **k):
        try:
            return fn(self, *a, **k)
        except Refused as r:
            if r.status != 202:
                self.refusal_counts["forgeries" if r.forgery else "errors"] += 1
                if r.forgery:
                    self.forged[{"accept_lease": "lease", "signal": "cut", "lift": "lift"}.get(fn.__name__, "other")] += 1
                    self.forged_saved = False   # saved at most once a minute (tick), with the cut set otherwise
            raise
    wrap.__doc__, wrap.__name__ = fn.__doc__, fn.__name__
    return wrap


BY = {"command-center": "command-center", "tripwire": "command-center", "owner": "owner", "authority": "cut-authority",
      "system": "self"}                    # a cut's role, as renewals and the brain view name it


class Brain:
    """The device side of the brain switch, the kill switch (API Standard 7.4): a Lease gives the brain for a short
    time and answers one renewal; a Cut takes it away and stays, saved; only its Lift removes it. The lease is counted
    on this computer's monotonic clock from the moment it arrived and is never saved.

    `card` is this greenhouse's configuration, in the Card's shape: system.id (and system.maker), labels, profiles,
    and brain.owner, brain.models, brain.uses, brain.cutAuthorities (the owner's keys), brain.restoreNeedsOwner and
    brain.maxLeaseSec. Its facts come from there only, never from a lease or a message (rule 9.2)."""

    def __init__(self, heart, url, card, physical=None):
        self.heart, self.url, self.card = heart, url.rstrip("/"), card
        b = card.get("brain") or {}
        self.system = card["system"]["id"]
        pinned = [a for a in b.get("cutAuthorities") or [] if isinstance(a, dict) and b64_strict(a.get("key"), 32)]
        self.owner_keys = [a["key"] for a in pinned if a.get("by") == "owner"]
        # the other cut authorities, with their scopes (absent: this system only; rule 9.2)
        self.authorities = [(a["key"], list(a["scopes"]) if isinstance(a.get("scopes"), list) else [f"device:{self.system}"])
                            for a in pinned if a.get("by") != "owner"]
        self.physical = any(c.get("physical") for c in CAPS.values()) if physical is None else bool(physical)
        self.restore_needs_owner = bool(b.get("restoreNeedsOwner")) or self.physical   # physical: always (rule 13)
        self.max_lease_sec = int(b.get("maxLeaseSec", MAX_LEASE_SEC))
        self.mono_ms = monotonic_ms        # every wait runs on the monotonic clock
        self.wall_ms = synchronised_ms     # 0 while the wall clock is not set
        self.keys = None                   # the Command Center's five keys, pinned at the first hello
        self.last_rotation = 0             # the newest accepted rotation statement's at (ns): saved
        self.rotated = []                  # (job, old key, until monotonic ms): old lease, cut and answer keys in their overlap
        self.refusal_counts = {"forgeries": 0, "errors": 0}
        self.forged = {"lease": 0, "cut": 0, "lift": 0, "other": 0}   # forgeries per source (API Standard 7.4 rule 20): totals
        #   that only go up, saved with the cut set and sent in every renewal, so the Command Center can alert on them
        self.forged_saved, self.forged_save_at = True, 0
        self.site_rotation = None          # (old, new) decision key after a rotation, for the monitor loop
        self.path = None                   # the private state file the cut set is saved in
        self.lease = None                  # {"id", "models", "uses", "durationMs", "received" (monotonic ms), ...}
        self.leased = False                # the brain is usable (as last looked at)
        self.requests = collections.deque(maxlen=64)   # (request digest, use) sent under the current lease
        self.why, self.since = "no-lease", utc()
        self.nonces = {}                   # nonce -> monotonic ms when sent
        self.used_nonces = []              # nonces used by accepted leases, newest last
        self.cuts = []                     # the cut set: saved, survives restarts
        self.epoch = 0                     # cuts ever applied: never goes down
        self.applied = {}                  # signer key ("" for this system) -> applied cut, drill and autonomy-stop IDs
        self.newest_at = {}                # signer key -> the newest at it signed
        self.used_lifts = []
        # No root (rule 10.5): one limit record per Command Center cut, {key, id, ageMs, _mono}, kept 30 days, saved as
        # the standard's wideHistory items (neither logged nor lasting)
        self.day_limits = []
        # Protocol 2: the device ring, one record {key, id, ageMs, _mono} per cut from others applied, kept 365 days
        # (rule 11.1); complete Lifts held for their hour {lift, cut, key, epoch, ageMs, _mono} (rule 13.1); the last
        # drill refund {ageMs, _mono}, None after 24 hours (rule 9.7); a lease with policy seen (rule 3.5). Without a
        # root no wide cut is ever applied, so the unlogged slot stays empty and no certificate is ever accepted (keyJobs).
        self.cap_ring, self.held, self.refund, self.policy_seen = [], [], None, False
        # The store's limits (rule 9.4): cut_places counts the place kept for memory-full; ids_kept None keeps the
        # standard's 4,096 per list (the oldest forgotten first), a smaller number never forgets an ID early.
        self.cut_places, self.ids_kept = CUT_SLOTS, None
        self.heard = {}                    # with ids_kept: ID -> monotonic ms it was heard, for the replay window
        self.new_id = lambda: str(uuid.uuid4())   # the IDs of this system's own cuts
        self.pending = {}                  # lift ID -> Lift wrapper that waits for the owner at the greenhouse
        self.rejected = 0                  # answers rejected since start
        self.rejections, self.refusals = collections.deque(), collections.deque()   # for the self-cut, monotonic
        self.refused_since, self.rejected_since = 0, 0  # sent with the next renewal
        self.link = None                   # last renewal: True answered, False not
        self.asking = False                # a consultation is on its way to the Command Center
        self.next_consult = 0.0            # simulated time: after a failed consultation, wait a little

    def facts(self):
        """The system's facts, from its configuration only (API Standard 7.4 rule 9.2)."""
        c, b = self.card, self.card.get("brain") or {}
        return {"system": self.system, "owner": b.get("owner"), "maker": (c.get("system") or {}).get("maker"),
                "fleets": list((c.get("labels") or {}).values()), "profiles": list(c.get("profiles") or []),
                "models": [{"id": m["id"], "version": m.get("version")} for m in b.get("models") or []],
                "uses": list(b.get("uses") or [])}

    # ---- the saved state (API Standard 7.4 rule 9.3)

    def apply_saved(self, saved):
        """Builds the cut set and the remembered IDs from their saved form. Returns how many saved cuts could not be
        read (each is a reason for a rollback cut)."""
        now, cuts, unreadable = self.mono_ms(), [], 0
        for c in saved.get("cuts", []):
            try:
                e = {"id": _str(c["id"], "id", _UUID), "signerKey": str(c.get("signerKey", "")), "role": c["role"],
                     "scope": _str(c["scope"], "scope", _SCOPE), "kind": _enum(c["kind"], "kind", BRAIN_KINDS),
                     "model": c.get("model"), "use": c.get("use"), "category": c.get("category", "controlled"),
                     "broad": bool(c.get("broad", is_broad(c["scope"]))), "epoch": _int(c.get("epoch", 0), "epoch"),
                     "at": c.get("at"), "why": c.get("why"), "elapsedMs": _int(c.get("elapsedMs", 0), "elapsedMs"), "_mono": now,
                     "provisional": c.get("provisional") is True}
                if e["role"] not in ("owner", "command-center", "tripwire", "authority", "system"):
                    raise ValueError("role")
                if c.get("mark") is not None:
                    e["mark"] = _str(c["mark"], "mark", _B64KEY)
                if e["provisional"] and c.get("provisionalLeftMs") is not None:   # it lapses when this much more has passed
                    e["_lapse"] = e["elapsedMs"] + _int(c["provisionalLeftMs"], "provisionalLeftMs")
                cuts.append(e)
            except (Refused, KeyError, TypeError, ValueError, AttributeError):
                unreadable += 1
        self.cuts = cuts
        self.epoch = _int(saved.get("cutEpoch", 0), "cutEpoch")
        self.applied = {str(k): [str(x) for x in v][-SEEN_MAX:] for k, v in (saved.get("applied") or {}).items()}
        self.newest_at = {str(k): str(v) for k, v in (saved.get("newestAt") or {}).items()}
        self.used_lifts = [str(x) for x in saved.get("usedLifts") or []][-SEEN_MAX:]
        self.last_rotation = _int(saved.get("lastRotation", 0), "lastRotation")
        self.day_limits = [{"key": str(x["key"]), "id": _str(x["id"], "wideHistory.id", _UUID),
                            "ageMs": _int(x.get("ageMs", 0), "wideHistory.ageMs"), "_mono": now}
                           for x in saved.get("wideHistory") or []]
        self.cap_ring = [{"key": str(x["key"]), "id": _str(x["id"], "capRing.id", _UUID),
                          "ageMs": _int(x.get("ageMs", 0), "capRing.ageMs"), "_mono": now} for x in saved.get("capRing") or []]
        self.held = [{"lift": _str(x["lift"], "held.lift", _UUID), "cut": _str(x["cut"], "held.cut", _UUID),
                      "key": str(x.get("key", "")), "epoch": _int(x.get("epoch", 0), "held.epoch"),
                      "ageMs": _int(x.get("ageMs", 0), "held.ageMs"), "_mono": now} for x in saved.get("held") or []][:HELD_MAX]
        r = saved.get("refundAgeMs")
        self.refund = None if r is None else {"ageMs": _int(r, "refundAgeMs"), "_mono": now}
        self.policy_seen = saved.get("policySeen") is True
        forged = saved.get("forged") or {}  # never below what this run counted already
        self.forged = {k: max(n, _int(forged.get(k, 0), "forged")) for k, n in self.forged.items()}
        ages = saved.get("idAgeMs") or {}
        self.heard = {x: now - int(ages.get(x, 0)) for lst in self.limited_lists() for x in lst} if self.ids_kept else {}
        return unreadable

    def saved_form(self):
        cuts = [{k: v for k, v in dict(c, elapsedMs=self.elapsed(c), **({"provisionalLeftMs": self.left(c)} if c.get("provisional") else {})).items()
                 if not k.startswith("_")} for c in self.cuts]
        out = {"cutEpoch": self.epoch, "cuts": cuts, "applied": self.applied, "newestAt": self.newest_at,
               "usedLifts": self.used_lifts, "lastRotation": self.last_rotation, "forged": dict(self.forged),
               "wideHistory": [{"key": x["key"], "id": x["id"], "ageMs": self.elapsed(x), "logged": False, "lasting": False}
                               for x in self.day_limits],
               "capRing": [{"key": x["key"], "id": x["id"], "ageMs": self.elapsed(x)} for x in self.cap_ring],
               "held": [{k: h[k] for k in ("lift", "cut", "key", "epoch")} | {"ageMs": self.elapsed(h)} for h in self.held],
               "refundAgeMs": self.elapsed(self.refund) if self.refund else None, "policySeen": self.policy_seen}
        if self.ids_kept:
            out["idAgeMs"] = self.id_ages()
        return out

    # ---- a store smaller than the standard's (rule 9.4): never a dropped cut, never an ID forgotten early

    def limited_lists(self):
        """Each signer's seen IDs (not the system's own: they never arrive from outside) and the Lift IDs."""
        return [v for k, v in self.applied.items() if k] + [self.used_lifts]

    def id_ages(self):
        now = self.mono_ms()
        return {x: now - self.heard.get(x, now) for x in sorted({x for lst in self.limited_lists() for x in lst})}

    def id_full(self, lst, cid):
        """No room for a new ID: the list holds ids_kept IDs and its oldest is younger than the replay window."""
        if not self.ids_kept or cid in lst or len(lst) < self.ids_kept:
            return False
        return self.mono_ms() - self.heard.get(lst[0], self.mono_ms()) < REPLAY_WINDOW_MS

    def keep_id(self, lst, cid):
        """Adds an ID to a limited list, pushing out the oldest (which id_full found old enough)."""
        if cid in lst:
            return
        while self.ids_kept and len(lst) >= self.ids_kept:
            self.heard.pop(lst.pop(0), None)
        if self.ids_kept:
            self.heard[cid] = self.mono_ms()
        lst.append(cid)
        del lst[:-SEEN_MAX]

    @staticmethod
    def is_memory_full(c):
        return c["role"] == "system" and c.get("why") == "memory-full"

    def cut_room(self):
        """A new cut needs a place other than the one kept for memory-full."""
        return sum(1 for c in self.cuts if not self.is_memory_full(c)) < self.cut_places - 1

    def memory_full(self):
        """Records the system's own memory-full cut, in the place kept for it, unless one stands already."""
        if not any(self.is_memory_full(c) for c in self.cuts):
            self.own_cut({"id": self.new_id(), "why": "memory-full"})

    def load(self, path, rollback=None):
        """Loads the saved cut set. On a rollback (state_rollback(), read before anything wrote the state) it keeps
        whatever could be read and records its own cut why state-rollback: never "no cuts" by losing a file."""
        self.path = path
        try:
            with open(path) as f:
                data = json.load(f)
            if self.apply_saved(data.get("brain") or {}):
                rollback = rollback or "a saved cut cannot be read"
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError, Refused) as e:
            rollback = rollback or f"the saved brain state cannot be read ({e.__class__.__name__})"
        if rollback:
            log(f"HEART: its saved state is a rollback ({rollback}): it records its own cut state-rollback, lifted only "
                f"by the Command Center's lift key and the owner")
            self.self_cut("state-rollback")
        elif self.cuts:
            log(f"HEART: {len(self.cuts)} brain cut(s) kept from before the restart: brainless until each is lifted")
            self.why = self.cut_why() or self.why

    def save(self):
        if self.path:
            state = self.saved_form()
            update_state(self.path, lambda d: d.__setitem__("brain", state))
            self.forged_saved, self.forged_save_at = True, self.mono_ms() + 60_000

    def elapsed(self, c):
        """How long ago the cut was heard, in ms, on the saved monotonic clock: counted across restarts. Also for a
        limit record, whose age is ageMs."""
        return c.get("elapsedMs", c.get("ageMs", 0)) + self.mono_ms() - c.get("_mono", self.mono_ms())

    def left(self, c):
        """How long a cut that lapses (rule 10.5) has left, in ms: a day after it was heard."""
        return c.get("_lapse", DAY_CUT_MS) - self.elapsed(c)

    def lapse(self):
        """What the monotonic clock does by itself, in the standard's order. No root (API Standard 7.4 rule 10.5): a cut
        by the Command Center (its tripwires included) or by a cut authority lapses 24 hours after the greenhouse heard
        it, on the saved monotonic clock. Its ID stays seen, so a resend is a duplicate and it never applies again; it is
        not a wide cut, so it never comes back as a logged version either. Then ring records leave at 365 days, the
        drill refund window ends at 24 hours, and a held Lift whose hour is over acts: it removes its cut if the cut's
        veto epoch is still the one it was held with, and goes either way; one whose cut left goes with it. Limit
        records end 30 days after their cut was heard."""
        gone = [c for c in self.cuts if c.get("provisional") and self.left(c) <= 0]
        kept = [x for x in self.day_limits if self.elapsed(x) < LIMIT_WINDOW_MS]
        ring = [x for x in self.cap_ring if self.elapsed(x) < CAP_KEEP_MS]
        refund = self.refund if self.refund and self.elapsed(self.refund) < REFUND_WINDOW_MS else None
        if gone:
            ids = {c["id"] for c in gone}
            self.cuts = [c for c in self.cuts if c["id"] not in ids]
            self.pending = {k: v for k, v in self.pending.items() if v["lift"]["cut"] not in ids}
            for c in gone:
                self.heart.event("ai.brain.lifted", f"Cut {c['id']} lapsed a day after it was heard (no root)", "info", "ai")
                log(f"HEART: cut {c['id']} by the {c['role']} lapsed, a day after the greenhouse heard it (no root pinned)")
        held, acted = [], []
        for h in self.held:
            c = next((x for x in self.cuts if x["id"] == h["cut"] and x["signerKey"] == h["key"]), None)
            if c is None:
                continue                   # its cut lapsed or left: the held Lift goes with it
            if self.elapsed(h) >= COOLING_MS:
                if c["epoch"] == h["epoch"]:
                    acted.append(c)        # a confirmation within the hour would have voided it
                continue
            held.append(h)
        changed = gone or acted or len(held) != len(self.held) or len(kept) != len(self.day_limits) \
            or len(ring) != len(self.cap_ring) or refund is not self.refund
        if not changed:
            return
        self.day_limits, self.cap_ring, self.refund, self.held = kept, ring, refund, held
        for c in acted:
            self.cuts = [x for x in self.cuts if x is not c]
            self.pending = {k: v for k, v in self.pending.items() if v["lift"]["cut"] != c["id"]}
            self.heart.event("ai.brain.lifted", f"Cut {c['id']} lifted: its Lift waited its hour", "info", "ai")
            log(f"HEART: cut {c['id']} lifted, its Lift held for an hour on the monotonic clock. "
                f"{'The brain comes back under a valid lease.' if not self.cuts else f'{len(self.cuts)} cut(s) still in force.'}")
        if (gone or acted) and not self.cuts and not self.live():
            self.why = "no-lease"
        self.save()
        if gone or acted:
            self.refresh()

    def pin(self, keys):
        if self.keys is None and isinstance(keys, dict) and all(b64_strict(keys.get(j), 32) for j in ("lease", "cut", "lift", "answer")):
            self.keys = {j: keys[j] for j in KEY_JOBS if keys.get(j)}

    # ---- key rotation (API Standard 7.4 rule 17; HEART Warden 1.0, Section 3 rule 9)

    def rotated_keys(self, job):
        """The old keys of `job` (lease, cut or answer) still counting during a rotation's overlap."""
        now = self.mono_ms()
        return [k for j, k, until in self.rotated if j == job and now < until]

    def check_rotation(self, st):
        """One statement {rotation: {type, purpose, old, new, at, overlapSec?}, signature}, against the key pinned for
        its purpose: {purpose, old, new, at (ns), overlapMs}, or Refused (always an error, never a forgery). This
        greenhouse pins no root: a statement carrying a certificate is refused."""
        _obj(st, "rotation statement", ("rotation", "signature"), ("certificate",))
        r = _obj(st["rotation"], "rotation", ("type", "purpose", "old", "new", "at"), ("overlapSec",))
        if r["type"] != "rotation":
            _bad("rotation.type: not rotation")
        purpose = _enum(r["purpose"], "rotation.purpose", KEY_JOBS)
        _key(r["old"], "rotation.old")
        _key(r["new"], "rotation.new")
        at = _time(r["at"], "rotation.at")
        overlap = _int(r.get("overlapSec", ROTATION_OVERLAP_SEC), "rotation.overlapSec", 0, ROTATION_OVERLAP_MAX_SEC)
        _sig(st["signature"], "signature")
        _whole_numbers(r, "rotation")
        if "certificate" in st:
            _deny("This greenhouse pins no root: a rotation carrying a certificate is refused")
        if b64_strict(r["old"], 32) == b64_strict(r["new"], 32):
            _deny("The rotation statement replaces a key with itself")
        pinned = (self.keys or {}).get(purpose)
        if not pinned or b64_strict(pinned, 32) != b64_strict(r["old"], 32):
            _deny(f"The rotation statement's old key is not the one pinned for {purpose}")
        if not signed_by(r["old"], "rotation", r, st["signature"]):
            _deny("The rotation statement is not signed (as a rotation) by the old key")
        return {"purpose": purpose, "old": pinned, "new": r["new"], "at": at,
                "overlapMs": 0 if purpose in ("lift", "decision") else overlap * 1000}

    def judge_rotation(self, body):
        """The body of PUT /heart/v1/brain/command-center, {url, keys, reason?, rotations}: (keys after, statements),
        or Refused. A move to another Command Center is not offered."""
        _obj(body, "body", ("url", "keys"), ("reason", "rotations"))
        if "rotations" not in body:
            raise Refused(501, "This greenhouse does not move to another Command Center (re-provision it instead); it takes "
                               "rotations of its pinned Command Center's keys", code="not-implemented")
        k = _obj(body["keys"], "keys", ("lease", "cut", "lift", "answer"), ("decision",))
        for j in k:
            _key(k[j], "keys." + j)
        if "reason" in body:
            _str(body["reason"], "reason", maxlen=500)
        rotations = body["rotations"]
        if not isinstance(rotations, list) or not 1 <= len(rotations) <= len(KEY_JOBS):
            _bad("rotations: a list of 1 to 5 rotation statements")
        if not self.keys:
            raise Refused(409, "No Command Center is pinned yet")
        if set(self.keys) - set(k):
            _bad("keys names every key pinned now, as it is after the rotation")
        if body["url"] != self.url:
            _deny("A rotation keeps the pinned Command Center's url; a move names no rotations")
        keys = dict(k)
        changes = [j for j in KEY_JOBS if b64_strict(keys.get(j), 32) != b64_strict(self.keys.get(j), 32)]
        if not changes:
            raise Refused(409, "Those keys are already pinned")
        checked = []
        for st in rotations:
            c = self.check_rotation(st)
            if c["at"] <= self.last_rotation or any(x["purpose"] == c["purpose"] for x in checked):
                _deny("The rotation statement is not newer than the last one accepted")
            if b64_strict(keys.get(c["purpose"]), 32) != b64_strict(c["new"], 32):
                _deny("The rotation statement's new key is not the one the owner approved")
            checked.append(c)
        for j in changes:
            if not any(c["purpose"] == j for c in checked):
                _deny(f"The {j} key changes without a rotation statement signed by its old key")
        return keys, checked

    @counted
    def rotate(self, body, approved=False):
        """Judges a rotation and, approved by the owner at the greenhouse, pins the new keys: the keys, the site key
        and the newest statement's time are written in one save. Returns the jobs rotated, or Refused."""
        keys, checked = self.judge_rotation(body)
        if not approved:
            raise Refused(403, "A key rotation needs the owner, present at the greenhouse", code="presence-required")
        now, old_site = self.mono_ms(), self.keys.get("decision")
        if "decision" in [c["purpose"] for c in checked]:
            self.site_rotation = (old_site, keys["decision"])    # the monitor loop's site key follows
        for c in checked:
            self.rotated = [x for x in self.rotated if x[0] != c["purpose"]]
            if c["overlapMs"]:
                self.rotated.append((c["purpose"], c["old"], now + c["overlapMs"]))
        self.keys = {j: keys[j] for j in KEY_JOBS if keys.get(j)}
        self.last_rotation = max([self.last_rotation] + [c["at"] for c in checked])
        if self.path:
            pinned, state = dict(self.keys), self.saved_form()

            def write(d):
                d["keys"] = pinned
                if old_site and d.get("siteKey") == old_site and pinned.get("decision"):
                    d["siteKey"] = pinned["decision"]     # the site's decision key is the Command Center's
                d["brain"] = state
            update_state(self.path, write)
        jobs = [c["purpose"] for c in checked]
        log(f"HEART: the Command Center's keys were rotated by statements their old keys signed: {', '.join(jobs)}")
        return jobs

    def find(self, cid):
        return next((c for c in self.cuts if c["id"] == cid), None)

    def was_applied(self, cid, key=None):
        """IDs are per signer (rule 9.4): an ID another signer used is a new cut. key None: any signer."""
        return any(cid in ids for k, ids in self.applied.items() if key is None or k == key)

    def id_clash(self, cid, key):
        """An ID in force: a duplicate from its own signer; refused 409 from any other (not recorded, so its next copy
        applies once that cut is lifted). The cut set holds each ID once. None when the ID is not in force."""
        held = self.find(cid)
        if held is None:
            return None
        if held["signerKey"] != key:
            raise Refused(409, "A cut with this ID is in force from another signer: send it again once that cut is lifted")
        return {"outcome": "duplicate", "cutEpoch": self.epoch}

    def remember(self, key, cid, at):
        ids = self.applied.setdefault(key, [])
        if key:
            self.keep_id(ids, cid)         # the 4,096 newest per signer are kept; the oldest is forgotten first
        elif cid not in ids:
            ids.append(cid)
            del ids[:-SEEN_MAX]
        if at is not None and (key not in self.newest_at or parse_time_ns(at) > parse_time_ns(self.newest_at[key])):
            self.newest_at[key] = at

    # ---- state

    def live(self):
        return self.lease is not None and self.mono_ms() - self.lease["received"] < self.lease["durationMs"]

    def usable(self):
        """What the held lease may still be used for, after the cuts: (models, uses), or None for nothing."""
        if not self.live():
            return None
        L = self.lease
        models = [m for m in L["models"] if any(not any(covers(c, m, u) for c in self.cuts) for u in L["uses"])]
        uses = [u for u in L["uses"] if any(not any(covers(c, m, u) for c in self.cuts) for m in L["models"])]
        return (models, uses) if models and uses else None

    def consult(self, inp):
        """May the brain be consulted now with this model for this use? {consult, leftMs}, or Refused 409 (400 for a
        malformed question)."""
        _obj(inp, "consult", ("model", "use"))
        _model(inp["model"], "consult.model")
        _enum(inp["use"], "consult.use", BRAIN_USES)
        self.lapse()
        L = self.lease
        if not L:
            raise Refused(409, "no lease")
        left = L["durationMs"] - (self.mono_ms() - L["received"])
        if left <= 0:
            raise Refused(409, "the lease ran out on the monotonic clock")
        m = {"id": inp["model"]["id"], "version": inp["model"]["version"]}
        if m not in L["models"]:
            raise Refused(409, "the model is not in the lease")
        if inp["use"] not in L["uses"]:
            raise Refused(409, "the use is not in the lease")
        c = next((c for c in self.cuts if covers(c, m, inp["use"])), None)
        if c:
            raise Refused(409, f"under cut {c['id']}")
        return {"consult": True, "leftMs": left}

    def cut_why(self):
        if not self.cuts:
            return None
        own = next((c for c in self.cuts if c["role"] == "system"), None)
        if own:
            return own.get("why") or "self-cut"
        if any(c["kind"] == "brain-off" for c in self.cuts):
            return "brain-off"
        L = self.lease
        if L and all(any(covers(c, m, u) for c in self.cuts) for m in L["models"] for u in L["uses"]):
            return "revoked"
        return None                        # revokes that leave something are no reason

    def state(self):
        self.tick()                        # a lease that ran out has ended, whoever asks first
        return "leased" if self.usable() else "brainless"

    def uses(self):
        u = self.usable() if self.state() == "leased" else None
        return list(u[1]) if u else []

    def allows(self, use):
        return use in self.uses()

    def https(self):
        return self.url.startswith("https://")

    # ---- answers (API Standard 7.4 rule 5)

    def sent(self, request, use):
        """Records a request sent to the brain, so that only an answer to exactly it can be used."""
        self.requests.append((sha256_hex(jcs(request)), use))

    def check(self, answer, use):
        """None if the answer may be used. Otherwise why not: it is recorded, counted, and may cut the brain."""
        why = self._check(answer, use)
        if why:
            self.reject(why)
        return why

    def _check(self, answer, use):
        if not self.allows(use):
            return f"no lease allows the use {use} now"
        if not isinstance(answer, dict):
            return "the answer is not a JSON object"
        signed = answer.get("signed")
        if not isinstance(signed, dict):
            return "the answer is not signed (and this system has no local model a lease could name)"
        field = lambda k: signed.get(k) if isinstance(signed.get(k), str) else ""   # noqa: E731
        if field("lease") != self.lease["id"]:
            return "the answer is for another lease"
        pair = lambda u: u == use or {u, use} <= {"propose", "plan"}               # noqa: E731
        at = next((i for i, (d, u) in enumerate(self.requests) if d == field("requestDigest") and pair(u)), None)
        if at is None:
            return "the answer is for a request this system did not send"
        bare = {k: v for k, v in answer.items() if k != "signed"}
        try:
            if sha256_hex(jcs(bare)) != field("answerDigest"):
                return "the answer was changed after it was signed"
        except ValueError:
            return "the answer is not I-JSON"
        model = signed.get("model") if isinstance(signed.get("model"), dict) else {}
        try:
            self.consult({"model": model, "use": use})
        except Refused:
            return "the answer comes from a model the lease does not name, or one a cut takes"
        body = {"type": "answer", "system": self.system, "lease": self.lease["id"], "requestDigest": field("requestDigest"),
                "answerDigest": field("answerDigest"), "model": model, "at": field("at")}
        if signed.get("type") != "answer" or not any(signed_by(k, "answer", body, field("signature"))
                                                      for k in [(self.keys or {}).get("answer")] + self.rotated_keys("answer")):
            return "the signature is not the Command Center's"
        del self.requests[at]              # used once: a replay is for a request no longer waiting
        return None

    def reject(self, why):
        now = time.monotonic()
        self.rejected += 1
        self.rejected_since += 1
        self.rejections.append(now)
        while self.rejections and now - self.rejections[0] >= 3600:
            self.rejections.popleft()
        h = self.heart
        h.event("ai.answer-rejected", f"A brain answer was rejected: {why}", "warning", "ai")
        log(f"HEART rejected a brain answer and did not use it: {why}")
        if h.open_alert("ai.answer-rejected", "brain") is None:
            h.raise_alert("ai.answer-rejected", "brain", "warning", "A brain answer was rejected and not used",
                          f"An answer that claimed to come from the Command Center did not check out ({why}). It was not used.",
                          [h.rseq])
        if len(self.rejections) >= REJECTIONS_PER_HOUR and self.state() != "brainless":
            self.self_cut("self-cut")

    def refused(self):
        """The gate refused one of the brain's Proposals: counts towards the self-cut (API Standard 7.4 rule 12)."""
        now = time.monotonic()
        self.refused_since += 1
        self.refusals.append(now)
        while self.refusals and now - self.refusals[0] >= 3600:
            self.refusals.popleft()
        if len(self.refusals) >= REFUSALS_PER_HOUR and self.state() != "brainless":
            self.self_cut("self-cut")

    # ---- leases (API Standard 7.4 rule 3)

    def ceiling(self):
        """The lease length ceiling: card.brain.maxLeaseSec, never above 300 s on a physical system (else 3600 s)."""
        return min(self.max_lease_sec, 300 if self.physical else 3600)

    @counted
    def accept_lease(self, w):
        """Checks a Lease wrapper and takes it: {lease, durationMs, brainless}. Refused otherwise (the host logs it;
        a refused lease has no answer)."""
        L = validate_lease(w)
        self.lapse()
        facts = self.facts()
        if L["system"] != self.system:
            _deny("the lease is for another system")
        issued, expires = parse_time_ns(L["issuedAt"]), parse_time_ns(L["expiresAt"])
        if expires <= issued:
            _deny("the lease ends before it starts")
        if not all(model_allowed(facts, m) for m in L["models"]):
            _deny("the lease names a model outside this greenhouse's configuration (card.brain.models)")
        if not all(u in facts["uses"] for u in L["uses"]):
            _deny("the lease names a use outside this greenhouse's configuration (card.brain.uses)")
        if "scope" in L and not scope_matches(L["scope"], facts):
            _deny("the lease's scope does not cover this greenhouse")
        key = (self.keys or {}).get("lease")
        if not key:
            _deny("no lease key is pinned")
        if not signed_by(key, "lease", L, w["signature"]) and \
                not any(signed_by(k, "lease", L, w["signature"]) for k in self.rotated_keys("lease")):
            _deny("the lease is not signed with the pinned lease key", forgery=True)
        if "policy" in L:                  # rule 3.5: a person approved it, and it ends within 30 days
            ap, ex = parse_time_ns(L["policy"]["approvedAt"]), parse_time_ns(L["policy"]["expiresAt"])
            if ex < ap or ex - ap > POLICY_MAX_MS * 1_000_000:
                _deny("the lease's policy ends more than 30 days after a person approved it")
            if self.wall_ms() and self.wall_ms() * 1_000_000 > ex:
                _deny("the lease's policy has ended: a person must approve it again")
        elif self.policy_seen:
            _deny("a lease without policy, after one with it")
        now = self.mono_ms()
        for n, t in list(self.nonces.items()):
            if now - t > NONCE_MS:
                del self.nonces[n]
        if L["nonce"] in self.used_nonces:
            _deny("the lease's nonce was used before")
        if L["nonce"] not in self.nonces:
            _deny("the lease's nonce is not one this greenhouse sent in the last 600 seconds")
        if L["cutEpoch"] != self.epoch:
            _deny(f"the lease is for cut epoch {L['cutEpoch']}, not this greenhouse's {self.epoch}: an earlier cut epoch is fenced off")
        wall = self.wall_ms()
        if wall and issued > (wall + ISSUED_AHEAD_MS) * 1_000_000:
            _deny("the lease was issued more than 5 minutes ahead of this synchronised clock")
        length = min((expires - issued) // 1_000_000, self.ceiling() * 1000)   # counted from now, on the monotonic clock
        self.used_nonces = (self.used_nonces + [L["nonce"]])[-SEEN_MAX:]
        del self.nonces[L["nonce"]]                    # used up, by an accepted lease only
        if "policy" in L and not self.policy_seen:
            self.policy_seen = True                    # for good
            self.save()
        if self.why == "drill":
            self.why = "no-lease"                      # the next valid lease ends a drill
        self.lease = {"id": L["lease"], "models": [{"id": m["id"], "version": m["version"]} for m in L["models"]],
                      "uses": list(L["uses"]), "durationMs": length, "received": now, "nonce": L["nonce"],
                      "cutEpoch": self.epoch, "countersign": L.get("countersign")}
        self.requests.clear()
        self.refresh()
        return {"lease": L["lease"], "durationMs": length, "brainless": self.usable() is None}

    def refresh(self):
        """After a lease or a Lift: the brain is back when the held lease may be used for something."""
        left = self.usable()
        if left is None:
            self.why = self.cut_why() or self.why
            return
        if not self.leased:
            again = self.why != "no-lease"
            self.since = utc()
            self.heart.event("ai.brain.leased", "The brain is back, under a lease", "info", "ai")
            L = self.lease
            log(f"HEART has a brain{' again' if again else ''}: lease for {', '.join(left[1])} from the Command Center, "
                f"{L['durationMs'] / 1000:.0f} s, {', '.join(m['id'] + '@' + m['version'] for m in left[0])}, answering "
                f"nonce {L['nonce'][:6]}… at cut epoch {L['cutEpoch']}")
            for code in ("ai.lease-expired", "ai.brain-revoked"):
                a = self.heart.open_alert(code, "brain")
                if a:
                    a.update(status="resolved", resolvedAt=utc())
        self.leased, self.why = True, None

    def tick(self):
        """The lease ends on time, by this computer's own clock: no message is needed to notice, and so does a cut that
        lapses (rule 10.5). New forgery counts are saved at most once a minute, so a flood of forged messages never wears
        out the storage."""
        self.lapse()
        if self.leased and not self.live():
            self.go_brainless("lease-expired", False)
        if not self.forged_saved and self.mono_ms() >= self.forged_save_at:
            self.save()

    def go_brainless(self, why, cut):
        """The brainless transition (Core Standard 7.8 rule 4), in one step and before anything else."""
        had = self.leased
        self.leased = False
        self.requests.clear()
        self.why = why
        if not had:
            return
        self.since = utc()
        h = self.heart
        ended = "The brain lease ran out" if why in ("lease-expired", "offline-ended") else "The brain was cut"
        log(f"HEART is BRAINLESS ({why}): it consults no brain. Minimum Tending, the schedule, adopted Playbooks "
            f"and what people approved carry on")
        for tr in h.trials:                # Trials whose plan came from a brain (none here came from an adopted Playbook)
            if not tr.get("proposalId") or tr.get("ruleId"):
                continue
            if tr["state"] == "awaiting-approval":
                tr["_"]["action"].update(status="cancelled", updatedAt=utc(), decision={"decision": "cancel", "at": utc()})
                h.move(tr, "stopped", f"{ended} before anything was applied")
            elif tr["state"] == "running":
                h.undo(tr, ended, stopped=True)
        for a in h.actions:                # waiting AI work is cancelled
            if a["status"] in ("awaiting-approval", "approved") and a.get("initiator", {}).get("kind") == "ai":
                a.update(status="cancelled", updatedAt=utc(), decision={"decision": "cancel", "at": utc()})
        code, summary = (("ai.lease-expired", "The brain lease ran out: running without a brain")
                         if why in ("lease-expired", "offline-ended", "drill") else
                         ("ai.brain-revoked", "The brain was cut: running without a brain"))
        h.event("ai.brain.cut", f"Brainless ({why})", "warning", "ai")
        if h.open_alert(code, "brain") is None:
            h.raise_alert(code, "brain", "warning", summary,
                          "The HEART consults no brain until a new lease comes. It still notices, explains and tells you; "
                          "the controller keeps watering on its schedule; changes a person approved carry on."
                          + (" A cut stays until its Lift; the owner approves the Lift at the greenhouse." if cut else ""),
                          [h.rseq])

    def narrow(self, c):
        """After cut c: brainless at once when the held lease is left with nothing. A brain-off, or a cut that leaves
        the greenhouse brainless (its own cuts and memory-full too), ends the lease held (API Standard 7.4 rule 9.3):
        lifting the cut never brings the brain back by itself; a fresh lease is needed (rule 15)."""
        ends = self.lease is not None and (c["kind"] == "brain-off" or self.usable() is None)
        if self.leased and self.usable() is None:
            self.go_brainless(self.cut_why() or "cut", True)
        elif not self.leased:
            self.why = self.cut_why() or self.why
        if ends:
            self.lease = None
            self.requests.clear()

    # ---- cuts (API Standard 7.4 rules 8 to 11): they can only lower risk, and they stay

    def own_cut(self, inp):
        """The system's own cut (rule 9.4): {id, why}; kind brain-off, scope device:<system id>, signer "". Lifted by
        the Command Center's lift key (and the owner: always for state-rollback and memory-full)."""
        _obj(inp, "own", ("id", "why"), ("kind",))
        _str(inp["id"], "own.id", _UUID)
        _enum(inp["why"], "own.why", OWN_WHY)
        kind = _enum(inp.get("kind", "brain-off"), "own.kind", ("brain-off",))
        self.lapse()
        clash = self.id_clash(inp["id"], "")
        if clash or self.was_applied(inp["id"], ""):
            return clash or {"outcome": "duplicate", "cutEpoch": self.epoch}
        if inp["why"] != "memory-full" and not self.cut_room():
            self.memory_full()             # its own cuts too are never dropped: memory-full stands in for them
            return {"outcome": "memory-full", "cutEpoch": self.epoch}
        c = {"id": inp["id"], "signerKey": "", "role": "system", "scope": f"device:{self.system}", "kind": kind,
             "model": None, "use": None, "category": "controlled", "broad": False, "epoch": 0, "at": None,
             "why": inp["why"], "elapsedMs": 0, "_mono": self.mono_ms(), "provisional": False}
        self.cuts.append(c)
        self.epoch += 1
        self.remember("", c["id"], None)
        self.save()
        self.heart.event("ai.brain.signal", f"The system cut its own brain ({inp['why']})", "warning", "ai")
        log(f"HEART cut its own brain ({inp['why']}, cut {c['id']}): it comes back only with the Command Center's Lift"
            f"{' and the owner' if self.restore_needs_owner or inp['why'] in OWNER_ALWAYS else ''}")
        self.narrow(c)
        return {"outcome": "applied", "cutEpoch": self.epoch, "cut": self.projection(c)}

    def self_cut(self, why):
        return self.own_cut({"id": str(uuid.uuid4()), "why": why})

    @staticmethod
    def projection(c):
        return {"id": c["id"], "role": c["role"], "kind": c["kind"], "scope": c["scope"], "category": c["category"],
                "wide": False, "provisional": c.get("provisional", False), "epoch": c["epoch"]}

    def ring_counts(self):
        """The cuts from others applied in the last 24 hours, 30 days and 365 days (rule 11.1): sent in every renewal."""
        return {name: sum(1 for x in self.cap_ring if self.elapsed(x) < w) for w, _n, name in CAP_WINDOWS}

    def over_cap(self):
        """One more counted cut would pass 4 in 24 hours, 10 in 30 days or 40 in 365 days (a record exactly a window
        old is outside it)."""
        counts = self.ring_counts()
        return any(counts[name] >= n for _w, n, name in CAP_WINDOWS)

    @counted
    def signal(self, w):
        """Applies one Cut wrapper: {outcome, cutEpoch, cut?}, or Refused. No clock decides a cut."""
        s = validate_cut(w)
        self.lapse()
        facts = self.facts()
        if "certificate" in w:
            _deny("A cut that carries a certificate needs a root, and this greenhouse pins none")
        signers = ([((self.keys or {}).get("cut"), "command-center", ["all"])] if (self.keys or {}).get("cut") else []) \
            + [(k, "command-center", ["all"]) for k in self.rotated_keys("cut")] + [(k, "owner", None) for k in self.owner_keys] \
            + [(k, "authority", sc) for k, sc in self.authorities]
        if "key" in s:
            signers = [x for x in signers if b64_strict(x[0], 32) == b64_strict(s["key"], 32)]
            if not signers:
                _deny("The cut names a key this greenhouse has not pinned for cuts")
        who = next((x for x in signers if signed_by(x[0], "cut", s, w["signature"])), None)
        if who is None:
            if "key" in s:
                _deny("The cut does not verify under the pinned key it names", forgery=True)
            _deny("The cut is not signed (as a cut) by a key this greenhouse pinned for cuts")
        key, role, scopes = who
        key = base64.urlsafe_b64encode(b64_strict(key, 32)).rstrip(b"=").decode()
        if role == "authority" and any(is_broad(x) for x in scopes) and not all(is_broad(x) for x in scopes):
            _deny("A pinned cut authority may not mix broad scopes with device: or owner: scopes (rule 16)")
        if "by" in s and {"owner": "owner", "command-center": "command-center", "cut-authority": "authority"}.get(s["by"]) != role:
            _deny(f"The cut says by {s['by']}, but the {role} signed it")
        if role == "command-center" and s.get("trip") is True:
            role = "tripwire"
        if "system" in s and s["system"] != self.system:
            _deny("The cut is for another system")
        if not scope_matches(s["scope"], facts):
            _deny(f"This greenhouse is not inside the cut's scope {s['scope']}")
        own = f"device:{self.system}"
        if role != "owner":                # a signer cuts within its own scopes (the Command Center's are all)
            ok = any(scope_matches(x, facts) for x in scopes) if s["scope"] == own else \
                any(scope_within(s["scope"], x) and scope_matches(x, facts) for x in scopes)
            if not ok:
                _deny("The cut's scope is not within its signer's scopes")
        if "broadcast" in s and role != "authority":
            _deny("A broadcast comes only from a cut authority or a root")
        if s["kind"] == "autonomy-stop" and (role not in ("command-center", "tripwire", "owner") or s["scope"] != own
                                             or "broadcast" in s):
            _deny("An autonomy-stop comes from the Command Center or the owner, for this system only")
        drill = s.get("drill") is True
        if drill:
            if s["kind"] != "brain-off" or role != "command-center" or s["scope"] != own or "broadcast" in s:
                _deny("A drill is a brain-off for this system only, from the Command Center")
            if self.policy_seen:
                _deny("drill: true from a Command Center that sends lease policies: its drills come as marked cuts (rule 9.7)")
        target = self.find(s["confirms"]) if "confirms" in s else None
        if target is not None:
            # Only a cut authority other than its signer confirms, and only a wide authority cut: with no root this
            # greenhouse holds none, so every confirmation is refused, and no veto epoch moves (rule 10.4).
            if s["kind"] != "brain-off":
                _bad("A confirmation is a brain-off")
            if self.was_applied(s["id"], key):
                return {"outcome": "duplicate", "cutEpoch": self.epoch}
            raise Refused(409, "A signer cannot confirm its own cut" if target["signerKey"] == key else
                          "Only a cut authority confirms, and only a wide authority cut: this greenhouse holds none")
        clash = self.id_clash(s["id"], key)
        if clash or self.was_applied(s["id"], key):
            return clash or {"outcome": "duplicate", "cutEpoch": self.epoch}   # this signer's ID again; another's is new
        if "broadcast" in s:
            newest = self.newest_at.get(key)
            if newest is not None and parse_time_ns(s["at"]) < parse_time_ns(newest) - 7 * 86_400_000_000_000:
                _deny("A broadcast more than 7 days older than its signer's newest cut")
            if self.wall_ms() and self.wall_ms() * 1_000_000 > parse_time_ns(s["broadcast"]["notAfter"]):
                _deny("The broadcast's offer ended (notAfter)")
        if is_broad(s["scope"]) and role != "owner":
            # rule 9.8: a broad cut reaches this system only at the step its bucket falls in. Steps 2 and 3 are proved
            # by a logged rollout entry under a witnessed head, and this greenhouse pins no root: every broad cut is at
            # step 1 here. Not reached: nothing is recorded, so its later steps apply.
            b = bucket(b64_strict(key, 32), s["id"], self.system)
            if b >= STEP1_BUCKET:
                log(f"HEART: broad cut {s['id']} is staged: this greenhouse is in bucket {b}, step 1 reaches buckets below {STEP1_BUCKET}")
                return {"outcome": "staged", "cutEpoch": self.epoch}
        reason = s.get("reason", "")[:200]
        # An autonomy-stop or a drill only lowers, so it is done even when its ID finds no room in a full list; the ID
        # is then not recorded, and memory-full stands for the missing memory.
        full = self.id_full(self.applied.get(key, []), s["id"])
        if s["kind"] == "autonomy-stop":   # not a brain cut: what POST /tending/stop does; no cut set, no epoch
            self.memory_full() if full else self.remember(key, s["id"], s["at"])
            self.save()
            self.heart.stop("a signed autonomy-stop cut")
            return {"outcome": "autonomy-stop", "cutEpoch": self.epoch}
        if drill:                          # a fire drill ends only the lease held; the next valid lease ends it
            self.memory_full() if full else self.remember(key, s["id"], s["at"])
            self.lease = None
            self.save()
            log(f"HEART: a fire drill cut the brain (cut {s['id']}); the next valid lease ends it")
            self.go_brainless("drill", False)
            return {"outcome": "drill", "cutEpoch": self.epoch}
        # No root (rule 10.5): a cut by the Command Center (its tripwires included) or by a cut authority lapses a day
        # after it was heard, and one signer key gets one such cut in 30 days, whether it lapsed or was lifted. The
        # owner's cut stays until its Lift.
        day = role in ("command-center", "tripwire", "authority")
        if day and any(x["key"] == key for x in self.day_limits):
            raise Refused(409, "This signer already cut this brain in the last 30 days, and the greenhouse pins no root: "
                               "a further cut is refused (the Command Center withholds leases instead)")
        # rule 11.1: cuts from others (the Command Center's, its tripwires', a cut authority's) are capped per system
        counted = role in ("command-center", "tripwire", "authority") \
            and not any(x["key"] == key and x["id"] == s["id"] for x in self.cap_ring)
        if counted and self.over_cap():
            raise Refused(409, "This greenhouse already applied 4 cuts from others in 24 hours, 10 in 30 days or 40 in a "
                               "year: the per-system cap (API Standard 7.4 rule 11.1)", body={"cap": "device"})
        if not self.cut_room() or full:
            # Never a dropped cut: the cut table (or this signer's ID list) is full, so the system cuts its own brain
            # (memory-full) instead. The held-off cut's ID is NOT recorded as seen: the Command Center sends it again
            # with every renewal while the system does not list it, and it is obeyed once there is room. Recorded,
            # that resend would be a duplicate, and the cut would be lost for good.
            self.memory_full()
            log(f"HEART: no room for cut {s['id']} ({'ID list' if full else 'cut table'} full): it is held off "
                f"by its own memory-full cut")
            return {"outcome": "memory-full", "cutEpoch": self.epoch}
        broad = is_broad(s["scope"])
        category = s.get("cut", "controlled")
        if category == "hard" and (broad or role == "authority"):
            category = "controlled"
        c = {"id": s["id"], "signerKey": key, "role": role, "scope": s["scope"], "kind": s["kind"],
             "model": {"id": s["model"]["id"], "version": s["model"]["version"]} if "model" in s else None,
             "use": s.get("use"), "category": category, "broad": broad, "epoch": 0, "at": s["at"], "why": None,
             "elapsedMs": 0, "_mono": self.mono_ms(), "provisional": day}
        if "mark" in s:
            c["mark"] = s["mark"]
        self.cuts.append(c)
        self.epoch += 1
        self.remember(key, s["id"], s["at"])
        if counted:
            self.cap_ring.append({"key": key, "id": s["id"], "ageMs": 0, "_mono": c["_mono"]})
        if day and not any(x["key"] == key and x["id"] == s["id"] for x in self.day_limits):
            self.day_limits.append({"key": key, "id": s["id"], "ageMs": 0, "_mono": c["_mono"]})
        self.save()
        self.heart.event("ai.brain.signal", f"Cut {s['kind']} by the {role}. {reason}".strip(), "warning", "ai")
        log(f"HEART: a {s['kind']} cut by the {role} (checked: signed as a cut with the pinned key; no clock decides a cut). "
            f"{'It stays until its Lift, or lapses a day after it was heard (no root)' if day else 'It stays until its Lift'}. "
            f"Cut epoch {self.epoch}. Cuts from others in 24 hours: {self.ring_counts()['day']} of 4. {reason}")
        self.narrow(c)
        return {"outcome": "applied", "cutEpoch": self.epoch, "cut": self.projection(c)}

    # ---- lifts (API Standard 7.4 rule 13)

    def lift_key_ok(self, w, L):
        """Signed with the Command Center's pinned lift key; False when unsigned; a bad signature is a forgery."""
        key = (self.keys or {}).get("lift")
        if "signature" not in w or not key:
            return False
        if not signed_by(key, "lift", L, w["signature"]):
            _deny("The Lift is not signed (as a lift) with the Command Center's lift key", forgery=True)
        return True

    def owner_part(self, w, L, present, key=None):
        """The owner's part: approved at the greenhouse (present), or an ownerSignature by a pinned owner key."""
        if present:
            return True
        if "ownerSignature" in w:
            keys = [key] if key else self.owner_keys
            if any(signed_by(k, "lift", L, w["ownerSignature"]) for k in keys):
                return True
            _deny("The ownerSignature is not the owner's", forgery=bool(keys))
        return False

    def held_for(self, c):
        """The Lift held for this cut (same ID, same signer), or None."""
        return next((h for h in self.held if h["cut"] == c["id"] and h["key"] == c["signerKey"]), None)

    def cooling(self, h):
        """A held Lift's answer (rule 13.1): the whole seconds left of its hour, rounded up."""
        return {"coolingSec": (max(COOLING_MS - self.elapsed(h), 0) + 999) // 1000}

    def pinned_cut_key(self, key):
        return any(b64_strict(k, 32) == b64_strict(key, 32) for k in self.owner_keys + [k for k, _ in self.authorities])

    def check_lift(self, w, owner_present=False):
        """What this Lift does now: ("ok", cut) applied at once; ("hold", cut) complete, so held for its hour;
        ("owner", cut) it also needs the owner at the greenhouse; ("drill", cut) a drill's salt; ("copy", held) a copy
        of a held Lift. Refused otherwise."""
        L = validate_lift(w)
        self.lapse()
        copy = next((h for h in self.held if h["lift"] == L["id"]), None)
        if copy is not None:
            return "copy", copy
        if L["id"] in self.used_lifts:
            raise Refused(409, "This Lift ID was used before")
        c = self.find(L["cut"])
        if c is None:
            raise Refused(404, "That cut is not in force here")
        if "system" in L and L["system"] != self.system:
            _deny("The Lift is for another system")
        if L["scope"] != c["scope"] or L["epoch"] != c["epoch"]:
            _deny("The Lift must name the cut's exact scope and its veto epoch")
        if "restore" in w:                 # a restore is judged on the root path only (API 7.4 rules 13, 14)
            _deny("This greenhouse pins no root, so a Lift that carries a restore lifts nothing here")
        role = c["role"]
        if "drill" in L:
            # rule 9.7: the Command Center's Lift with the drill's salt, for its own marked cut: at once, no owner
            if L["by"] != "command-center" or role != "command-center" or not c.get("mark"):
                _deny("A drill's salt ends only a marked cut of the Command Center")
            if not self.lift_key_ok(w, L):
                _deny("A drill's Lift is signed with the Command Center's lift key")
            if hashlib.sha256(b"HEART-v1/drill\x00" + b64_strict(L["drill"], 32)).digest() != b64_strict(c["mark"], 32):
                _deny("The drill's salt does not hash to the cut's mark")
            return "drill", c
        if role == "authority":
            # No root: the authority's own retraction, or the Command Center's lift key; either way with the owner's
            # part (rules 13 and 13.1)
            if L["by"] == "cut-authority":
                if "signature" not in w:
                    _deny("Not the authority's own retraction")
                if not self.pinned_cut_key(c["signerKey"]):
                    _deny("A retraction by a key no longer pinned needs its certificate, and this greenhouse pins no root")
                if not signed_by(c["signerKey"], "lift", L, w["signature"]):
                    _deny("The retraction is not signed by the authority key that cut", forgery=True)
            elif L["by"] == "command-center":
                if not self.lift_key_ok(w, L):
                    _deny("The Lift is not signed (as a lift) with the Command Center's lift key")
            else:
                _deny("A cut authority's cut is lifted by its own retraction or by the Command Center, with the owner")
            return ("hold" if self.owner_part(w, L, owner_present) else "owner"), c
        if role == "owner":                # the owner's cut: the owner key that made it, or the owner present
            if L["by"] != "owner":
                _deny("The owner's cut is lifted by the owner")
            if "signature" in w:
                if not signed_by(c["signerKey"], "lift", L, w["signature"]):
                    _deny("The Lift is not signed by the owner key that made the cut", forgery=True)
                signed = True
            else:
                signed = "ownerSignature" in w and self.owner_part(w, L, False, c["signerKey"])
            # the owner's key lifts it at once; with a physical capability only with the owner present too (rule 13);
            # the owner's own cut has no cooling-off
            return ("ok" if owner_present or (signed and not self.physical) else "owner"), c
        if role not in ("system", "command-center", "tripwire"):
            _deny("This greenhouse lifts only the cuts of its Command Center, its cut authorities, its owner and its own")
        broad = role == "command-center" and c["broad"]
        need = "key-holders" if broad else "command-center"
        if L["by"] != need:
            _deny(f"This cut is lifted with by {need}")
        if not self.lift_key_ok(w, L):
            _deny("The Lift is not signed (as a lift) with the Command Center's lift key")
        if role == "tripwire" and ("review" not in L or self.elapsed(c) < TRIPWIRE_WAIT_MS):
            _deny("A tripwire's cut is lifted after a written review and an hour")
        if broad and (len({h for h in L.get("holders", []) if h}) < 3 or "review" not in L or self.elapsed(c) < HOLDERS_WAIT_MS):
            _deny("A broad Command Center cut is lifted by 3 key holders, after a review and 24 hours")
        need_owner = (role in ("command-center", "tripwire") and not broad) or (broad and self.restore_needs_owner) \
            or (role == "system" and (self.restore_needs_owner or c.get("why") in OWNER_ALWAYS))
        if need_owner and not self.owner_part(w, L, owner_present):
            return "owner", c
        # rule 13.1: a complete Lift waits an hour, except on a broad Command Center cut (its own 24 hours) and on
        # this system's own cuts that a timer or a move made
        return ("ok" if broad or c.get("why") in TIMER_OR_MOVE else "hold"), c

    def remove_cut(self, c):
        """A cut leaves the cut set; a Lift held or waiting for it goes with it."""
        self.cuts = [x for x in self.cuts if x is not c]
        self.held = [h for h in self.held if not (h["cut"] == c["id"] and h["key"] == c["signerKey"])]
        self.pending = {k: v for k, v in self.pending.items() if v["lift"]["cut"] != c["id"]}

    def use_lift_id(self, L, c):
        """Keeps the Lift's ID, used once. With no room left the cut stays and memory-full is recorded (409); the
        memory-full cut itself needs no place: its ID is this system's own and never comes back."""
        if self.id_full(self.used_lifts, L["id"]):
            if not self.is_memory_full(c):
                self.memory_full()
                self.save()
                raise Refused(409, "No room to remember this Lift's ID: the cut stays, and memory-full is recorded", keep=True)
        else:
            self.keep_id(self.used_lifts, L["id"])

    @counted
    def lift(self, w, approved=False):
        """Applies one Lift wrapper: {lifted, cutEpoch, cuts} when it lifts now; {coolingSec} when it is complete and
        held for its hour (rule 13.1); "pending" when it waits for the owner; else Refused. approved: the owner
        approved it at the greenhouse (proof of presence)."""
        verdict, c = self.check_lift(w, approved)
        L = w["lift"]
        if verdict == "copy":              # a copy of a held Lift changes nothing
            return self.cooling(c)
        if verdict == "owner":
            if L["id"] not in self.pending:
                self.pending[L["id"]] = {k: v for k, v in w.items() if k not in ("actionId", "presence")}
                log(f"HEART: the Lift for cut {c['id']} waits for the owner. To approve at the greenhouse: touch button.press")
            return "pending"
        if verdict == "hold":
            h = self.held_for(c)
            if h is not None:              # one held Lift per cut: another answers the time left
                return self.cooling(h)
            if len(self.held) >= HELD_MAX:
                raise Refused(409, f"{HELD_MAX} Lifts are already held in their cooling-off")
            if self.is_memory_full(c) and self.id_full(self.used_lifts, L["id"]):
                pass                       # the memory-full cut's own Lift is held without a place in a full list
            else:
                self.use_lift_id(L, c)
            h = {"lift": L["id"], "cut": c["id"], "key": c["signerKey"], "epoch": c["epoch"], "ageMs": 0, "_mono": self.mono_ms()}
            self.held.append(h)
            self.pending = {k: v for k, v in self.pending.items() if v["lift"]["cut"] != c["id"]}
            self.save()
            self.heart.event("ai.brain.signal", f"Lift of cut {c['id']} held for an hour ({L['by']})", "info", "ai")
            log(f"HEART: the Lift of cut {c['id']} is complete ({L['by']}{', approved by the owner at the greenhouse' if approved else ''}) "
                f"and held for an hour on the monotonic clock (API Standard 7.4 rule 13.1): the brain stays cut until then")
            return self.cooling(h)
        self.use_lift_id(L, c)
        self.remove_cut(c)
        refunded = None
        if verdict == "drill":
            # the first drill in 24 hours is refunded: it leaves the ring (rule 11.1) and the 30-day count (rule 10.5)
            refunded = self.refund is None
            if refunded:
                self.cap_ring = [x for x in self.cap_ring if not (x["key"] == c["signerKey"] and x["id"] == c["id"])]
                self.day_limits = [x for x in self.day_limits if not (x["key"] == c["signerKey"] and x["id"] == c["id"])]
                self.refund = {"ageMs": 0, "_mono": self.mono_ms()}
        self.save()
        self.heart.event("ai.brain.lifted", f"Cut {c['id']} lifted ({L['by']})", "info", "ai")
        log(f"HEART: cut {c['id']} lifted ({L['by']}{', approved by the owner at the greenhouse' if approved else ''}"
            f"{', the Command Center showed the salt of its mark' if verdict == 'drill' else ''}). "
            f"{'The brain comes back under a valid lease.' if not self.cuts else f'{len(self.cuts)} cut(s) still in force.'}")
        if not self.cuts and not self.live():
            self.why = "no-lease"
        self.refresh()
        out = {"lifted": c["id"], "cutEpoch": self.epoch, "cuts": len(self.cuts)}
        if refunded is not None:
            out["refunded"] = refunded
        return out

    def approve_pending(self):
        """The owner pressed the button with no Action waiting: every Lift waiting for the owner is approved."""
        done = 0
        for w in list(self.pending.values()):
            try:
                if isinstance(self.lift(w, approved=True), dict):
                    done += 1
            except Refused as r:
                log(f"HEART: a waiting Lift no longer applies ({r.why})")
        self.pending = {}
        return done

    # ---- talking to the Command Center (HEART Command Center 1.0, Section 3)

    def renewal(self):
        nonce = base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode()
        self.nonces[nonce] = self.mono_ms()
        self.lapse()
        cuts = []
        for c in self.cuts:                # each with its signer's key, its veto epoch and the seconds left on a held Lift
            h = self.held_for(c)
            cuts.append({"id": c["id"], "by": BY.get(c["role"], "command-center"), **({"key": c["signerKey"]} if c["signerKey"] else {}),
                         "scope": c["scope"], "kind": c["kind"], **({"why": c["why"]} if c.get("why") else {}), "epoch": c["epoch"],
                         **({"cooling": self.cooling(h)["coolingSec"]} if h else {})})
        return {"type": "renewal", "system": self.system, "class": "KS-0", "nonce": nonce, "cutEpoch": self.epoch, "cuts": cuts,
                "refused": self.refused_since, "rejected": self.rejected_since, "maxLeaseSec": self.max_lease_sec,
                "lastLease": self.lease["id"] if self.lease else None,
                "forged": dict(self.forged),       # the forgery totals per source, as a Warden status has them (rule 20)
                "protocol": PROTOCOL,              # it judges by the Core 0.11 rules (protocol 2)
                "caps": self.ring_counts()}        # cuts from others applied in 24 h, 30 days, 365 days (rule 11.1)

    def renew_in(self):
        """Renew when a third of the lease is left; every 5 seconds while there is none."""
        if self.live():
            L = self.lease
            return max((L["received"] + L["durationMs"] * 2 / 3 - self.mono_ms()) / 1000, 0.5)
        return 5.0

    def may_consult(self, t):
        """A Proposal is asked for only under a lease that allows it, and not just before a renewal: an answer that
        arrives after the lease changed would be under another lease, and rejected."""
        if not (self.allows("propose") or self.allows("plan")) or self.asking or t < self.next_consult:
            return False
        return self.renew_in() > CC_TIMEOUT_SEC + 1

    def consult_cc(self, c, ident):
        """Sends a Consultation to the Command Center, which asks the brain and signs its Proposal. In a thread: the
        HEART never waits on the network."""
        self.sent(c, "propose")
        self.asking = True
        lease_id = self.lease["id"]
        threading.Thread(target=self._consult, args=(c, lease_id, ident), daemon=True).start()

    def _consult(self, c, lease_id, ident):
        try:
            status, reply = post(self.url, f"/cc/v1/devices/{ident['id']}/reason", {"lease": lease_id, "request": c},
                                 ident["key"], timeout=CC_TIMEOUT_SEC)
        except (OSError, ValueError) as e:
            status, reply = 0, {"detail": e.__class__.__name__}
        h = self.heart
        with h.lock:
            self.asking = False
            if status != 200:
                self.next_consult = h.t + 60
                log(f"HEART: the Command Center gave no Proposal ({status} {str(reply.get('detail', ''))[:120]}). "
                    f"Rules only for now.")
                return
            use = "plan" if isinstance(reply, dict) and isinstance(reply.get("steps"), list) and len(reply["steps"]) > 1 else "propose"
            if self.check(reply, use):
                self.next_consult = h.t + 60
                return
            code, problem, detail, _ = h.accept(reply, "brain via the Command Center")
            if code != 202:
                self.refused()
                self.next_consult = h.t + 60
                log(f"HEART refused the brain's Proposal: {code} {problem}: {detail}")

    # ---- what each caller may see (brain.schema.json)

    def view(self, owner):
        state = self.state()
        v = {"state": state}
        if state == "brainless":
            v["why"] = self.cut_why() or self.why or "no-lease"
        if not owner:
            return v
        v.update(since=self.since, restoreNeedsOwner=self.restore_needs_owner, rejectedAnswers=self.rejected,
                 offline={"enabled": False, "maxSec": 0}, cutEpoch=self.epoch)
        v["cuts"] = [{"id": c["id"], "kind": c["kind"], "scope": c["scope"], "by": BY.get(c["role"], "command-center"),
                      **({"why": c["why"]} if c.get("why") else {}), "provisional": c.get("provisional", False)}
                     for c in self.cuts][:CUT_SLOTS]
        if self.pending:
            v["pendingLifts"] = [{"id": k, "cut": w["lift"]["cut"]} for k, w in self.pending.items()][:16]
        left = self.usable() if state == "leased" else None
        if left:
            L = self.lease
            v["lease"] = {"id": L["id"], "models": left[0], "uses": left[1],
                          "expiresAt": utc(time.time() + max(0, L["received"] + L["durationMs"] - self.mono_ms()) / 1000)}
        if self.keys and self.https():
            v["commandCenter"] = {"url": self.url, "keys": dict(self.keys)}
        return v


def brain_loop(heart, brain, path, stop):
    """Renews the brain lease (HEART Command Center 1.0, Section 3). The Command Center is the monitor site this device said hello
    to: its five keys were pinned then. Outbound only. While the greenhouse Wi-Fi is down, or the Command Center does
    not answer within 10 seconds, nothing is renewed, and the lease simply runs out."""
    said = None
    while not stop.is_set():
        try:
            with open(path) as f:
                ident = json.load(f)
        except (OSError, ValueError):
            ident = {}
        if not ident.get("siteKey"):
            stop.wait(1)
            continue
        if not ident.get("keys"):          # an older hello gave only the site key: ask for the five keys once, and pin them
            try:
                req = urllib.request.Request(brain.url + "/cc/v1/keys", headers={"User-Agent": "heart-greenhouse-simulator/1.0"})
                with urllib.request.urlopen(req, timeout=CC_TIMEOUT_SEC) as r:
                    keys = json.loads(r.read())
                update_state(path, lambda d: d.setdefault("keys", keys))
            except (OSError, ValueError):
                pass
            stop.wait(1)
            continue
        with heart.lock:
            brain.pin(ident["keys"])       # pinned at the first hello, never changed
            heart.ident = {"id": ident["id"], "key": ident["key"]}
            body = brain.renewal()
        status, reply = 0, {}
        if not heart.ctl.link_down:
            try:
                status, reply = post(brain.url, f"/cc/v1/devices/{ident['id']}/lease", body, ident["key"], timeout=CC_TIMEOUT_SEC)
            except (OSError, ValueError) as e:
                reply = {"detail": e.__class__.__name__}
        notes = []
        with heart.lock:
            brain.link = status != 0
            if status == 200 and isinstance(reply, dict):
                brain.refused_since = brain.rejected_since = 0      # the Command Center has counted them
                for w in reply.get("cuts") or []:                  # cuts first, then lifts, then the lease
                    try:
                        brain.signal(w)
                    except Refused as r:
                        notes.append(f"HEART refused a cut in the renewal: {r.why}")
                for w in reply.get("lifts") or []:
                    try:
                        brain.lift(w)
                    except Refused as r:
                        notes.append(f"HEART refused a Lift in the renewal: {r.why}")
                if isinstance(reply.get("lease"), dict):
                    try:
                        brain.accept_lease(reply["lease"])
                    except Refused as r:
                        notes.append(f"HEART refused a brain lease: {r.why}")
            elif status == 0:
                notes.append(f"HEART: the Command Center cannot be reached ({reply.get('detail', 'link down')}). The lease runs out by itself.")
            else:
                notes.append(f"HEART: the Command Center gives no lease ({status} {str(reply.get('detail', ''))[:120]})")
            wait = brain.renew_in()
        note = "\n".join(notes) or None
        if note and note != said:
            log(note)
        said = note
        stop.wait(wait)


def mock_gateway(port, stop):
    """A small upstream Reasoning Gateway (API Standard 7.2) with the MOCK brain behind it, for the demonstration and
    the tests. The Command Center calls POST /heart/v1/reason here; for a Consultation it asks for task "propose" and
    takes the Proposal from the reply's `json`. It holds no keys and signs nothing: the Command Center signs."""
    brain = MockBrain()

    class G(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path.split("?")[0] != "/heart/v1/reason" or req.get("task") != "propose":
                    raise ValueError("this mock answers only task propose")
                p = brain.propose(req)
                p["brain"] = {"tier": "cloud", "model": GATEWAY_MODEL["id"]}
                status, out = 200, {"id": str(uuid.uuid4()), "status": "completed", "json": p,
                                    "model": {"reasoning": "cloud", "provider": "mock", "model": GATEWAY_MODEL["id"]},
                                    "usage": {"inputTokens": 0, "outputTokens": 0}}
            except (ValueError, KeyError, IndexError, TypeError) as e:
                status, out = 400, {"status": 400, "code": "invalid-request", "detail": str(e)}
            raw = json.dumps(out).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", port), G)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log(f"MOCK upstream Reasoning Gateway on http://127.0.0.1:{port}/heart/v1/reason (model {GATEWAY_MODEL['id']}@{GATEWAY_MODEL['version']})")
    return srv


# ------------------------------------------------------------------------------------------------ HEART Monitor

def identity(path, url, new=False):
    """Made once from a cryptographic random source, never from anything public."""
    if not new and os.path.exists(path):
        try:
            with open(path) as f:
                ident = json.load(f)
            if isinstance(ident, dict) and ident.get("id"):
                return ident
        except (OSError, ValueError):
            pass
        log("HEART Monitor: the state file cannot be read: this greenhouse starts with a new identity")
    ident = {"id": secrets.token_hex(8), "claimCode": "".join(secrets.choice(CROCKFORD) for _ in range(20)),
             "key": secrets.token_urlsafe(32)}
    save_identity(path, ident)
    return ident


def save_identity(path, ident):
    """The identity and pinned keys; the saved brain cut set in the same private file is kept."""
    def put(d):
        brain = d.get("brain")
        d.clear()
        d.update(ident)
        if brain is not None:
            d["brain"] = brain
    update_state(path, put)


def show_claim(ident, url):
    code = "-".join(ident["claimCode"][i:i + 5] for i in range(0, 20, 5))
    print(f"""
  HEART Monitor: register this simulated greenhouse
    1. Sign in at {url}/login with your email (a 6-digit code is sent to you).
    2. Open {url}/register?id={ident['id']}
    3. Enter the claim code  {code}
    4. Watch it at {url}/device/{ident['id']}  (private to you until you share it)
""", file=sys.stderr, flush=True)


def post(url, path, body, key=None, timeout=15):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "heart-greenhouse-simulator/1.0",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    try:   # strict I-JSON (duplicate keys refused); a signed object inside is checked for whole numbers again
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, parse_json(r.read() or b"{}", allow_float=True)
    except urllib.error.HTTPError as e:
        try:
            return e.code, parse_json(e.read() or b"{}", allow_float=True)
        except ValueError:
            return e.code, {}


def approval_requests(heart, args):
    """With --monitor-approvals, waiting Actions are offered to the owner on the site: a title and a change in plain
    words, never the Proposal or a reading. Physical ones only with --remote-site-physical as well."""
    if not args.monitor_approvals:
        return []
    with heart.lock:
        return [{"actionId": a["id"], "digest": a["digest"], "title": a["_title"][:120], "change": a["_change"][:200],
                 "physical": a["physical"], "expiresAt": a["expiresAt"]}
                for a in heart.waiting() if heart.remote_physical or not a["physical"]][:4]


def monitor_decisions(heart, reply, site_key, args):
    """A decision counts only for an Action this device is waiting on, with the digest the owner saw, signed by the
    site key pinned at hello, at most 300 seconds old, and for a physical Action only with remoteSitePhysical."""
    if not args.monitor_approvals:
        return
    for d in reply.get("decisions") or []:
        if not decision_ok(d, site_key):
            continue
        with heart.lock:
            a = next((x for x in heart.waiting() if x["id"] == d.get("actionId")), None)
            if not a or d.get("digest") != a["digest"] or (a["physical"] and not heart.remote_physical):
                continue
            if d.get("decision") == "approve":
                heart.approve(a, "remote-site")
            else:
                heart.deny(a)


def monitor(heart, ctl, url, path, stop, args):
    """Outbound only. Reports at most every 10 seconds, at once when something changes, and never while the
    simulated greenhouse Wi-Fi is down: then the site shows a Flatline after three missed intervals."""
    host = url.split("://", 1)[-1].split("/")[0].split(":")[0]
    if not url.startswith("https://") and host not in ("127.0.0.1", "localhost"):
        log("HEART Monitor: refusing a site without https")
        return
    ident, phase, next_at, last, sent, backoff, claimed = identity(path, url), "hello", 0.0, 0.0, None, 0, None
    show_claim(ident, url)
    while not stop.is_set():
        with heart.lock:
            seen = (heart.status, tuple((a["code"], a["status"]) for a in heart.alerts[-16:]),
                    tuple(a["id"] for a in heart.waiting()) if args.monitor_approvals else ())
        due = time.time() >= next_at or (phase == "report" and seen != sent and time.time() - last >= 10)
        if not due or (phase == "report" and ctl.link_down):
            stop.wait(1)
            continue
        try:
            if phase == "hello":
                status, reply = post(url, f"/v1/devices/{ident['id']}/hello", {
                    "claimHash": hashlib.sha256(f"heart-claim:{ident['claimCode']}".encode()).hexdigest(),
                    "keyHash": hashlib.sha256(ident["key"].encode()).hexdigest(), "template": TEMPLATE,
                    "class": "KS-0"})                    # its kill switch class: no Warden
                if status in (200, 201):
                    phase, next_at = "report", 0
                    keys = reply.get("keys") or (reply.get("commandCenter") or {}).get("keys")
                    if reply.get("siteKey") and not ident.get("siteKey"):     # pinned once, at the first hello
                        ident["siteKey"] = reply["siteKey"]                  # the decision key
                        if isinstance(keys, dict):
                            ident["keys"] = keys                             # the Command Center's five keys
                        save_identity(path, ident)
                    log(f"HEART Monitor: {url} knows this device")
                elif status == 409:
                    ident = identity(path, url, new=True)
                    show_claim(ident, url)
                else:
                    log(f"HEART Monitor: hello answered {status}; trying again in 10 minutes")
                    next_at = time.time() + 600
                continue
            last, sent = time.time(), seen
            body = {"pulse": heart.pulse(), "alerts": heart.public_alerts()}
            asks = approval_requests(heart, args)
            if asks:
                body["approvals"] = asks
            status, reply = post(url, f"/v1/devices/{ident['id']}/report", body, ident["key"])
            backoff = 0
            if status in (200, 202) and reply.get("claimed") != claimed:
                claimed = reply.get("claimed")
                log("HEART Monitor: registered, reports are now stored" if claimed else
                    "HEART Monitor: not registered yet, nothing is stored (see the claim code above)")
            if status == 200:
                rot = heart.brain_mod.site_rotation if heart.brain_mod else None
                if rot and ident.get("siteKey") == rot[0]:
                    ident["siteKey"] = rot[1]              # the decision key was rotated (API Standard 7.4 rule 17)
                monitor_decisions(heart, reply, ident.get("siteKey"), args)
            if status in (200, 202, 429):
                next_at = time.time() + int(reply.get("nextSec") or PULSE_SEC)
            elif status == 404:
                phase = "hello"
            elif status == 401:
                log("HEART Monitor: the site refused this device's key. Reporting has stopped.")
                return
            else:
                log(f"HEART Monitor: report answered {status} {reply.get('detail', '')}; not retrying it unchanged")
                next_at = time.time() + 600
        except (OSError, ValueError) as e:
            backoff = min(backoff * 2 or 30, 600)
            log(f"HEART Monitor: offline ({e.__class__.__name__}); trying again in {backoff} s. Noticing goes on.")
            next_at = time.time() + backoff


# ------------------------------------------------------------------------------------------------ the HEART API

def handler(heart):
    class H(BaseHTTPRequestHandler):
        def send(self, status, body, ctype="application/cloudevents+json", headers=None):
            raw = json.dumps(body, indent=1).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Heart-Version", "1.0")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def problem(self, status, code, detail, headers=None, extra=None):
            self.send(status, {"type": f"https://heartcortex.ai/problems/{code}", "title": code.replace("-", " "),
                               "status": status, "detail": detail, "code": code, **(extra or {})}, "application/problem+json", headers)

        def key(self, which):
            return secrets.compare_digest(self.headers.get("Authorization", ""), f"Bearer {which}")

        def owner(self):
            return self.key(heart.owner_key)

        def items(self, kind, rows, privacy="internal"):
            return self.send(200, {"items": [heart.envelope(kind, heart.clean(r), privacy) for r in reversed(rows)]},
                             "application/json")

        def do_GET(self):
            path, owner = self.path.split("?")[0].rstrip("/"), self.owner()
            if path == "/.well-known/heart-card.json":
                return self.send(200, heart.card(self.server.server_address[1], owner))
            if path == "/heart/v1/pulse":
                return self.send(200, heart.pulse(owner))
            if path == "/heart/v1/arrhythmias":
                if owner:
                    with heart.lock:
                        return self.items("heart.arrhythmia", heart.alerts)
                return self.send(200, {"items": heart.public_alerts(100)}, "application/json")
            if path == "/heart/v1/properties":
                with heart.lock:
                    return self.send(200, {"items": heart.properties(owner)}, "application/json")
            if path == "/heart/v1/brain":
                if not heart.brain_mod:
                    return self.problem(404, "not-found", "This greenhouse has no brain module (start it with --command-center)")
                with heart.lock:      # state and why are public, so anyone nearby can see that a brain was cut
                    return self.send(200, heart.envelope("heart.brain", heart.brain_mod.view(owner), "internal" if owner else "public"))
            if not path.startswith("/heart/v1/"):
                return self.problem(404, "not-found", "Try /heart/v1/pulse, /arrhythmias, /properties")
            if not owner:
                return self.problem(403, "insufficient-clearance", "Tending, Trials and the Rhythm are not public: send the owner key")
            with heart.lock:
                if path == "/heart/v1/rhythm":
                    return self.send(200, {"items": [dict(heart.envelope("heart.rhythm", d, pv), time=at)
                                                     for pv, at, d in reversed(heart.rhythm)]
                                           + [heart.envelope("heart.rhythm", {"sequence": 0, "name": v["name"], "category": "domain",
                                                                              "attributes": {"at": v["time"]}}, "private")
                                              for v in reversed(heart.world.visits)]}, "application/json")
                if path == "/heart/v1/tending/autonomy":
                    return self.send(200, heart.control())
                if path == "/heart/v1/tending/consultations":
                    return self.send(200, {"items": list(reversed(heart.consultations))}, "application/json")
                if path == "/heart/v1/tending/proposals":
                    return self.items("heart.proposal", heart.proposals)
                if path == "/heart/v1/tending/trials":
                    return self.items("heart.trial", heart.trials, "private")
                if path.startswith("/heart/v1/tending/trials/"):
                    tr = next((t for t in heart.trials if t["id"] == path.rsplit("/", 1)[1]), None)
                    return self.send(200, heart.envelope("heart.trial", heart.clean(tr), "private")) if tr else \
                        self.problem(404, "not-found", "No such Trial")
                if path == "/heart/v1/tending/rules":
                    return self.items("heart.rule", heart.rules)
                if path == "/heart/v1/actions":
                    return self.items("heart.action", heart.actions, "private")
                if path.startswith("/heart/v1/actions/"):
                    a = next((x for x in heart.actions if x["id"] == path.rsplit("/", 1)[1]), None)
                    return self.send(200, heart.envelope("heart.action", heart.clean(a), "private")) if a else \
                        self.problem(404, "not-found", "No such Action")
            return self.problem(404, "not-found", "Try /heart/v1/pulse, /arrhythmias, /properties, /rhythm, /actions or /tending/...")

        def body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}") if n <= 65536 else None
            except ValueError:
                return None

        def signed_body(self):
            """A signed message: strict I-JSON, whole numbers only (API Standard 7.4 rule 17). None if it is not."""
            try:
                n = int(self.headers.get("Content-Length") or 0)
                return parse_json(self.rfile.read(n) or b"{}") if 0 <= n <= 65536 else None
            except ValueError:
                return None

        def do_POST(self):
            path = self.path.split("?")[0].rstrip("/")
            if path == "/heart/v1/tending/proposals":
                if self.owner():
                    return self.problem(403, "insufficient-clearance",
                                        "Proposals come with a brain's token (scope heart.propose), never with the owner's key")
                if not self.key(heart.brain_key):
                    return self.problem(401, "unauthenticated", "Send the brain key (scope heart.propose)")
                b = self.body()
                p = b.get("proposal") if isinstance(b, dict) else None
                with heart.lock:
                    bm = heart.brain_mod
                    if bm:
                        # With the brain module a Proposal must be the Command Center's signed answer to a
                        # Consultation this HEART sent, under the current lease (API Standard 7.4 rule 5).
                        use = "plan" if isinstance(p, dict) and isinstance(p.get("steps"), list) and len(p["steps"]) > 1 else "propose"
                        if not bm.allows(use):
                            return self.problem(409, "conflict", f"No brain lease allows {use} now: this system is brainless for it")
                        why = bm.check(p, use)
                        if why:
                            return self.problem(403, "signature-invalid", why)
                    status, code, detail, action = heart.accept(p, "remote brain")
                    if status != 202 and bm:
                        bm.refused()
                if status != 202:
                    return self.problem(status, code, detail)
                return self.send(202, heart.envelope("heart.action", heart.clean(action), "private"))
            if path.startswith("/heart/v1/brain/") and not heart.brain_mod:
                return self.problem(404, "not-found", "This greenhouse has no brain module (start it with --command-center)")
            if path in ("/heart/v1/brain/signal", "/heart/v1/brain/lift"):
                wait = heart.rate.wait(self.client_address[0], path)
                if wait:
                    return self.problem(429, "rate-limited", f"At most {heart.rate.per_min} a minute from one client: "
                                        f"try again in {wait} s", {"Retry-After": str(wait)})
            if path == "/heart/v1/brain/signal":
                # No token and no approval: a signal can only lower risk, and must be signed with the pinned key.
                b = self.signed_body()
                if b is None:
                    return self.problem(400, "invalid-request", "A Cut is strict JSON: no duplicate keys, whole numbers below 2^53")
                with heart.lock:
                    try:
                        out = heart.brain_mod.signal(b)
                    except Refused as r:
                        return self.problem(*r.problem(), extra=r.body)
                    if out["outcome"] == "duplicate":      # seen before: applied once, never again
                        return self.send(200, {"duplicate": True}, "application/json")
                    if out["outcome"] == "memory-full":    # held off, its ID not kept: send it again once lifted
                        return self.send(200, {"memoryFull": True}, "application/json")
                    if out["outcome"] == "staged":         # a broad cut whose step does not reach this system yet
                        return self.send(200, {"staged": True}, "application/json")
                    return self.send(200, heart.envelope("heart.brain", heart.brain_mod.view(self.owner()),
                                                         "internal" if self.owner() else "public"))
            if path == "/heart/v1/brain/lift":
                # A Lift wrapper (API Standard 7.4 rule 13). One that needs the owner waits for the button (202).
                b = self.signed_body()
                if b is None:
                    return self.problem(400, "invalid-request", "A Lift is strict JSON: no duplicate keys, whole numbers below 2^53")
                with heart.lock:
                    try:
                        out = heart.brain_mod.lift(b)
                    except Refused as r:
                        return self.problem(*r.problem())
                    w = {k: v for k, v in b.items() if k not in ("actionId", "presence")}
                    if isinstance(out, dict) and "coolingSec" in out:   # complete, and held for its hour (rule 13.1)
                        return self.send(202, {"coolingSec": out["coolingSec"]}, "application/json")
                    if out != "pending":
                        return self.send(200, heart.envelope("heart.brain", heart.brain_mod.view(self.owner()),
                                                             "internal" if self.owner() else "public"))
                    if b.get("presence"):
                        return self.problem(403, "presence-invalid",
                                            "This demo verifies no passkeys, and a button press is accepted only on the device itself")
                    if not self.owner():   # held as pending: the owner approves it at the greenhouse
                        return self.send(202, heart.envelope("heart.brain", heart.brain_mod.view(False)))
                    return self.send(202, heart.envelope("heart.action", heart.clean(heart.ask_lift(w)), "private"))
            if path == "/heart/v1/tending/stop":
                if not self.owner():
                    return self.problem(401, "unauthenticated", "Send the owner key, or hold the button at the greenhouse")
                heart.stop("the owner, through the API")
                return self.send(200, heart.control())
            if path.startswith("/heart/v1/actions/") and path.endswith("/decision"):
                if not self.owner():
                    return self.problem(401, "unauthenticated", "Send the owner key")
                b = self.body() or {}
                with heart.lock:
                    a = next((x for x in heart.actions if x["id"] == path.split("/")[4]), None)
                    if a is None:
                        return self.problem(404, "not-found", "No such Action")
                    if a["status"] != "awaiting-approval":
                        return self.problem(409, "conflict", f"The Action is {a['status']}")
                    if b.get("decision") in ("deny", "cancel"):
                        heart.deny(a, b["decision"])
                        return self.send(200, heart.envelope("heart.action", heart.clean(a), "private"))
                    if b.get("decision") != "approve":
                        return self.problem(400, "invalid-request", "decision must be approve, deny or cancel")
                    if not b.get("presence") or (isinstance(b["presence"], dict) and b["presence"].get("method") == "device-button"):
                        # A button press proves presence only for a person's own request, never as an approval of
                        # another's Action, an AI's Proposal included: as an approval it carries no proof (HC 6.3.6(2)(d)).
                        return self.problem(403, "presence-required",
                                            "Approving needs a person's proof of presence over this Action's digest: confirm it in the "
                                            "owner's app (simulator: echo <digest> > app.approve). The key alone, or a button press, is not enough.")
                    return self.problem(403, "presence-invalid",
                                        "This demo verifies no passkeys, and a button press is accepted only on the device itself")
            self.refuse()

        def do_PUT(self):
            path = self.path.split("?")[0].rstrip("/")
            if path == "/heart/v1/tending/autonomy":
                if self.key(heart.brain_key):
                    return self.problem(403, "capability-not-allowed", "Only a person may change the autonomy ceiling, never a brain")
                if not self.owner():
                    return self.problem(401, "unauthenticated", "Send the owner key")
                b = self.body() or {}
                m = b.get("max") if isinstance(b, dict) else None
                if (not isinstance(m, int) or isinstance(m, bool) or not 0 <= m <= 5
                        or set(b) - {"max", "reason", "actionId", "presence"}):
                    return self.problem(400, "invalid-request", "Send {\"max\": 0 to 5}")
                with heart.lock:
                    if m <= heart.max:                       # lowering only reduces power: at once
                        if m <= 2:
                            heart.stop("the owner, through the API")
                        heart.max = min(m, heart.max)
                        return self.send(200, heart.control())
                    if b.get("presence"):
                        return self.problem(403, "presence-invalid",
                                            "This demo verifies no passkeys, and a button press is accepted only on the device itself")
                    return self.send(202, heart.envelope("heart.action", heart.clean(heart.ask_max(m)), "private"))
            if path == "/heart/v1/brain/command-center":
                # A key rotation (API Standard 7.4 rule 17): checked now, applied when the owner approves at the greenhouse.
                if not heart.brain_mod:
                    return self.problem(404, "not-found", "This greenhouse has no brain module (start it with --command-center)")
                if not self.owner():
                    return self.problem(401, "unauthenticated", "Send the owner key")
                b = self.signed_body()
                if not isinstance(b, dict):
                    return self.problem(400, "invalid-request", "A rotation is strict JSON: no duplicate keys, whole numbers below 2^53")
                if "actionId" in b or "presence" in b:
                    return self.problem(403, "presence-invalid",
                                        "This demo verifies no passkeys, and a button press is accepted only on the device itself")
                with heart.lock:
                    try:
                        heart.brain_mod.judge_rotation(b)
                    except Refused as r:
                        heart.brain_mod.refusal_counts["errors"] += r.code != "not-implemented"
                        log(f"HEART refused a key rotation (an error, not a forgery): {r.why}")
                        return self.problem(*r.problem())
                return self.send(202, heart.envelope("heart.action", heart.clean(heart.ask_rotation(b)), "private"))
            if path == "/heart/v1/brain/offline":
                if not heart.brain_mod:
                    return self.problem(404, "not-found", "This greenhouse has no brain module (start it with --command-center)")
                if not self.owner():
                    return self.problem(401, "unauthenticated", "Send the owner key")
                b = self.body() or {}
                if not isinstance(b.get("enabled"), bool):
                    return self.problem(400, "invalid-request", "Send {\"enabled\": true or false}")
                if b["enabled"]:
                    return self.problem(409, "conflict", "This greenhouse has no auto mode: no model runs on it (card.brain.offline.maxSec is 0)")
                with heart.lock:
                    return self.send(200, heart.envelope("heart.brain", heart.brain_mod.view(True), "internal"))
            if path.startswith("/heart/v1/tending/rules/"):
                return self.problem(501, "not-implemented",
                                    "Adopting a learned Playbook is not part of this demonstration: it stays proposed and never runs")
            self.refuse()

        def refuse(self):
            self.problem(403, "capability-not-allowed",
                         "The schedule is set on the controller's own panel. Through HEART it changes only as a Trial "
                         "that a person approves at the greenhouse.")

        do_PATCH = do_DELETE = lambda self: self.refuse()

        def log_message(self, *a):
            pass
    return H


# ------------------------------------------------------------------------------------------------ main

INSTANCE = "sim"
SCENARIOS = {"link", "sensor", "valve", "hot", "pump", "tank"}


def brain_card(args):
    """This greenhouse's configuration for the brain switch, in the Card's shape: the facts its cuts are matched
    against, and the keys it pins besides the Command Center's."""
    brain = {"models": [dict(GATEWAY_MODEL)], "uses": list(CONFIG_USES), "maxLeaseSec": MAX_LEASE_SEC,
             "restoreNeedsOwner": True}
    if args.brain_owner:
        brain["owner"] = args.brain_owner
    if args.brain_owner_key:
        brain["cutAuthorities"] = [{"id": "owner", "key": args.brain_owner_key, "by": "owner"}]
    for a in args.cut_authority:           # ID=KEY or ID=KEY=SCOPE,SCOPE
        aid, _, rest = a.partition("=")
        key, _, scopes = rest.partition("=")
        brain.setdefault("cutAuthorities", []).append(
            {"id": aid, "key": key, "by": "cut-authority", **({"scopes": scopes.split(",")} if scopes else {})})
    return {"system": {"id": SYSTEM_ID}, "brain": brain}


def brain_switch_problem(level, card, command_center):
    """API Standard 7.4 rule 2 (Part 2, Rule 7): a configuration that gives this system an AI model at a promised
    Autonomy Level of A3 or above needs the brain switch (the brain module with its Command Center). None when it may
    start, else the message it stops with. The MOCK brain is fixed rules on this computer, not a model: a model reaches
    this greenhouse only through its Command Center (card.brain.models)."""
    models = ((card or {}).get("brain") or {}).get("models") or []
    if models and level >= 3 and not command_center:
        return (f"a model ({models[0].get('id')}) at Autonomy Level A{level} needs the brain switch: start with "
                f"--command-center, or promise A2")
    return None


def main():
    global INSTANCE
    ap = argparse.ArgumentParser(description="A simulated greenhouse irrigation system with a HEART, reporting to HEART Monitor. Demo only.")
    ap.add_argument("--monitor-url", default=os.environ.get("HEART_MONITOR_URL", "https://heartcortex.ai"))
    ap.add_argument("--no-monitor", action="store_true", help="do not report to a monitor site")
    ap.add_argument("--monitor-approvals", action="store_true", help="also offer waiting changes for approval on the monitor site")
    ap.add_argument("--remote-site-physical", action="store_true",
                    help="with --monitor-approvals: accept the site's approval for physical changes too (remoteSitePhysical)")
    ap.add_argument("--state-file", default="greenhouse-monitor.json", help="the device ID, claim code and key")
    ap.add_argument("--port", type=int, default=43278, help="local HEART API port (0: none)")
    ap.add_argument("--scenario", default="", help="link,sensor,valve,hot,pump,tank or all")
    ap.add_argument("--speed", type=float, default=1.0, help="simulated seconds per real second (default 1)")
    ap.add_argument("--seed", type=int, default=None, help="random seed, to repeat a run")
    ap.add_argument("--duration", type=float, default=0, help="stop after this many real seconds (0: run until Ctrl-C)")
    ap.add_argument("--command-center", default="", metavar="URL",
                    help="the brain switch (D36): consult a brain only through this Command Center, under its signed lease. "
                         "It is the monitor site this device says hello to (its key is the one pinned then). Off by default")
    ap.add_argument("--brain-owner-key", default="", metavar="KEY",
                    help="the owner's own Ed25519 cut key (base64url), pinned for cuts and the owner's Lifts")
    ap.add_argument("--cut-authority", action="append", default=[], metavar="ID=KEY[=SCOPES]",
                    help="a cut authority's Ed25519 cut key (base64url), pinned for its cuts and its own retractions; "
                         "SCOPES, separated by commas, where it may cut (default: this system only). May be repeated")
    ap.add_argument("--brain-owner", default="", metavar="ID",
                    help="card.brain.owner: the owner's ID at the Command Center, which owner:<ID> cut scopes match")
    ap.add_argument("--mock-gateway", type=int, default=0, metavar="PORT",
                    help="run the MOCK brain behind a small upstream Reasoning Gateway on this port, for a local Command "
                         "Center (CC_PROVIDER_URL=http://127.0.0.1:PORT)")
    args = ap.parse_args()
    scenarios = set(SCENARIOS) if args.scenario == "all" else {s for s in args.scenario.split(",") if s}
    unknown = scenarios - SCENARIOS
    if unknown:
        ap.error(f"unknown scenario: {', '.join(sorted(unknown))}")
    if args.speed <= 0:
        ap.error("--speed must be above 0")
    if args.command_center:
        host = args.command_center.split("://", 1)[-1].split("/")[0].split(":")[0]
        if args.no_monitor:
            ap.error("--command-center needs the monitor site: the device says hello there and pins its key")
        if not args.command_center.startswith("https://") and host not in ("127.0.0.1", "localhost"):
            ap.error("--command-center must be https (or this computer)")

    # Read before anything writes the state file: a missing, unreadable or older state is a rollback (rule 9.3).
    rollback = state_rollback(args.state_file) if args.command_center else None
    rng = random.Random(args.seed)
    world, ctl, probes = Greenhouse(rng, scenarios), Controller(rng, scenarios), Probes(rng)
    heart = Heart(world, ctl, probes, args)
    if not args.no_monitor:
        INSTANCE = identity(args.state_file, args.monitor_url)["id"]
    problem = brain_switch_problem(AUTONOMY_LEVEL, brain_card(args) if args.command_center else None, args.command_center)
    if problem:
        sys.exit(f"HEART does not start: {problem}")
    if args.command_center:
        heart.brain_mod = Brain(heart, args.command_center, brain_card(args))
        heart.brain_mod.load(args.state_file, rollback)   # the saved cut set: a restart forgets no cut

    print(f"""
  {NAME}
  A DEMONSTRATION. Simulated plants, tank, pump and valves. The brain is a MOCK (fixed rules, no model).
  The controller keeps its own limits; HEART changes the schedule only in a Trial a person approved at the greenhouse.
  Scenarios: {', '.join(sorted(scenarios)) or 'none (random life only)'} · speed {args.speed}x · a greenhouse day lasts {DAY_SEC / args.speed / 60:g} min
  Owner's app:  echo <digest> > app.approve  (approve the brain's Proposal; the digest is in the log)
  At the greenhouse:  touch button.press  (approve your own request)   touch button.hold  (Stop)
""", file=sys.stderr, flush=True)

    stop = threading.Event()
    if args.port:
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler(heart))
        except OSError as e:
            sys.exit(f"cannot bind port {args.port}: {e}. Free it, or pass --port: the Card gives the real port")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        p = srv.server_address[1]
        log(f"HEART API on http://127.0.0.1:{p}/heart/v1/pulse  (owner key for private views: {heart.owner_key})")
        log(f"Brain key for POST /heart/v1/tending/proposals (scope heart.propose only): {heart.brain_key}")
    if not args.no_monitor:
        threading.Thread(target=monitor, args=(heart, ctl, args.monitor_url, args.state_file, stop, args), daemon=True).start()
    if args.mock_gateway:
        mock_gateway(args.mock_gateway, stop)
    if heart.brain_mod:
        log(f"Brain switch ON: the brain is consulted only through the Command Center at {args.command_center}, under its "
            f"signed lease. Brainless until the first lease.")
        threading.Thread(target=brain_loop, args=(heart, heart.brain_mod, args.state_file, stop), daemon=True).start()

    t, wall0, last_print, owed = 0.0, time.time(), 0.0, 0.0
    try:
        while not stop.is_set():
            owed += args.speed
            with heart.lock:
                while owed >= 1:              # the world moves in one-second steps, whatever the speed
                    owed -= 1
                    t += 1
                    water = ctl.step(t)
                    world.step(t, water)
                    heart.sample(t, probes.read(world, ctl))
                heart.button()
                heart.tend(t)
            if time.time() - last_print >= 15:
                last_print = time.time()
                m = " ".join(f"z{z + 1} {heart.value(f'soil_moisture_zone{z + 1}'):4.1f}%/{ctl.minutes[z]}m" for z in range(ZONES))
                log(f"{int(hour_of(t)):02d}:{int(hour_of(t) % 1 * 60):02d} · {world.temp:4.1f} °C · soil {m} · "
                    f"tank {ctl.tank:3.0f}% · pump {ctl.pump_temp:3.0f} °C{' CUT-OUT' if ctl.cutout else ''} · "
                    f"link {'down' if ctl.link_down else 'up'} · mode {heart.mode} · HEART {heart.status}")
            if args.duration and time.time() - wall0 >= args.duration:
                break
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    stop.set()
    log("stopped. The monitor site will show a Flatline if this device stays silent for three Pulse intervals.")


if __name__ == "__main__":
    main()
