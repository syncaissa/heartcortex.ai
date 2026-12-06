#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Template: heart/embeddedstandard/rover-simulator/v1.2611.2
"""roverSimulator.py: a simulated planetary rover with a HEART inside, that reports to HEART Hub.

A DEMONSTRATION ONLY. There is no rover, no Mars and no mission team: everything is simulated. Its numbers are
plausible, not measured. It is not flight software or safety equipment, and must never command a real machine. See
README.md beside this file, and the case study guides/Rover.md.

What it does, in one process and with only the Python standard library:

  * a simulated SITE on Mars: a camp, a viewpoint, a rock to sample and a ridge, the time of day (sunlight on the
    solar panels, the cold), dust and wind;
  * a simulated LINK to Earth: a one-way light delay (--light-delay, 20 minutes), and contact only during PASSES, when
    a ground station sees the rover. Everything the ground sends arrives one light delay later, and only in a pass;
    what the rover says reaches the ground one light delay later, and only if it was said in a pass. Time is sped up
    (--speed 60: one simulated minute is one real second). The rover's own clock, and so every time HEART counts
    (leases, Heart-Valid-Until, arm windows, mission times), runs at that speed;
  * a simulated ROVER (the product): six wheels, a robotic arm with a drill, a mast camera, solar panels and a
    battery, two X-band radios (A prime, B spare), and its own FLIGHT SOFTWARE with its own FAULT PROTECTION. The
    fault protection is outside HEART: a stalled wheel motor is cut by its motor controller, and the flight software
    stops the drive and keeps itself safe, whatever HEART or the ground says;
  * a simulated GROUND (mission operations on Earth): a mission manager (the owner), a flight director, a rover
    planner and a systems engineer. Each is a HEART client, and every request of theirs crosses the light delay;
  * a HEART that WATCHES the rover's health: it notices problems, raises alerts with standard fault codes, serves the
    HEART API on this computer, and reports public health (status and fault codes only) to a HEART Hub site, during
    passes only;
  * CONTROL AUTHORITY (module authority, API Standard 13.2 rule 24, Part 6 Section 9.2): at most one holder commands
    the rover, of kind local, remote, fleet or autonomy. Commands that move it come only from the holder; anyone else
    is refused with 409 not-control-holder before any approval. The ground's remote control is a lease of up to an
    hour, approved by a second person; when the ground stops renewing it (the pass ended), it runs out by itself and
    the rover holds (remote: hold, fleet: hold). The mission runs as the autonomy holder, and its policy is
    continue-mission: the approved timeline goes on without contact. A person at the rover (the test port heart.sock,
    used in assembly and test) reclaims at once;
  * COMMANDS THAT EXPIRE (API Standard 6.3 rules 7 and 8, Part 6 Section 9.5): under the space profile EVERY physical
    request carries Heart-Valid-Until, at most an hour ahead (limits.maxValidSec 3600), plus the arm window for a
    hazardous one, and every physical mission step states validForSec. A command that arrives after its time (the
    light delay pushed it past its window), or is approved after it, is refused with 409 expired and never run late.
    A request that only lowers risk (Stop, a stop request, hold, pause, abort, release, reclaim, cancel, deny) is
    never refused for its time. Every Action records its stages: accepted, started, completed or failed;
  * MISSIONS (module mission, API Standard 13.2 rule 26): the ground uploads a day's TIMELINE (every step has an at
    time): drive to a rock, deploy the arm, take a sample, switch to radio B, stow the arm, drive back, point the
    antenna for the next pass. A step is a capability, or a machine module's operation (POST /heart/v1/redundancy/
    radio-b/switch-to), and may add preconditions. The rover's twin predicts each step first (simulate); a second
    person approves the whole plan once; the timeline runs as the autonomy holder with no contact. Each step still
    passes its own checks, and a step that is due but cannot start within its validForSec is refused, never run late.
    A step that fails follows its onFailure: the drive back says safe-mode. Missions are saved, and go on after a
    restart;
  * HAZARDOUS COMMANDS (API Standard 6.3 rule 6, Part 6 Section 9.3): switching to a spare unit
    (POST /heart/v1/redundancy/{unit}/{op}) and a localisation reset (POST /heart/v1/localization/reset) are hazardous
    under the space profile; so is firing a pyrotechnic seal (rover.pyro). They are never automatic. Two different
    people with the rover-systems qualification approve a unit switch or a pyro with proof of presence, which ARMS it
    for armWindowSec (300 s); the second approver then FIRES it. Across a 40-minute round trip nobody can arm and fire
    within 300 s, so the space profile selects PRE-APPROVED STEPS (13.2 rule 26.9): the hazardous step goes in a
    mission with "preapproved": true, an at time and validForSec; a simulation gives it its own step Action, whose
    digest covers what it sends, what the twin expects, its time and its window; two qualified people, neither the
    uploader, approve that Action; on board the mission fires it at its time, with nobody asked, only inside its
    window and only if no lockout is in place, the rover is not stopped, and its preconditions hold then. Otherwise
    nothing is sent and the step follows its onFailure. It fires at most once, also across a restart, and the black
    box freezes either way;
  * the SAFETY module (API Standard 13.2 rule 25, Part 6 Section 9.4): GET /heart/v1/safety shows the rover's own
    state; anyone with a key may ask the flight software to stop (POST /heart/v1/safety/stop), with no approval and no
    control, however unwell the rover is. A stop with no category asks for category 2 (the profile's stopCategory):
    the wheels and the arm stop, and power stays on for the heaters, the computers and the radio. Releasing that stop
    is hazardous (arm, then fire). Safe mode, the flight software's own, is never released through HEART;
  * MACHINE MODULES (API Standard 13.2 rule 27): motion, maps, tools (the arm, drill and instruments), power (battery,
    solar, budget, loads, survival mode), redundancy (spare radios and computers), recorder (the black box, frozen on a
    critical alert, on a stop request and when a pre-approved step fires or does not, exported only through the Valve),
    permits (a lockout refuses every physical request, missions included, with 409 locked-out) and environment;
  * the SPACE PROFILE (Part 8, Section 5): the Card claims it (profiles: ["space"]) and meets it in full: the modules
    authority, safety, mission, power, redundancy and recorder; limits of at most 3600 s for leases and
    Heart-Valid-Until and 300 s for the arm window; expiring physical commands; the two hazardous operations; the
    link-loss policies; stop category 2. A setting that breaks the profile (--arm-window 600, --without-module
    redundancy) stops the simulator at start, with the requirement and the value;
  * NO BRAIN. The rover is brainless. A brain lease answers a nonce at most 600 s old (API Standard 7.4 rule 3.1), and
    the round trip here is 40 minutes, so this rover could never renew one (Part 8, Section 8, an open item). --brain
    stops the simulator at start and says so. The rover runs its approved timeline and keeps itself safe without one.

Run it:

  python3 roverSimulator.py                          # report to https://heartcortex.ai, the staged day
  python3 roverSimulator.py --no-monitor             # local only: http://127.0.0.1:43284/heart/v1/missions
  python3 roverSimulator.py --monitor-url http://127.0.0.1:8787   # a local monitor site
  python3 roverSimulator.py --scenario none --contact always --light-delay 0 --speed 1   # a rover on the bench

At first start it prints a device ID and a claim code. Register them at https://heartcortex.ai/register, signed in
with your email, then watch the device at https://heartcortex.ai/device/<ID>. The ID, claim code and key are kept
in rover-monitor.json (mode 600), so the same simulated rover comes back after a restart.

Only public data ever leaves this computer: the Pulse status and the fault codes of open and recent alerts. Who
holds control, the position, the timeline, the samples, the power figures, the black box and every reading stay
local.
"""
import argparse
import calendar
import hashlib
import json
import math
import operator
import os
import random
import re
import secrets
import signal
import socket
import socketserver
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SYSTEM_ID = "org.heartaispec.demo.rover"
NAME = "Rover Simulator (demo)"
VERSION = "1.0.0"
TEMPLATE = "heart/embeddedstandard/rover-simulator/v1.2611.2"
PULSE_SEC = 30                           # real seconds between reports to HEART Hub, in a pass
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PROMISED_LEVEL = 1                       # the Card's autonomy.level: A1, it notices and tells a person
SOCKET_NAME = "heart.sock"               # the local interface: the rover's test port (assembly and test)

# The simulated site, in metres, in the site's own frame (x east, y north).
PLACES = {"camp": (0.0, 0.0), "outcrop-view": (6.0, 5.0), "rock-1": (24.0, 18.0), "ridge": (60.0, 40.0)}
ROCKS = ("rock-1",)
DRIVE_MPS = 0.04                         # the flight software drives at 4 cm/s, with its hazard checks
ARM_SEC, DRILL_SEC, SLEW_SEC = 300, 1200, 120   # deploy or stow the arm; drill a sample; point the antenna
STALL_LATCH_SEC = 10                     # a wheel motor drawing too much this long is cut by its controller
START_LMST = 8 * 3600                    # the rover's local solar time at start: 08:00

# Power (module power). The flight software keeps these; HEART reads them.
BATTERY_WH = 1800.0
SOLAR_PEAK_W = 300.0
BUDGET_W = 450                           # what battery and panels may give for long, W
BATTERY_LOW, BATTERY_OK, SURVIVAL_AT, SURVIVAL_OFF = 35.0, 38.0, 20.0, 30.0
POWER_MODES = ("performance", "balanced", "eco", "survival")
LOADS = ("drive", "arm", "drill", "mastcam", "heaters", "radio")
VITAL_LOADS = ("heaters", "radio")       # the flight software never sheds these

# Control authority (API Standard 13.2 rule 24). Leases count the rover's own clock.
KINDS = ["local", "remote", "fleet", "autonomy"]
ON_LINK_LOSS = {"remote": "hold", "fleet": "hold", "autonomy": "continue-mission"}
MIN_LEASE, MAX_LEASE = 1, 3600           # limits.minLeaseSec, maxLeaseSec (--max-lease)
OFFER_DEFAULT, OFFER_MAX = 30, 300
APPROVAL_TIMEOUT = 7200                  # rover seconds a waiting Action waits for a person

# Hazardous commands, the safety module, and commands that expire (API Standard 6.3 rules 6 to 8, 13.2 rule 25).
ARM_WINDOW = 300                         # limits.armWindowSec (--arm-window)
MAX_VALID_SEC = 3600                     # limits.maxValidSec (--max-valid)
STOP_CATEGORY = 2                        # a stop request that names no category asks for this one
RISK_RANK = {"read": 0, "write": 1, "destructive": 2, "hazardous": 3}
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
RELEASE_OP = "POST /heart/v1/safety/release"
LOCALIZATION_RESET = "POST /heart/v1/localization/reset"
SAFETY_NOTE = ("HEART's stop request is not a safety function. The rover's own fault protection is, and the flight "
               "software may refuse or delay a stop request.")
STOP_WORDS = {0: "wheel, arm and drill power cut at once (heaters, computers and radio stay on)",
              1: "wheels and arm braked to a standstill, then their power cut (heaters, computers and radio stay on)",
              2: "wheels and arm brought to a standstill, power kept on for the heaters, the computers and the radio"}

# The product profile the rover claims (Part 8, Section 5; profiles/1.0/space.json). A profile only tightens HEART.
# The simulator checks itself against it at start, and refuses to start if it breaks it (Part 8, Section 3).
PROFILES = ["space"]
SPACE = {"requiredModules": ("authority", "safety", "mission", "power", "redundancy", "recorder"),
         "limits": {"maxLeaseSec": 3600, "maxValidSec": 3600, "armWindowSec": 300},
         "expiringCommands": "physical",
         "hazardous": ("POST /heart/v1/redundancy/{unit}/{op}", LOCALIZATION_RESET),
         "missions": {"hazardousSteps": "preapproved"},
         "onLinkLoss": {"remote": "hold", "fleet": "hold", "autonomy": "continue-mission"}, "stopCategory": 2}
BRAIN_NONCE_SEC = 600                    # API Standard 7.4 rule 3.1: a brain lease answers a nonce at most this old

# Missions (API Standard 13.2 rule 26).
RESUME_WITHIN = 1800
MISSION_FIELDS = ("title", "steps", "endsBy", "resumeWithinSec", "simulateFirst")
STEP_FIELDS = ("id", "capability", "arguments", "operation", "body", "preconditions", "at", "after", "when",
               "validForSec", "timeoutSec", "onFailure", "preapproved")
STEP_OP = re.compile(r"^(POST|PUT|PATCH|DELETE) /heart/v1/[^ ]+$")
STEP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
UNIT_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MISSIONS_FILE = "rover-missions.json"
READABLE = {"speed_mps", "battery_pct", "arm_deployed", "tilt_deg", "in_contact", "radio_b_healthy"}   # what a check reads
STAGE_OF = {"approved": ("accepted",), "armed": ("accepted",), "running": ("accepted", "started"),
            "succeeded": ("accepted", "started", "completed"), "failed": ("failed",), "expired": ("failed",),
            "refused": ("failed",)}

MACHINE_MODULES = ("motion", "maps", "tools", "power", "redundancy", "recorder", "permits", "environment")
REQUIRED_ALWAYS = ("properties", "authority", "control", "safety", "mission")
CARD_MODULES = list(REQUIRED_ALWAYS + MACHINE_MODULES)
RETENTION_SEC = 3600                     # the black box keeps one sample per rover minute, for an hour
SAMPLE_EVERY = 60
REDUNDANCY_OP = "POST /heart/v1/redundancy/{unit}/{op}"
UNIT_OPS = ("switch-to", "isolate", "restore")

# The staged day (--scenario day), in rover minutes from the start. Passes are when a ground station sees the rover.
PASSES = [(0, 130), (200, 270), (300, 345)]
WHEEL_STALL_AT, WHEEL_CLEAR_AT = 178, 195          # the right-middle wheel motor stalls, then cools and turns again
RADIO_WEAK_AT = 0                                  # radio A's power amplifier is weak: it loses frames
RADIO_SWITCH_AT = 161                              # the timeline's pre-approved switch to radio B, out of contact


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


class Clock:
    """The rover's own clock. It starts at this computer's time and runs --speed times as fast. HEART counts every
    time on it: leases, Heart-Valid-Until, arm windows, approvals, mission times. Monotonic underneath, so a lease
    never depends on the wall clock being set."""

    def __init__(self, speed=1.0):
        self.speed, self.m0, self.w0 = speed, time.monotonic(), time.time()

    def now(self):
        return self.w0 + (time.monotonic() - self.m0) * self.speed

    def minutes(self, t=None):
        """Rover minutes since the start."""
        return ((self.now() if t is None else t) - self.w0) / 60.0

    def at_minute(self, m):
        return self.w0 + 60.0 * m

    def earth(self, t):
        """The moment on this computer's clock when the rover's clock showed t (for HEART Hub, which counts real time)."""
        return self.w0 + (t - self.w0) / self.speed

    def real(self, sec):
        """Rover seconds as real seconds."""
        return sec / self.speed


CLOCK = Clock()


def now():
    return CLOCK.now()


def utc(t=None, ms=False):
    t = now() if t is None else t
    s = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t))
    return s + (f".{int((t % 1) * 1000):03d}Z" if ms else "Z")


def met(t=None):
    """Rover time since the start, as T+hh:mm."""
    m = int(CLOCK.minutes(t))
    return f"T+{m // 60:02d}:{m % 60:02d}"


def canonical(v):
    """RFC 8785 for the simple values used here: sorted keys, no spaces, integral numbers without a fraction."""
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k) + ":" + canonical(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, list):
        return "[" + ",".join(canonical(x) for x in v) + "]"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return json.dumps(v, ensure_ascii=False)


def parse_time(text):
    """An RFC 3339 time, as seconds since the epoch; None if it is not one."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)[Tt](\d\d):(\d\d):(\d\d)(\.\d+)?([Zz]|[+-]\d\d:\d\d)", text or "")
    if not m:
        return None
    if not (1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31 and int(m[4]) < 24 and int(m[5]) < 60 and int(m[6]) < 61):
        return None
    try:
        t = calendar.timegm((int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6]), 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    if m[8] not in ("Z", "z"):
        sign = 1 if m[8][0] == "+" else -1
        t -= sign * (int(m[8][1:3]) * 3600 + int(m[8][4:6]) * 60)
    return t + (float(m[7]) if m[7] else 0.0)


def dist(p, q=(0.0, 0.0)):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# ------------------------------------------------------------------------------------------------ the link to Earth

class Link:
    """The deep-space link: a one-way light delay, and contact only during passes. Messages are closures run when
    they arrive. Uplink: sent by the ground at t, it arrives at the rover at t + delay, if the rover is in a pass
    then. Downlink: said by the rover at t (in a pass), it reaches the ground at t + delay."""

    def __init__(self, delay_sec, passes):
        self.delay, self.passes = delay_sec, passes          # passes: None (always in contact) or [(from, to)] minutes
        self.queue, self.seq, self.was = [], 0, None

    def contact(self, t=None):
        if self.passes is None:
            return True
        m = CLOCK.minutes(t)
        return any(a <= m < b for a, b in self.passes)

    def next_pass(self, t=None):
        if self.passes is None:
            return None
        m = CLOCK.minutes(t)
        nxt = [a for a, _ in self.passes if a > m]
        return CLOCK.at_minute(min(nxt)) if nxt else None

    def send(self, fn, up=True):
        """Queue fn to run one light delay from now. up: to the rover (dropped if it arrives out of a pass); down: to
        the ground (dropped if it is said out of a pass)."""
        if not up and not self.contact():
            return False
        self.seq += 1
        self.queue.append((now() + self.delay, self.seq, fn, up))
        self.queue.sort(key=lambda x: (x[0], x[1]))
        return True

    def due(self):
        """The messages that arrive now, in the order they were sent: [(fn, delivered)]."""
        out, t = [], now()
        while self.queue and self.queue[0][0] <= t:
            _, _, fn, up = self.queue.pop(0)
            out.append((fn, self.contact() if up else True))
        return out


# ------------------------------------------------------------------------------------------------ the simulation

class Site:
    """The simulated world around the rover: the time of day, sunlight, cold, dust and wind. No product values."""

    def __init__(self, rng):
        self.rng = rng
        self.temp, self.tau, self.wind = -60.0, 0.6, 5.0

    def lmst(self, t):
        """The rover's local solar time, in seconds of the day."""
        return (START_LMST + (t - CLOCK.w0)) % 86400

    def daylight(self, t):
        h = self.lmst(t) / 3600.0
        return max(0.0, math.sin(math.pi * (h - 6.0) / 12.0)) if 6.0 <= h <= 18.0 else 0.0

    def step(self, t, dt):
        d = self.daylight(t)
        target = -78.0 + 62.0 * d
        self.temp += max(-0.01 * dt, min(0.01 * dt, target - self.temp))
        if self.rng.random() < 0.02:
            self.wind = max(0.0, min(15.0, self.wind + self.rng.gauss(0, 0.6)))


class Rover:
    """The simulated product: its flight software, wheels, arm and drill, antenna, power system, radios and computers.
    HEART reads these values, and asks the flight software for the things the ground or a mission asks (drive, arm,
    sample, point the antenna, leave safe mode, a unit switch, a stop). The flight software decides, and may refuse."""

    def __init__(self, rng, site, battery=76.0):
        self.rng, self.site = rng, site
        self.x, self.y = PLACES["camp"]
        self.heading = 0.0
        self.mode = "idle"                   # idle driving holding stopped safe-mode survival
        self.path, self.goal, self.epoch, self.speed, self.odometer = [], None, None, 0.0, 0.0
        self.arm, self.arm_target, self.arm_busy = "stowed", "stowed", 0.0    # stowed deployed; seconds left moving
        self.drill_left, self.drill_rock, self.samples = 0.0, None, []
        self.antenna_left, self.antenna_for = 0.0, None
        self.battery, self.battery_low = battery, False
        self.power_mode, self.shed = "balanced", set()
        self.safe_mode, self.safe_why = False, None
        self.halt = None                     # a stop HEART asked for and the flight software holds: its category
        self.wheel_stall, self.stall_try, self.stall_latched = False, 0.0, False
        self.currents = [0.4] * 6
        self.loc_lost, self.tilt = False, 3.0
        self.radio_a_weak = False
        self.units = {"radio-a": {"id": "radio-a", "group": "x-band-radio", "role": "prime", "status": "healthy",
                                  "isolated": False},
                      "radio-b": {"id": "radio-b", "group": "x-band-radio", "role": "backup", "status": "healthy",
                                  "isolated": False},
                      "rce-a": {"id": "rce-a", "group": "rover-computer", "role": "prime", "status": "healthy",
                                "isolated": False},
                      "rce-b": {"id": "rce-b", "group": "rover-computer", "role": "backup", "status": "healthy",
                                "isolated": False}}
        self.blackbox, self.frozen, self.box_t = [], [], -1
        self.still_allowed = lambda epoch: True      # set by the HEART: is control still with that holder?
        self.t = now()

    # ---- what the rover measures

    @property
    def pos(self):
        return (self.x, self.y)

    @property
    def place(self):
        return next((k for k, p in PLACES.items() if dist(self.pos, p) < 0.5), None)

    def where(self):
        return f"{self.place or 'open ground'} ({self.x:.1f}, {self.y:.1f})"

    def prime(self, group):
        return next(u for u in self.units.values() if u["group"] == group and u["role"] == "prime")

    def no_spare(self, group):
        return not any(u["group"] == group and u["role"] == "backup" and u["status"] == "healthy"
                       and not u["isolated"] for u in self.units.values())

    def degraded(self):
        """True while a group runs without a healthy backup."""
        return any(self.no_spare(g) for g in {u["group"] for u in self.units.values()})

    def link_weak(self):
        return self.prime("x-band-radio")["id"] == "radio-a" and self.radio_a_weak

    def solar_w(self):
        return round(SOLAR_PEAK_W * self.site.daylight(self.t) * math.exp(-self.site.tau / 2.0), 1)

    def draw_w(self):
        """What the rover draws now, W: computers, heaters, radio, and the wheels, arm, drill and antenna at work."""
        survival = self.power_mode == "survival"
        w = 30.0 if survival else 60.0
        if "heaters" not in self.shed:
            w += 45.0 if self.site.temp < -40 else 15.0
        w += 55.0 if (self.antenna_left > 0 or self.transmitting) else 5.0
        if self.speed > 0:
            w += 110.0
        if self.arm_busy > 0:
            w += 35.0
        if self.drill_left > 0:
            w += 160.0
        return round(w)

    transmitting = False                     # set by the HEART each step: in a pass, the radio talks to Earth

    def motion_state(self):
        if self.halt is not None or self.mode in ("stopped", "safe-mode"):
            return "stopped"
        if self.mode == "holding":
            return "holding"
        return "moving" if self.path else "idle"

    def localization(self):
        if self.loc_lost:
            return {"state": "lost", "quality": 0}
        return {"state": "good", "quality": 0.93}

    # ---- the flight software's own refusals

    def guard(self, what="move"):
        """The flight software's refusal of a command, whoever asks. None when it may go on."""
        if self.safe_mode:
            return f"The rover is in safe mode ({self.safe_why}): it only keeps itself alive until the ground has it leave"
        if self.halt is not None:
            return (f"The rover holds a category {self.halt} stop that was asked for. Release it first "
                    "(POST /heart/v1/safety/release: arm, then fire).")
        if self.power_mode == "survival":
            return f"Survival mode, battery {self.battery:.0f} %: nothing moves until it has charged"
        if what == "move" and self.stall_latched:
            return "The right-middle wheel motor is cut by its controller (stalled): the rover cannot drive"
        if what == "move" and self.loc_lost:
            return "The rover does not know where it is: visual odometry lost it. Reset its localisation first."
        return None

    # ---- what the flight software is asked to do (always with the HEART's lock held)

    def drive(self, to, epoch):
        self.path, self.goal, self.epoch, self.mode = [PLACES[to]], {"place": to}, epoch, "driving"

    def set_arm(self, position):
        if position != self.arm_target:
            self.arm_target, self.arm_busy = position, float(ARM_SEC)

    def sample(self, rock):
        self.drill_left, self.drill_rock = float(DRILL_SEC), rock

    def point_antenna(self, window):
        self.antenna_left, self.antenna_for = float(SLEW_SEC), window

    def stop_motion(self):
        self.path, self.goal, self.epoch, self.speed = [], None, None, 0.0
        self.arm_busy, self.drill_left, self.antenna_left = 0.0, 0.0, 0.0
        self.arm_target = self.arm

    def hold(self):
        """Stop where it is and wait (module motion: hold)."""
        self.path, self.goal, self.epoch, self.speed = [], None, None, 0.0
        if self.mode not in ("stopped", "safe-mode", "survival"):
            self.mode = "holding"

    def enter_safe_mode(self, why):
        """Safe mode, the flight software's own: stops moving, keeps power, heaters, attitude and the radio on, and
        waits for the ground (the profile's minimal risk condition). Stop category 2."""
        self.stop_motion()
        self.safe_mode, self.safe_why, self.mode = True, why[:200], "safe-mode"
        log(f"rover: {met()} (flight software) SAFE MODE: {why}. Wheels and arm stopped; power, heaters, computers and the "
            "radio kept on (stop category 2). Waiting for the ground")

    def leave_safe_mode(self):
        if self.stall_latched:
            return False, "The flight software stays in safe mode: the right-middle wheel motor is still cut"
        self.safe_mode, self.safe_why, self.mode = False, None, "idle"
        return True, f"Safe mode left at {self.where()}: the flight software's checks pass, it waits for commands"

    def safety_stop(self, category):
        self.halt = category
        self.stop_motion()
        if self.mode not in ("safe-mode", "survival"):
            self.mode = "stopped"
        return True, f"Stopped at {self.where()}: {STOP_WORDS[category]} (category {category})"

    def safety_release(self):
        self.halt = None
        if self.mode == "stopped":
            self.mode = "idle"
        return True, f"Released at {self.where()}: wheels and arm may move again, waiting for the next command"

    def control_changed(self):
        """Control changed hands: a drive the old holder asked for stops at once."""
        if self.epoch is not None:
            self.path, self.goal, self.epoch, self.speed = [], None, None, 0.0
            if self.mode == "driving":
                self.mode = "holding"
            return True
        return False

    def apply_policy(self, policy):
        """The link-loss policy, carried out by the flight software. Returns what it did, in plain words."""
        if policy == "safe-mode":
            self.enter_safe_mode("the link-loss policy")
            return f"Safe mode at {self.where()}"
        self.hold()
        return f"Held at {self.where()}: wheels stopped, waiting for a new holder"

    def switch_unit(self, unit, op):
        """A unit switch asked through HEART: the flight software carries it out. Returns (ok, what it did)."""
        u = self.units[unit]
        group = [v for v in self.units.values() if v["group"] == u["group"]]
        if op == "switch-to":
            if u["role"] == "prime":
                return False, f"{unit} is the prime {u['group']} already"
            if u["isolated"]:
                return False, f"{unit} is isolated: restore it first"
            for v in group:
                v["role"] = "prime" if v is u else "backup"
            return True, f"{unit} is now the prime {u['group']}"
        if op == "isolate":
            if u["role"] == "prime":
                return False, f"{unit} is the prime unit: switch to the other one first"
            u["isolated"] = True
            return True, f"{unit} is isolated: powered off, kept as it is"
        u["isolated"] = False
        return True, f"{unit} is restored as the backup {u['group']}"

    def freeze(self, reason):
        """The black box keeps its last RETENTION_SEC (a frozen stretch is never overwritten or erased)."""
        n = len(self.frozen) + 1
        samples = [dict(x) for x in self.blackbox]
        e = {"id": f"freeze-{n}", "at": utc(), "reason": reason[:500],
             "from": samples[0]["at"] if samples else utc(), "to": samples[-1]["at"] if samples else utc()}
        self.frozen.append({**e, "_samples": samples})
        return e

    # ---- one step of the simulation

    def step(self, t, dt):
        self.t = t
        # Belt and braces: a drive accepted under one holder never goes on under another (13.2 rule 24.1).
        if self.epoch is not None and not self.still_allowed(self.epoch):
            self.control_changed()
        stopped = self.halt is not None or self.safe_mode or self.power_mode == "survival"
        # The wheels. A stalled motor draws too much and does not turn; its controller cuts it, and the flight
        # software stops the drive (its own fault protection, outside HEART).
        want = DRIVE_MPS if self.path and not stopped and "drive" not in self.shed else 0.0
        if self.wheel_stall and want > 0 and not self.stall_latched:
            self.stall_try += dt
            self.currents = [0.6, 0.6, 0.6, 0.6, 3.8, 0.6]
            if self.stall_try >= STALL_LATCH_SEC:
                self.stall_latched = True
                self.path, self.goal, self.epoch, self.speed, self.mode = [], None, None, 0.0, "stopped"
                log(f"rover: {met()} (fault protection) the right-middle wheel motor draws 3.8 A and does not turn: its "
                    f"controller cuts it, and the flight software stops the drive at {self.where()}")
        if self.stall_latched:
            want = 0.0
        if not self.wheel_stall and self.stall_latched:
            self.stall_latched, self.stall_try = False, 0.0
            if self.mode == "stopped" and self.halt is None:
                self.mode = "idle"
        moved = 0.0
        if want > 0 and self.path:
            tx, ty = self.path[0]
            d = dist((tx, ty), self.pos)
            step = want * dt
            if d > 1e-9:
                self.heading = round(math.atan2(ty - self.y, tx - self.x), 3)
            if d <= step:
                self.x, self.y, moved = tx, ty, d
                self.path.pop(0)
            else:
                self.x += (tx - self.x) * step / d
                self.y += (ty - self.y) * step / d
                moved = step
            if not self.path:
                self.goal, self.mode = None, "idle"
        self.speed = moved / dt if dt > 0 else 0.0
        self.odometer += moved
        if not (self.wheel_stall and want > 0):
            load = 0.4 + 6.0 * self.speed
            self.currents = [round(load + self.rng.gauss(0, 0.02), 2) for _ in range(6)]
        if not stopped:
            if self.arm_busy > 0:
                self.arm_busy = max(0.0, self.arm_busy - dt)
                if self.arm_busy == 0:
                    self.arm = self.arm_target
            if self.drill_left > 0 and "drill" not in self.shed:
                self.drill_left = max(0.0, self.drill_left - dt)
                if self.drill_left == 0:
                    self.samples.append({"rock": self.drill_rock, "at": utc()})
            if self.antenna_left > 0:
                self.antenna_left = max(0.0, self.antenna_left - dt)
        self.tilt = round(3.0 + 2.0 * math.sin(self.x / 9.0) + 1.5 * math.cos(self.y / 7.0), 1)
        # Power: the panels charge the battery; every load drains it. The flight software enters survival mode by
        # itself below SURVIVAL_AT %, and leaves it at SURVIVAL_OFF %.
        net_w = self.solar_w() - self.draw_w()
        self.battery = min(100.0, max(0.0, self.battery + 100.0 * net_w * dt / 3600.0 / BATTERY_WH))
        self.battery_low = self.battery < BATTERY_LOW or (self.battery_low and self.battery < BATTERY_OK)
        if self.battery < SURVIVAL_AT and self.power_mode != "survival":
            self.power_mode, self.mode = "survival", "survival"
            self.stop_motion()
            log(f"rover: (flight software) battery {self.battery:.1f} %: SURVIVAL MODE, only the computers, heaters "
                "and radio. Nothing moves until it charges")
        elif self.power_mode == "survival" and self.battery >= SURVIVAL_OFF and self.mode == "survival":
            self.power_mode, self.mode = "balanced", "idle"
            log(f"rover: (flight software) battery {self.battery:.1f} %: survival mode left")
        # The black box: one sample per rover minute, the last hour kept.
        k = int((t - CLOCK.w0) // SAMPLE_EVERY)
        if k != self.box_t:
            self.box_t = k
            self.blackbox.append({"at": utc(ms=True), "x": round(self.x, 2), "y": round(self.y, 2),
                                  "speedMps": round(self.speed, 3), "mode": self.mode, "arm": self.arm,
                                  "batteryPct": round(self.battery, 1), "solarW": self.solar_w(),
                                  "drawW": self.draw_w(), "wheelA": list(self.currents), "safeMode": self.safe_mode,
                                  "radio": self.prime("x-band-radio")["id"]})
            del self.blackbox[:-(RETENTION_SEC // SAMPLE_EVERY)]

    def main_job_problem(self):
        """CHANGE for a product: None while the rover can do its main job (drive and do science)."""
        if self.safe_mode:
            return (f"The rover is in safe mode ({self.safe_why}): it keeps itself alive and waits for the ground. "
                    "No driving and no science until the ground has it leave.")
        if self.power_mode == "survival":
            return f"Survival mode, battery {self.battery:.0f} %: no driving and no science until it has charged."
        return None


class Caller:
    """Who sends a request: a principal, an initiator kind (human, rule, peer, ai), whether it came through the
    local interface (the test port, at the rover), its clearance (public, internal, private), and the qualifications
    its token carries (the heart_qual claim, API Standard 8.2)."""

    def __init__(self, principal, kind, local=False, clearance="public", quals=()):
        self.principal, self.kind, self.local, self.clearance, self.quals = principal, kind, local, clearance, quals

    @property
    def sees_internal(self):
        return self.clearance in ("internal", "private")


OWNER = Caller("owner", "human", False, "private", ("rover-systems",))             # the mission manager
FD = Caller("flight-director", "human", False, "internal", ("rover-systems",))
PLANNER = Caller("planner", "human", False, "internal")                            # the rover planner
SYS = Caller("systems", "human", False, "internal", ("rover-systems",))            # the systems engineer
TESTPORT = Caller(None, "human", True, "private")
PEOPLE = {"owner": OWNER, "flight-director": FD, "planner": PLANNER, "systems": SYS}
SEQUENCER = Caller("sequencer", "peer", False, "internal")     # the ground's planning software: a peer, not a person
CALLERS = {**PEOPLE, "sequencer": SEQUENCER}


# ------------------------------------------------------------------------------------------------ the HEART

class Authority:
    """Module authority: one control holder, leases on the rover's own clock, the link-loss policy, handover and
    reclaim. It follows the reference implementation (heart-core-rs, crates/heart-core/src/authority.rs). Control is
    never saved: after a restart nobody holds it. Always called with the HEART's lock held."""

    def __init__(self, heart):
        self.h = heart
        self.holder, self.offer, self.last_loss, self.epoch = None, None, None, 0

    @staticmethod
    def now():
        return now()

    def alive(self, h):
        return h["kind"] == "local" or h["received"] <= self.now() < h["until"]

    def tick(self):
        """Ends an offer that closed, and a lease that ran out. Runs every 10 ms and before every request."""
        if self.offer and self.now() >= self.offer["until"]:
            self.offer = None
        h = self.holder
        if h and not self.alive(h):
            self.lose(h, f"The {h['kind']} control lease ran out without a renewal")

    def policy(self, kind):
        """The link-loss policy for a kind now. continue-mission applies only while a mission with a stated end is
        running, which here is always the holder itself; otherwise it is hold (13.2 rule 24.8)."""
        p = ON_LINK_LOSS.get(kind, "hold")
        if p == "continue-mission" and not any(m["status"] == "running" for m in self.h.missions.values()):
            return "hold"
        return p

    def lose(self, h, why):
        """Ends a leased holder's control: the flight software carries out the link-loss policy at once."""
        mission = next((m for m in self.h.missions.values() if self.h.mission_principal(m) == h["principal"]), None)
        if mission and mission["status"] == "running":       # its lease ends at endsBy: the mission ends first
            self.h.mission_end(mission, "failed", "It reached endsBy before its last step")
        policy = self.policy(h["kind"])
        if policy == "continue-mission":
            policy = "hold"
        self.holder, self.offer = None, None
        self.epoch += 1
        outcome = self.h.rover.apply_policy(policy)
        self.last_loss = {"at": utc(ms=True), "kind": h["kind"], "policy": policy, "outcome": outcome[:500]}
        self.h.record("system.authority.lease-expired", "system", "warning", f"{why}: {policy}. {outcome}.",
                      attributes={"kind": h["kind"], "policy": policy})
        lease = "" if "Stop" in why else f" (a {h['leaseSec']:g} s lease)"
        self.h.raise_now("connectivity.control-lost", "warning", "Control of the rover was lost",
                         f"{why}{lease}. The rover was asked to {policy}: {outcome}. Nobody holds control until "
                         "someone claims it again.")
        log(f"HEART control    {met()} {why}: the flight software was asked to {policy} ({outcome})")

    def is_holder(self, c):
        h = self.holder
        if not h or not self.alive(h):
            return False
        if h["kind"] == "local":
            return c.local and c.kind == "human"
        return c.principal is not None and c.principal == h["principal"] and c.kind == h["caller"]

    def control_for(self, c):
        """For a request that needs control: (the control epoch it was accepted under, None), or (None, refusal)."""
        if self.is_holder(c):
            return self.holder["epoch"], None
        return None, (409, "not-control-holder", "This needs control of the rover, and the caller does not hold it "
                                                 "(or its lease has ended)")

    def control_still(self, epoch):
        h = self.holder
        return bool(h) and h["epoch"] == epoch and self.alive(h)

    def view(self, full):
        d = {"state": "free"}
        h = self.holder if self.holder and self.alive(self.holder) else None
        if h:
            d["state"] = "held"
            d["holder"] = {"kind": h["kind"], "leased": h["kind"] != "local"}
        if not full:
            return d
        d.update(kinds=list(KINDS), onLinkLoss={k: self.policy(k) for k in ("remote", "fleet", "autonomy")},
                 leaseSec={"min": MIN_LEASE, "max": MAX_LEASE})
        if h:
            d["holder"]["since"] = utc(h["since"], ms=True)
            if h["kind"] != "local":
                d["holder"].update(principal=h["principal"], lease=h["lease"], leaseSec=h["leaseSec"],
                                   leaseUntil=utc(h["until"], ms=True), onLinkLoss=self.policy(h["kind"]))
        if self.offer:
            d["offer"] = {"to": {"kind": self.offer["kind"], "principal": self.offer["principal"]},
                          "until": utc(self.offer["until"], ms=True)}
        if self.last_loss:
            d["lastLoss"] = dict(self.last_loss)
        return d

    @staticmethod
    def fields(body, allowed):
        extra = set(body) - set(allowed)
        if extra:
            return 400, "invalid-request", f"Unknown field: {sorted(extra)[0]}"
        r = body.get("reason", "")
        if not isinstance(r, str) or len(r) > 500:
            return 400, "invalid-request", "reason must be text of at most 500 characters"
        return None

    def claim_check(self, body, c):
        """Checks a claim before anyone is asked to approve it, and again when it runs. (leased, None) or (None,
        refusal)."""
        bad = self.fields(body, ("kind", "leaseSec", "reason", "actionId", "presence"))
        if bad:
            return None, bad
        kind = body.get("kind")
        if kind not in KINDS:
            return None, (400, "invalid-request", "kind must be local, remote, fleet or autonomy")
        ok = {"local": c.local and c.kind == "human", "remote": not c.local and c.kind == "human",
              "fleet": c.kind == "peer", "autonomy": c.kind in ("rule", "ai")}[kind]
        if not ok:
            return None, (403, "capability-not-allowed", {
                "local": "local control is claimed only by a person on the local interface (the rover's test port), "
                         "or taken with POST /heart/v1/authority/reclaim there",
                "remote": "remote control is claimed by a person elsewhere (the ground)",
                "fleet": "fleet control is claimed by a peer: the ground's own system",
                "autonomy": "autonomy control is the rover's own: a mission takes it when it starts"}[kind])
        if kind == "local":
            if "leaseSec" in body:
                return None, (400, "invalid-request", "local control has no lease")
        else:
            sec = body.get("leaseSec")
            if not number(sec) or sec <= 0:
                return None, (400, "invalid-request", "leaseSec is required: a number of seconds")
            if not MIN_LEASE <= sec <= MAX_LEASE:
                return None, (422, "out-of-range", f"leaseSec must be from {MIN_LEASE:g} to {MAX_LEASE:g}")
        h = self.holder if self.holder and self.alive(self.holder) else None
        if h:
            o = self.offer
            offered = bool(o) and o["kind"] == kind and o["principal"] == c.principal and self.now() < o["until"]
            same = self.is_holder(c) and h["kind"] == kind
            if not offered and not same:
                return None, (409, "conflict", "A person at the rover holds control" if h["kind"] == "local"
                              else "Someone else holds control; they may hand it over")
        return kind != "local", None

    def claim_run(self, body, c):
        _, bad = self.claim_check(body, c)
        if bad:
            return None, bad
        kind = body["kind"]
        handover = bool(self.holder) and not (self.is_holder(c) and self.holder["kind"] == kind)
        sec = float(body.get("leaseSec", 0))
        self.epoch += 1
        t = self.now()
        self.holder = {"kind": kind, "principal": None if kind == "local" else c.principal, "caller": c.kind,
                       "lease": None if kind == "local" else str(uuid.uuid4()), "leaseSec": sec, "received": t,
                       "until": t + sec, "since": t, "epoch": self.epoch}
        self.offer = None
        self.h.rover.control_changed()
        what = "system.authority.handed-over" if handover else "system.authority.claimed"
        self.h.record(what, "system", "info", f"Control taken: {kind}" + (f", a {sec:g} s lease" if sec else ""),
                      attributes={"kind": kind})
        self.h.resolve_code("connectivity.control-lost")
        log(f"HEART control    {'handed over to' if handover else 'claimed by'} {c.principal or 'the person at the rover'} "
            f"({kind}{f', {sec:g} s lease' if sec else ''})")
        return self.view(True), None

    def holder_with_lease(self, body, c):
        h = self.holder if self.holder and self.alive(self.holder) else None
        if not h:
            return None, (409, "conflict", "Nobody holds control: claim it again")
        if not self.is_holder(c):
            return None, self.control_for(c)[1]
        if h["kind"] != "local" and body.get("lease") != h["lease"]:
            return None, (409, "conflict", "That is not the current lease")
        return h, None

    def renew(self, body, c):
        bad = self.fields(body, ("lease",))
        if bad:
            return None, bad
        h, bad = self.holder_with_lease(body, c)
        if bad:
            return None, bad
        if h["kind"] == "local":
            return None, (409, "conflict", "local control has no lease")
        h["received"] = self.now()
        h["until"] = h["received"] + h["leaseSec"]
        return self.view(True), None

    def handover(self, body, c):
        bad = self.fields(body, ("lease", "to", "withinSec", "reason"))
        if bad:
            return None, bad
        _, bad = self.holder_with_lease(body, c)
        if bad:
            return None, bad
        to = body.get("to")
        if not isinstance(to, dict) or set(to) != {"kind", "principal"}:
            return None, (400, "invalid-request", "to needs kind and principal")
        kind, principal = to["kind"], to["principal"]
        if kind not in ("remote", "fleet", "autonomy") or not isinstance(principal, str) or not 1 <= len(principal) <= 256:
            return None, (400, "invalid-request", "to.kind must be remote, fleet or autonomy, with a principal")
        within = body.get("withinSec", OFFER_DEFAULT)
        if not isinstance(within, int) or isinstance(within, bool) or not 1 <= within <= OFFER_MAX:
            return None, (400, "invalid-request", "withinSec must be 1 to 300")
        self.offer = {"kind": kind, "principal": principal, "until": self.now() + within}
        log(f"HEART control    the holder offers control to {principal} ({kind}) for {within} s")
        return self.view(True), None

    def release(self, body, c):
        bad = self.fields(body, ("lease", "reason"))
        if bad:
            return None, bad
        _, bad = self.holder_with_lease(body, c)
        if bad:
            return None, bad
        self.holder, self.offer = None, None
        self.epoch += 1
        self.h.rover.control_changed()
        self.h.record("system.authority.released", "system", "info", "Control released")
        log(f"HEART control    released by {c.principal or 'the person at the rover'}: nobody holds control")
        return self.view(True), None

    def reclaim(self, body, c):
        bad = self.fields(body, ("reason",))
        if bad:
            return None, bad
        if not (c.local and c.kind == "human"):
            return None, (403, "capability-not-allowed", "Only a person at the rover can reclaim control: its test "
                                                         "port (the local interface, heart.sock)")
        self.reclaim_now("the local interface")
        return self.view(True), None

    def reclaim_now(self, how):
        """A person at the rover takes control at once from any holder, without the old holder's link-loss policy."""
        old = self.holder["kind"] if self.holder and self.alive(self.holder) else None
        self.epoch += 1
        t = self.now()
        self.holder = {"kind": "local", "principal": None, "caller": "human", "lease": None, "leaseSec": 0.0,
                       "received": t, "until": t, "since": t, "epoch": self.epoch}
        self.offer = None
        self.h.rover.control_changed()
        for m in list(self.h.missions.values()):      # a reclaim at the machine pauses a running mission (26.5)
            if m["status"] == "running":
                self.h.mission_pause(m, "A person at the rover took control (reclaim)")
        self.h.record("system.authority.reclaimed", "system", "warning", "A person at the rover took control"
                      + (f" from the {old} holder" if old else ""))
        self.h.resolve_code("connectivity.control-lost")
        log(f"HEART control    reclaimed by a person at the rover ({how})"
            + (f": the {old} holder lost control at once, without its link-loss policy" if old else ""))

    def stop_autonomy(self):
        """Stop ends an autonomy lease at once, with its policy (13.2 rule 24.9)."""
        h = self.holder
        if h and h["kind"] == "autonomy" and self.alive(h):
            self.lose(h, "Stop ended the rover's own control")


RULES = [
    # code, severity, condition, summary
    ("system.main-function-lost", "critical", lambda r: r.main_job_problem() is not None,
     "The rover cannot drive or do science"),
    ("power.battery-low", "warning", lambda r: r.battery_low, "The battery is low"),
    ("power.survival", "error", lambda r: r.power_mode == "survival", "The rover is in survival mode"),
    ("power.budget-exceeded", "warning", lambda r: r.draw_w() > BUDGET_W, "The rover draws more power than its budget"),
    ("actuators.stalled", "error", lambda r: r.stall_latched, "A wheel motor is stalled"),
    ("connectivity.link-unstable", "warning", lambda r: r.link_weak(), "The prime radio loses frames"),
    ("system.redundancy-switched", "warning", lambda r: r.degraded(), "A unit group runs without a healthy spare"),
    ("sensors.localization-lost", "error", lambda r: r.loc_lost, "The rover no longer knows where it is"),
]

EXPLAIN = {
    "system.main-function-lost": lambda r: r.main_job_problem() or "",
    "power.battery-low": lambda r: f"Battery {r.battery:.1f} %, below {BATTERY_LOW:.0f} %. The panels give "
                                   f"{r.solar_w():.0f} W against a draw of {r.draw_w()} W. The flight software "
                                   f"enters survival mode by itself below {SURVIVAL_AT:.0f} %.",
    "power.survival": lambda r: f"Battery {r.battery:.0f} %: the flight software keeps only the computers, heaters and "
                                "radio. Nothing moves until it has charged.",
    "power.budget-exceeded": lambda r: f"The rover draws {r.draw_w()} W, over its {BUDGET_W} W budget. Shedding a load "
                                       "(POST /heart/v1/power/loads/{id}/shed) lowers the draw.",
    "actuators.stalled": lambda r: "The right-middle wheel motor draws 3.8 A and does not turn. Its controller cut it, "
                                   "and the flight software stopped the drive by itself. A hot or blocked motor often "
                                   "turns again once it has cooled.",
    "connectivity.link-unstable": lambda r: "Radio A, the prime X-band radio, loses frames: its power amplifier "
                                            "is weak. Radio B, the spare, is healthy. Switching to it is hazardous "
                                            "(POST /heart/v1/redundancy/radio-b/switch-to): across the light delay it "
                                            "is a pre-approved step of a mission, which two people approve.",
    "system.redundancy-switched": lambda r: "A unit group runs without a healthy spare behind it: "
                                            + ", ".join(f"{u['group']} on {u['id']}" for u in r.units.values()
                                                        if u["role"] == "prime" and r.no_spare(u["group"]))
                                            + ". One more fault there and the rover has no backup.",
    "sensors.localization-lost": lambda r: "Visual odometry lost the rover (wheel slip on sand, or a bad image "
                                           "match). The flight software refuses every drive until it finds itself or "
                                           "a person resets its localisation (hazardous: arm, then fire).",
}


def hazard_spec(a):
    """What a hazardous Action needs: approvals, qualifications and preconditions, from its capability or its
    operation."""
    if a.get("capability"):
        return CAPS.get(a["capability"]) or {}
    op = a.get("operation") or ""
    if op.startswith("POST /heart/v1/redundancy/"):
        return {"approvalsRequired": 2, "requiresQualification": ["rover-systems"]}
    return {}


class Heart:
    """Minimum Tending (notice, change status, raise, explain, escalate), the gate for requests, control authority,
    missions, the safety module and the machine modules. No network or model is needed for any of it."""

    def __init__(self, rover, site, link):
        self.rover, self.site, self.link = rover, site, link
        self.lock = threading.RLock()
        self.sequence, self.status, self.alerts, self.since = 0, "unknown", [], {}
        self.keys = {name: secrets.token_urlsafe(18) for name in CALLERS}
        self.heart_stop = None                # the last stop HEART asked for (safety module)
        self.actions = []                     # every Action, newest last
        self.events, self.event_seq = [], 0   # Rhythm events, newest last
        self.auth = Authority(self)
        self.missions, self.missions_file = {}, None
        self.permits = {}                     # module permits: lockouts and tags placed through HEART
        self.max, self.stopped_at, self.stop_reason = PROMISED_LEVEL, None, None
        self.in_contact = None
        rover.still_allowed = self.auth.control_still

    # ---- noticing

    def tend(self, t):
        with self.lock:
            self.sequence += 1
            self.link_tick()
            for code, severity, cond, summary in RULES:
                hit = cond(self.rover)
                # A condition must hold for 5 rover seconds before it is raised: one odd reading is not a fault.
                prev = self.since.get(code)
                self.since[code] = (t if prev is None else prev) if hit else None
                held = hit and t - self.since[code] >= 5
                open_ = self.open_alert(code)
                if held and open_ is None:
                    self.raise_now(code, severity, summary, EXPLAIN[code](self.rover))
                elif not hit and open_ is not None:
                    self.resolve_code(code)
            self.update_status()
            for a in self.actions:
                if a["status"] == "awaiting-approval" and a["_expires"] < now():
                    self.mark(a, "expired", error="expired: nobody approved it in time")
                    log(f"HEART action     {a.get('capability') or a.get('operation')} expired: nobody approved it")
            self.hazard_tick()
            self.mission_tick()

    def link_tick(self):
        """A pass begins or ends. At loss of signal the approved timeline goes on, as the autonomy holder's policy
        says (continue-mission, 13.2 rule 26.6); a remote lease simply stops being renewed and runs out by itself."""
        c = self.link.contact()
        self.rover.transmitting = c
        if c == self.in_contact:
            return
        first, self.in_contact = self.in_contact is None, c
        if first and c:
            return
        running = [m for m in self.missions.values() if m["status"] == "running"]
        if c:
            self.record("comm.pass.started", "domain", "info", "A ground station sees the rover: a pass begins")
            log(f"link: {met()} ACQUISITION OF SIGNAL: a pass begins. What the rover says now reaches Earth in "
                f"{self.link.delay / 60:g} min")
            return
        nxt = self.link.next_pass()
        self.record("comm.pass.ended", "domain", "info", "Loss of signal: no station sees the rover until the next "
                    "pass", attributes={"nextPass": utc(nxt) if nxt else None})
        log(f"link: {met()} LOSS OF SIGNAL: no station sees the rover"
            + (f" until {met(nxt)}" if nxt else "") + ". Nothing the ground sends arrives now")
        for m in running:
            policy = self.auth.policy("autonomy")
            if policy == "continue-mission" and self.locked_out():
                policy = "hold"                      # a lockout turns a policy that moves the rover into hold (27.9)
            if policy == "continue-mission":
                self.record("tending.mission.link-lost", "tending", "info", f"No contact: the mission goes on "
                            f"(continue-mission): {m['title']}", attributes={"mission": m["id"]})
                log(f"HEART mission    no contact: {m['title']!r} goes on, as approved (autonomy onLinkLoss "
                    "continue-mission). It reports what happened at the next pass")
            else:
                self.mission_pause(m, f"No contact, and the autonomy link-loss policy is {policy}")
                self.rover.apply_policy(policy)

    def open_alert(self, code):
        return next((a for a in self.alerts if a["code"] == code and a["status"] != "resolved"), None)

    def update_status(self):
        sev = {a["severity"] for a in self.alerts if a["status"] != "resolved"}
        self.status = "failing" if "critical" in sev else "degraded" if sev else "healthy"

    def raise_now(self, code, severity, summary, explanation):
        if self.open_alert(code):
            return
        a = {"id": str(uuid.uuid4()), "code": code, "severity": severity, "status": "open", "detectedAt": utc(),
             "summary": summary, "explanation": explanation, "_t": now()}
        self.alerts = (self.alerts + [a])[-100:]
        self.escalate(a)
        self.update_status()
        if severity == "critical":          # the black box keeps what happened (13.2 rule 27.7)
            self.freeze_now(f"critical alert {code}", "HEART")

    def resolve_code(self, code):
        a = self.open_alert(code)
        if a:
            a.update(status="resolved", resolvedAt=utc(), _rt=now())
            log(f"HEART resolved   {code}: {a['summary'].lower()}")
            self.update_status()

    def escalate(self, a):
        """CHANGE for a product: the mission team's alert channel. Here: the console. Out of a pass the ground hears
        it only at the next pass."""
        a["status"] = "escalated"
        log(f"HEART {a['severity']:8} {a['code']}: {a['summary']}. {a['explanation']}"
            + ("" if self.link.contact() else " (no contact: the ground hears it at the next pass)"))

    def record(self, name, category, severity, summary, privacy="internal", attributes=None):
        self.event_seq += 1
        e = {"sequence": self.event_seq, "name": name, "category": category, "severity": severity, "summary": summary,
             "attributes": {"at": utc(ms=True), **(attributes or {})}, "_privacy": privacy}
        self.events = (self.events + [e])[-400:]

    # ---- the gate

    def chosen_id(self, body):
        """The Action id the client chose (6.3 rule 1): (id or None, refusal or None)."""
        aid = body.get("actionId")
        if aid is None:
            return None, None
        if not isinstance(aid, str) or not UUID_RE.match(aid):
            return None, (400, "invalid-request", "actionId must be a UUID, in lower case")
        if any(x["id"] == aid for x in self.actions):
            return None, (409, "conflict", "That actionId has been used")
        return aid, None

    def new_action(self, caller, what, args, physical, risk, op=False, valid_until=None, aid=None):
        aid = aid or str(uuid.uuid4())
        a = {"id": aid, "status": "running", "risk": risk, "createdAt": utc(), "updatedAt": utc(),
             "initiator": {"kind": caller.kind, "id": caller.principal or "test-port"}, "arguments": args,
             "physical": physical, ("operation" if op else "capability"): what, "_caller": caller,
             "_expires": now() + APPROVAL_TIMEOUT, "stages": [],
             "digest": hashlib.sha256(canonical({"system": SYSTEM_ID, "id": aid, "operation": what,
                                                 "arguments": args, "physical": physical}).encode()).hexdigest()}
        if valid_until is not None:                # it is never carried out later (6.3 rule 7)
            a["validUntil"], a["_valid_until"] = utc(valid_until, ms=True), valid_until
        self.actions = (self.actions + [a])[-500:]
        return a

    @staticmethod
    def mark(a, status, code=None, **fields):
        """Sets an Action's status, and records the stage it means (6.3 rule 8): accepted (checked and gated),
        started (sent to the flight software), completed or failed (with the problem code that ended it), each with
        its time. It follows the reference implementation (heart-core-rs, crates/heart-core/src/timing.rs)."""
        a.update(status=status, updatedAt=utc(), **fields)
        at, have = utc(ms=True), {x["stage"] for x in a.setdefault("stages", [])}
        for stage in STAGE_OF.get(status, ()):
            if stage in have:
                continue
            e = {"stage": stage, "at": at}
            if stage == "failed":
                c = code or (re.match(r"^([a-z][a-z-]*): ", a.get("error") or "") or [None, None])[1]
                if c:
                    e["code"] = c
            a["stages"].append(e)

    @staticmethod
    def request_times(until, not_before):
        """Heart-Valid-Until and Heart-Not-Before on a changing request (6.3 rule 7): 409 expired after the first, 409
        conflict (with Retry-After) before the second. None when it may go on. This simulator trusts its clock."""
        t = now()
        if until is not None and t >= until:
            return 409, "expired", "The request arrived after its Heart-Valid-Until: nothing was done"
        if not_before is not None and t < not_before:
            return 409, "conflict", "Not before Heart-Not-Before: send it again then", {
                "Retry-After": str(max(1, math.ceil(not_before - t)))}
        return None

    @staticmethod
    def needs_time(valid_until, hazardous=False):
        """expiringCommands physical (Part 8, Section 3 rule 2.4): every physical request carries Heart-Valid-Until,
        at most maxValidSec after its arrival, plus armWindowSec for a hazardous one. None, or the refusal."""
        ahead = MAX_VALID_SEC + (ARM_WINDOW if hazardous else 0)
        if valid_until is None:
            return 400, "invalid-request", ("A physical command must carry Heart-Valid-Until (the space profile: "
                                            f"expiringCommands physical), at most {MAX_VALID_SEC} s ahead"
                                            + (f", {ahead} s for a hazardous one" if hazardous else ""))
        if valid_until > now() + ahead:
            return 400, "invalid-request", (f"Heart-Valid-Until may be at most {MAX_VALID_SEC} s ahead on this rover "
                                            "(limits.maxValidSec)" + (f"; {ahead} s for a hazardous command, with "
                                                                      "armWindowSec" if hazardous else ""))
        return None

    def wait_for_person(self, a, why):
        code = a["digest"][:6].upper()
        if (a.get("operation") or "").startswith("DELETE /heart/v1/permits/"):
            who = a["initiator"]["id"]
            how = (f"Only {who}, who placed it, removes it: their proof of presence for code {code} arms it for "
                   f"{ARM_WINDOW} s, and they fire it with fresh proof (in this simulator: echo {who} <id> > "
                   "presence.press).")
        elif a["risk"] == "hazardous":
            spec = hazard_spec(a)
            two = spec.get("approvalsRequired", 1) == 2
            quals = spec.get("requiresQualification")
            how = (f"{'Two different people' if two else 'A person'}"
                   f"{' with the ' + ', '.join(quals) + ' qualification' if quals else ''}, not the one who asked, "
                   f"{'approve' if two else 'approves'} code {code} with proof of presence. That arms it for "
                   f"{ARM_WINDOW} s; {'the second approver' if two else 'the approver'} then fires it with fresh proof "
                   "(in this simulator: echo <name> <id> > presence.press).")
        else:
            how = (f"A second person, not the one who asked, approves code {code} with proof of presence (in this "
                   "simulator: echo <name> <id> > presence.press, with name owner, flight-director, planner or "
                   "systems).")
        a.update(status="awaiting-approval", expiresAt=utc(a["_expires"]), explanation=f"{why} {how}")
        log(f"HEART waiting    {a.get('capability') or a.get('operation')} {json.dumps(a['arguments'])}: {why} {how}")

    @staticmethod
    def presence_refusal(body):
        if "presence" in body and "actionId" not in body:
            return 400, "invalid-request", "presence needs actionId"
        if "presence" in body:
            return 403, "presence-invalid", ("This simulator verifies no passkeys: a person approves with "
                                             "echo <name> <id> > presence.press in its working folder")
        return None

    def invoke(self, caller, cap, body, valid_until=None, not_before=None):
        """POST /heart/v1/capabilities/{cap}/invoke. Returns (status, kind, payload). valid_until and not_before: the
        request's Heart-Valid-Until and Heart-Not-Before, as rover seconds since the epoch."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            who = caller.principal or "the test port"
            bad = self.request_times(valid_until, not_before)
            if bad:
                log(f"HEART refused    {cap} from {who}: {bad[0]} {bad[1]} (it arrived after its Heart-Valid-Until"
                    f" {utc(valid_until) if valid_until else ''}: nothing was done)")
                return bad[0], "problem", bad[1:]
            if cap not in CAPS:
                return 403, "problem", ("capability-not-allowed", "This rover offers " + ", ".join(CAPS) + " only")
            extra = set(body) - {"arguments", "reason", "actionId", "presence", "dryRun"}
            args = body.get("arguments")
            if extra or not isinstance(args, dict):
                return 400, "problem", ("invalid-request", "The body is {\"arguments\": {...}}")
            bad = self.bad_arguments(cap, args)
            if bad:
                return bad[0], "problem", bad[1:]
            spec = CAPS[cap]
            bad = self.lockout_refusal()             # every physical request, before anyone is asked (13.2 rule 27.9)
            if bad:
                log(f"HEART refused    {cap} from {who}: 409 locked-out")
                return bad[0], "problem", bad[1:]
            # Control first, before anyone is asked to approve (13.2 rule 24.1).
            epoch = None
            if spec.get("needsAuthority"):
                epoch, bad = self.auth.control_for(caller)
                if bad:
                    log(f"HEART refused    {cap} from {who}: 409 not-control-holder")
                    return bad[0], "problem", bad[1:]
            risk = spec["risk"]
            # Every physical request carries Heart-Valid-Until (expiringCommands physical).
            bad = self.needs_time(valid_until, risk == "hazardous")
            if bad:
                log(f"HEART refused    {cap} from {who}: 400 invalid-request ({bad[2]})")
                return bad[0], "problem", bad[1:]
            why = self.cap_guard(cap, args)
            if why:
                log(f"HEART refused    {cap} from {who}: 409 guard-failed ({why})")
                return 409, "problem", ("guard-failed", why)
            if risk == "hazardous" and caller.kind == "rule":
                log(f"HEART refused    {cap} from {who}: 403 capability-not-allowed (a hazardous command is never "
                    "automatic)")
                return 403, "problem", ("capability-not-allowed", "A hazardous command is never automatic: a rule, "
                                                                  "Playbook, allowlist entry or schedule never reaches "
                                                                  "it. A person must ask.")
            bad = self.qualified(spec, caller) or self.presence_refusal(body)
            if bad:
                log(f"HEART refused    {cap} from {who}: {bad[0]} {bad[1]}")
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]
            a = self.new_action(caller, cap, args, True, risk, valid_until=valid_until, aid=aid)
            a["_epoch"] = epoch
            if risk == "hazardous":
                if caller.local:              # at the rover: the person's own request carries its proof
                    return self.begin_arm(a, "test-port")
                self.wait_for_person(a, "Hazardous: it cannot be undone.")
                return 202, "heart.action", a
            if caller.local:
                a["explanation"] = "From the test port at the rover: a person there."
                return self.carry_out(a)
            self.wait_for_person(a, "Physical: a second person checks every command the ground sends.")
            return 202, "heart.action", a

    def bad_arguments(self, cap, args):
        """The capability's arguments checked against its inputSchema. None, or (status, code, detail)."""
        if not isinstance(args, dict):
            return 400, "invalid-request", "arguments must be an object"
        want = {"rover.drive": ("to", list(PLACES)), "rover.arm": ("position", ["deployed", "stowed"]),
                "rover.sample": ("target", list(ROCKS)), "rover.comm": ("window", None),
                "rover.pyro": ("device", ["sample-tube-seal"])}.get(cap)
        if want is None:
            return None if not args else (400, "invalid-request", f"{cap} takes no arguments")
        key, allowed = want
        v = args.get(key)
        if set(args) != {key} or not isinstance(v, str) or (allowed and v not in allowed) or not 1 <= len(v) <= 64:
            return 400, "invalid-request", (f"arguments.{key} is " + (" or ".join(allowed) if allowed
                                                                       else "text of 1 to 64 characters"))
        return None

    def cap_guard(self, cap, args):
        """The flight software's own refusal of a command, before anything is sent. None when it may go on."""
        r = self.rover
        if cap == "rover.leave-safe-mode":
            return None if r.safe_mode else "The rover is not in safe mode"
        why = r.guard("move" if cap == "rover.drive" else "other")
        if why:
            return why
        busy = r.path or r.arm_busy > 0 or r.drill_left > 0
        if cap == "rover.drive" and (r.arm != "stowed" or r.arm_busy > 0):
            return "The arm is not stowed: the flight software never drives with the arm out"
        if cap == "rover.drive" and r.drill_left > 0:
            return "The drill is working"
        if cap in ("rover.arm", "rover.pyro") and r.path:
            return "The rover is driving: the arm moves only while it stands still"
        if cap == "rover.sample":
            if busy:
                return "The rover is busy: driving or moving its arm"
            if r.arm != "deployed":
                return "The arm is not deployed"
            if r.place != args["target"]:
                return f"The rover is not at {args['target']}: it is at {r.where()}"
        return None

    def carry_out(self, a, caller=None):
        """Just before a command is sent: its Heart-Valid-Until (6.3 rule 7.1), a lockout (13.2 rule 27.9), control
        again (rule 24.1), then the flight software's own guard. A mission's step stays running until its effect is
        reached. caller: who must hold control, if not the one who asked (a mission, for a pre-approved step)."""
        c, r, args, cap = caller or a["_caller"], self.rover, a["arguments"], a["capability"]
        if a.get("_valid_until") is not None and now() >= a["_valid_until"]:
            self.mark(a, "expired", error="expired: its Heart-Valid-Until passed before it could be carried out. "
                                          "Nothing was sent.")
            log(f"HEART refused    {cap} {json.dumps(args)} just before it was sent: 409 expired (valid until "
                f"{a['validUntil']}; never run late)")
            return 409, "problem", ("expired", a["error"][len("expired: "):])
        bad = self.lockout_refusal()                 # a lockout may have come while it waited
        if bad:
            self.mark(a, "failed", error=f"locked-out: {bad[2]} Nothing was sent.")
            log(f"HEART refused    {cap} {json.dumps(args)} just before it was sent: 409 locked-out")
            return bad[0], "problem", bad[1:]
        if CAPS[cap].get("needsAuthority") and not (self.auth.control_still(a["_epoch"]) and self.auth.is_holder(c)):
            self.mark(a, "failed", error="not-control-holder: control changed hands, or its lease ended, before this "
                                         "could run")
            log(f"HEART refused    {cap} from {c.principal or 'the test port'} just before it ran: not-control-holder")
            return 409, "problem", ("not-control-holder", a["error"])
        why = self.cap_guard(cap, args)
        if why:
            self.mark(a, "failed", error=f"guard-failed: {why}")
            log(f"HEART refused    {cap} {json.dumps(args)} just before it was sent: 409 guard-failed ({why})")
            return 409, "problem", ("guard-failed", why)
        before = {"mode": r.mode, "place": r.place, "arm": r.arm}
        if cap == "rover.drive":
            r.drive(args["to"], a["_epoch"])
        elif cap == "rover.arm":
            r.set_arm(args["position"])
        elif cap == "rover.sample":
            a["_samples"] = len(r.samples)
            r.sample(args["target"])
        elif cap == "rover.comm":
            r.point_antenna(args["window"])
        elif cap == "rover.pyro":
            log("rover: (flight software) the pyrotechnic sample-tube seal is fired: the tube is sealed for good")
        else:
            ok, said = r.leave_safe_mode()
            if not ok:
                self.mark(a, "failed", error=f"guard-failed: {said}")
                return 409, "problem", ("guard-failed", said)
            log(f"rover: (flight software) {said}")
        after = {"mode": r.mode, "arm": r.arm_target}
        until_done = "missionId" in a and "step" not in a and cap in ("rover.drive", "rover.arm", "rover.sample",
                                                                      "rover.comm")
        self.mark(a, "running" if until_done else "succeeded", result={"before": before, "after": after})
        return 200, "heart.action", a

    # ---- hazardous Actions (API Standard 6.3 rule 6; Part 6, Section 9.3)

    def read(self, signal):
        """The value a check reads now, straight from the rover. None: it cannot be read."""
        r, name = self.rover, signal.rsplit(".", 1)[-1]
        if not signal.startswith(SYSTEM_ID + "."):
            return None
        b = r.units["radio-b"]
        return {"speed_mps": round(r.speed, 3), "battery_pct": round(r.battery, 1),
                "arm_deployed": int(r.arm == "deployed" or r.arm_busy > 0), "tilt_deg": r.tilt,
                "in_contact": int(self.link.contact()),
                "radio_b_healthy": int(b["status"] == "healthy" and not b["isolated"])}.get(name)

    def check_holds(self, c):
        v = self.read(c["signal"])
        return None if v is None else OPS[c["op"]](v, c["value"])

    def failed_checks(self, checks, read=None):
        """The checks that do not hold, each read now (or by read()); one that cannot be read fails."""
        out = []
        for c in checks or []:
            v = (read or self.read)(c["signal"])
            if v is None or not OPS[c["op"]](v, c["value"]):
                out.append(f"{c['signal'].rsplit('.', 1)[-1]} {c['op']} {c['value']:g} (read: "
                           f"{'nothing, it cannot be read' if v is None else v})")
        return out

    @staticmethod
    def check_problem(c):
        """None if c is a check this rover can read (signal, op, value), or what is wrong with it."""
        if not (isinstance(c, dict) and set(c) == {"signal", "op", "value"} and c["op"] in OPS and number(c["value"])
                and isinstance(c["signal"], str) and c["signal"].startswith(SYSTEM_ID + ".")
                and c["signal"].rsplit(".", 1)[1] in READABLE):
            return f"a check is {{signal, op, value}} on one of {', '.join(sorted(READABLE))}"
        return None

    @staticmethod
    def qualified(spec, caller):
        for q in spec.get("requiresQualification", []):
            if q not in caller.quals:
                return 403, "not-qualified", (f"This needs the {q} qualification, and the token of "
                                              f"{caller.principal or 'the test port'} does not carry it (heart_qual)")
        return None

    @staticmethod
    def target_hazardous(target):
        """True for a target that is always hazardous: no allowlist entry may name it (6.3 rule 6.1)."""
        if " /" in target:
            method, path = target.split(" ", 1)
            parts = path.split("/")
            return (path.startswith("/heart/v1/safety/release") or path.endswith("/execute")
                    or (method == "DELETE" and path.startswith("/heart/v1/permits/"))
                    or (method == "POST" and len(parts) == 6 and parts[1:4] == ["heart", "v1", "redundancy"])
                    or target == REDUNDANCY_OP or target == LOCALIZATION_RESET)
        spec = CAPS.get(target)
        return bool(spec) and spec["risk"] == "hazardous"

    def arm_checks(self, a):
        """What must hold to arm or fire, each read now; a value that cannot be read fails. ([failed], code). The
        target's own preconditions, and a mission step's own (a["_pre"], 13.2 rule 26.1)."""
        op = a.get("operation") or ""
        if op == RELEASE_OP:
            why = self.release_refusal()
            return ([why], "conflict") if why else ([], None)
        failed = []
        if op.startswith("POST /heart/v1/redundancy/"):
            unit = op.split("/")[4]
            u = self.rover.units.get(unit)
            if op.endswith("/switch-to") and (u is None or u["status"] != "healthy" or u["isolated"]):
                failed.append(f"{unit} is not a healthy, powered unit")
        failed += self.failed_checks(hazard_spec(a).get("preconditions", []))
        if op == LOCALIZATION_RESET and self.rover.speed > 0:
            failed.append(f"speed_mps == 0 (read: {self.rover.speed:.3f})")
        failed += self.failed_checks(a.get("_pre"))
        return (failed, "precondition-failed") if failed else ([], None)

    def would_send(self, a):
        op = a.get("operation") or ""
        if op == RELEASE_OP:
            return {"to": "flight software", "release": f"the category {(self.heart_stop or {}).get('category')} "
                                                        "stop HEART asked for"}
        if op == LOCALIZATION_RESET:
            return {"to": "flight software", "reset": "start visual odometry again from the last good image"}
        if op.startswith("POST /heart/v1/redundancy/"):
            return {"to": "flight software", "unit": op.split("/")[4], "op": op.split("/")[5]}
        if op.startswith("DELETE /heart/v1/permits/"):
            return {"to": "permits", "remove": op.rsplit("/", 1)[1]}
        return {"to": "flight software", "pyro": a["arguments"]["device"], "fire": True}

    def begin_arm(self, a, by):
        """Approval with proof of presence arms a hazardous Action: its checks are read now, then it waits to be
        fired by the same person, until armedUntil. Nothing is sent yet."""
        what = a.get("capability") or a.get("operation")
        failed, code = self.arm_checks(a)
        if failed:
            self.mark(a, "refused", error=f"{code}: {'; '.join(failed)}. Not armed.")
            a.pop("expiresAt", None)
            log(f"HEART refused    {what}: not armed, 409 {code}: {'; '.join(failed)}")
            return 409, "problem", (code, f"Not armed: {'; '.join(failed)}")
        until = now() + ARM_WINDOW
        self.mark(a, "armed", armedUntil=utc(until, ms=True), wouldSend=self.would_send(a))
        a.pop("expiresAt", None)
        a["_armed_until"], a["_armed_by"] = until, by
        self.record("tending.action.armed", "tending", "warning", f"A hazardous Action is armed for {ARM_WINDOW} s: "
                    f"{what}", attributes={"action": a["id"], "armedBy": by})
        log(f"HEART ARMED      {what} {json.dumps(a['arguments'])}: armed for {ARM_WINDOW} s. Would send "
            f"{json.dumps(a['wouldSend'])}. Only {by} may fire it, with fresh proof: POST /heart/v1/actions/{a['id']}"
            "/execute")
        return 202, "heart.action", a

    def hazard_tick(self):
        """An armed Action whose window ended lapses: nothing is sent."""
        t = now()
        for a in self.actions:
            if a["status"] == "armed" and t >= a["_armed_until"]:
                self.mark(a, "expired", code="arm-expired", error="The arm window ended before it was fired: "
                                                                  "nothing was sent")
                a["_lapsed"] = True
                what = a.get("capability") or a.get("operation")
                self.record("tending.action.arm-expired", "tending", "info", f"An armed hazardous Action was not "
                            f"fired in time: {what}", attributes={"action": a["id"]})
                log(f"HEART lapsed     {what}: not fired within {ARM_WINDOW} s. Nothing was sent; it would need a new "
                    "request and new approvals")

    def approve_hazardous(self, a, person):
        """A person's approval with proof of presence: qualification, never the one who asked, two different people
        where two are needed. The last approval arms it."""
        spec, what, who = hazard_spec(a), a.get("capability") or a.get("operation"), person.principal
        bad = self.qualified(spec, person)
        if (a.get("operation") or "").startswith("DELETE /heart/v1/permits/"):
            if who != a["initiator"]["id"]:         # only the placer, with their own proof (13.2 rule 27.9)
                bad = 403, "capability-not-allowed", "Only the person who placed the lockout may remove it"
        elif not bad and who == a["initiator"]["id"]:
            bad = 403, "capability-not-allowed", "The one who asked never approves their own request"
        approvals = a.get("approvals", [])
        if not bad and any(x["by"] == who for x in approvals):
            bad = 403, "capability-not-allowed", "The two approvals must come from two different people"
        if bad:
            log(f"HEART refused    approval of {what} by {who}: {bad[0]} {bad[1]} ({bad[2]})")
            return bad[0], "problem", bad[1:]
        a["approvals"] = approvals + [{"by": who, "at": utc()}]
        need = spec.get("approvalsRequired", 1)
        if len(a["approvals"]) < need:
            a["updatedAt"] = utc()
            log(f"HEART approval   {what}: {who} approved with proof of presence (1 of {need}). Waiting for a second, "
                "different person")
            return 202, "heart.action", a
        a["decision"] = {"decision": "approve", "at": utc(), "by": who, "presenceMethod": "webauthn"}
        log(f"HEART approval   {what}: {who} approved with proof of presence"
            + (f" ({len(a['approvals'])} of {need}: two different people)" if need > 1 else ""))
        return self.begin_arm(a, who)

    def execute(self, caller, aid, body, proved=False):
        """POST /heart/v1/actions/{id}/execute: fire an armed hazardous Action, by the person who armed it, with fresh
        proof of presence, before armedUntil. proved: the proof was checked (the simulator's presence.press)."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            a = next((x for x in self.actions if x["id"] == aid), None)
            if a is None:
                return 404, "problem", ("not-found", "No such Action")
            if set(body) - {"presence", "reason"}:
                return 400, "problem", ("invalid-request", "execute takes presence (and a reason)")
            what, who = a.get("capability") or a.get("operation"), "test-port" if caller.local else caller.principal
            if a.get("_lapsed"):
                log(f"HEART refused    firing {what} by {who}: 409 arm-expired (its window ended at {a['armedUntil']})")
                return 409, "problem", ("arm-expired", f"The arm window ended at {a['armedUntil']}: nothing was sent. "
                                                       "Ask again: a new request, new approvals.")
            if a["status"] != "armed":
                return 409, "problem", ("conflict", f"The Action is {a['status']}, not armed")
            if who != a["_armed_by"]:
                log(f"HEART refused    firing {what} by {who}: 403 capability-not-allowed (only {a['_armed_by']}, who "
                    "armed it, may fire it)")
                return 403, "problem", ("capability-not-allowed", "Only the person who armed it may fire it (with two "
                                                                  "approvals, the second approver)")
            bad = self.qualified(hazard_spec(a), caller)
            if bad:
                return bad[0], "problem", bad[1:]
            if not proved and not caller.local:
                if "presence" not in body:
                    return 403, "problem", ("presence-required", "Firing needs fresh proof of presence for this "
                                                                 f"Action's digest (in this simulator: echo {who} "
                                                                 f"{aid} > presence.press)")
                return 403, "problem", ("presence-invalid", f"This simulator verifies no passkeys: echo {who} {aid} > "
                                                            "presence.press")
            failed, code = self.arm_checks(a)          # read again, now
            if failed:
                self.mark(a, "failed", error=f"{code}: {'; '.join(failed)}. Nothing was sent.")
                log(f"HEART refused    firing {what} by {who}: 409 {code}: {'; '.join(failed)}. Nothing was sent")
                return 409, "problem", (code, '; '.join(failed))
            if a.get("_valid_until") is not None and now() >= a["_valid_until"]:
                self.mark(a, "expired", error="expired: its Heart-Valid-Until passed before it was fired. Nothing was "
                                              "sent.")
                return 409, "problem", ("expired", "Its Heart-Valid-Until passed before it was fired")
            self.mark(a, "running")
            log(f"HEART FIRED      {what} {json.dumps(a['arguments'])} by {who}, with fresh proof of presence")
            if a.get("operation") == RELEASE_OP:
                return self.release_now(a, who)
            if "_run" in a:
                return self.run_waiting(a)
            return self.carry_out(a)

    def presence_press(self, text):
        """The simulator's stand-in for one named person's proof of presence (a passkey tap on the ground): it fires
        an Action that person armed, approves a hazardous one, or approves any other that waits for a second person.
        "name <id>" names the Action; with no id, the newest that fits."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            name, _, aid = text.partition(" ")
            aid = aid.strip()
            person = PEOPLE.get(name)
            if person is None:
                log(f"presence.press: who? Write owner, flight-director, planner or systems (not {name[:20]!r})")
                return None
            mine = [x for x in self.actions if not aid or x["id"] == aid]
            armed = next((x for x in reversed(mine) if x["status"] == "armed" and x["_armed_by"] == name), None)
            if armed:
                return self.execute(person, armed["id"], {}, proved=True)
            late = next((x for x in reversed(mine) if x.get("_lapsed") and x["_armed_by"] == name and aid), None)
            if late:
                return self.execute(person, late["id"], {}, proved=True)
            waiting = next((x for x in reversed(mine) if x["status"] == "awaiting-approval"), None)
            if waiting is None:
                log(f"presence.press ({name}): nothing waits for {name}" + (f" with id {aid[:8]}..." if aid else ""))
                return None
            if waiting.get("step"):
                return self.approve_step(waiting, person)
            if waiting["risk"] == "hazardous":
                return self.approve_hazardous(waiting, person)
            return self.approve_now(waiting, person)

    def approve_now(self, a, person):
        """A second person's approval with proof of presence of an Action that is not hazardous: it runs now."""
        what = a.get("capability") or a.get("operation")
        if person.principal == a["initiator"]["id"]:
            log(f"HEART refused    approval of {what} by {person.principal}: 403 capability-not-allowed (the one who "
                "asked never approves their own request)")
            return 403, "problem", ("capability-not-allowed", "The one who asked never approves their own request")
        self.mark(a, "approved", decision={"decision": "approve", "at": utc(), "by": person.principal,
                                           "presenceMethod": "webauthn"})
        if what == "POST /heart/v1/authority/claim":
            view, bad = self.auth.claim_run(a["arguments"], a["_caller"])
            if bad:
                self.mark(a, "failed", error=f"{bad[1]}: {bad[2]}")
                log(f"HEART action     claim approved by {person.principal}, but refused when it ran: {bad[1]}")
                return bad[0], "problem", bad[1:]
            self.mark(a, "succeeded", result=view)
            return 200, "heart.action", a
        if what == "PUT /heart/v1/tending/autonomy":
            self.max, self.stopped_at, self.stop_reason = a["arguments"]["max"], None, None
            self.record("tending.started", "tending", "info", "A person started automatic action again")
            self.mark(a, "succeeded", result={"max": self.max, "current": self.current, "mode": "observe"})
            log(f"HEART action     automatic action started again, approved by {person.principal}")
            return 200, "heart.action", a
        if what == "POST /heart/v1/missions":
            m = self.mission_create(a)
            m["_approver"] = person.principal         # a hazardous step's "initiator" for qualifications (6.3 rule 6.7)
            self.mark(a, "succeeded", result=self.mission_view(m, True))
            log(f"HEART mission    {person.principal} approved the whole plan once: {m['title']} ({len(m['steps'])} "
                f"steps, risk {m['risk']}, ends by {m['endsBy']}). Mission {m['id'][:8]}... is approved")
            return 200, "heart.action", a
        if what.startswith("POST /heart/v1/missions/"):
            m = self.missions.get(a.get("missionId"))
            st, kind, out = self.mission_resume(m, a["_caller"]) if m else (404, "problem", ("not-found", "No such mission"))
            if st == 200:
                self.mark(a, "succeeded", result=self.mission_view(m, True))
            else:
                self.mark(a, "failed", error=f"{out[0]}: {out[1]}")
            return st, kind if st != 200 else "heart.action", out if st != 200 else a
        if "_run" in a:
            st, kind, out = self.run_waiting(a)
        else:
            st, kind, out = self.carry_out(a)
        log(f"HEART action     {what} {json.dumps(a['arguments'])} approved by {person.principal}: "
            + ("carried out" if st == 200 else f"refused ({out[0]})"))
        return st, kind, out

    # ---- the safety module (API Standard 13.2 rule 25; Part 6, Section 9.4)

    def safety_data(self, full):
        r, hs = self.rover, self.heart_stop
        heart = bool(hs) and hs["state"] in ("requested", "stopped")
        d = {"stopped": r.safe_mode or heart}
        if not full:
            return d
        limits = [f"{DRIVE_MPS} m/s top speed (the flight software's own limit)",
                  "the arm moves only while the rover stands still"]
        if r.safe_mode:
            limits.append(f"safe mode: nothing moves ({r.safe_why})")
        if r.power_mode == "survival":
            limits.append("survival mode: nothing moves until the battery has charged")
        d.update(estop=False, protectiveStop={"active": r.safe_mode, "source": "the rover's fault protection: safe mode"},
                 limits=limits, category=hs["category"] if heart else 2 if r.safe_mode else None)
        if hs:
            d["heartStop"] = {k: v for k, v in hs.items() if v is not None}
        d["note"] = SAFETY_NOTE
        return d

    def safety_msg(self, full):
        with self.lock:
            return self.envelope("heart.safety", self.safety_data(full), "internal" if full else "public")

    def release_refusal(self):
        """Why a release cannot happen now: HEART never releases the rover's own safe mode."""
        r, hs = self.rover, self.heart_stop
        if r.safe_mode:
            return ("Safe mode is the flight software's own: it is never released through HEART. The flight software "
                    "leaves it when its own checks pass and the ground asks it (rover.leave-safe-mode)")
        if not hs or hs["state"] not in ("requested", "stopped"):
            return "HEART asked for no stop that could be released"
        return None

    def safety_stop(self, caller, body):
        """POST /heart/v1/safety/stop: passed to the flight software at once. No approval, no control, no time limit,
        and it works however unwell the rover is and while automatic action is stopped. A request, not a safety
        function."""
        with self.lock:
            if set(body) - {"category", "reason"}:
                return 400, "problem", ("invalid-request", "Send {\"category\": 0, 1 or 2, \"reason\"}")
            cat = body.get("category", STOP_CATEGORY)   # the profile's stopCategory
            if cat not in (0, 1, 2) or isinstance(cat, bool) or not isinstance(cat, int):
                return 400, "problem", ("invalid-request", "category is 0, 1 or 2 (IEC 60204-1)")
            reason = body.get("reason")
            if reason is not None and (not isinstance(reason, str) or len(reason) > 500):
                return 400, "problem", ("invalid-request", "reason is text of at most 500 characters")
            by, status = caller.principal or "test-port", self.status
            holds = self.auth.is_holder(caller)
            self.heart_stop = {"state": "requested", "category": cat, "by": by, "at": utc(), "reason": reason}
            ok, said = self.rover.safety_stop(cat)
            self.heart_stop.update(state="stopped" if ok else "refused", controller=said[:500])
            self.freeze_now("stop request", by)          # the black box keeps what led to it (13.2 rule 27.7)
            self.record("system.safety.stop-requested", "system", "warning", f"A category {cat} stop was asked of the "
                        f"flight software: {said}", attributes={"category": cat, "by": by, "status": status,
                                                                "holdsControl": holds, "controller": said[:500]})
            log(f"HEART SAFETY     {by} asks the flight software to stop, category {cat}"
                f"{'' if 'category' in body else ' (none named: the profile stopCategory'})"
                f": no approval, {'from the control holder' if holds else 'no control needed'}, HEART {status}. "
                f"The flight software: {said}")
            return 200, "heart.safety", self.safety_msg(True)

    def safety_release(self, caller, body, valid_until=None):
        """POST /heart/v1/safety/release: hazardous. Refused while safe mode holds the rover."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            if set(body) - {"reason", "actionId", "presence"}:
                return 400, "problem", ("invalid-request", "release takes a reason")
            who = caller.principal or "the test port"
            why = self.release_refusal()
            if why:
                log(f"HEART refused    release asked by {who}: 409 conflict ({why})")
                return 409, "problem", ("conflict", why)
            if caller.kind != "human":
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic")
            bad = self.needs_time(valid_until, True) or self.presence_refusal(body) or self.lockout_refusal()
            if bad:
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]
            args = {k: v for k, v in body.items() if k not in ("actionId", "presence")}
            a = self.new_action(caller, RELEASE_OP, args, True, "hazardous", op=True, valid_until=valid_until, aid=aid)
            if caller.local:
                return self.begin_arm(a, "test-port")
            self.wait_for_person(a, "Releasing a stop HEART asked for is hazardous: the rover may move again.")
            return 202, "heart.action", a

    def release_now(self, a, who):
        bad = self.lockout_refusal()                 # a release counts as physical here (13.2 rule 27.9)
        if bad:
            self.mark(a, "failed", error=f"locked-out: {bad[2]} Nothing was sent.")
            log(f"HEART refused    firing the release by {who}: 409 locked-out. Nothing was sent")
            return bad[0], "problem", bad[1:]
        ok, said = self.rover.safety_release()
        if not ok:
            self.mark(a, "failed", error=f"conflict: the flight software did not release: {said}")
            return 409, "problem", ("conflict", f"The flight software did not release: {said}")
        self.heart_stop.update(state="released", controller=said[:500])
        self.record("system.safety.released", "system", "warning", f"A stop HEART asked for was released: {said}",
                    attributes={"by": who})
        self.mark(a, "succeeded", result=self.safety_data(True))
        log(f"HEART SAFETY     the stop HEART asked for is released, fired by {who}. The flight software: {said}")
        return 200, "heart.action", a

    def allowlist_put(self, target):
        """PUT /heart/v1/tending/allowlist/{target}: nothing automatic may reach a hazardous target (6.3 rule 6.1)."""
        if self.target_hazardous(target):
            log(f"HEART refused    an allowlist entry for {target}: 400 invalid-request (hazardous: never automatic)")
            return 400, "problem", ("invalid-request", f"{target} is hazardous: no allowlist entry or "
                                                       "human envelope may name it")
        return 403, "problem", ("capability-not-allowed", "This rover's allowlist was set before launch")

    def claim(self, caller, body):
        """POST /heart/v1/authority/claim. A local claim runs at once; remote, fleet and autonomy are destructive."""
        with self.lock:
            self.auth.tick()
            leased, bad = self.auth.claim_check(body, caller)
            if bad:
                return bad[0], "problem", bad[1:]
            if not leased:
                view, bad = self.auth.claim_run(body, caller)
                return (200, "heart.authority", view) if not bad else (bad[0], "problem", bad[1:])
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]
            args = {k: v for k, v in body.items() if k not in ("actionId", "presence")}
            a = self.new_action(caller, "POST /heart/v1/authority/claim", args, False, "destructive", op=True, aid=aid)
            self.wait_for_person(a, f"Taking {body['kind']} control of the rover is destructive.")
            return 202, "heart.action", a

    def authority_post(self, op, caller, body):
        """renew, handover, release and reclaim: no approval (13.2 rule 24)."""
        with self.lock:
            self.auth.tick()
            fn = {"renew": self.auth.renew, "handover": self.auth.handover, "release": self.auth.release,
                  "reclaim": self.auth.reclaim}[op]
            view, bad = fn(body, caller)
            return (200, "heart.authority", view) if not bad else (bad[0], "problem", bad[1:])

    def stop(self, caller, reason="Stop pressed"):
        """Stop (API Standard 13.4): automatic action stops; nothing waiting may start; the autonomy lease ends with
        its link-loss policy (13.2 rule 24.9). Needs no approval, and works whoever holds control."""
        with self.lock:
            self.auth.tick()
            self.max, self.stopped_at, self.stop_reason = min(self.max, 2), utc(), reason
            for m in list(self.missions.values()):
                if m["status"] == "running":
                    self.mission_pause(m, "Stop paused the mission")
            for a in self.actions:            # a pre-approved step's Action too, approved or not (13.2 rule 26.9.5)
                if a["status"] in ("awaiting-approval", "armed") or (a["status"] == "approved" and a.get("step")):
                    self.mark(a, "cancelled", decision={"decision": "cancel", "at": utc()},
                              error="Stop was pressed before it started")
            self.record("tending.stopped", "tending", "warning", f"Stop: {reason}")
            log(f"HEART STOP       ({caller.principal or 'the test port'}): automatic action stopped")
            self.auth.stop_autonomy()
            return 200, "heart.control", self.control_view(True)

    def put_autonomy(self, caller, body):
        """PUT /heart/v1/tending/autonomy, the small control module (13.2 rule 10, Basic). Lower is Stop; higher, or
        the same while stopped, starts again, which is destructive and waits for a second person."""
        with self.lock:
            m = body.get("max")
            if set(body) - {"max", "reason", "actionId", "presence"} or not isinstance(m, int) or isinstance(m, bool) \
                    or m not in (0, 1, 2, PROMISED_LEVEL):
                return 400, "problem", ("invalid-request", "max is 0, 1 or 2 on this rover")
            if m < self.max or (m == self.max and not self.stopped_at):
                st, kind, out = self.stop(caller, body.get("reason") or "max lowered")
                self.max = m
                return st, kind, self.control_view(True)
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]
            a = self.new_action(caller, "PUT /heart/v1/tending/autonomy", {"max": m}, False, "destructive", op=True,
                                aid=aid)
            self.wait_for_person(a, "Starting automatic action again is destructive.")
            return 202, "heart.action", a

    def decide(self, caller, aid, body):
        """POST /heart/v1/actions/{id}/decision. deny and cancel need no proof and are never refused for their time;
        approve needs proof of presence (here: presence.press)."""
        with self.lock:
            self.hazard_tick()
            a = next((x for x in self.actions if x["id"] == aid), None)
            if a is None:
                return 404, "problem", ("not-found", "No such Action")
            d = body.get("decision")
            if a["status"] == "armed" and d in ("deny", "cancel"):     # disarms it (6.3 rule 6.3)
                self.mark(a, "denied" if d == "deny" else "cancelled",
                          decision={"decision": d, "at": utc(), "by": caller.principal or "test-port"})
                log(f"HEART action     {a.get('capability') or a.get('operation')}: disarmed ({d})")
                return 200, "heart.action", a
            if a["status"] == "approved" and a.get("step") and d in ("deny", "cancel"):   # 13.2 rule 26.9.4
                self.mark(a, "denied" if d == "deny" else "cancelled",
                          decision={"decision": d, "at": utc(), "by": caller.principal or "test-port"})
                log(f"HEART action     the step Action of step {a['step']}: {d}. The step fails when it is due")
                return 200, "heart.action", a
            if a["status"] != "awaiting-approval":
                return 409, "problem", ("conflict", f"The Action is {a['status']}, not awaiting approval")
            if d in ("deny", "cancel"):
                self.mark(a, "denied" if d == "deny" else "cancelled",
                          decision={"decision": d, "at": utc(), "by": caller.principal or "test-port"})
                log(f"HEART action     {a.get('capability') or a.get('operation')}: {d}")
                return 200, "heart.action", a
            if d != "approve":
                return 400, "problem", ("invalid-request", "decision must be approve, deny or cancel")
            if caller.kind != "human":
                return 403, "problem", ("capability-not-allowed", "Only a person may decide")
            permit = (a.get("operation") or "").startswith("DELETE /heart/v1/permits/")
            if permit and (caller.principal or "test-port") != a["initiator"]["id"]:
                return 403, "problem", ("capability-not-allowed", "Only the person who placed the lockout may remove it")
            if not permit and (caller.principal or "test-port") == a["initiator"]["id"]:
                return 403, "problem", ("capability-not-allowed", "The one who asked never approves their own request"
                                        + (" (the step Action's initiator is the person who uploaded the mission)"
                                           if a.get("step") else ""))
            if a.get("step") and any(x["by"] == caller.principal for x in a.get("approvals", [])):
                return 403, "problem", ("capability-not-allowed", "The two approvals of a pre-approved step come from "
                                                                  "two different people")
            bad = self.qualified(hazard_spec(a), caller) if a["risk"] == "hazardous" else None
            if bad:
                return bad[0], "problem", bad[1:]
            method = body.get("presence", {}).get("method") if isinstance(body.get("presence"), dict) else None
            if a.get("step") and "presence" in body and method not in ("webauthn", "ciba"):
                return 403, "problem", ("presence-invalid", "A pre-approved step is approved only with webauthn or "
                                                            f"ciba proof over its digest, not {method or 'that'} "
                                                            "(13.2 rule 26.9.4)")
            if "presence" not in body:
                return 403, "problem", ("presence-required", "This needs a person's proof of presence. The key alone "
                                                             "cannot approve it (in this simulator: echo "
                                                             f"{caller.principal} {aid} > presence.press).")
            return 403, "problem", ("presence-invalid", "This simulator verifies no passkeys: echo "
                                                        f"{caller.principal} {aid} > presence.press")

    # ---- missions (module mission, API Standard 13.2 rule 26; Part 6, Section 9.5)
    #
    # It follows the reference implementation (heart-core-rs, crates/heart-core/src/mission.rs): an upload is checked
    # whole, and one destructive approval creates the mission; it may be simulated on the rover's twin; start takes
    # autonomy control with a lease that ends at endsBy; each step, when due, is an Action that passes its own checks
    # (control, the flight software's guard, its validForSec, its own preconditions) but not the gate again, except a
    # hazardous step, which waits for its own people; Stop and a reclaim at the rover pause it; it is saved. A step is
    # a capability or a machine module's operation (26.1). Under the space profile a hazardous step may be
    # pre-approved (26.9): two people approve its own step Action on the ground, and the mission fires it at its time.
    # Pre-approved steps follow the text of API Standard 13.2 rule 26.9.

    @staticmethod
    def preapproved_selected():
        """True while a profile this rover claims selects pre-approved hazardous steps (13.2 rule 26.9; space)."""
        return "space" in PROFILES and SPACE["missions"]["hazardousSteps"] == "preapproved" == HAZARDOUS_STEPS

    def mission_check(self, body, caller):
        """Checks an upload whole, before anyone is asked (26.1, 26.2). (mission, None) or (None, refusal)."""
        def no(detail):
            return None, (400, "invalid-request", detail)
        extra = set(body) - set(MISSION_FIELDS) - {"actionId", "presence"}
        if extra:
            return no(f"Unknown field {sorted(extra)[0]}")
        title = body.get("title")
        if not isinstance(title, str) or not 1 <= len(title) <= 200:
            return no("title is required, at most 200 characters")
        ends = parse_time(body.get("endsBy")) if isinstance(body.get("endsBy"), str) else None
        if ends is None:
            return no("endsBy is required: an RFC 3339 time")
        if ends <= now():
            return no("endsBy must be in the future")
        steps = body.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 200:
            return no("steps lists 1 to 200 steps")
        ids = []
        for st in steps:
            sid = st.get("id") if isinstance(st, dict) else None
            if not isinstance(sid, str) or not STEP_ID.match(sid):
                return no("Each step is an object with an id: lower-case letters, digits and dashes")
            if sid in ids:
                return no(f"Two steps share the id {sid}")
            ids.append(sid)
        out, highest, preapproved = [], "read", []
        for st in steps:
            sid = st["id"]
            extra = set(st) - set(STEP_FIELDS)
            if extra:
                return no(f"Step {sid}: unknown field {sorted(extra)[0]}")
            cap, opn = st.get("capability"), st.get("operation")
            if (cap is None) == (opn is None):
                return no(f"Step {sid} names a capability or an operation: one of the two")
            step = json.loads(json.dumps(st))
            if cap is not None:
                spec = CAPS.get(cap)
                if spec is None:
                    return no(f"Step {sid}: this rover offers no capability {str(cap)[:60]!r}")
                if "body" in st:
                    return no(f"Step {sid}: a capability takes arguments, not body")
                args = st.get("arguments", {})
                bad = self.bad_arguments(spec["name"], args)
                if bad:
                    return None, (bad[0], bad[1], f"Step {sid}: {bad[2]}")
                if "rule" not in spec["callers"] and spec["risk"] != "hazardous":
                    return None, (403, "capability-not-allowed", f"Step {sid}: {spec['name']} is not offered to a "
                                                                  "mission (it is for a person only)")
                risk, physical, name = spec["risk"], spec["physical"], spec["name"]
                step["arguments"] = args
            else:
                b = st.get("body", {})
                if "arguments" in st:
                    return no(f"Step {sid}: an operation takes body, not arguments")
                if not isinstance(opn, str) or not STEP_OP.match(opn) or not isinstance(b, dict):
                    return no(f"Step {sid}: operation is \"METHOD /heart/v1/...\", and body an object")
                got, bad = self.machine_op(opn, b)
                if bad:
                    return None, (400 if bad[0] == 404 else bad[0], "invalid-request" if bad[0] == 404 else bad[1],
                                  f"Step {sid}: {bad[2]}")
                risk, physical, name = got[0], True, opn
                step["body"] = b
            if sum(k in st for k in ("at", "after", "when")) > 1:
                return no(f"Step {sid} has more than one trigger (at, after or when)")
            if "at" in st and (not isinstance(st["at"], str) or parse_time(st["at"]) is None):
                return no(f"Step {sid}: at must be an RFC 3339 time")
            if "after" in st and (st["after"] not in ids or st["after"] == sid):
                return no(f"Step {sid}: after must name another step")
            if "when" in st and self.check_problem(st["when"]):
                return no(f"Step {sid}: when must be a check: {self.check_problem(st['when'])}")
            pre = st.get("preconditions", [])
            if not isinstance(pre, list) or len(pre) > 20 or any(self.check_problem(c) for c in pre):
                return no(f"Step {sid}: preconditions lists at most 20 checks; "
                          + self.check_problem(None))
            # Every physical step states validForSec, at most maxValidSec (expiringCommands physical).
            if physical:
                v = st.get("validForSec")
                if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= MAX_VALID_SEC:
                    return no(f"Step {sid} is physical: it states validForSec, at most {MAX_VALID_SEC} "
                              "(limits.maxValidSec, the space profile)")
            v = st.get("timeoutSec", 1)
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 86400:
                return no(f"Step {sid}: timeoutSec is 1 to 86400")
            f = st.get("onFailure", "abort")
            if not (f in ("abort", "skip", "hold", "safe-mode") or (isinstance(f, str) and f.startswith("branch:")
                                                                   and f[7:] in ids and f[7:] != sid)):
                return no(f"Step {sid}: onFailure is abort, skip, hold, safe-mode or branch:<another step>")
            pa = st.get("preapproved", False)
            if not isinstance(pa, bool):
                return no(f"Step {sid}: preapproved is true or false")
            if pa:                                   # 13.2 rule 26.9.1
                if risk != "hazardous":
                    return no(f"Step {sid} says preapproved, and {name} is {risk}, not hazardous: only a hazardous "
                              "step is pre-approved (13.2 rule 26.9.1)")
                if "at" not in st or "validForSec" not in st:
                    return no(f"Step {sid} says preapproved: it needs an at time and validForSec, its window "
                              "(13.2 rule 26.9.1)")
                if not self.preapproved_selected():
                    return no(f"Step {sid} says preapproved, and no profile this rover claims selects pre-approved "
                              "hazardous steps (missions.hazardousSteps)")
                preapproved.append(sid)
            highest = risk if RISK_RANK[risk] > RISK_RANK[highest] else highest
            step["status"] = "waiting"
            out.append(step)
        if preapproved and caller.kind != "human":
            return None, (403, "capability-not-allowed", f"Only a person uploads a mission with a pre-approved step "
                                                         f"({', '.join(preapproved)}): no rule, Playbook, AI or peer "
                                                         "does (13.2 rule 26.9)")
        within = body.get("resumeWithinSec", RESUME_WITHIN)
        if not isinstance(within, int) or isinstance(within, bool) or not 1 <= within <= 86400:
            return no("resumeWithinSec is 1 to 86400")
        if not isinstance(body.get("simulateFirst", False), bool):
            return no("simulateFirst is true or false")
        return {"title": title, "steps": out, "endsBy": utc(ends, ms=not float(ends).is_integer()), "_ends": ends,
                "resumeWithinSec": within, "simulateFirst": body.get("simulateFirst", False), "risk": highest,
                "current": None}, None

    def mission_post(self, caller, body):
        """POST /heart/v1/missions: checked whole, then one destructive Action whose digest covers every step."""
        with self.lock:
            m, bad = self.mission_check(body, caller)
            if bad:
                log(f"HEART refused    a mission from {caller.principal or 'the test port'}: {bad[0]} {bad[1]} ({bad[2]})")
                return bad[0], "problem", bad[1:]
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]
            plan = {k: v for k, v in m.items() if not k.startswith("_") and k not in ("risk", "current")}
            plan["steps"] = [{k: v for k, v in s.items() if k != "status"} for s in m["steps"]]
            a = self.new_action(caller, "POST /heart/v1/missions", plan, True, "destructive", op=True, aid=aid)
            a["_mission"] = m
            self.wait_for_person(a, f"A mission is a whole plan ({len(m['steps'])} steps, risk {m['risk']}): one "
                                    "approval covers every step, and it is destructive.")
            return 202, "heart.action", a

    def mission_create(self, a):
        m = a.pop("_mission")
        m.update(id=str(uuid.uuid4()), status="approved", actionId=a["id"])
        m["_uploader"] = a["initiator"]["id"]      # the initiator of its pre-approved steps' Actions (26.9.2)
        a["missionId"] = m["id"]
        self.missions[m["id"]] = m
        ended = [k for k, x in self.missions.items() if x["status"] in ("completed", "aborted", "failed", "denied")]
        for k in ended[:max(0, len(self.missions) - 50)]:
            del self.missions[k]
        self.mission_save()
        return m

    @staticmethod
    def mission_view(m, full):
        if not full:
            return {"status": m["status"]}            # public: whether the rover is on a mission
        v = {k: x for k, x in m.items() if not k.startswith("_")}
        v["steps"] = [{k: x for k, x in s.items() if not k.startswith("_")} for s in m["steps"]]
        return json.loads(json.dumps(v))

    def mission_msg(self, m, full):
        return self.envelope("heart.mission", self.mission_view(m, full), "internal" if full else "public")

    def missions_list(self, full):
        with self.lock:
            return [self.mission_msg(m, full) for m in self.missions.values()]

    def mission_save(self):
        """Missions are saved at every change, so one running when the HEART stops goes on after a restart."""
        if not self.missions_file:
            return
        tmp = self.missions_file + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        # A pre-approved step's Action is saved with its mission: its approvals, and whether it has fired (26.9.5).
        kept = [{k: v for k, v in a.items() if k not in ("_caller", "_run")} for a in self.actions
                if a.get("step") and a.get("missionId") in self.missions]
        with os.fdopen(fd, "w") as f:
            json.dump({"missions": list(self.missions.values()), "stepActions": kept}, f)
        os.replace(tmp, self.missions_file)

    def mission_load(self, path):
        """At start: the saved missions. One that was running goes on from the step it was on (that step starts
        again, as a new Action), or that step fails by its onFailure if its validForSec ran out meanwhile."""
        self.missions_file = path
        if not os.path.exists(path):
            return
        try:
            with open(path) as f:
                data = json.load(f)
            saved, kept = data["missions"], data.get("stepActions", [])
        except (OSError, ValueError, KeyError, TypeError):
            log(f"HEART mission    {path} could not be read: no missions loaded")
            return
        with self.lock:
            for a in kept:
                if any(x["id"] == a["id"] for x in self.actions):
                    continue
                who = a["initiator"]["id"]
                a["_caller"] = TESTPORT if who == "test-port" else PEOPLE.get(who) or Caller(who, "human")
                self.actions.append(a)
            late, cut = [], []
            for m in saved:
                self.missions[m["id"]] = m
                for s in m["steps"]:
                    if s.get("preapproved"):             # its step Action is kept, with its approvals
                        a = self.mission_action(s)
                        if s["status"] == "running" or (a and a["status"] == "running"):
                            cut.append((m, s, a))        # it was being sent: it is never sent again
                        elif s["status"] == "awaiting-approval":
                            s["status"] = "waiting"
                        continue
                    if s["status"] in ("due", "running", "awaiting-approval", "armed"):
                        if now() > s.get("_due", 0) + s.get("validForSec", 86400):
                            late.append((m, s))
                        else:
                            s["status"] = "waiting"
                            for k in ("actionId", "_timeout"):
                                s.pop(k, None)
                if m["status"] in ("running", "paused"):
                    log(f"HEART mission    {m['title']} was {m['status']} when the HEART stopped: it goes on from step "
                        f"{m['current']}" + ("" if m["status"] == "running" else " when it is resumed"))
            for m, s in late:
                self.mission_step_failed(m, s, "its validForSec ran out while the HEART was stopped")
            for m, s, a in cut:
                if a and a["status"] == "running":
                    self.mark(a, "failed", code="conflict", error="conflict: the HEART stopped while it was being "
                                                                   "sent. It is never sent again.")
                if s["status"] == "running":
                    self.mission_step_failed(m, s, "the HEART stopped while this pre-approved step was being sent; "
                                                   "it fires at most once")
            self.mission_save()

    @staticmethod
    def mission_principal(m):
        return f"mission:{m['id']}"

    def mission_holds(self, m):
        h = self.auth.holder
        return bool(h) and h["principal"] == self.mission_principal(m) and self.auth.alive(h)

    def mission_take_control(self, m):
        """The mission takes autonomy control, with a lease that ends at endsBy and is never extended (26.4)."""
        a, h = self.auth, self.auth.holder
        if h and a.alive(h) and h["principal"] != self.mission_principal(m):
            return False
        left = m["_ends"] - now()
        if left <= 0:
            return False
        a.epoch += 1
        t = a.now()
        a.holder = {"kind": "autonomy", "principal": self.mission_principal(m), "caller": "rule", "lease": m["id"],
                    "leaseSec": round(left, 3), "received": t, "until": t + left, "since": t, "epoch": a.epoch}
        a.offer = None
        self.rover.control_changed()
        self.record("system.authority.claimed", "system", "info", "A mission took control: autonomy, until it must end",
                    attributes={"kind": "autonomy", "mission": m["id"]})
        self.resolve_code("connectivity.control-lost")
        log(f"HEART control    the mission {m['title']!r} takes control (autonomy, a lease to its endsBy, {left:.0f} s, "
            "never extended; on link loss: continue-mission)")
        return True

    def mission_release(self, m):
        if self.mission_holds(m):
            self.auth.holder, self.auth.offer = None, None
            self.auth.epoch += 1
            self.rover.control_changed()
            self.record("system.authority.released", "system", "info", "A mission gave up control",
                        attributes={"mission": m["id"]})
            log("HEART control    the mission gives up control: nobody holds it")

    @staticmethod
    def mission_step_of(m, sid):
        return next((s for s in m["steps"] if s["id"] == sid), None)

    def mission_action(self, s):
        return next((x for x in self.actions if x["id"] == s.get("actionId")), None)

    def mission_reset_step(self, m, why):
        s = self.mission_step_of(m, m.get("current"))
        if not s or s["status"] not in ("due", "running", "awaiting-approval", "armed"):
            return
        if s.get("preapproved"):                  # its step Action stays; it is checked again when it is due
            if s["status"] == "awaiting-approval":
                s["status"] = "waiting"
            return
        a = self.mission_action(s)
        if a and a["status"] in ("awaiting-approval", "armed", "approved", "running"):
            self.mark(a, "cancelled", error=why)
        s["status"] = "waiting"
        for k in ("actionId", "_due", "_timeout"):
            s.pop(k, None)

    def cancel_step_actions(self, m, why, only=None):
        """Ends the step Actions of m's pre-approved steps that have not fired (13.2 rule 26.9.5): cancelled."""
        for s in m["steps"]:
            a = self.mission_action(s) if s.get("preapproved") and (only is None or s is only) else None
            if a and a["status"] in ("awaiting-approval", "approved"):
                self.mark(a, "cancelled", decision={"decision": "cancel", "at": utc()}, error=why)
                log(f"HEART mission    the step Action of pre-approved step {s['id']} is cancelled: {why}")

    def mission_pause(self, m, why):
        m.update(status="paused", pausedAt=utc())
        m["_paused"] = now()
        self.mission_reset_step(m, "The mission was paused: this step starts again when it resumes")
        self.mission_release(m)
        self.record("tending.mission.paused", "tending", "info", f"Mission paused: {why}", attributes={"mission": m["id"]})
        log(f"HEART mission    {m['title']!r} PAUSED: {why}. Resume within {m['resumeWithinSec']} s as a write; after "
            "that it needs a new approval")
        self.mission_save()

    def mission_end(self, m, status, reason=None):
        self.mission_reset_step(m, f"The mission ended ({status}) before this step finished")
        self.cancel_step_actions(m, f"The mission ended ({status}) before this step fired")
        m.update(status=status, endedAt=utc())
        if reason:
            m["reason"] = reason[:500]
        self.mission_release(m)
        if status == "completed":
            self.record("tending.mission.completed", "tending", "info", f"Mission completed: {m['title']}",
                        attributes={"mission": m["id"]})
            self.resolve_code("system.mission-failed")
            log(f"HEART mission    {m['title']!r} COMPLETED: " + ", ".join(f"{s['id']} {s['status']}" for s in m["steps"]))
        else:
            why = reason or "The mission did not finish"
            self.record("tending.mission.aborted", "tending", "warning", why, attributes={"mission": m["id"]})
            log(f"HEART mission    {m['title']!r} ended {status.upper()}: {why}")
            self.raise_now("system.mission-failed", "warning", "A mission ended without finishing",
                           f"{m['title']}: {why}. Steps: " + ", ".join(f"{s['id']} {s['status']}" for s in m["steps"]))
        self.mission_save()

    def mission_advance(self, m):
        ids = [s["id"] for s in m["steps"]]
        at = ids.index(m["current"]) if m.get("current") in ids else -1
        nxt = next((s for s in m["steps"][at + 1:] if s["status"] == "waiting"), None)
        if nxt:
            m["current"] = nxt["id"]
        else:
            self.mission_end(m, "completed")

    def mission_step_failed(self, m, s, why):
        """A step failed: the mission follows its onFailure (abort, skip, hold, safe-mode or branch:<step>)."""
        s["status"], why = "failed", why.rstrip(".")
        on = s.get("onFailure", "abort")
        self.record("tending.mission.step", "tending", "warning", f"Step {s['id']} failed: {why}",
                    attributes={"mission": m["id"], "step": s["id"], "onFailure": on})
        log(f"HEART mission    step {s['id']} FAILED: {why}. onFailure: {on}")
        if on == "skip":
            self.mission_advance(m)
        elif on == "hold":
            self.mission_pause(m, f"Step {s['id']} failed; the mission holds for a person: {why}")
        elif on == "safe-mode":
            self.rover.enter_safe_mode(f"mission step {s['id']} failed, and its onFailure says safe-mode")
            self.mission_end(m, "failed", f"Step {s['id']} failed ({why}); the flight software was asked to enter safe "
                                          "mode")
        elif on.startswith("branch:"):
            t = self.mission_step_of(m, on[7:])
            t["status"] = "waiting"
            for k in ("actionId", "_due", "_timeout"):
                t.pop(k, None)
            m["current"] = t["id"]
            log(f"HEART mission    the mission branches to step {t['id']}")
        else:
            self.mission_end(m, "failed", f"Step {s['id']} failed: {why}")
        self.mission_save()

    def mission_tick(self):
        for m in list(self.missions.values()):
            for _ in range(8):
                if not self.mission_step(m):
                    break

    def mission_step(self, m):
        """One move of a running mission; True if it may move again at once."""
        if m["status"] != "running":
            return False
        if now() >= m["_ends"]:
            self.mission_end(m, "failed", "It reached endsBy before its last step")
            return False
        if not self.mission_holds(m):                # taken back after a restart; lost to anyone else, it pauses
            h = self.auth.holder
            free = not h or (h["kind"] != "local" and not self.auth.alive(h))
            if not (free and not self.stopped_at and self.mission_take_control(m)):
                self.mission_pause(m, "A person at the rover took control (reclaim)" if h and h["kind"] == "local"
                                   else "Someone else holds control of the rover")
                return False
        s = self.mission_step_of(m, m["current"])
        if s is None:
            self.mission_advance(m)
            return True
        if s.get("preapproved") and s["status"] in ("waiting", "awaiting-approval"):
            return self.mission_preapproved(m, s)
        if s["status"] == "waiting":
            if "at" in s:
                due_at = parse_time(s["at"])
                due = now() >= due_at
            elif "after" in s:
                due = self.mission_step_of(m, s["after"])["status"] in ("done", "skipped")
                due_at = now()
            elif "when" in s:
                due = self.check_holds(s["when"]) is True
                due_at = now()
            else:
                due, due_at = True, now()
            if not due:
                return False
            self.mission_start_step(m, s, due_at)
            return True
        if s["status"] in ("due", "running", "awaiting-approval", "armed"):
            return self.mission_watch(m, s)
        self.mission_advance(m)
        return True

    @staticmethod
    def step_target(s):
        """What a step asks for: (the capability or operation, its arguments or body)."""
        return (s["capability"], s["arguments"]) if s.get("capability") else (s["operation"], s.get("body", {}))

    def mission_start_step(self, m, s, due_at):
        """A due step becomes an Action that passes its own checks, but not the gate again (26.3): a capability, or a
        machine module's operation (26.1), with the step's own preconditions read just before it is sent. It is valid
        for validForSec from when it became due (its at time): a step that cannot start by then is refused, never
        run late."""
        t = now()
        what, args = self.step_target(s)
        run = module = None
        if s.get("capability"):
            risk = CAPS[what]["risk"]
        else:
            got, bad = self.machine_op(what, args)
            if bad:
                self.mission_step_failed(m, s, f"{bad[1]}: {bad[2]}")
                return
            risk, module, run = got[0], got[1], got[2]
        vf = s.get("validForSec")
        until = None if not vf else due_at + vf + (ARM_WINDOW if risk == "hazardous" else 0)
        a = self.new_action(Caller(self.mission_principal(m), "rule", False, "internal"), what, args, True, risk,
                            op=run is not None, valid_until=until)
        a["missionId"], a["_epoch"] = m["id"], self.auth.holder["epoch"] if self.mission_holds(m) else None
        a["_pre"] = s.get("preconditions") or []
        if run:
            a["_run"], a["_module"] = run, module
        s.update(actionId=a["id"], status="running", _due=due_at)
        if s.get("timeoutSec"):
            s["_timeout"] = t + s["timeoutSec"]
        if risk == "hazardous":                      # it waits for its own approval, arming and firing (26.3)
            bad = self.qualified(hazard_spec(a), PEOPLE.get(m.get("_approver"), Caller(None, None)))
            if bad:                                  # the person who approved the mission holds the qualification
                self.mark(a, "refused", error=f"not-qualified: {bad[2]}")
                log(f"HEART mission    step {s['id']}: {what} -> 403 not-qualified (the mission's approver)")
                self.mission_save()
                return
            s["status"] = "awaiting-approval"
            self.wait_for_person(a, f"Step {s['id']} of the mission {m['title']!r} is hazardous: the plan's approval "
                                    "does not cover it.")
            self.record("tending.mission.step", "tending", "warning", f"Step {s['id']} is hazardous: it waits for "
                        "people", attributes={"mission": m["id"], "step": s["id"]})
            self.mission_save()
            return
        failed = self.failed_checks(a["_pre"])       # the step's own preconditions, read now (26.1)
        if failed:
            self.mark(a, "failed", code="precondition-failed", error=f"precondition-failed: {'; '.join(failed)}. "
                                                                    "Nothing was sent.")
            log(f"HEART mission    {met()} step {s['id']}: {what} -> 409 precondition-failed ({'; '.join(failed)})")
            self.mission_save()
            return
        st, _, out = self.run_waiting(a) if run else self.carry_out(a)
        log(f"HEART mission    {met()} step {s['id']}: {what} {json.dumps(args)} -> "
            + ("sent to the flight software" if st < 300 else f"{st} {out[0]}"))
        self.mission_save()

    # ---- pre-approved hazardous steps (13.2 rule 26.9; the space profile selects them)

    def step_digest_input(self, m, s, would, expected):
        return {"mission": m["id"], "id": s["id"], "at": s["at"], "validForSec": s["validForSec"],
                "preconditions": json.loads(json.dumps(s.get("preconditions") or [])), "wouldSend": would,
                "expected": expected}

    def step_action(self, m, s, would, expected):
        """The step Action of a pre-approved step (26.9.2): awaiting-approval, its initiator the person who uploaded
        the mission, its digest over the operation and arguments and also over the step: its time, window,
        preconditions, what it will send and what the twin expects. Two people approve exactly that."""
        who = m.get("_uploader") or "test-port"
        caller = TESTPORT if who == "test-port" else PEOPLE.get(who) or Caller(who, "human")
        what, args = self.step_target(s)
        a = self.new_action(caller, what, json.loads(json.dumps(args)), True, "hazardous",
                            op=not s.get("capability"))
        a.update(missionId=m["id"], step=s["id"], wouldSend=would, expected=expected)
        a["_pre"] = json.loads(json.dumps(s.get("preconditions") or []))
        a["_expires"] = parse_time(s["at"]) + s["validForSec"]
        a["digest"] = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": a["id"], "operation": what,
                                                "arguments": a["arguments"], "physical": True,
                                                "step": self.step_digest_input(m, s, would, expected)}).encode()).hexdigest()
        quals = hazard_spec(a).get("requiresQualification")
        a.update(status="awaiting-approval", expiresAt=utc(a["_expires"]),
                 explanation=f"Pre-approved step {s['id']} of the mission {m['title']!r}: it fires on board at "
                             f"{s['at']}, inside {s['validForSec']} s, with nobody asked. Two different people"
                             + (f" with the {', '.join(quals)} qualification" if quals else "")
                             + f", neither {who}, who uploaded it, approve code {a['digest'][:6].upper()} with proof "
                             "of presence (webauthn or ciba; in this simulator: echo <name> <id> > presence.press). "
                             "It is not armed: it waits for its time.")
        s["actionId"] = a["id"]
        log(f"HEART step       pre-approved step {s['id']}: step Action {a['id'][:8]}... (code "
            f"{a['digest'][:6].upper()}) waits for two people. Would send {json.dumps(would)} at {s['at']}, window "
            f"{s['validForSec']} s; the twin expects: {expected.get('note')}")
        return a

    def approve_step(self, a, person):
        """A person's approval of a step Action with proof of presence (26.9.4): never its initiator, two different
        people, each with the target's qualifications. The second leaves it approved, not armed."""
        who, quals = person.principal, hazard_spec(a)
        bad = None
        if person.kind != "human":
            bad = 403, "capability-not-allowed", "Only a person approves"
        elif who == a["initiator"]["id"]:
            bad = 403, "capability-not-allowed", "The person who uploaded the mission never approves its step"
        elif any(x["by"] == who for x in a.get("approvals", [])):
            bad = 403, "capability-not-allowed", "The two approvals must come from two different people"
        else:
            bad = self.qualified(quals, person)
        if bad:
            log(f"HEART refused    approval of step {a['step']} by {who}: {bad[0]} {bad[1]} ({bad[2]})")
            return bad[0], "problem", bad[1:]
        a["approvals"] = a.get("approvals", []) + [{"by": who, "at": utc()}]
        a["updatedAt"] = utc()
        if len(a["approvals"]) < 2:
            log(f"HEART approval   step {a['step']}: {who} approved its digest with proof of presence (1 of 2). "
                "Waiting for a second, different person")
            self.mission_save()
            return 202, "heart.action", a
        a.update(status="approved", decision={"decision": "approve", "at": utc(), "by": who,
                                              "presenceMethod": "webauthn"})
        a.pop("expiresAt", None)
        self.record("tending.action.approved", "tending", "warning", f"A pre-approved step is approved by two people: "
                    f"{a['step']}", attributes={"action": a["id"], "by": [x["by"] for x in a["approvals"]]})
        log(f"HEART approval   step {a['step']}: {who} approved (2 of 2: "
            f"{' and '.join(x['by'] for x in a['approvals'])}). APPROVED, not armed: it fires on board at its time, "
            "inside its window, if its checks hold then")
        self.mission_save()
        return 200, "heart.action", a

    def step_not_fired(self, m, s, a, code, why):
        """A pre-approved step that does not fire (26.9.5): nothing is sent, its step Action ends failed (expired
        once its window has closed), it is recorded with its digest, the black box freezes, and the step follows its
        onFailure."""
        if a and a["status"] in ("approved", "awaiting-approval"):
            if not any(x["stage"] == "accepted" for x in a.get("stages", [])):
                a.setdefault("stages", []).append({"stage": "accepted", "at": utc(ms=True)})
            self.mark(a, "expired" if code == "expired" else "failed", code=code,
                      error=f"{code}: {why}. Nothing was sent.")
        self.record("tending.mission.step", "tending", "warning", f"Pre-approved step {s['id']} did not fire: {why}",
                    attributes={"mission": m["id"], "step": s["id"], "fired": False, "code": code,
                                "digest": (a or {}).get("digest"), "action": (a or {}).get("id")})
        log(f"HEART NOT FIRED  {met()} pre-approved step {s['id']}: 409 {code} ({why}). Nothing was sent")
        self.freeze_now(f"pre-approved step {s['id']} did not fire ({code})", "HEART")
        self.mission_step_failed(m, s, f"{code}: {why}")
        return True

    def mission_preapproved(self, m, s):
        """A pre-approved step, when it is due (26.9.5): the mission fires its step Action, with nobody asked, only
        inside its window and only if every check holds on values read now. At most once. True if it may move on."""
        t, at = now(), parse_time(s["at"])
        end = at + s["validForSec"]
        if t < at:
            return False
        a = self.mission_action(s)
        if t >= end:
            return self.step_not_fired(m, s, a, "expired", f"its window closed at {utc(end)} before it could fire")
        if a is None or a["status"] == "awaiting-approval":
            if s["status"] != "awaiting-approval":
                s["status"] = "awaiting-approval"
                log(f"HEART mission    {met()} step {s['id']} is due and not approved yet ("
                    + ("no step Action: the mission has not been simulated" if a is None
                       else f"{len(a.get('approvals', []))} of 2 approvals")
                    + f"): it waits while its window is open, until {utc(end)}")
                self.mission_save()
            return False
        if a["status"] != "approved":
            return self.step_not_fired(m, s, a, "conflict", f"its step Action is {a['status']}")
        bad = self.lockout_refusal()
        if bad:
            return self.step_not_fired(m, s, a, "locked-out", bad[2].rstrip("."))
        r, hs = self.rover, self.heart_stop
        if r.safe_mode or (hs and hs["state"] in ("requested", "stopped")) or self.stopped_at:
            why = ("the rover is in safe mode (its fault protection)" if r.safe_mode else
                   "automatic action is stopped" if self.stopped_at else "a stop HEART asked for holds the rover")
            return self.step_not_fired(m, s, a, "autonomy-stopped", why)
        bad = self.qualified(hazard_spec(a), PEOPLE.get(m.get("_approver"), Caller(None, None)))
        if bad:
            return self.step_not_fired(m, s, a, "not-qualified", f"the person who approved the mission: {bad[2]}")
        failed, code = self.arm_checks(a)            # its target's preconditions and its own, read now
        if failed:
            return self.step_not_fired(m, s, a, code, "; ".join(failed))
        what, args = self.step_target(s)
        if s.get("capability"):
            why = self.cap_guard(what, args)
            if why:
                return self.step_not_fired(m, s, a, "guard-failed", why)
        a["_epoch"] = self.auth.holder["epoch"] if self.mission_holds(m) else None
        self.mark(a, "running")                      # approved -> running, once: accepted, started
        s["status"] = "running"
        self.mission_save()                          # saved before it is sent: after a restart it is never sent again
        log(f"HEART FIRED      {met()} pre-approved step {s['id']}: {what} {json.dumps(args)}, nobody asked, approved "
            f"on the ground by {' and '.join(x['by'] for x in a['approvals'])} (code {a['digest'][:6].upper()})"
            + ("" if self.link.contact() else "; no station sees the rover"))
        if s.get("capability"):
            st, _, out = self.carry_out(a, caller=Caller(self.mission_principal(m), "rule", False, "internal"))
            ok = st == 200
        else:
            got, bad = self.machine_op(what, args)
            bad = bad or got[2](a)
            if bad:
                self.mark(a, "failed", code=bad[1], error=f"{bad[1]}: {bad[2]}")
            else:
                self.mark(a, "succeeded", result={got[1]: self.module_data(got[1], "internal")})
            ok = not bad
        self.record("tending.mission.step", "tending", "warning", f"Pre-approved step {s['id']} fired"
                    + ("" if ok else f", and the flight software did not do it: {a.get('error')}"),
                    attributes={"mission": m["id"], "step": s["id"], "fired": True, "digest": a["digest"],
                                "action": a["id"]})
        self.freeze_now(f"pre-approved step {s['id']} fired", "HEART")
        if not ok:
            self.mission_step_failed(m, s, a.get("error") or "failed")
            return True
        s["status"] = "done"
        log(f"HEART mission    {met()} step {s['id']} done ({what})")
        self.mission_advance(m)
        self.mission_save()
        return True

    def mission_reached(self, s, a):
        """For a step that was sent: True when its effect is reached, False while it goes on, or why it never will."""
        r, args, cap = self.rover, s.get("arguments", {}), s.get("capability")
        if cap == "rover.drive":
            if r.place == args["to"] and not r.path:
                return True
            return False if r.path else f"the rover stopped at {r.where()} before it reached {args['to']}"
        if cap == "rover.arm":
            if r.arm == args["position"] and r.arm_busy == 0:
                return True
            return False if r.arm_busy > 0 and r.arm_target == args["position"] else "the arm stopped before it got there"
        if cap == "rover.sample":
            if len(r.samples) > a.get("_samples", 0):
                return True
            return False if r.drill_left > 0 else "the drill stopped before the sample was taken"
        if cap == "rover.comm":
            return True if r.antenna_left == 0 and not r.safe_mode else False
        return True

    def mission_watch(self, m, s):
        a = self.mission_action(s)
        status = a["status"] if a else "failed"
        if status == "running" and a.get("result"):     # sent: is it done yet?
            got = self.mission_reached(s, a)
            if got is True:
                self.mark(a, "succeeded", result={**a["result"], "after": {"place": self.rover.place,
                                                                           "arm": self.rover.arm}})
                status = "succeeded"
            elif got:
                self.mark(a, "failed", error=f"guard-failed: {got}")
                status = "failed"
        if status == "succeeded":
            s["status"] = "done"
            self.record("tending.mission.step", "tending", "info", f"Step {s['id']} done",
                        attributes={"mission": m["id"], "step": s["id"]})
            what, args = self.step_target(s)
            log(f"HEART mission    {met()} step {s['id']} done ({what} {json.dumps(args)})")
            self.mission_advance(m)
            self.mission_save()
            return True
        if status in ("failed", "refused", "expired", "denied", "cancelled"):
            self.mission_step_failed(m, s, (a or {}).get("error") or status)
            return True
        if status in ("armed", "awaiting-approval") and s["status"] != status:
            s["status"] = status
            self.mission_save()
        if s.get("_timeout") and now() >= s["_timeout"]:
            if a and a["status"] in ("awaiting-approval", "armed", "running"):
                self.mark(a, "failed", error="timeout: the step's timeoutSec ran out")
            self.mission_step_failed(m, s, "it timed out")
            return True
        return False

    def mission_simulate(self, caller, mid):
        """POST /heart/v1/missions/{id}/simulate: the twin predicts each step, touching nothing (26.7)."""
        with self.lock:
            m = self.missions.get(mid)
            if m is None:
                return 404, "problem", ("not-found", "No such mission")
            # The simulation creates the step Actions two people approve: only a person simulates a mission with a
            # pre-approved step (26.9.2).
            if any(s.get("preapproved") for s in m["steps"]) and caller.kind != "human":
                return 403, "problem", ("capability-not-allowed", "Only a person simulates a mission with a "
                                                                  "pre-approved hazardous step: the simulation creates "
                                                                  "the step Actions two people approve")
            twin = Twin(self, m)
            for s in m["steps"]:
                s["expected"] = twin.expect(s)
                log(f"HEART twin       step {s['id']}: {'ok' if s['expected']['ok'] else 'NOT OK'}, "
                    f"{s['expected']['note']}")
                if s.get("preapproved") and m["status"] in ("approved", "running", "paused"):
                    self.simulate_step(m, s)
            m["simulatedAt"] = utc()
            self.mission_save()
            return 200, "heart.mission", m

    def simulate_step(self, m, s):
        """A simulation gives a pre-approved step its step Action (26.9.2). A later one that changes what it would
        send or what the twin expects cancels it, with its approvals, and gives the step a new one (26.9.3)."""
        what, args = self.step_target(s)
        would = self.would_send({"operation" if not s.get("capability") else "capability": what, "arguments": args})
        s["wouldSend"] = would
        old = self.mission_action(s)
        if old and old["status"] not in ("awaiting-approval", "approved"):
            return                                   # it fired, or ended: it is kept as it is
        if old and canonical(old["wouldSend"]) == canonical(would) and canonical(old["expected"]) == canonical(
                s["expected"]):
            return
        if old:
            self.mark(old, "cancelled", decision={"decision": "cancel", "at": utc()},
                      error="A later simulation changed what this step would send or what the twin expects: its "
                            "approvals lapse, and the step has a new step Action")
            log(f"HEART step       step {s['id']}: the twin's result changed. Step Action {old['id'][:8]}... is "
                f"cancelled with its {len(old.get('approvals', []))} approval(s); a new one waits for two people")
        self.step_action(m, s, would, s["expected"])

    def mission_control(self, caller, mid, control, body):
        """POST /heart/v1/missions/{id}/{start, pause, resume, abort, skip} (26.5)."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            m = self.missions.get(mid)
            if m is None:
                return 404, "problem", ("not-found", "No such mission")
            if control not in ("start", "pause", "resume", "abort", "skip"):
                return 404, "problem", ("not-found", "The control is start, pause, resume, abort or skip")
            if set(body) - {"reason"}:
                return 400, "problem", ("invalid-request", "A mission control takes only a reason")
            who, st = caller.principal or "the test port", m["status"]
            if control == "start":
                if st != "approved":
                    return 409, "problem", ("conflict", "Only an approved mission that has not run can start")
                if m["simulateFirst"] and "simulatedAt" not in m:
                    return 409, "problem", ("conflict", "This mission says simulateFirst: simulate it first "
                                                        f"(POST /heart/v1/missions/{mid}/simulate)")
                if now() >= m["_ends"]:
                    return 409, "problem", ("conflict", "This mission's endsBy has passed")
                if self.stopped_at:
                    return 409, "problem", ("autonomy-stopped", "Automatic action is stopped: a person must start it "
                                                                "again (PUT /heart/v1/tending/autonomy)")
                if not self.mission_take_control(m):
                    return 409, "problem", ("conflict", "Someone else holds control of the rover")
                m.update(status="running", startedAt=utc(), current=m["steps"][0]["id"])
                self.record("tending.mission.started", "tending", "info", f"Mission started: {m['title']}",
                            attributes={"mission": mid, "by": who})
                log(f"HEART mission    {m['title']!r} STARTED by {who}: steps "
                    + " -> ".join(f"{s['id']} ({self.step_target(s)[0]})" for s in m["steps"]))
                self.mission_save()
                self.mission_tick()
            elif control == "pause":
                if st != "running":
                    return 409, "problem", ("conflict", "Only a running mission can be paused")
                self.mission_pause(m, f"Paused by {who}")
            elif control == "resume":
                if st != "paused":
                    return 409, "problem", ("conflict", "Only a paused mission can be resumed")
                if self.stopped_at:
                    return 409, "problem", ("autonomy-stopped", "Automatic action is stopped: a person must start it "
                                                                "again first (PUT /heart/v1/tending/autonomy)")
                paused = now() - m.get("_paused", now())
                if paused > m["resumeWithinSec"]:           # a long pause: a new approval (destructive)
                    a = self.new_action(caller, f"POST /heart/v1/missions/{mid}/resume",
                                        {k: v for k, v in body.items() if k == "reason"}, True, "destructive", op=True)
                    a["missionId"] = mid
                    self.wait_for_person(a, f"The mission was paused {paused:.0f} s, longer than its resumeWithinSec "
                                            f"({m['resumeWithinSec']} s): resuming it is destructive.")
                    return 202, "heart.action", a
                return self.mission_resume(m, caller)
            elif control == "abort":
                if st not in ("running", "paused", "approved"):
                    return 409, "problem", ("conflict", "This mission has ended")
                reason = body.get("reason")
                self.mission_end(m, "aborted", f"Aborted by {who}" + (f": {reason}" if isinstance(reason, str) else ""))
            else:
                if st != "running":
                    return 409, "problem", ("conflict", "Only a running mission can skip a step")
                s = self.mission_step_of(m, m["current"])
                self.mission_reset_step(m, f"Skipped by {who}")
                self.cancel_step_actions(m, f"Skipped by {who}", only=s)
                s["status"] = "skipped"
                self.record("tending.mission.step", "tending", "info", f"Step {s['id']} skipped by {who}",
                            attributes={"mission": mid, "step": s["id"]})
                log(f"HEART mission    step {s['id']} skipped by {who}")
                self.mission_advance(m)
                self.mission_save()
                self.mission_tick()
            return 200, "heart.mission", m

    def mission_resume(self, m, caller):
        if m["status"] != "paused":
            return 409, "problem", ("conflict", "Only a paused mission can be resumed")
        if self.stopped_at:
            return 409, "problem", ("autonomy-stopped", "Automatic action is stopped: a person must start it again "
                                                        "first (PUT /heart/v1/tending/autonomy)")
        if now() >= m["_ends"]:
            self.mission_end(m, "failed", "It reached endsBy while paused")
            return 409, "problem", ("conflict", "This mission's endsBy has passed")
        if not self.mission_take_control(m):
            return 409, "problem", ("conflict", "Someone else holds control of the rover")
        m["status"] = "running"
        m.pop("pausedAt", None)
        m.pop("_paused", None)
        self.record("tending.mission.resumed", "tending", "info", f"Mission resumed by {caller.principal or 'the test port'}",
                    attributes={"mission": m["id"]})
        log(f"HEART mission    {m['title']!r} resumed by {caller.principal or 'the test port'}")
        self.mission_save()
        self.mission_tick()
        return 200, "heart.mission", m

    def mission_delete(self, mid):
        with self.lock:
            m = self.missions.get(mid)
            if m is None:
                return 404, "not-found", "No such mission"
            if m["status"] == "running":
                return 409, "conflict", "A running mission is paused or aborted first"
            del self.missions[mid]
            self.mission_save()
            return 204, None, None

    # ---- machine modules (API Standard 13.2 rule 27; Part 6, Section 9.6)

    def module_data(self, module, clearance):
        """A module's GET view, from the rover. public: its public fields only; internal and private: all of it."""
        r, s = self.rover, self.site
        full = clearance in ("internal", "private")
        if module == "motion":
            h = self.auth.holder if self.auth.holder and self.auth.alive(self.auth.holder) else None
            d = {"state": r.motion_state(), "mode": "manual" if h and h["kind"] in ("local", "remote") else "auto"}
            if full:
                d.update(pose={"x": round(r.x, 2), "y": round(r.y, 2), "theta": r.heading, "frame": "site-12"},
                         speed=round(r.speed, 3), goal=json.loads(json.dumps(r.goal)), limits={"maxSpeed": DRIVE_MPS},
                         places=list(PLACES))
        elif module == "maps":
            d = {"localization": r.localization()}
            if full:
                d.update(active="site-12", maps=[{"id": "site-12", "version": "sol-1012",
                                                  "sha256": hashlib.sha256(b"site-12 sol-1012").hexdigest(),
                                                  "updatedAt": utc(CLOCK.w0 - 86400)}])
        elif module == "tools":
            d = {}
            if full:
                ok = not (r.safe_mode or r.halt is not None)
                d["tools"] = [{"id": "arm", "kind": "robotic-arm", "attached": True, "enabled": ok,
                               "loaded": r.arm == "deployed", "status": "healthy"},
                              {"id": "drill", "kind": "percussion-drill", "attached": True, "enabled": ok,
                               "loaded": r.drill_left > 0, "status": "healthy"},
                              {"id": "mastcam", "kind": "camera", "attached": True, "enabled": True, "status": "healthy"},
                              {"id": "spectrometer", "kind": "x-ray-spectrometer", "attached": True, "enabled": ok,
                               "status": "healthy"}]
        elif module == "power":
            d = {"mode": r.power_mode}
            if full:
                d.update(sources=[{"id": "battery", "kind": "li-ion", "socPct": round(r.battery, 1), "healthPct": 91,
                                   "charging": r.solar_w() > r.draw_w()},
                                  {"id": "solar", "kind": "solar-array"}],
                         budgetW=BUDGET_W, drawW=r.draw_w(),
                         loads=[{"id": x, "shed": x in r.shed, "priority": 1 if x in VITAL_LOADS else 2}
                                for x in LOADS])
        elif module == "redundancy":
            d = {"degraded": r.degraded()}
            if full:
                d["units"] = [dict(u) for u in r.units.values()]
        elif module == "recorder":
            d = {"recording": True}
            if full:
                d.update(retentionSec=RETENTION_SEC, usedPct=round(100.0 * len(r.blackbox) * SAMPLE_EVERY
                                                                   / RETENTION_SEC, 1),
                         frozen=[{k: v for k, v in f.items() if not k.startswith("_")} for f in r.frozen])
        elif module == "permits":
            d = {"lockedOut": self.locked_out()}
            if full:                                 # who placed one is about a person: private
                d["permits"] = [{k: v for k, v in p.items() if k != "placedBy" or clearance == "private"}
                                for p in self.permits.values()]
        else:
            d = {}
            if full:
                at = utc()
                d["readings"] = [{"name": "temperature", "value": round(s.temp, 1), "unit": "Cel", "at": at},
                                 {"name": "wind", "value": round(s.wind, 1), "unit": "m/s", "at": at},
                                 {"name": "dust-opacity", "value": s.tau, "unit": "1", "at": at},
                                 {"name": "radiation", "value": 9.4, "unit": "uGy/h", "at": at}]
        return d

    def module_msg(self, module, clearance):
        with self.lock:
            level = "public" if clearance not in ("internal", "private") else \
                "private" if clearance == "private" and module == "permits" else "internal"
            return self.envelope(f"heart.{module}", self.module_data(module, clearance), level)

    def machine_gate(self, caller, op, args, risk, run, module, why, valid_until=None, aid=None):
        """A physical change that passed its checks. It runs at once for a person at the rover (the test port: being
        there is the proof); otherwise it is an Action that waits for a second person. run(a) checks again what may
        have changed, then asks the flight software; it returns None or (status, code, detail)."""
        who = caller.principal or "the test port"
        if caller.local:
            bad = run(None)
            if bad:
                log(f"HEART refused    {op} from {who}: {bad[0]} {bad[1]}")
                return bad[0], "problem", bad[1:]
            return 200, f"heart.{module}", self.module_msg(module, caller.clearance)
        a = self.new_action(caller, op, args, True, risk, op=True, valid_until=valid_until, aid=aid)
        a["_run"], a["_module"] = run, module
        self.wait_for_person(a, why)
        return 202, "heart.action", a

    def run_waiting(self, a):
        """An approved (or fired) machine Action: its own checks again, then the flight software."""
        bad = a["_run"](a)
        if bad:
            self.mark(a, "expired" if bad[1] == "expired" else "failed", code=bad[1], error=f"{bad[1]}: {bad[2]}")
            log(f"HEART refused    {a['operation']} just before it was sent: {bad[0]} {bad[1]}")
            return bad[0], "problem", bad[1:]
        self.mark(a, "succeeded", result={a["_module"]: self.module_data(a["_module"], "internal")})
        return 200, "heart.action", a

    def still_ok(self, a, lockout=True):
        """Checked again just before a waiting change is sent: a lockout (13.2 rule 27.9) and its Heart-Valid-Until."""
        bad = self.lockout_refusal() if lockout else None
        if bad:
            return bad
        if a is not None and a.get("_valid_until") is not None and now() >= a["_valid_until"]:
            return 409, "expired", "Its Heart-Valid-Until passed before it could be carried out. Nothing was sent."
        return None

    def first_checks(self, caller, body, allowed, valid_until, hazardous=False):
        """Fields, presence, the client's actionId, the time a physical request must carry, and a lockout:
        (aid, refusal)."""
        extra = set(body) - set(allowed) - {"reason", "actionId", "presence"}
        if extra:
            return None, (400, "invalid-request", f"Unknown field: {sorted(extra)[0]}")
        r = body.get("reason")
        if r is not None and (not isinstance(r, str) or len(r) > 500):
            return None, (400, "invalid-request", "reason is text of at most 500 characters")
        bad = self.needs_time(valid_until, hazardous) or self.presence_refusal(body) or self.lockout_refusal()
        if bad:
            return None, bad
        return self.chosen_id(body)

    def machine_op(self, op, body):
        """A changing operation of a machine module this rover offers, asked over the API or as a mission step
        (13.2 rules 26.1 and 27): ((risk, module, run), None) or (None, refusal). run(a) checks again what may have
        changed just before it is sent, then asks the flight software: None, or (status, code, detail)."""
        method, _, path = op.partition(" ")
        parts, r = path.split("/"), self.rover
        body = body if isinstance(body, dict) else {}

        def fields(allowed):
            extra = set(body) - set(allowed) - {"reason"}
            if extra:
                return 400, "invalid-request", f"Unknown field in the body: {sorted(extra)[0]}"
            why = body.get("reason")
            if why is not None and (not isinstance(why, str) or len(why) > 500):
                return 400, "invalid-request", "reason is text of at most 500 characters"
            return None
        if method == "POST" and len(parts) == 6 and parts[1:4] == ["heart", "v1", "redundancy"] \
                and "redundancy" in CARD_MODULES:
            unit, uop = urllib.parse.unquote(parts[4]), parts[5]
            if unit not in r.units or uop not in UNIT_OPS:
                return None, (404, "not-found", f"A unit is one of {', '.join(r.units)}; op is " + ", ".join(UNIT_OPS))
            bad = fields(())
            if bad:
                return None, bad

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                ok, said = r.switch_unit(unit, uop)
                if not ok:
                    return 409, "conflict", f"The flight software did not do it: {said}"
                self.record("system.redundancy.changed", "system", "warning", f"Unit {uop}: {said}",
                            attributes={"unit": unit, "op": uop})
                log(f"HEART redundancy {said} (asked through HEART: {op})")
                return None
            return ("hazardous", "redundancy", run), None
        if op == LOCALIZATION_RESET and "maps" in CARD_MODULES:
            bad = fields(())
            if bad:
                return None, bad

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                r.loc_lost = False
                log(f"HEART maps       localisation reset: visual odometry starts again at {r.where()}")
                return None
            return ("hazardous", "maps", run), None
        if op == "PUT /heart/v1/power/mode" and "power" in CARD_MODULES:
            mode = body.get("mode")
            bad = fields(("mode",))
            if bad:
                return None, bad
            if mode not in POWER_MODES:
                return None, (400, "invalid-request", "mode is performance, balanced, eco or survival")

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                if r.battery < SURVIVAL_OFF and r.power_mode == "survival" and mode != "survival":
                    return 409, "guard-failed", "The battery is too low: the flight software stays in survival mode"
                r.power_mode = mode
                r.mode = "survival" if mode == "survival" else ("idle" if r.mode == "survival" else r.mode)
                if mode == "survival":
                    r.stop_motion()
                log(f"HEART power      power mode {mode}")
                return None
            return ("write", "power", run), None
        if method == "POST" and len(parts) == 7 and parts[1:5] == ["heart", "v1", "power", "loads"] \
                and "power" in CARD_MODULES:
            load, lop = parts[5], parts[6]
            if load not in LOADS or lop not in ("shed", "restore"):
                return None, (404, "not-found", f"A load is one of {', '.join(LOADS)}; op is shed or restore")
            bad = fields(())
            if bad:
                return None, bad
            if lop == "shed" and load in VITAL_LOADS:
                return None, (409, "conflict", "The flight software never sheds the heaters or the radio: the rover "
                                               "would not survive the night, or could not be heard")

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                (r.shed.add if lop == "shed" else r.shed.discard)(load)
                log(f"HEART power      load {load} {lop}: the flight software "
                    + ("switches it off" if lop == "shed" else "switches it on again"))
                return None
            return ("write", "power", run), None
        return None, (404, "not-found", f"This rover offers no operation {op[:80]!r} to a mission: unit switches, "
                                        "the localisation reset, the power mode and loads")

    def motion_hold(self, caller, body):
        """POST /heart/v1/motion/hold: it lowers risk, so no approval, no control and no time limit (13.2 rule 27.1,
        6.3 rule 7.5)."""
        with self.lock:
            if set(body) - {"reason"}:
                return 400, "problem", ("invalid-request", "hold takes only a reason")
            self.rover.hold()
            log(f"HEART motion     POST /heart/v1/motion/hold from {caller.principal or 'the test port'}: no approval, "
                f"no control. The flight software stops and waits at {self.rover.where()}")
            return 200, "heart.motion", self.module_msg("motion", caller.clearance)

    def power_mode(self, caller, body, valid_until=None):
        """PUT /heart/v1/power/mode: a write, and physical (13.2 rule 27.5), so it carries Heart-Valid-Until."""
        with self.lock:
            aid, bad = self.first_checks(caller, body, ("mode",), valid_until)
            if bad:
                return bad[0], "problem", bad[1:]
            op = "PUT /heart/v1/power/mode"
            got, bad = self.machine_op(op, {k: v for k, v in body.items() if k in ("mode", "reason")})
            if bad:
                return bad[0], "problem", bad[1:]
            return self.machine_gate(caller, op, {"mode": body["mode"]}, "write", got[2], "power",
                                     "Physical: a second person confirms the power mode.", valid_until, aid)

    def power_load(self, caller, load, op, body, valid_until=None):
        """POST /heart/v1/power/loads/{id}/{op}: shed or restore a load; a physical write (13.2 rule 27.5)."""
        with self.lock:
            if load not in LOADS or op not in ("shed", "restore"):
                return 404, "problem", ("not-found", f"A load is one of {', '.join(LOADS)}; op is shed or restore")
            aid, bad = self.first_checks(caller, body, (), valid_until)
            if bad:
                return bad[0], "problem", bad[1:]
            path = f"POST /heart/v1/power/loads/{load}/{op}"
            got, bad = self.machine_op(path, {})
            if bad:
                return bad[0], "problem", bad[1:]
            return self.machine_gate(caller, path, {}, "write", got[2], "power",
                                     "Physical: a second person confirms the load.", valid_until, aid)

    def redundancy_op(self, caller, unit, op, body, valid_until=None):
        """POST /heart/v1/redundancy/{unit}/{op}: switch-to, isolate or restore. Destructive in the standard, and
        hazardous under the space profile (postRedundancyUnitOp): never automatic; two people with the rover-systems
        qualification approve it with proof of presence, which arms it; the second fires it. Across a delay longer
        than the arm window, it goes in a mission as a pre-approved step instead (13.2 rule 26.9)."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            path = f"POST /heart/v1/redundancy/{unit}/{op}"
            who = caller.principal or "the test port"
            if unit not in self.rover.units or op not in UNIT_OPS:
                return 404, "problem", ("not-found", f"A unit is one of {', '.join(self.rover.units)}; op is "
                                                     + ", ".join(UNIT_OPS))
            if caller.kind != "human":
                log(f"HEART refused    {path} from {who}: 403 capability-not-allowed (hazardous: never automatic)")
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic: a unit "
                                                                  "switch through HEART is always asked by a person")
            aid, bad = self.first_checks(caller, body, (), valid_until, hazardous=True)
            if bad:
                log(f"HEART refused    {path} from {who}: {bad[0]} {bad[1]}")
                return bad[0], "problem", bad[1:]
            bad = self.qualified({"requiresQualification": ["rover-systems"]}, caller)
            if bad:
                log(f"HEART refused    {path} from {who}: 403 not-qualified")
                return bad[0], "problem", bad[1:]
            got, _ = self.machine_op(path, {})
            a = self.new_action(caller, path, {}, True, "hazardous", op=True, valid_until=valid_until, aid=aid)
            a["_run"], a["_module"] = got[2], "redundancy"
            if caller.local:
                return self.begin_arm(a, "test-port")
            self.wait_for_person(a, "A unit switch is hazardous (the space profile): it cannot be undone from the "
                                    "ground if the other unit does not answer.")
            return 202, "heart.action", a

    def localization_reset(self, caller, body, valid_until=None):
        """POST /heart/v1/localization/reset: hazardous under the space profile. A person, not the one who asked,
        approves it with proof of presence, which arms it, and fires it."""
        with self.lock:
            self.hazard_tick()
            if caller.kind != "human":
                log(f"HEART refused    {LOCALIZATION_RESET} from {caller.principal}: 403 capability-not-allowed (a "
                    "hazardous request is never automatic)")
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic")
            aid, bad = self.first_checks(caller, body, (), valid_until, hazardous=True)
            if bad:
                return bad[0], "problem", bad[1:]
            got, _ = self.machine_op(LOCALIZATION_RESET, {})
            a = self.new_action(caller, LOCALIZATION_RESET, {}, True, "hazardous", op=True, valid_until=valid_until,
                                aid=aid)
            a["_run"], a["_module"] = got[2], "maps"
            if caller.local:
                return self.begin_arm(a, "test-port")
            self.wait_for_person(a, "A localisation reset is hazardous (the space profile): a wrong position makes the "
                                    "rover drive where it believes the way is clear, and it cannot be undone from the "
                                    "ground.")
            return 202, "heart.action", a

    # ---- module permits (13.2 rule 27.9): lockouts and tags

    def locked_out(self):
        return any(p["kind"] == "lockout" for p in self.permits.values())

    def lockout_refusal(self):
        """(409, locked-out, detail) while any lockout is in place, else None."""
        if not self.locked_out():
            return None
        held = [f"{p['id']} (by {p['placedBy']})" for p in self.permits.values() if p["kind"] == "lockout"]
        return 409, "locked-out", ("A lockout is in place: nothing physical runs until it is removed. Held: "
                                   + ", ".join(held) + ".")

    def permit_post(self, caller, body):
        """POST /heart/v1/permits: a lockout or tag. It lowers risk: no approval (13.2 rule 27.9)."""
        with self.lock:
            kind, pid, reason = body.get("kind", "lockout"), body.get("id"), body.get("reason")
            if set(body) - {"id", "kind", "reason"} or kind not in ("lockout", "tagout"):
                return 400, "problem", ("invalid-request", "A permit is {\"kind\": lockout or tagout, \"id\"?, "
                                                           "\"reason\"?}")
            if pid is None:
                pid = f"permit-{len(self.permits) + 1}-{secrets.token_hex(2)}"
            if not isinstance(pid, str) or not UNIT_ID.match(pid):
                return 400, "problem", ("invalid-request", "id is 1 to 64 letters, digits, dots, colons, dashes or "
                                                           "underscores")
            if reason is not None and (not isinstance(reason, str) or len(reason) > 500):
                return 400, "problem", ("invalid-request", "reason is text of at most 500 characters")
            if pid in self.permits:
                return 409, "problem", ("conflict", "A permit with that id is in place")
            by = caller.principal or "test-port"
            self.permits[pid] = {"id": pid, "kind": kind, "placedBy": by, "at": utc(),
                                 **({"reason": reason} if reason else {})}
            self.record("system.permit.placed", "system", "warning", f"A {kind} was placed: {pid}"
                        + (f" ({reason})" if reason else ""), attributes={"permit": pid, "by": by})
            log(f"HEART permits    {by} places a {kind} ({pid}): no approval. "
                + ("Every physical request now answers 409 locked-out" if kind == "lockout" else "A tag, for information"))
            return 200, "heart.permits", self.module_msg("permits", caller.clearance)

    def permit_delete(self, caller, pid, body, valid_until=None):
        """DELETE /heart/v1/permits/{id}: hazardous, and only by the person who placed it (403 otherwise)."""
        with self.lock:
            self.hazard_tick()
            by = caller.principal or "test-port"
            p = self.permits.get(pid)
            if p is None:
                return 404, "problem", ("not-found", "No such permit")
            if p["placedBy"] != by:
                log(f"HEART refused    DELETE /heart/v1/permits/{pid} from {by}: 403 capability-not-allowed (only "
                    f"{p['placedBy']}, who placed it)")
                return 403, "problem", ("capability-not-allowed", "Only the person who placed it may remove it")
            if caller.kind != "human":
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic")
            if set(body) - {"reason", "actionId", "presence"}:
                return 400, "problem", ("invalid-request", "Removing a permit takes a reason")
            bad = self.needs_time(valid_until, True) or self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            aid, bad = self.chosen_id(body)
            if bad:
                return bad[0], "problem", bad[1:]

            def run(a):
                bad = self.still_ok(a, lockout=False)    # the removal of a lockout passes it
                if bad:
                    return bad
                q = self.permits.pop(pid, None)
                if q is None:
                    return 409, "conflict", "The permit is gone already"
                self.record("system.permit.removed", "system", "warning", f"A {q['kind']} was removed by the person "
                            f"who placed it: {pid}", attributes={"permit": pid, "by": by})
                log(f"HEART permits    {pid} removed by {by}, who placed it"
                    + ("" if self.locked_out() else ": physical requests run again"))
                return None
            a = self.new_action(caller, f"DELETE /heart/v1/permits/{pid}", {}, True, "hazardous", op=True,
                                valid_until=valid_until, aid=aid)
            a["_run"], a["_module"] = run, "permits"
            if caller.local:
                return self.begin_arm(a, "test-port")
            self.wait_for_person(a, "Removing a lockout is hazardous: the rover may move again.")
            return 202, "heart.action", a

    def freeze_now(self, reason, by):
        e = self.rover.freeze(reason)
        self.record("system.recorder.frozen", "system", "warning", f"The black box was frozen: {reason}",
                    attributes={"freeze": e["id"], "by": by})
        log(f"HEART recorder   the black box is frozen ({e['id']}, {reason}): the last {RETENTION_SEC // 60} min are "
            "kept, never erased through HEART")
        return e

    def recorder_freeze(self, caller, body):
        """POST /heart/v1/recorder/freeze: no approval (13.2 rule 27.7)."""
        with self.lock:
            reason = body.get("reason", "Frozen by a person")
            if set(body) - {"reason"} or not isinstance(reason, str) or len(reason) > 500:
                return 400, "problem", ("invalid-request", "freeze takes a reason, text of at most 500 characters")
            self.freeze_now(reason, caller.principal or "test-port")
            return 200, "heart.recorder", self.module_msg("recorder", caller.clearance)

    def recorder_export(self, caller, fid):
        """GET /heart/v1/recorder/export: a frozen stretch, through the Valve. Internal; never public."""
        with self.lock:
            if not caller.sees_internal:
                return 403, "problem", ("insufficient-clearance", "The black box is internal: send a key")
            f = next((x for x in reversed(self.rover.frozen) if not fid or x["id"] == fid), None)
            if f is None:
                return 404, "problem", ("not-found", "No frozen recording" + (f" {fid}" if fid else ""))
            out = {"export": {**{k: v for k, v in f.items() if not k.startswith("_")},
                              "samples": [dict(x) for x in f["_samples"]]}, "privacy": "internal", "redacted": False}
            return 200, "export", out

    # ---- views

    @property
    def current(self):
        return min(self.max, PROMISED_LEVEL)

    def envelope(self, kind, data, privacy="public"):
        return {"specversion": "1.0", "id": str(uuid.uuid4()), "source": f"/heart/{SYSTEM_ID}/{INSTANCE}", "type": kind,
                "time": utc(), "datacontenttype": "application/json", "heartversion": "1.0", "heartprivacy": privacy,
                "data": data}

    @staticmethod
    def clean(a):
        return json.loads(json.dumps({k: v for k, v in a.items() if not k.startswith("_")}))

    def wrap(self, kind, payload, caller):
        with self.lock:
            if kind == "heart.action":
                return self.envelope(kind, self.clean(payload), "internal")
            if kind == "heart.mission":
                return self.mission_msg(payload, caller.sees_internal)
            if kind == "heart.authority":
                return self.authority_msg(caller.sees_internal)
            return payload

    def authority_msg(self, full):
        with self.lock:
            self.auth.tick()
            return self.envelope("heart.authority", self.auth.view(full), "internal" if full else "public")

    def control_view(self, full):
        d = {"max": self.max, "current": self.current, "mode": "observe"}
        if self.stopped_at:
            d["stoppedAt"] = self.stopped_at
        if full:
            d["approvalTimeoutSec"] = APPROVAL_TIMEOUT
            if self.stop_reason:
                d["reason"] = self.stop_reason
        return self.envelope("heart.control", d, "internal" if full else "public")

    def pulse(self, full=False):
        with self.lock:
            d = {"system": {"id": SYSTEM_ID, "name": NAME, "version": VERSION}, "status": self.status,
                 "sequence": self.sequence, "intervalSec": PULSE_SEC}
            if full:
                d["reconnaissance"] = {"state": self.rover.mode}
                d["autonomy"] = {"current": self.current, "max": self.max}
                if self.current < PROMISED_LEVEL:
                    d["autonomy"]["limitedBy"] = "stopped"
                d["tending"] = {"openIssues": sum(a["status"] != "resolved" for a in self.alerts)}
        return self.envelope("heart.pulse", d, "internal" if full else "public")

    def public_alerts(self, n=16, earth=False):
        """The public view of open and recent alerts. earth: with times on this computer's clock, for HEART Hub,
        which counts real time (the rover's clock runs --speed times as fast)."""
        with self.lock:
            keep = ("id", "code", "severity", "status", "detectedAt", "resolvedAt")
            out = []
            for a in reversed(self.alerts[-n:]):
                d = {k: a[k] for k in keep if k in a}
                if earth:
                    d["detectedAt"] = utc(CLOCK.earth(a["_t"]))
                    if "_rt" in a:
                        d["resolvedAt"] = utc(CLOCK.earth(a["_rt"]))
                out.append(self.envelope("heart.arrhythmia", d))
            return out

    def properties(self, clearance):
        r = self.rover
        with self.lock:
            nxt = self.link.next_pass()
            items = [  # name, value, unit, privacy
                ("battery_pct", round(r.battery, 1), "%", "public"),
                ("battery_status", "survival" if r.power_mode == "survival" else "low" if r.battery_low else "ok",
                 None, "public"),
                ("rover_mode", r.mode, None, "internal"),
                ("place", r.place, None, "internal"),
                ("position_x_m", round(r.x, 2), "m", "internal"),
                ("position_y_m", round(r.y, 2), "m", "internal"),
                ("speed_mps", round(r.speed, 3), "m/s", "internal"),
                ("odometer_m", round(r.odometer, 1), "m", "internal"),
                ("tilt_deg", r.tilt, "deg", "internal"),
                ("arm", r.arm, None, "internal"),
                ("samples_taken", len(r.samples), "1", "internal"),
                ("wheel_currents_a", ", ".join(f"{c:.2f}" for c in r.currents), None, "internal"),
                ("solar_w", r.solar_w(), "W", "internal"),
                ("draw_w", r.draw_w(), "W", "internal"),
                ("power_mode", r.power_mode, None, "internal"),
                ("safe_mode", r.safe_mode, None, "internal"),
                ("prime_radio", r.prime("x-band-radio")["id"], None, "internal"),
                ("radio_b_healthy", self.read(f"{SYSTEM_ID}.radio_b_healthy"), None, "internal"),
                ("in_contact", self.link.contact(), None, "internal"),
                ("light_delay_s", self.link.delay, "s", "internal"),
                ("next_pass", utc(nxt) if nxt else None, None, "internal"),
                ("local_solar_time", time.strftime("%H:%M", time.gmtime(self.site.lmst(now()))), None, "internal"),
            ]
        level = {"public": 0, "internal": 1, "private": 2}
        out = []
        for name, value, unit, privacy in items:
            if level[privacy] > level[clearance]:
                continue
            d = {"name": f"{SYSTEM_ID}.{name}", "privacy": privacy, "value": value, "writable": False, "time": utc()}
            if unit:
                d["unit"] = unit
            out.append(self.envelope("heart.property", d, privacy))
        return out

    def rhythm(self, clearance):
        with self.lock:
            out = []
            for e in reversed(self.events):
                if e["_privacy"] == "private" and clearance != "private":
                    continue
                d = self.clean(e)
                if clearance != "private":
                    d.pop("attributes", None)        # attributes are private (rhythm schema)
                out.append(self.envelope("heart.rhythm", d, e["_privacy"]))
            return out

    def card(self, caller, port):
        d = {"system": {"id": SYSTEM_ID, "name": NAME, "version": VERSION}, "featureSet": "basic",
             "bindings": ["http-server"], "endpoints": {"api": f"http://127.0.0.1:{port}/heart/v1"},
             "pulse": {"intervalSec": PULSE_SEC},
             "modules": list(CARD_MODULES), "profiles": list(PROFILES),
             "shares": {"pulse": "public", "arrhythmia": "public", "property": "internal", "rhythm": "internal",
                        "action": "internal", "control": "public", "authority": "public", "safety": "public",
                        "mission": "public", **{m: "public" for m in MACHINE_MODULES if m in CARD_MODULES}},
             "limits": {"minLeaseSec": MIN_LEASE, "maxLeaseSec": MAX_LEASE, "armWindowSec": ARM_WINDOW,
                        "maxValidSec": MAX_VALID_SEC},
             "autonomy": {"level": PROMISED_LEVEL}, "template": TEMPLATE}
        if caller.sees_internal:
            d["capabilities"] = CAPABILITIES     # internal: shown only to a caller with that clearance
            d["authority"] = {"kinds": list(KINDS), "onLinkLoss": dict(ON_LINK_LOSS)}
        return self.envelope("heart.card", d)


def _cap(name, title, risk, callers, description, schema=None, **extra):
    return {"name": name, "title": title, "kind": "product", "risk": risk, "privacy": "internal", "physical": True,
            "needsAuthority": True, "callers": callers, "reversible": False, "idempotent": True,
            "description": description,
            "inputSchema": schema or {"type": "object", "properties": {}, "additionalProperties": False}, **extra}


def _one(key, values=None):
    p = {"enum": values} if values else {"type": "string", "minLength": 1, "maxLength": 64}
    return {"type": "object", "properties": {key: p}, "required": [key], "additionalProperties": False}


CAPABILITIES = [
    _cap("rover.drive", "Drive to a place", "write", ["human", "rule"],
         "Drive to a named place at the site, along the flight software's own path, at 4 cm/s with its hazard checks. "
         "Only the control holder may. Like every physical command here it carries Heart-Valid-Until (at most an hour "
         "ahead); from the ground a second person approves it. The flight software never drives with the arm out.",
         _one("to", list(PLACES))),
    _cap("rover.arm", "Deploy or stow the arm", "write", ["human", "rule"],
         "Deploy the robotic arm to the work position, or stow it for driving. It takes five minutes, and only while "
         "the rover stands still.", _one("position", ["deployed", "stowed"])),
    _cap("rover.sample", "Drill a sample", "write", ["human", "rule"],
         "Drill a rock and keep the powder for the instruments: twenty minutes, with the arm deployed, at the rock.",
         _one("target", list(ROCKS))),
    _cap("rover.comm", "Point the antenna for a pass", "write", ["human", "rule"],
         "Slew the high-gain antenna to Earth for a communication pass, and keep the radio talking through it.",
         _one("window")),
    _cap("rover.leave-safe-mode", "Leave safe mode", "write", ["human"],
         "Ask the flight software to leave safe mode. It runs its own checks and decides; with a wheel motor still "
         "cut it stays in safe mode. A request, not a release: HEART never releases safe mode itself."),
    _cap("rover.pyro", "Fire a pyrotechnic seal", "hazardous", ["human"],
         "Fire the pyrotechnic seal of the sample tube: it can never be undone. Hazardous: never automatic; two "
         "different people with the rover-systems qualification approve it with proof of presence, which arms it; "
         "the second fires it within the arm window. The rover must stand still with its arm stowed and the battery "
         "at 30 % or more, checked when it is armed and when it is fired. In a mission it waits for its own people.",
         _one("device", ["sample-tube-seal"]),
         preconditions=[{"signal": f"{SYSTEM_ID}.speed_mps", "op": "==", "value": 0},
                        {"signal": f"{SYSTEM_ID}.arm_deployed", "op": "==", "value": 0},
                        {"signal": f"{SYSTEM_ID}.battery_pct", "op": ">=", "value": 30}],
         approvalsRequired=2, requiresQualification=["rover-systems"]),
]
CAPS = {c["name"]: c for c in CAPABILITIES}


class Twin:
    """The rover's twin: a copy of where the rover is, its arm and its battery, that predicts what each step of a
    mission would do, touching nothing (API Standard 13.2 rule 26.7). Times are rover seconds."""

    def __init__(self, heart, mission):
        r = heart.rover
        self.h, self.pos, self.arm, self.battery = heart, r.pos, r.arm, r.battery
        self.units = json.loads(json.dumps(r.units))
        self.guard = None if not r.safe_mode and r.halt is None else r.guard()
        self.ends, self.t = mission["_ends"], now()

    def read(self, signal, t):
        """A check's value as the twin predicts it at rover time t."""
        name = signal.rsplit(".", 1)[-1]
        b = self.units["radio-b"]
        got = {"speed_mps": 0.0, "battery_pct": round(self.battery, 1), "arm_deployed": int(self.arm == "deployed"),
               "in_contact": int(self.h.link.contact(t)),
               "radio_b_healthy": int(b["status"] == "healthy" and not b["isolated"])}
        return got[name] if name in got else self.h.read(signal)

    def operation(self, op, body):
        """An operation step: (ok, note)."""
        if op.startswith("POST /heart/v1/redundancy/"):
            unit, uop = op.split("/")[4], op.split("/")[5]
            u = self.units[unit]
            group = [v for v in self.units.values() if v["group"] == u["group"]]
            if uop == "switch-to":
                if u["role"] == "prime" or u["isolated"] or u["status"] != "healthy":
                    return False, f"{unit} is not a healthy backup unit: the flight software would refuse it"
                for v in group:
                    v["role"] = "prime" if v is u else "backup"
                return True, f"{unit} becomes the prime {u['group']}"
            if uop == "isolate":
                if u["role"] == "prime":
                    return False, f"{unit} is the prime unit: the flight software would refuse it"
                u["isolated"] = True
                return True, f"{unit} is isolated"
            u["isolated"] = False
            return True, f"{unit} is restored as the backup {u['group']}"
        if op == LOCALIZATION_RESET:
            return True, "visual odometry starts again from the last good image"
        if op == "PUT /heart/v1/power/mode":
            return True, f"power mode {body.get('mode')}"
        return True, f"load {op.split('/')[5]} {op.split('/')[6]}"

    def expect(self, step):
        cap, args = step.get("capability"), step.get("arguments", {})
        if self.guard:
            return {"ok": False, "note": f"refused now by the flight software: {self.guard}"}
        start = max(self.t, parse_time(step["at"]) if "at" in step else self.t)
        ok, note, sec = True, "", 0.0
        if cap is None:
            ok, note = self.operation(step["operation"], step.get("body", {}))
            if step.get("preapproved"):
                note += ". Pre-approved: it fires on board at its time, inside its window, with nobody asked"
        elif cap == "rover.drive":
            to = PLACES[args["to"]]
            d = dist(self.pos, to)
            sec = d / DRIVE_MPS
            ok = self.arm == "stowed"
            note = f"drives {d:.1f} m to {args['to']} in {sec / 60:.0f} min" + ("" if ok else ": the arm is out")
            self.pos, self.battery = to, self.battery - 0.0017 * sec
        elif cap == "rover.arm":
            sec, self.arm = ARM_SEC, args["position"]
            note = f"{'deploys' if args['position'] == 'deployed' else 'stows'} the arm in {ARM_SEC // 60} min"
        elif cap == "rover.sample":
            sec = DRILL_SEC
            ok = self.arm == "deployed" and dist(self.pos, PLACES[args["target"]]) < 0.5
            note = f"drills {args['target']} for {DRILL_SEC // 60} min" + ("" if ok else ": not at the rock with the arm out")
        elif cap == "rover.comm":
            sec, note = SLEW_SEC, f"points the antenna for {args['window']}"
        elif cap == "rover.pyro":
            note = ("fires the seal. Pre-approved: it fires on board at its time, with nobody asked" if
                    step.get("preapproved") else "fires the seal. Hazardous: it waits for two people, then is armed "
                                                 "and fired")
        else:
            note = "asks the flight software to leave safe mode"
        late = "validForSec" in step and "at" in step and self.t > parse_time(step["at"]) + step["validForSec"]
        if late:
            ok, note = False, note + ". The step before ends after this step's validForSec: it would be refused"
        failed = self.h.failed_checks(step.get("preconditions"), read=lambda sig: self.read(sig, start))
        if failed and not late:
            ok, note = False, note + ". A precondition would not hold: " + "; ".join(failed)
        self.t = start + sec
        out = {"ok": ok, "note": note, "durationSec": round(sec), "doneBy": utc(self.t)}
        if not step.get("preapproved"):          # a pre-approved step's expected is what its approvers sign
            out["batteryPct"] = round(self.battery, 1)
        if self.t > self.ends:
            out.update(ok=False, note=out["note"] + ". It would not be done before endsBy")
        return out


# ------------------------------------------------------------------------------------------------ the ground

def said(st, kind, out):
    """A short word on an answer, for the console."""
    if st >= 300:
        return f"{st} {out[0]}"
    if kind in ("heart.action", "heart.mission"):
        return f"{st} {out['status']}"
    return str(st)


class Ground:
    """Mission operations on Earth (scenario day): the mission manager (the owner), the flight director, the rover
    planner and the systems engineer. Each is a HEART client of the rover, and everything they send crosses the light
    delay, through the very same functions as the HTTP API. They choose each Action's id themselves (6.3 rule 1), so
    a second person's approval can be sent right behind the request it approves, as real ground teams send command
    loads: two people check every command before it leaves Earth. The switch to radio B is hazardous and cannot be
    armed and fired across the delay, so it is a pre-approved step of the day's timeline (13.2 rule 26.9)."""

    def __init__(self, heart, link):
        self.h, self.link, self.known, self.done = heart, link, {}, set()
        self.ids = {k: str(uuid.uuid4()) for k in ("claim", "view", "late", "plan", "claim2", "leave", "home")}
        self.steps = [
            (1, "claim", self.claim),
            (2, "view", self.drive_view),
            (3, "late", self.late_drive),
            (5, "plan", self.upload),
            (42, "renew", self.renew),
            (46, "simulate", self.simulate),
            (87, "go", self.go),
            (223, "claim2", self.claim2),
            (224, "leave", self.leave),
            (225, "home", self.home),
            (226, "export", self.export),
            (301, "report", self.report),
            (330, "told", self.told),
        ]

    def step(self):
        m = CLOCK.minutes()
        for at, key, fn in self.steps:
            if key not in self.done and m >= at and fn() is not False:
                self.done.add(key)

    def send(self, who, what, call, key=None):
        """Sends one request to the rover. call() runs when it arrives (or never, out of a pass); its answer comes
        back one light delay later, if the rover said it in a pass."""
        delay = self.link.delay / 60

        def arrive():
            st, kind, out = call() or (404, "problem", ("nothing", "nothing waited"))
            word = said(st, kind, out)
            log(f"rover: {met()} {what} from {who} arrives -> {word}")

            def heard():
                if key:
                    self.known[key] = (st, kind, out)
                log(f"ground: {met()} {who} hears back, {delay:g} min later: {what} -> {word}")
            if not self.link.send(heard, up=False):
                log(f"rover: {met()} no station sees the rover: the answer to {what} is not heard on Earth")
        log(f"ground: {met()} {who} sends {what}; it reaches the rover in {delay:g} min")
        self.link.send(arrive, up=True)
        return True

    def approve(self, who, key, what):
        aid = self.ids.get(key, key)
        return self.send(who, f"{who}'s approval of {what} (proof of presence)",
                         lambda: self.h.presence_press(f"{who} {aid}"), key=f"{key}-ok")

    @staticmethod
    def until(minutes):
        return now() + 60 * minutes

    # ---- pass 1: control, a drive, a late command, the day's timeline

    def claim(self):
        self.send("flight-director", "a claim of remote control (lease 1 h)", lambda: self.h.claim(
            FD, {"kind": "remote", "leaseSec": 3600, "reason": "Today's commanding", "actionId": self.ids["claim"]}))
        return self.approve("systems", "claim", "the claim")

    def drive_view(self):
        vu = self.until(40)                         # counted from when it is sent, on Earth
        self.send("flight-director", "rover.drive to outcrop-view (valid 40 min)", lambda: self.h.invoke(
            FD, "rover.drive", {"arguments": {"to": "outcrop-view"}, "actionId": self.ids["view"]},
            valid_until=vu))
        return self.approve("planner", "view", "the drive to outcrop-view")

    def late_drive(self):
        log("ground: (staged) the planner sets a drive valid for 15 minutes, forgetting the 20-minute light delay")
        vu = self.until(15)
        return self.send("flight-director", "rover.drive to rock-1 (valid 15 min)", lambda: self.h.invoke(
            FD, "rover.drive", {"arguments": {"to": "rock-1"}, "actionId": self.ids["late"]},
            valid_until=vu))

    def timeline(self):
        # Rounded up to the whole second, so a step is never due before its rover minute.
        at = lambda m: utc(math.ceil(CLOCK.at_minute(m)))  # noqa: E731
        return {"title": "Sol 1013: sample rock-1", "endsBy": at(260), "simulateFirst": True, "resumeWithinSec": 1800,
                "steps": [
                    {"id": "drive-out", "capability": "rover.drive", "arguments": {"to": "rock-1"}, "at": at(112),
                     "validForSec": 1800, "timeoutSec": 3600},
                    {"id": "arm-out", "capability": "rover.arm", "arguments": {"position": "deployed"}, "at": at(130),
                     "validForSec": 1800, "timeoutSec": 1800},
                    {"id": "sample", "capability": "rover.sample", "arguments": {"target": "rock-1"}, "at": at(140),
                     "validForSec": 1800, "timeoutSec": 3600},
                    {"id": "radio-b", "operation": "POST /heart/v1/redundancy/radio-b/switch-to",
                     "body": {"reason": "Radio A loses frames"}, "preapproved": True, "at": at(RADIO_SWITCH_AT),
                     "validForSec": 600, "onFailure": "skip",
                     "preconditions": [{"signal": f"{SYSTEM_ID}.radio_b_healthy", "op": "==", "value": 1},
                                       {"signal": f"{SYSTEM_ID}.in_contact", "op": "==", "value": 0}]},
                    {"id": "arm-in", "capability": "rover.arm", "arguments": {"position": "stowed"}, "at": at(165),
                     "validForSec": 1800, "timeoutSec": 1800},
                    {"id": "drive-back", "capability": "rover.drive", "arguments": {"to": "camp"}, "at": at(172),
                     "validForSec": 1800, "timeoutSec": 3600, "onFailure": "safe-mode"},
                    {"id": "comm", "capability": "rover.comm", "arguments": {"window": "pass-2"}, "at": at(198),
                     "validForSec": 1800, "timeoutSec": 1800}]}

    def upload(self):
        log("ground: (staged) radio A has lost frames since the last sol. The planner puts the switch to radio B in the "
            "day's timeline: a pre-approved step at T+02:41, between passes, when the radio is idle (13.2 rule 26.9)")
        body = {**self.timeline(), "actionId": self.ids["plan"]}
        self.send("planner", "the day's timeline (POST /heart/v1/missions, 7 steps, one pre-approved)",
                  lambda: self.h.mission_post(PLANNER, body))
        return self.approve("flight-director", "plan", "the timeline")

    def lease(self, key):
        got = self.known.get(f"{key}-ok")
        return got[2]["result"]["holder"]["lease"] if got and got[0] == 200 else None

    def renew(self):
        lease = self.lease("claim")
        if not lease:
            return False                  # not heard back yet
        return self.send("flight-director", "a lease renewal", lambda: self.h.authority_post("renew", FD, {"lease": lease}))

    def mission_id(self):
        got = self.known.get("plan-ok")
        return got[2]["result"]["id"] if got and got[0] == 200 else None

    def simulate(self):
        mid = self.mission_id()
        if not mid:
            return False
        return self.send("flight-director", "simulate the timeline on the twin",
                         lambda: self.h.mission_simulate(FD, mid), key="simulate")

    def go(self):
        got = self.known.get("simulate")
        if not got:
            return False
        steps = got[2]["steps"]
        bad = [s["id"] for s in steps if not s.get("expected", {}).get("ok")]
        log(f"ground: {met()} the twin predicts every step: "
            + "; ".join(f"{s['id']} {'ok' if s['expected']['ok'] else 'NOT OK'}" for s in steps))
        if bad:
            log(f"ground: the twin says {', '.join(bad)} would fail: the flight director does not start it")
            return True
        lease, mid = self.lease("claim"), self.mission_id()
        st = next((s for s in steps if s.get("preapproved")), None)
        if st and st.get("actionId"):
            aid = st["actionId"]
            log(f"ground: {met()} the twin shows the radio-b step: it would send {json.dumps(st['wouldSend'])}; "
                f"expected: {st['expected']['note']}. The flight director and the systems engineer approve its "
                "step Action with proof of presence over its digest")
            for who in ("flight-director", "systems"):
                self.send(who, f"{who}'s approval of the radio-b step (proof of presence over its digest)",
                          lambda who=who: self.h.presence_press(f"{who} {aid}"), key=f"radio-{who}")
        self.send("flight-director", "a release of remote control", lambda: self.h.authority_post(
            "release", FD, {"lease": lease}))
        return self.send("flight-director", "start the timeline", lambda: self.h.mission_control(FD, mid, "start", {}))

    # ---- pass 2: the fault report, safe mode left, a drive home

    def claim2(self):
        self.send("flight-director", "a claim of remote control (lease 30 min)", lambda: self.h.claim(
            FD, {"kind": "remote", "leaseSec": 1800, "reason": "Bring the rover home", "actionId": self.ids["claim2"]}))
        return self.approve("systems", "claim2", "the claim")

    def leave(self):
        vu = self.until(40)
        self.send("flight-director", "rover.leave-safe-mode (valid 40 min)", lambda: self.h.invoke(
            FD, "rover.leave-safe-mode", {"arguments": {}, "actionId": self.ids["leave"]}, valid_until=vu))
        return self.approve("systems", "leave", "leaving safe mode")

    def home(self):
        vu = self.until(40)
        self.send("flight-director", "rover.drive to camp (valid 40 min)", lambda: self.h.invoke(
            FD, "rover.drive", {"arguments": {"to": "camp"}, "actionId": self.ids["home"]}, valid_until=vu))
        return self.approve("planner", "home", "the drive to camp")

    def export(self):
        def ask():
            st, kind, out = self.h.recorder_export(OWNER, "")
            if st == 200:
                e = out["export"]
                log(f"rover: the black box export ({e['id']}, frozen on {e['reason']}, {len(e['samples'])} samples) "
                    "goes down through the Valve, to the owner only")
            return st, kind, out
        return self.send("owner", "GET /heart/v1/recorder/export", ask)

    # ---- pass 3: what happened while nobody saw the rover

    def report(self):
        return self.send("owner", "GET /heart/v1/authority (what happened out of contact)",
                         lambda: (200, "heart.authority", self.h.auth.view(True)), key="report")

    def told(self):
        got = self.known.get("report")
        if not got:
            return False
        ll = got[2].get("lastLoss")
        if ll:
            log(f"ground: {met()} pass 3: the rover reports that the flight director's remote lease ran out at "
                f"{ll['at']} with no contact, and the rover was asked to {ll['policy']}: {ll['outcome']}")
        return True


def stage_world(heart, scenario):
    """The staged day's faults, at set rover minutes."""
    if scenario != "day":
        return
    r, m = heart.rover, CLOCK.minutes()
    stall = WHEEL_STALL_AT <= m < WHEEL_CLEAR_AT
    if stall != r.wheel_stall and (stall or m >= WHEEL_CLEAR_AT) and not getattr(r, "_cleared", False):
        r.wheel_stall = stall
        if stall:
            log(f"world: {met()} (staged) the right-middle wheel motor overheats in the sand and stops turning")
        else:
            r._cleared = True
            log(f"world: {met()} (staged) the right-middle wheel motor has cooled: it turns freely again")
    if m >= RADIO_WEAK_AT and not r.radio_a_weak and not getattr(r, "_weak_said", False):
        r._weak_said, r.radio_a_weak = True, True
        r.units["radio-a"]["status"] = "degraded"
        log(f"world: {met()} (staged) radio A's power amplifier is weak, as in the last sol: it loses frames")


# ------------------------------------------------------------------------------------------------ HEART Hub

def identity(path, new=False):
    """Made once from a cryptographic random source, never from anything public."""
    if not new and os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    ident = {"id": secrets.token_hex(8), "claimCode": "".join(secrets.choice(CROCKFORD) for _ in range(20)),
             "key": secrets.token_urlsafe(32)}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(ident, f)
    return ident


def show_claim(ident, url):
    code = "-".join(ident["claimCode"][i:i + 5] for i in range(0, 20, 5))
    print(f"""
  HEART Hub: register this simulated rover
    1. Sign in at {url}/login with your email (a 6-digit code is sent to you).
    2. Open {url}/register?id={ident['id']}
    3. Enter the claim code  {code}
    4. Watch it at {url}/device/{ident['id']}  (private to you until you share it)
""", file=sys.stderr, flush=True)


def post(url, path, body, key=None):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "heart-rover-simulator/1.0",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def monitor(heart, link, url, path, stop):
    """Outbound only. Reports only during a pass, and each report reaches Earth one light delay after the rover
    said it. Between passes HEART Hub hears nothing, and may show a Flatline: that is what a planned loss of signal
    looks like from Earth. Only the public Pulse and public alerts are sent."""
    host = url.split("://", 1)[-1].split("/")[0].split(":")[0]
    if not url.startswith("https://") and host not in ("127.0.0.1", "localhost"):
        log("HEART Hub: refusing a site without https")
        return
    ident, phase, next_at, last, sent, backoff, claimed = identity(path), "hello", 0.0, 0.0, None, 0, None
    show_claim(ident, url)
    while not stop.is_set():
        with heart.lock:
            seen = (heart.status, tuple((a["code"], a["status"]) for a in heart.alerts[-16:]))
            contact = link.contact()
        due = time.time() >= next_at or (phase == "report" and seen != sent and time.time() - last >= 10)
        if not due or not contact:
            stop.wait(1)
            continue
        try:
            if phase == "hello":
                status, reply = post(url, f"/v1/devices/{ident['id']}/hello", {
                    "claimHash": hashlib.sha256(f"heart-claim:{ident['claimCode']}".encode()).hexdigest(),
                    "keyHash": hashlib.sha256(ident["key"].encode()).hexdigest(), "template": TEMPLATE})
                if status in (200, 201):
                    phase, next_at = "report", 0
                    log(f"HEART Hub: {url} knows this device")
                elif status == 409:
                    ident = identity(path, new=True)
                    show_claim(ident, url)
                else:
                    log(f"HEART Hub: hello answered {status}; trying again in 10 minutes")
                    next_at = time.time() + 600
                continue
            last, sent = time.time(), seen
            body = {"pulse": heart.pulse(), "alerts": heart.public_alerts(earth=True)}
            if stop.wait(CLOCK.real(link.delay)):            # on its way to Earth
                return
            status, reply = post(url, f"/v1/devices/{ident['id']}/report", body, ident["key"])
            log(f"HEART Hub: {met()} a report said {CLOCK.real(link.delay):g} s ago (one light delay) reaches Earth: "
                f"status {body['pulse']['data']['status']}, {len(body['alerts'])} alerts -> {status}")
            backoff = 0
            if status in (200, 202) and reply.get("claimed") != claimed:
                claimed = reply.get("claimed")
                log("HEART Hub: registered, reports are now stored" if claimed else
                    "HEART Hub: not registered yet, nothing is stored (see the claim code above)")
            if status in (200, 202, 429):
                next_at = time.time() + int(reply.get("nextSec") or PULSE_SEC)
            elif status == 404:
                phase = "hello"
            elif status == 401:
                log("HEART Hub: the site refused this device's key. Reporting has stopped.")
                return
            else:
                log(f"HEART Hub: report answered {status} {reply.get('detail', '')}; not retrying it unchanged")
                next_at = time.time() + 600
        except (OSError, ValueError) as e:
            backoff = min(backoff * 2 or 30, 600)
            log(f"HEART Hub: offline ({e.__class__.__name__}); trying again in {backoff} s. Noticing goes on.")
            next_at = time.time() + backoff


# ------------------------------------------------------------------------------------------------ the HEART API

LOWERS_RISK = ("/heart/v1/tending/stop", "/heart/v1/safety/stop", "/heart/v1/motion/hold", "/heart/v1/permits",
               "/heart/v1/authority/release", "/heart/v1/authority/reclaim")


def lowers_risk(path, body):
    """A request that only lowers risk is never refused for its time (6.3 rule 7.5)."""
    parts = path.split("/")
    if path in LOWERS_RISK:
        return True
    if len(parts) == 6 and parts[1:4] == ["heart", "v1", "missions"] and parts[5] in ("pause", "abort"):
        return True
    return path.endswith("/decision") and body.get("decision") in ("deny", "cancel")


def handler(heart, port, local=False):
    """The HEART API. local=True: the rover's test port (heart.sock): a person at the rover."""

    class H(BaseHTTPRequestHandler):
        def send(self, status, body, ctype="application/cloudevents+json", extra=None):
            raw = json.dumps(body, indent=1).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Heart-Version", "1.0")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def problem(self, status, code, detail, extra=None):
            self.send(status, {"type": f"https://heartcortex.ai/problems/{code}", "title": code.replace("-", " "),
                               "status": status, "detail": detail, "code": code}, "application/problem+json", extra)

        def times(self):
            """Heart-Valid-Until and Heart-Not-Before (Part 4, Section 4.3), on the rover's clock."""
            out = []
            for name in ("Heart-Valid-Until", "Heart-Not-Before"):
                v = self.headers.get(name)
                t = None if v is None else parse_time(v.strip())
                if v is not None and t is None:
                    return None, None, (400, "invalid-request", f"{name} must be an RFC 3339 time")
                out.append(t)
            return out[0], out[1], None

        def caller(self):
            if local:
                return TESTPORT
            auth = self.headers.get("Authorization", "")
            for name, key in heart.keys.items():
                if secrets.compare_digest(auth, f"Bearer {key}"):
                    return CALLERS[name]
            return Caller(None, None)

        def body(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                b = json.loads(self.rfile.read(n) or b"{}") if n else {}
                return b if isinstance(b, dict) else None
            except ValueError:
                return None

        def answer(self, st, kind, payload, c):
            if kind == "problem":
                return self.problem(st, *payload)
            if kind == "export":
                return self.send(st, payload, "application/json")
            if kind == "heart.mission":
                return self.send(st, heart.mission_msg(payload, c.sees_internal))
            if kind in ("heart.safety", "heart.control") or kind.startswith("heart.") and kind[6:] in MACHINE_MODULES:
                return self.send(st, payload)
            msg = heart.wrap(kind, payload, c)
            extra = {"Location": f"/heart/v1/actions/{payload['id']}"} if st == 202 else None
            return self.send(st, msg, extra=extra)

        def do_GET(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            full = c.sees_internal
            if path == "/.well-known/heart-card.json":
                return self.send(200, heart.card(c, port))
            if path == "/heart/v1/pulse":
                return self.send(200, heart.pulse(full))
            if path == "/heart/v1/authority":
                return self.send(200, heart.authority_msg(full))
            if path == "/heart/v1/tending/autonomy":
                with heart.lock:
                    return self.send(200, heart.control_view(full))
            if path == "/heart/v1/safety":
                return self.send(200, heart.safety_msg(full))
            if path == "/heart/v1/arrhythmias":
                if full:
                    with heart.lock:
                        return self.send(200, {"items": [heart.envelope("heart.arrhythmia", heart.clean(a), "internal")
                                                         for a in reversed(heart.alerts)]}, "application/json")
                return self.send(200, {"items": heart.public_alerts(100)}, "application/json")
            if path == "/heart/v1/properties":
                return self.send(200, {"items": heart.properties(c.clearance if c.kind else "public")},
                                 "application/json")
            if path == "/heart/v1/missions":
                return self.send(200, {"items": heart.missions_list(full)}, "application/json")
            if path.startswith("/heart/v1/missions/") and len(path.split("/")) == 5:
                with heart.lock:
                    m = heart.missions.get(path.rsplit("/", 1)[1])
                    if m is None:
                        return self.problem(404, "not-found", "No such mission")
                    return self.send(200, heart.mission_msg(m, full))
            if path == "/heart/v1/rhythm":
                if not full:
                    return self.problem(403, "insufficient-clearance", "Events are internal: send a key")
                return self.send(200, {"items": heart.rhythm(c.clearance)}, "application/json")
            if path == "/heart/v1/actions" or path.startswith("/heart/v1/actions/"):
                with heart.lock:
                    if path == "/heart/v1/actions":
                        if c.clearance != "private":
                            return self.problem(403, "insufficient-clearance", "The Actions list needs the owner key")
                        return self.send(200, {"items": [heart.envelope("heart.action", heart.clean(a), "internal")
                                                         for a in reversed(heart.actions)]}, "application/json")
                    a = next((x for x in heart.actions if x["id"] == path.rsplit("/", 1)[1]), None)
                    if a is None:
                        return self.problem(404, "not-found", "No such Action")
                    if c.clearance != "private" and a["_caller"].principal != c.principal:
                        return self.problem(403, "insufficient-clearance", "Only the owner, or whoever asked, sees it")
                    return self.send(200, heart.envelope("heart.action", heart.clean(a), "internal"))
            if path == "/heart/v1/recorder/export":
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                return self.answer(*heart.recorder_export(c, (q.get("id") or [""])[0]), c)
            parts = path.split("/")
            if len(parts) == 4 and parts[1:3] == ["heart", "v1"] and parts[3] in MACHINE_MODULES \
                    and parts[3] in CARD_MODULES:
                return self.send(200, heart.module_msg(parts[3], c.clearance if c.kind else "public"))
            return self.problem(404, "not-found", "Try /heart/v1/authority, /safety, /missions, /pulse, /arrhythmias, "
                                                  "/properties, /rhythm, /actions, /tending/autonomy or a machine "
                                                  "module: /" + ", /".join(MACHINE_MODULES))

        def do_POST(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            parts = path.split("/")
            if c.kind is None:
                return self.problem(401, "unauthenticated", "Send a key")
            body = self.body()
            if body is None:
                return self.problem(400, "invalid-request", "The body must be a JSON object")
            until, not_before, bad = self.times()
            if bad:
                return self.problem(*bad)
            if not lowers_risk(path, body):
                bad = heart.request_times(until, not_before)      # a changing request may expire (6.3 rule 7)
                if bad:
                    log(f"HEART refused    POST {path} from {c.principal or 'the test port'}: {bad[0]} {bad[1]}")
                    return self.problem(*bad)
            if path == "/heart/v1/missions":
                return self.answer(*heart.mission_post(c, body), c)
            if len(parts) == 6 and parts[1:4] == ["heart", "v1", "missions"]:
                if parts[5] == "simulate":
                    return self.answer(*heart.mission_simulate(c, parts[4]), c)
                return self.answer(*heart.mission_control(c, parts[4], parts[5], body), c)
            if len(parts) == 5 and parts[1:4] == ["heart", "v1", "authority"]:
                op = parts[4]
                if op == "claim":
                    return self.answer(*heart.claim(c, body), c)
                if op in ("renew", "handover", "release", "reclaim"):
                    return self.answer(*heart.authority_post(op, c, body), c)
                return self.problem(404, "not-found", "claim, renew, handover, release or reclaim")
            if len(parts) == 6 and parts[1:4] == ["heart", "v1", "capabilities"] and parts[5] == "invoke":
                return self.answer(*heart.invoke(c, parts[4], body, until, not_before), c)
            if path == "/heart/v1/tending/stop":
                if set(body) - {"reason"}:
                    return self.problem(400, "invalid-request", "Stop takes only a reason")
                st, _, msg = heart.stop(c, body.get("reason") or f"Stop pressed by {c.principal or 'the test port'}")
                return self.send(st, msg)
            if path.startswith("/heart/v1/actions/") and path.endswith("/decision") and len(parts) == 6:
                return self.answer(*heart.decide(c, parts[4], body), c)
            if path.startswith("/heart/v1/actions/") and path.endswith("/execute") and len(parts) == 6:
                return self.answer(*heart.execute(c, parts[4], body), c)
            if path == "/heart/v1/safety/stop":
                st, kind, out = heart.safety_stop(c, body)
                return self.send(st, out) if kind == "heart.safety" else self.problem(st, *out)
            if path == "/heart/v1/safety/release":
                return self.answer(*heart.safety_release(c, body, until), c)
            if path == "/heart/v1/motion/hold" and "motion" in CARD_MODULES:
                return self.answer(*heart.motion_hold(c, body), c)
            if path in ("/heart/v1/motion/goal", "/heart/v1/motion/home", "/heart/v1/motion/jog"):
                return self.problem(403, "capability-not-allowed", "This rover takes drives as rover.drive, to a named "
                                                                   "place; motion offers hold")
            if path == "/heart/v1/localization/reset" and "maps" in CARD_MODULES:
                return self.answer(*heart.localization_reset(c, body, until), c)
            if path == "/heart/v1/permits" and "permits" in CARD_MODULES:
                return self.answer(*heart.permit_post(c, body), c)
            if path == "/heart/v1/recorder/freeze" and "recorder" in CARD_MODULES:
                return self.answer(*heart.recorder_freeze(c, body), c)
            if len(parts) == 7 and parts[1:5] == ["heart", "v1", "power", "loads"] and "power" in CARD_MODULES:
                return self.answer(*heart.power_load(c, parts[5], parts[6], body, until), c)
            if len(parts) == 6 and parts[1:4] == ["heart", "v1", "redundancy"] and "redundancy" in CARD_MODULES:
                return self.answer(*heart.redundancy_op(c, urllib.parse.unquote(parts[4]), parts[5], body, until), c)
            self.refuse()

        def do_PUT(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            if c.kind is None:
                return self.problem(401, "unauthenticated", "Send a key")
            body = self.body()
            if body is None:
                return self.problem(400, "invalid-request", "The body must be a JSON object")
            until, not_before, bad = self.times()
            bad = bad or heart.request_times(until, not_before)
            if bad:
                return self.problem(*bad)
            if path.startswith("/heart/v1/tending/allowlist/") and len(path.split("/")) == 6:
                st, _, (code, detail) = heart.allowlist_put(urllib.parse.unquote(path.split("/")[5]))
                return self.problem(st, code, detail)
            if path == "/heart/v1/tending/autonomy":
                st, kind, out = heart.put_autonomy(c, body)
                return self.send(st, out) if kind == "heart.control" else self.answer(st, kind, out, c)
            if path == "/heart/v1/power/mode" and "power" in CARD_MODULES:
                return self.answer(*heart.power_mode(c, body, until), c)
            return self.refuse()

        def refuse(self):
            self.problem(403, "capability-not-allowed",
                         "This rover takes control requests (POST /heart/v1/authority/{claim, renew, handover, release, "
                         "reclaim}), its capabilities from the control holder, missions (/heart/v1/missions), Stop, "
                         "stop requests and their release, approvals and firing, motion hold, the localisation reset, "
                         "power mode and loads, unit switches (/heart/v1/redundancy/{unit}/{op}), lockouts "
                         "(/heart/v1/permits) and recorder freeze. "
                         "Its fault protection and safe mode are its own, not HEART's.")

        def do_DELETE(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            if path.startswith("/heart/v1/permits/") and len(path.split("/")) == 5 and "permits" in CARD_MODULES:
                if c.kind is None:
                    return self.problem(401, "unauthenticated", "Send a key")
                body = self.body()
                if body is None:
                    return self.problem(400, "invalid-request", "The body must be a JSON object")
                until, not_before, bad = self.times()
                bad = bad or heart.request_times(until, not_before)
                if bad:
                    return self.problem(*bad)
                return self.answer(*heart.permit_delete(c, urllib.parse.unquote(path.rsplit("/", 1)[1]), body, until), c)
            if not (path.startswith("/heart/v1/missions/") and len(path.split("/")) == 5):
                return self.refuse()
            if c.kind is None:
                return self.problem(401, "unauthenticated", "Send a key")
            st, code, detail = heart.mission_delete(path.rsplit("/", 1)[1])
            if st != 204:
                return self.problem(st, code, detail)
            self.send_response(204)
            self.send_header("Heart-Version", "1.0")
            self.end_headers()

        do_PATCH = lambda self: self.refuse()  # noqa: E731

        def log_message(self, *a):
            pass
    return H


class UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


# ------------------------------------------------------------------------------------------------ main

INSTANCE = "sim"
EXPIRING = "physical"                    # which requests must carry Heart-Valid-Until here: every physical one
HAZARDOUS_STEPS = "preapproved"          # hazardous mission steps: two people approve them on the ground (26.9)
HAZARDOUS_OPS = (REDUNDANCY_OP, LOCALIZATION_RESET)   # operations this rover always treats as hazardous


def profile_problems():
    """What breaks the space profile the Card claims (Part 8, Section 3 rule 2): [(requirement, value)]. Nothing is
    clamped to fit: a setting that breaks it stops the simulator at start (rule 3)."""
    out = [(f"requiredModules: card.modules lists {m}", "missing") for m in SPACE["requiredModules"]
           if m not in CARD_MODULES]
    for k, v in (("maxLeaseSec", MAX_LEASE), ("maxValidSec", MAX_VALID_SEC), ("armWindowSec", ARM_WINDOW)):
        if v > SPACE["limits"][k]:
            out.append((f"limits.{k} at most {SPACE['limits'][k]}", f"{v:g}"))
    for op in SPACE["hazardous"]:
        if op not in HAZARDOUS_OPS:
            out.append((f"hazardous: {op} is treated as hazardous", "not hazardous"))
    if HAZARDOUS_STEPS != SPACE["missions"]["hazardousSteps"]:
        out.append(("missions.hazardousSteps: pre-approved hazardous steps", HAZARDOUS_STEPS))
    if EXPIRING != SPACE["expiringCommands"]:
        out.append(("expiringCommands: every physical request carries Heart-Valid-Until", EXPIRING))
    if STOP_CATEGORY not in (0, 1, 2):
        out.append(("stopCategory: a stop request asks for category 0, 1 or 2", str(STOP_CATEGORY)))
    return out


def main():
    global INSTANCE, ARM_WINDOW, MAX_VALID_SEC, MAX_LEASE, CLOCK, CARD_MODULES
    ap = argparse.ArgumentParser(description="A simulated planetary rover with a HEART, reporting to HEART Hub. Demo only.")
    ap.add_argument("--monitor-url", default=os.environ.get("HEART_MONITOR_URL", "https://heartcortex.ai"))
    ap.add_argument("--no-monitor", action="store_true", help="do not report to a monitor site")
    ap.add_argument("--state-file", default="rover-monitor.json", help="the device ID, claim code and key")
    ap.add_argument("--missions-file", default=MISSIONS_FILE, help="where missions are saved, to go on after a restart")
    ap.add_argument("--port", type=int, default=43284, help="local HEART API port (0: none, and no test port socket)")
    ap.add_argument("--scenario", default="day", choices=("day", "none"),
                    help="day: the staged day with the simulated ground (default); none: the rover alone")
    ap.add_argument("--speed", type=float, default=60.0,
                    help="rover seconds per real second (default 60: one rover minute is one real second)")
    ap.add_argument("--light-delay", type=float, default=20.0, help="one-way light delay, rover minutes (default 20)")
    ap.add_argument("--contact", default="passes", choices=("passes", "always"),
                    help="passes: contact only in the staged passes (default); always: never out of contact")
    ap.add_argument("--seed", type=int, default=None, help="random seed, to repeat a run")
    ap.add_argument("--duration", type=float, default=0, help="stop after this many real seconds (0: run until Ctrl-C)")
    ap.add_argument("--battery", type=float, default=76.0, help="the battery's charge at start, percent")
    ap.add_argument("--arm-window", type=int, default=ARM_WINDOW,
                    help="rover seconds an approved hazardous Action stays armed (default 300; the space profile "
                         "allows at most 300)")
    ap.add_argument("--max-valid", type=int, default=MAX_VALID_SEC,
                    help="limits.maxValidSec, rover seconds (default 3600, the profile's most)")
    ap.add_argument("--max-lease", type=int, default=MAX_LEASE,
                    help="limits.maxLeaseSec, rover seconds (default 3600, the profile's most)")
    ap.add_argument("--without-module", action="append", default=[], choices=SPACE["requiredModules"],
                    help="leave a module out of the Card (to see the profile refuse it)")
    ap.add_argument("--brain", action="store_true", help="ask for a brain (it is refused: see Part 8, Section 8)")
    args = ap.parse_args()
    if args.speed <= 0:
        ap.error("--speed must be above 0")
    if args.light_delay < 0 or not 1 <= args.arm_window <= 3600 or args.max_valid < 1 or args.max_lease < MIN_LEASE:
        ap.error("--light-delay is 0 or more; --arm-window 1 to 3600; --max-valid and --max-lease 1 or more")
    ARM_WINDOW, MAX_VALID_SEC, MAX_LEASE = args.arm_window, args.max_valid, args.max_lease
    CARD_MODULES = [m for m in CARD_MODULES if m not in args.without_module]
    bad = profile_problems()
    if bad:                                  # it fails closed: never started with a profile it breaks
        sys.exit("The Card claims the profile space, and this setting breaks it (Part 8, Section 3):\n"
                 + "\n".join(f"  {req}: {val}" for req, val in bad))
    if args.brain:
        rtt = 2 * 60 * args.light_delay
        if rtt > BRAIN_NONCE_SEC:
            sys.exit(f"--brain: refused. A brain lease answers a nonce at most {BRAIN_NONCE_SEC} s old (API Standard "
                     f"7.4 rule 3.1), and this rover's round trip to Earth is {rtt:g} s, so it could never renew one. "
                     "How a craft this far away leases a local model is open (Part 8, Section 8). The rover runs "
                     "brainless: its approved timeline and its own flight software keep it working and safe.")
        sys.exit("--brain: this simulator has no brain module. It is a brainless rover.")

    CLOCK = Clock(args.speed)
    passes = None if args.contact == "always" else PASSES
    link = Link(args.light_delay * 60.0, passes)
    rng = random.Random(args.seed)
    site = Site(rng)
    rover = Rover(rng, site, battery=args.battery)
    heart = Heart(rover, site, link)
    heart.mission_load(args.missions_file)
    ground = Ground(heart, link) if args.scenario == "day" else None
    if not args.no_monitor:
        INSTANCE = identity(args.state_file)["id"]

    print(f"""
  {NAME}
  DEMONSTRATION ONLY. Simulated Mars, rover and mission team. Not flight software, not safety equipment; never
  connect it to a real machine. Its numbers are plausible, not measured.
  HEART watches the rover's health and says who is in control. The rover's own fault protection and safe mode stay
  outside HEART. Profile space: every physical command carries Heart-Valid-Until (at most {MAX_VALID_SEC} s ahead);
  a late one is refused, never run late. The day's timeline is a mission, approved once, run with no contact.
  A unit switch and a localisation reset are hazardous: armed by people's proof of presence, then fired
  (echo <name> <id> > presence.press, with name owner, flight-director, planner or systems). Across the delay a
  hazardous step is pre-approved in a mission by two people, and fires on board at its time. No brain.
  Light delay {args.light_delay:g} min · contact {'always' if passes is None else 'in passes ' + ', '.join(f'T+{a // 60:02d}:{a % 60:02d}-T+{b // 60:02d}:{b % 60:02d}' for a, b in passes)}
  Rover clock {args.speed:g}x: {utc()} at start · scenario {args.scenario}
""", file=sys.stderr, flush=True)

    stop = threading.Event()
    servers = []
    if args.port:
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", args.port), None)
        except OSError as e:
            sys.exit(f"cannot bind port {args.port}: {e}. Free it, or pass --port: the Card gives the real port")
        port = srv.server_address[1]
        srv.RequestHandlerClass = handler(heart, port)
        servers.append(srv)
        log(f"HEART API on http://127.0.0.1:{port}/heart/v1/missions  (owner key for private views: {heart.keys['owner']})")
        log(f"Flight director key (internal views; rover-systems qualification): {heart.keys['flight-director']}")
        log(f"Rover planner key (internal views; no rover-systems qualification): {heart.keys['planner']}")
        log(f"Systems engineer key (internal views; rover-systems qualification): {heart.keys['systems']}")
        log(f"Ground sequencer key (a peer, the ground's planning software; not a person): {heart.keys['sequencer']}")
        log(f"Rover clock: {CLOCK.w0:.3f} at start, {args.speed:g} rover seconds per real second")
        if hasattr(socket, "AF_UNIX"):
            if os.path.exists(SOCKET_NAME):
                os.unlink(SOCKET_NAME)
            old = os.umask(0o177)                  # the test port's socket: only this user may connect (mode 600)
            try:
                usrv = UnixHTTPServer(SOCKET_NAME, handler(heart, port, local=True))
            finally:
                os.umask(old)
            servers.append(usrv)
            log(f"Test port (the local interface, a person at the rover): curl --unix-socket {SOCKET_NAME} "
                "http://localhost/heart/v1/authority")
        for s in servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()
    if not args.no_monitor:
        threading.Thread(target=monitor, args=(heart, link, args.monitor_url, args.state_file, stop),
                         daemon=True).start()

    def watch_leases():
        """Leases are counted on the rover's monotonic clock, so a lost one is noticed within 10 ms."""
        while not stop.wait(0.01):
            with heart.lock:
                heart.auth.tick()
                heart.hazard_tick()
    threading.Thread(target=watch_leases, daemon=True).start()

    def ended(*_):
        raise KeyboardInterrupt              # SIGTERM: stop as on Ctrl-C, and remove the test port's socket
    signal.signal(signal.SIGTERM, ended)
    wall0, last_print, last_t, tick = time.time(), 0.0, now(), 0.2
    try:
        while not stop.is_set():
            t1 = now()
            while last_t < t1 - 1e-9:
                dt = min(5.0, t1 - last_t)
                last_t += dt
                with heart.lock:
                    stage_world(heart, args.scenario)
                    site.step(last_t, dt)
                    rover.step(last_t, dt)
                heart.tend(last_t)
            with heart.lock:
                for fn, delivered in link.due():
                    if delivered:
                        fn()
                    else:
                        log(f"link: {met()} a message from the ground reaches Mars while no station sees the rover: "
                            "it is lost")
                if ground:
                    ground.step()
            if os.path.exists("presence.press"):        # a named person's proof of presence (a passkey tap)
                with open("presence.press") as f:
                    who = f.read().strip()
                # Empty: still being written (echo name > presence.press), so read it again next tick; an empty
                # file older than a second is a mistake, and is dropped with a word.
                if who or time.time() - os.path.getmtime("presence.press") > 1.0:
                    os.unlink("presence.press")
                    if link.delay:
                        log(f"ground: {who.split(' ')[0]}'s proof of presence leaves Earth: it reaches the rover in "
                            f"{link.delay / 60:g} min")
                    link.send(lambda who=who: heart.presence_press(who), up=True)
            for name in ("safemode.press", "wheel.stall", "wheel.clear", "radio.weak", "loc.lost", "battery.at"):
                if not os.path.exists(name):
                    continue
                with open(name) as f:
                    text = f.read().strip()
                os.unlink(name)
                with heart.lock:
                    if name == "safemode.press":
                        rover.enter_safe_mode("its fault protection tripped (safemode.press)")
                    elif name == "wheel.stall":
                        rover.wheel_stall = True
                        log("world: wheel.stall: the right-middle wheel motor stops turning")
                    elif name == "wheel.clear":
                        rover.wheel_stall = False
                        log("world: wheel.clear: the right-middle wheel motor turns again")
                    elif name == "radio.weak":
                        rover.radio_a_weak = True
                        rover.units["radio-a"]["status"] = "degraded"
                        log("world: radio.weak: radio A starts to lose frames")
                    elif name == "loc.lost":
                        rover.loc_lost = True
                        log("world: loc.lost: the wheels slip in sand and visual odometry loses the rover")
                    else:
                        try:
                            rover.battery = max(0.0, min(100.0, float(text)))
                            log(f"world: battery.at: the battery is at {rover.battery:g} %")
                        except ValueError:
                            log("battery.at: write a percentage")
            if time.time() - last_print >= 15:
                last_print = time.time()
                with heart.lock:
                    v = heart.auth.view(True)
                    ctl = f"{v['holder']['kind']}" + (f" ({v['holder'].get('principal')})" if v["holder"].get("principal")
                                                      else "") if v["state"] == "held" else "nobody"
                    r = rover
                    log(f"{met()} rover {r.mode} at {r.where()} · arm {r.arm} · control {ctl}"
                        f"{' · STOPPED' if heart.stopped_at else ''}"
                        + "".join(f" · mission {m['status']} at {m['current']}" for m in heart.missions.values()
                                  if m["status"] in ("running", "paused"))
                        + f" · battery {r.battery:4.1f} % · {'IN CONTACT' if link.contact() else 'no contact'}"
                        f" · radio {r.prime('x-band-radio')['id']} · HEART {heart.status}"
                        f"{' · SAFE MODE' if r.safe_mode else ''}{' · stop requested' if r.halt is not None else ''}"
                        f"{'' if r.power_mode == 'balanced' else ' · power ' + r.power_mode}")
            if args.duration and time.time() - wall0 >= args.duration:
                break
            time.sleep(tick)
    except KeyboardInterrupt:
        pass
    stop.set()
    for s in servers:
        s.shutdown()
        s.server_close()
    if servers and hasattr(socket, "AF_UNIX") and os.path.exists(SOCKET_NAME):
        os.unlink(SOCKET_NAME)
    log("stopped. Control is never saved: after a restart nobody holds it. HEART Hub shows a Flatline if this rover "
        "stays silent for three Pulse intervals, as between passes.")


if __name__ == "__main__":
    main()
