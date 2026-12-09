#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Template: heart/embeddedstandard/warehouse-robot-simulator/v1.2611.2
"""warehouseRobotSimulator.py: a simulated warehouse robot with a HEART inside, that reports to HEART Hub.

A DEMONSTRATION ONLY. There is no robot, no warehouse and no operator: everything is simulated. Its numbers are
plausible, not measured. It is not safety equipment and must never drive a real machine. See README.md beside this
file, and the case study guides/Warehouse-Robot.md.

What it does, in one process and with only the Python standard library:

  * a simulated WAREHOUSE: eight aisles off one cross corridor, a dock with a charger, a pack station, orders that
    arrive now and then (carry a tote from a shelf to the pack station), and people who sometimes walk in the
    robot's aisle;
  * a simulated ROBOT (the product): a small autonomous mobile robot with a motion controller, wheel motors, a
    battery, a localisation system (scan matching against wheel odometry), Wi-Fi, and its own SAFETY SCANNER. The
    scanner is outside HEART: a person within 3 m slows the robot to 0.3 m/s, within 1 m it stops, whatever HEART or
    anyone else says. The robot's ORDER RUNNER (its own mission software, part of the product) carries out orders;
  * a HEART that WATCHES the robot's health: it notices problems, raises alerts with standard fault codes, tells a
    person, serves the HEART API on this computer, and reports public health (status and fault codes only) to a
    HEART Hub site;
  * CONTROL AUTHORITY (module authority, API Standard 13.2 rule 24, Part 6 Section 9.2): at most one holder controls
    the robot, of kind local, remote, fleet or autonomy. Commands that move it (robot.drive, robot.goto: physical,
    needsAuthority) come only from the holder, and anyone else is refused with 409 not-control-holder before any
    approval. remote, fleet and autonomy claims are leases, and destructive, so a person approves them (in this
    simulator: touch button.press for a person's own claim; the order runner's claim, which is not a person's own
    request, is approved in the HEART app over its digest: echo <digest> > app.approve; Part 6, HC 6.3.6(2)(d)). A person at the robot reclaims at once from anyone (its pendant: touch
    pendant.press, or the local interface heart.sock). A lease that is not renewed ends by itself, counted on this
    process's monotonic clock: the robot then applies the link-loss policy set in its Card (remote: hold, fleet:
    stop, autonomy: return-home), HEART raises connectivity.control-lost, and a late command is refused;
  * TELEOPERATION: a simulated remote operator drives with a 0.5 s lease renewed every 0.2 s. Orders run under the
    autonomy holder (the order runner), and Stop (POST /heart/v1/tending/stop) ends its lease with return-home;
  * HAZARDOUS COMMANDS (API Standard 6.3 rule 6, Part 6 Section 9.3): robot.lift raises a pallet. It is hazardous: never
    automatic, two different people with the forklift qualification approve it with proof of presence (in this
    simulator: echo lead > presence.press, then echo owner > presence.press), which ARMS it for armWindowSec; the
    second approver then FIRES it (POST /heart/v1/actions/{id}/execute; here, the same press again). Its preconditions
    (nobody within 3 m, speed 0) are read when it is armed and again when it is fired. robot.drive becomes hazardous
    while a person is within 3 m (riskWhen), and a drive approved before a person walked in is refused before it is sent;
  * the SAFETY module (API Standard 13.2 rule 25, Part 6 Section 9.4): GET /heart/v1/safety shows the robot's own safety
    state; anyone with a key may ask the controller to stop (POST /heart/v1/safety/stop, category 0, 1 or 2), with no
    approval and no control, however unwell the robot is; releasing that stop is hazardous (arm, then fire). The
    emergency stop (touch estop.press, reset with touch estop.release) and the scanner's protective stop are released
    only at the robot, never through HEART;
  * COMMANDS THAT EXPIRE (API Standard 6.3 rules 7 and 8, Part 6 Section 9.5): every command that needs control
    (robot.drive, robot.goto, robot.lift) carries Heart-Valid-Until, at most limits.maxValidSec (2 s) ahead, plus
    armWindowSec for a hazardous one. One that arrives later, or is approved later, is refused with 409 expired and
    nothing is sent. The remote operator's commands are valid for 2 s. Every Action records its stages: accepted,
    started, completed or failed;
  * MISSIONS (module mission, API Standard 13.2 rule 26): a pallet order is a plan, go to the aisle, lift, go to the
    dock, approved once by a person (the order runner's plan in the HEART app: echo <digest> > app.approve; a
    person's own plan also by touch button.press). The robot's twin predicts each step first (simulate). The
    mission holds autonomy control until its endsBy; each step still passes its own checks, and the lift still waits
    for its own two people, arming and firing. A step that fails follows its onFailure. Stop and a reclaim at the
    robot pause it; resuming after resumeWithinSec needs a new approval. Missions are saved, and go on after a
    restart;
  * MACHINE MODULES (API Standard 13.2 rule 27, Part 6 Section 9.6): motion, zones, maps, tools, power, recorder,
    operator, permits and environment, with values from the robot. A goal names a place (POST /heart/v1/motion/goal,
    /motion/home, /power/dock); hold needs no control. Adding a no-go or speed zone, or lowering a limit, is a write;
    loosening one is destructive. A LOCKOUT (POST /heart/v1/permits, no approval) refuses every physical request with
    409 locked-out until the person who placed it removes it (hazardous: arm, then fire); the key switch on the robot
    (touch keyswitch.lock) is a lock HEART can never remove. The BLACK BOX freezes itself on a critical alert and on
    a stop request, and is exported only through the Valve. The front camera is a private stream, never sent out.
    A LOCALISATION RESET (POST /heart/v1/localization/reset) is hazardous: a person approves it, which arms it, and
    fires it;
  * the MOBILE-ROBOT PROFILE (Part 8, Section 4): the Card claims it (profiles: ["mobile-robot"]) and meets it in full:
    the modules authority, safety, motion, zones and permits; leases of at most 1 s (the order runner renews every
    0.25 s, the remote operator every 0.2 s); Heart-Valid-Until at most 2 s ahead; an arm window of at most 30 s; the
    localisation reset hazardous; a stop request with no category asks for category 1. A setting that breaks the
    profile (--arm-window above 30) stops the simulator at start, with the requirement and the value.

Run it:

  python3 warehouseRobotSimulator.py                       # report to https://heartcortex.ai
  python3 warehouseRobotSimulator.py --scenario all        # also stage each fault, one after another
  python3 warehouseRobotSimulator.py --no-monitor          # local only: http://127.0.0.1:43282/heart/v1/authority
  python3 warehouseRobotSimulator.py --monitor-url http://127.0.0.1:8787   # a local monitor site

At first start it prints a device ID and a claim code. Register them at https://heartcortex.ai/register, signed in
with your email, then watch the device at https://heartcortex.ai/device/<ID>. The ID, claim code and key are kept
in warehouse-robot-monitor.json (mode 600), so the same simulated robot comes back after a restart.

Scenarios (--scenario, comma-separated): lowbattery, stall, localization, walkin, teleop, network, lift, estop, person,
safestop, stop, mission, missionbranch, missionpause, coldstore, busyaisle, lockout, all. Each starts at a set time, lasts a while, and is then put right, so you can watch an alert
open, escalate and resolve.

Only public data ever leaves this computer: the Pulse status and the fault codes of open and recent alerts. Who
holds control, the position, the orders, the missions, the scanner's sightings of people, the safety state, the zones,
the lockouts, the black box, the camera and every reading stay local.
"""
import argparse
import calendar
import hashlib
import json
import math
import operator
import os
import re
import random
import secrets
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

SYSTEM_ID = "org.heartaispec.demo.warehouse-robot"
NAME = "Warehouse Robot Simulator (demo)"
VERSION = "1.0.1"  # 1.0.1 (HEART-CORTEX 1.1 release, 9 Dec 2026): the button approves only a person's own request; an AI's or automatic request is approved over its digest in the HEART app (HC 6.3.6(2)(d))
TEMPLATE = "heart/embeddedstandard/warehouse-robot-simulator/v1.2611.2"
PULSE_SEC = 30
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PROMISED_LEVEL = 1                       # the Card's autonomy.level: A1, it notices and tells a person
SOCKET_NAME = "heart.sock"               # the local interface: the robot's pendant

# The simulated warehouse, in metres. x runs along the cross corridor (y = 0), aisle n is at x = 4n.
AISLES = 8
FLOOR_W, FLOOR_D = 40.0, 32.0
DOCK, PACK = (0.0, 0.0), (38.0, 0.0)
AISLE_ENTRY_Y, SHELF_DEPTH = 2.0, (4.0, 30.0)

# The robot's own limits. They live in its controller; HEART reads them and cannot widen them.
MAX_SPEED = 1.5                          # what the drive can do, m/s
CRUISE = 1.2                             # the order runner's cruising speed
SLOW = 0.3                               # the scanner's warning field, or poor localisation
WARN_FIELD_M, PROTECT_FIELD_M = 3.0, 1.0
PICK_SEC, DROP_SEC = 10, 8
STALL_LATCH_SEC = 2.0                    # the controller cuts the motors after a wheel is blocked this long
CHARGE_TO = 90.0
DIRECTIONS = {"north": (0.0, 1.0), "south": (0.0, -1.0), "east": (1.0, 0.0), "west": (-1.0, 0.0)}
PLACES = ["dock", "pack-station"] + [f"aisle-{n}" for n in range(1, AISLES + 1)]

# The human envelope the owner approved once, at commissioning, with proof of presence (API Standard 6.3): a
# person's own teleoperation drive command at up to 1.0 m/s runs at once. Faster, or a goto, needs fresh presence.
DRIVE_ENVELOPE_MPS = 1.0

# Healthy ranges, as in the case study's fault table.
BATTERY_LOW, BATTERY_OK, BATTERY_EMPTY = 20.0, 22.0, 5.0
DISAGREE_SLOW_M, DISAGREE_M = 0.3, 0.5
STALL_LOST_SEC = 120

# Control authority (API Standard 13.2 rule 24). Leases are real seconds on this process's monotonic clock.
KINDS = ["local", "remote", "fleet", "autonomy"]
ON_LINK_LOSS = {"remote": "hold", "fleet": "stop", "autonomy": "return-home"}
POLICIES = ("hold", "stop", "return-home", "finish-task", "continue-mission", "safe-mode")
MIN_LEASE, MAX_LEASE = 0.5, 1.0
OFFER_DEFAULT, OFFER_MAX = 30, 300
RUNNER_LEASE, RUNNER_RENEW = 1.0, 0.25   # the order runner's autonomy lease
TELEOP_LEASE, TELEOP_RENEW = 0.5, 0.2    # the remote operator's lease
APPROVAL_TIMEOUT = 600                   # real seconds a waiting Action waits for a person

# Hazardous commands and the safety module (API Standard 6.3 rule 6, 13.2 rule 25).
ARM_WINDOW = 30                          # real seconds an approved hazardous Action stays armed (--arm-window)
LIFT_MAX_M, LIFT_RATE = 1.8, 0.25        # the pallet lift's top height (m) and speed (m/s)
SCANNER_RANGE_M = 10.0                   # nobody seen within this: the scanner's reading is "10 m or more"
RISK_RANK = {"read": 0, "write": 1, "destructive": 2, "hazardous": 3}
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}
RELEASE_OP = "POST /heart/v1/safety/release"
SAFETY_NOTE = ("HEART's stop request is not a safety function. The robot's own emergency stop and safety scanner are, "
               "and the controller may refuse or delay a stop request.")
STOP_WORDS = {0: "drive and lift power cut at once", 1: "braked to a standstill, then drive and lift power cut",
              2: "braked to a standstill, power kept on, brakes held"}

# Commands that expire, and missions (API Standard 6.3 rules 7 and 8, 13.2 rule 26).
MAX_VALID_SEC = 2                        # the Card's limits.maxValidSec: the longest Heart-Valid-Until on a command
                                         # (a hazardous one may add armWindowSec)

# The product profile the robot claims (Part 8, Section 4; profiles/1.0/mobile-robot.json). A profile only tightens
# HEART. The simulator checks itself against it at start, and refuses to start if it breaks it (Part 8, Section 3).
PROFILES = ["mobile-robot"]
MOBILE_ROBOT = {"requiredModules": ("authority", "safety", "motion", "zones", "permits"),
                "limits": {"maxLeaseSec": 1, "maxValidSec": 2, "armWindowSec": 30},
                "hazardous": ("POST /heart/v1/localization/reset",), "stopCategory": 1}
LOCALIZATION_RESET = "POST /heart/v1/localization/reset"   # hazardous under the profile: arm, then fire
STOP_CATEGORY = 1                        # a stop request that names no category asks for this one
TELEOP_VALID = 2.0                       # the remote operator's commands are valid for 2 s
RESUME_WITHIN = 300                      # a mission's default resumeWithinSec
MISSION_FIELDS = ("title", "steps", "endsBy", "resumeWithinSec", "simulateFirst")
STEP_FIELDS = ("id", "capability", "arguments", "at", "after", "when", "validForSec", "timeoutSec", "onFailure")
STEP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MISSIONS_FILE = "warehouse-robot-missions.json"
READABLE = {"person_nearby_m", "people_in_zone", "speed_mps", "battery_pct"}   # what a check may read
SPEED = 1.0                              # simulated seconds per real second (--speed): the twin's times are real
STAGE_OF = {"approved": ("accepted",), "armed": ("accepted",), "running": ("accepted", "started"),
            "succeeded": ("accepted", "started", "completed"), "failed": ("failed",), "expired": ("failed",),
            "refused": ("failed",)}

SCENARIOS = ("lowbattery", "stall", "localization", "walkin", "teleop", "network", "lift", "estop", "person",
             "safestop", "stop", "mission", "missionbranch", "missionpause", "coldstore", "busyaisle", "lockout")
# When each staged event starts and how long it lasts, in simulated seconds. safestop: the wheel encoder's failure;
# the stop request and its release follow at set times (Stage). lift and walkin: a remote operator's session.
STAGED = {"lowbattery": [(0, 240)], "stall": [(260, 100)], "localization": [(400, 120)], "walkin": [(530, 45)],
          "teleop": [(600, 200)], "network": [(660, 60)], "lift": [(800, 200)], "estop": [(850, 30)],
          "person": [(900, 100)], "safestop": [(1010, 50)], "stop": [(1100, 115)], "mission": [(1220, 80)],
          "missionbranch": [(1300, 45)], "missionpause": [(1345, 110)], "coldstore": [(1460, 45)],
          "busyaisle": [(1462, 45)], "lockout": [(1510, 75)]}

# Machine modules (API Standard 13.2 rule 27; Part 6, Section 9.6).
MACHINE_MODULES = ("motion", "zones", "maps", "tools", "power", "recorder", "operator", "permits", "environment")
CARD_MODULES = ("properties", "authority", "control", "safety", "mission", *MACHINE_MODULES, "custom")
MACHINE_ZONE = "people-scanner"          # the zone the robot's own scanner keeps: source machine, never changed by HEART
ZONE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
ZONE_KINDS = ("no-go", "speed", "cell", "people")
FIRE_EXIT = [[34.5, 4.0], [40.0, 4.0], [40.0, 32.0], [34.5, 32.0], [34.5, 4.0]]   # the fire-exit lane: a no-go zone
LIMITS = {"maxSpeed": MAX_SPEED, "maxAccel": 0.8, "maxForce": 600.0}  # the controller's limits at commissioning
POWER_MODES = ("performance", "balanced", "eco", "survival")
MODE_CAP = {"performance": MAX_SPEED, "balanced": MAX_SPEED, "eco": 0.5, "survival": 0.3}   # m/s in each power mode
BUDGET_W = 700                           # the power budget: what the battery may give for long, W
HEATER_W = {"performance": 650, "balanced": 650, "eco": 300, "survival": 0}   # the battery heater below 5 degrees C
RETENTION_SEC = 600                      # the black box keeps one sample per simulated second, for 10 minutes
RELOCK_SEC = 15                          # pushed by hand, the scan match finds the robot again after this long
HOLD_PAUSE = 30                          # the order runner honours a hold asked through HEART for this long
KEYSWITCH = "keyswitch.lock"             # the key switch on the robot: a lock HEART reports and never removes
CAMERA = "rtsp://127.0.0.1:8554/front"   # the front camera's stream (simulated: there is no video)


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


def utc(t=None, ms=False):
    t = time.time() if t is None else t
    s = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t))
    return s + (f".{int((t % 1) * 1000):03d}Z" if ms else "Z")


def wall(mono):
    """A time on the monotonic clock, as a wall-clock time (for messages only: leases never use the wall clock)."""
    return time.time() - (time.monotonic() - mono)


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
    try:
        t = calendar.timegm((int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6]), 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    if not (1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31 and int(m[4]) < 24 and int(m[5]) < 60 and int(m[6]) < 61):
        return None
    if m[8] not in ("Z", "z"):
        sign = 1 if m[8][0] == "+" else -1
        t -= sign * (int(m[8][1:3]) * 3600 + int(m[8][4:6]) * 60)
    return t + (float(m[7]) if m[7] else 0.0)


def dist(p, q=(0.0, 0.0)):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def place_xy(name):
    if name == "dock":
        return DOCK
    if name == "pack-station":
        return PACK
    return (4.0 * int(name.split("-")[1]), AISLE_ENTRY_Y)


def route_from(p, to):
    """The controller's own path: down the aisle to the corridor, along it, and up the next aisle."""
    (x, y), (tx, ty) = p, to
    pts = []
    if abs(x - tx) > 0.05:
        if abs(y) > 0.05:
            pts.append((x, 0.0))
        pts.append((tx, 0.0))
    if not pts or abs(ty - pts[-1][1]) > 0.05:
        pts.append((tx, ty))
    return pts


def route_length(p, to):
    pts, n = route_from(p, to), 0.0
    for q in pts:
        n, p = n + dist(p, q), q
    return n


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def inside(p, zone):
    """True when the point p is inside the zone's polygon (its first ring), by ray casting."""
    ring = zone["shape"]["coordinates"][0]
    x, y, hit = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def box(x0, y0, x1, y1):
    """A rectangle as a local polygon in the warehouse's frame (metres)."""
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]], "frame": "warehouse"}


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


def staged(scenarios, name, t):
    """True while a staged event of this scenario is running."""
    return name in scenarios and any(s <= t < s + n for s, n in STAGED[name])


def staged_ended(scenarios, name, t):
    return name in scenarios and any(t >= s + n for s, n in STAGED[name])


class Warehouse:
    """The simulated world: orders arriving, and people walking about. Nothing here is a product value."""

    def __init__(self, rng, scenarios):
        self.rng, self.sc = rng, scenarios
        self.orders, self.seq = [], 0
        self.t_order = Timer(rng, 40, 80) if scenarios else Timer(rng, 90, 300)
        self.person_ep = Episode(rng, (1800, 7200), (40, 120))
        self.person_d = None                 # how far the nearest person is from the robot, m (None: nobody near)
        # A person put somewhere by hand (person.at) or by the stage: a distance in m, "unknown" (the scanner's
        # reading does not reach the HEART; the scanner itself still protects the robot), or None.
        self.override, self.unknown = None, False
        # Conditions around the robot, read by its own sensors (module environment). cold: it is in the cold store.
        self.temp, self.humidity, self.floor, self.cold = 18.0, 45.0, "dry", False
        for _ in range(3 if scenarios else 1):
            self.new_order()

    def new_order(self):
        self.seq += 1
        self.orders.append({"id": f"ORD-{self.seq:04d}", "aisle": self.rng.randint(1, AISLES),
                            "depthM": round(self.rng.uniform(*SHELF_DEPTH), 1)})

    def pallet_order(self, aisle, height, on_failure="abort", resume_within=RESUME_WITHIN):
        """A pallet to fetch from a rack at an aisle entrance and bring to the dock: the order runner runs it as a
        mission, because its lift is hazardous."""
        self.seq += 1
        o = {"id": f"ORD-{self.seq:04d}", "aisle": aisle, "kind": "pallet", "heightM": height,
             "onFailure": on_failure, "resumeWithinSec": resume_within}
        self.orders.insert(0, o)
        return o

    def step(self, t, dt):
        if self.t_order.due(t) and t > 0 and len(self.orders) < 12:
            self.new_order()
        target = -22.0 if self.cold else 18.0       # the cold store, or the warehouse floor
        self.temp += max(-2.0 * dt, min(2.0 * dt, target - self.temp))
        self.humidity = 80.0 if self.cold else 45.0
        self.unknown = self.override == "unknown"
        if self.override is not None:
            self.person_d = None if self.unknown else float(self.override)
            return
        # A person walks towards the robot, comes closest, and walks away again.
        if staged(self.sc, "person", t):
            s, n = STAGED["person"][0]
            self.person_d = max(0.6, 0.6 + abs(t - (s + n / 2)) * 0.16)
        elif not self.sc and self.person_ep.active(t):
            mid = (self.person_ep.start + self.person_ep.end) / 2
            self.person_d = max(0.8, 0.8 + abs(t - mid) * 0.25)
        else:
            self.person_d = None
        if self.person_d is not None and self.person_d > 10:
            self.person_d = None


class Robot:
    """The simulated product: its motion controller, drive, battery, localisation, Wi-Fi and safety scanner. HEART
    reads these values, and asks the controller for three things only: move as the control holder asked (drive,
    goto), and carry out a link-loss policy (hold, stop, return-home). The controller decides, and may refuse."""

    def __init__(self, rng, scenarios, world):
        self.rng, self.sc, self.world = rng, scenarios, world
        self.x, self.y = DOCK
        self.mode = "idle"                   # idle working goto teleop pendant holding returning-home stopped charging
        self.path, self.cmd, self.epoch = [], None, None
        self.speed, self.limit, self.heading = 0.0, MAX_SPEED, "east"
        self.battery = 21.0 if "lowbattery" in scenarios else rng.uniform(60, 92)
        self.battery_low = False
        self.wifi_down, self.wifi_ep = False, Episode(rng, (86400, 4 * 86400), (60, 600))
        self.stall_ep = Episode(rng, (3 * 86400, 10 * 86400), (60, 300))
        self.stall_try, self.stall_latched, self.stall_since = 0.0, False, None
        self.disagree = 0.05
        self.field = "clear"
        self.currents = (0.3, 0.3)
        self.odometer = 0.0
        self.lift_h, self.lift_target = 0.0, 0.0        # the pallet lift's height and where it was told to go, m
        self.estop = False                              # the red emergency stop on the robot (estop.press)
        self.halt = None                                # a stop HEART asked for and the controller holds: its category
        self.encoder_fail = False
        self.t = 0.0
        self.emit = lambda *a, **k: None                # set by the HEART: the scanner's private events
        self.still_allowed = lambda epoch: True         # set by the HEART: is control still with that holder?
        self._swapped = self._cleared = self._located = False
        # What the machine modules report (API Standard 13.2 rule 27). The controller keeps its limits and zones;
        # HEART asks it to change them.
        self.limits = dict(LIMITS)
        self.zones = {"fire-exit": {"id": "fire-exit", "kind": "no-go", "shape": {
            "type": "Polygon", "coordinates": [FIRE_EXIT], "frame": "warehouse"}, "active": True, "source": "owner"}}
        self.breached = False
        self.loc_lost, self.relock_at = False, 0.0      # pushed by hand: the scan match has lost the robot
        self.power_mode = "balanced"
        self.goal, self.goal_speed, self.charge_on_arrival = None, None, False
        self.hold_until = -1.0                          # a hold asked through HEART: the order runner waits till then
        self.keyswitch = None                           # when the key switch was turned to LOCKED, or None
        self.blackbox, self.frozen, self.box_t = [], [], -1     # the black box: samples, and frozen stretches
        self.pendant_user = None                        # who is signed in at the pendant

    # ---- what the robot measures

    @property
    def pos(self):
        return (self.x, self.y)

    @property
    def zone(self):
        if dist(self.pos, DOCK) < 1.5:
            return "dock"
        if dist(self.pos, PACK) < 1.5:
            return "pack-station"
        if self.y > 1.5 and self.x > 4 * AISLES + 2:
            return "east-lane"
        if self.y > 1.5:
            return f"aisle-{min(AISLES, max(1, round(self.x / 4)))}"
        return "corridor"

    def where(self):
        return f"{self.zone} ({self.x:.1f}, {self.y:.1f})"

    def people_zone(self):
        """The zone the safety scanner keeps around the robot while someone is in its warning field (source machine)."""
        d = self.world.person_d
        return {"id": MACHINE_ZONE, "kind": "people", "source": "machine",
                "active": d is not None and d < WARN_FIELD_M,
                "shape": box(round(self.x - WARN_FIELD_M, 2), round(self.y - WARN_FIELD_M, 2),
                             round(self.x + WARN_FIELD_M, 2), round(self.y + WARN_FIELD_M, 2))}

    def in_no_go(self, p):
        return next((z["id"] for z in self.zones.values() if z["kind"] == "no-go" and z.get("active", True)
                     and inside(p, z)), None)

    def zone_cap(self):
        """The lowest maxSpeed of the active speed zones the robot is in."""
        caps = [z["maxSpeed"] for z in self.zones.values() if z["kind"] == "speed" and z.get("active", True)
                and "maxSpeed" in z and inside(self.pos, z)]
        return min(caps) if caps else MAX_SPEED

    def heater_w(self):
        return HEATER_W[self.power_mode] if self.world.temp < 5.0 else 0

    def draw_w(self):
        """What the robot draws now, W: electronics, drive, lift, the battery heater in the cold, the lights."""
        base = {"performance": 140, "balanced": 120, "eco": 90, "survival": 60}[self.power_mode]
        lift = 300 if abs(self.lift_h - self.lift_target) > 1e-6 and not (self.estop or self.halt is not None) else 0
        lights = 30 if self.power_mode in ("performance", "balanced") else 0
        return round(base + 350 * self.speed + lift + self.heater_w() + lights)

    def motion_state(self):
        if self.estop or self.halt is not None or self.mode == "stopped":
            return "stopped"
        if self.mode == "holding":
            return "holding"
        if self.mode == "returning-home" and self.path:
            return "homing"
        if self.path or (self.cmd and self.cmd[1] > 0):
            return "moving"
        return "idle"

    def localization(self):
        if self.loc_lost:
            return {"state": "lost", "quality": 0}
        return {"state": "degraded" if self.disagree > DISAGREE_SLOW_M else "good",
                "quality": round(max(0.0, min(1.0, 1 - self.disagree)), 2)}

    def route(self, to):
        return route_from(self.pos, to)

    # ---- what the controller is asked to do (always with the HEART's lock held)

    def follow(self, to, epoch, mode="working"):
        self.path, self.cmd, self.epoch, self.mode = self.route(to), None, epoch, mode
        self.goal, self.goal_speed, self.charge_on_arrival = {"pose": {"x": to[0], "y": to[1]}}, None, False
        self.hold_until = -1.0

    def drive(self, direction, speed, epoch, local):
        self.path, self.epoch, self.goal, self.hold_until = [], epoch, None, -1.0
        self.cmd = (DIRECTIONS[direction], float(speed)) if speed > 0 else None
        self.mode = "pendant" if local else "teleop"
        if speed <= 0:
            self.mode = "idle" if not local else "pendant"

    def goto(self, place, epoch, local):
        self.follow(place_xy(place), epoch, "pendant" if local else "goto")
        self.goal = {"place": place}

    def go(self, goal, epoch, local, speed=None, charge=False):
        """A goal from module motion: a place, a pose or waypoints. The controller plans the path itself."""
        if "place" in goal:
            self.goto(goal["place"], epoch, local)
        else:
            pts = goal["waypoints"] if "waypoints" in goal else [goal["pose"]]
            pts = [place_xy(p) if isinstance(p, str) else (float(p["x"]), float(p["y"])) for p in pts]
            path, at = [], self.pos
            for q in pts:
                path += route_from(at, q)
                at = q
            self.follow(pts[0], epoch, "pendant" if local else "goto")
            self.path = path
            self.goal = json.loads(json.dumps(goal))
        self.goal_speed, self.charge_on_arrival = speed, charge

    def hold(self):
        """Stop and keep position (module motion: hold). The order runner waits HOLD_PAUSE before it goes on."""
        self.path, self.cmd, self.epoch, self.speed, self.goal = [], None, None, 0.0, None
        if self.mode != "stopped":
            self.mode = "holding"
        self.hold_until = self.t + HOLD_PAUSE

    def push_to(self, x, y):
        """A person pushes the robot by hand, brakes released: the wheels turn without the drive, so the scan match
        loses it until it finds the robot again."""
        self.x, self.y, self.path, self.cmd, self.speed = x, y, [], None, 0.0
        self.loc_lost, self.relock_at = True, self.t + RELOCK_SEC

    def freeze(self, reason):
        """The black box keeps its last RETENTION_SEC (a frozen stretch is never overwritten or erased)."""
        n = len(self.frozen) + 1
        samples = [dict(x) for x in self.blackbox]
        e = {"id": f"freeze-{n}", "at": utc(), "reason": reason[:500],
             "from": samples[0]["at"] if samples else utc(), "to": samples[-1]["at"] if samples else utc()}
        self.frozen.append({**e, "_samples": samples})
        return e

    def lift(self, height):
        self.lift_target = float(height)

    def stop_now(self):
        self.path, self.cmd, self.epoch, self.speed, self.mode = [], None, None, 0.0, "stopped"
        self.goal = None

    def safety_stop(self, category):
        """A stop request from HEART, of stop category 0, 1 or 2 (IEC 60204-1). The controller decides, and answers
        with what it did. This one always stops; a real one may refuse or delay."""
        self.halt = category
        self.stop_now()
        return True, f"Stopped at {self.where()}: {STOP_WORDS[category]} (category {category})"

    def safety_release(self):
        """Releases only the stop HEART asked for. The emergency stop and the scanner keep theirs."""
        if self.estop:
            return False, "The emergency stop is pressed: it is reset at the robot"
        self.halt = None
        if self.mode == "stopped":
            self.mode = "idle"
        return True, f"Released at {self.where()}: drive and lift power on again, waiting for the next command"

    def control_changed(self):
        """Control changed hands: whatever the old holder asked for stops at once. A link-loss policy (no epoch)
        is the controller's own and goes on."""
        if self.epoch is not None:
            self.path, self.cmd, self.epoch, self.mode, self.speed = [], None, None, "stopped", 0.0
            self.goal = None
            return True
        return False

    def apply_policy(self, policy):
        """The link-loss policy, carried out by the controller. Returns what it did, in plain words."""
        self.cmd, self.epoch, self.goal = None, None, None
        if policy == "return-home":
            if dist(self.pos, DOCK) < 0.05:
                self.path, self.mode = [], "idle"
                return "Already at the dock: parked there"
            self.path, self.mode, self.goal = self.route(DOCK), "returning-home", {"place": "dock"}
            return f"Driving back to the dock from {self.where()}"
        self.path, self.speed = [], 0.0
        if policy == "stop":
            self.mode = "stopped"
            return f"Stopped at {self.where()}"
        self.mode = "holding"
        return f"Held position at {self.where()}: stopped, brakes on, waiting for a new holder"

    def guard(self):
        """The controller's own refusal of a motion command, whoever asks. None when it can move."""
        if self.estop:
            return "The emergency stop on the robot is pressed. It is reset there, by its own key."
        if self.halt is not None:
            return (f"The robot holds a category {self.halt} stop that was asked for. Release it first "
                    "(POST /heart/v1/safety/release: arm, then fire).")
        if self.battery <= BATTERY_EMPTY:
            return f"The battery is at {self.battery:.0f} %: the controller keeps what is left for the brakes and lights."
        if self.stall_latched:
            return "The left drive wheel is stalled and the motors are cut. A technician must clear it first."
        if self.loc_lost:
            return "The robot does not know where it is: its scan match lost it. Wait, or reset its localisation."
        return None

    def step(self, t, dt):
        self.t, sc = t, self.sc
        # Staged faults, for the demo. Each lasts a while and is then put right.
        was = self.wifi_down
        self.wifi_down = staged(sc, "network", t) or (not sc and self.wifi_ep.active(t))
        if self.wifi_down != was:
            log("world: (staged) the robot's Wi-Fi access point fails: nothing reaches the robot over the network"
                if self.wifi_down else "world: (staged) the Wi-Fi access point is back")
        if "lowbattery" in sc and staged_ended(sc, "lowbattery", t) and not self._swapped:
            self._swapped, self.battery = True, 96.0
            log("world: (staged) a technician swaps in a fresh battery: 96 %")
        stall_now = staged(sc, "stall", t) or (not sc and self.stall_ep.active(t))
        if self.stall_latched and not stall_now and not self._cleared:
            self._cleared = bool(sc)
            self.stall_latched, self.stall_try, self.stall_since = False, 0.0, None
            log("world: (staged) a technician cuts a loose pallet strap out of the left wheel and resets the drive")
        if staged(sc, "localization", t):
            self.disagree = min(1.2, self.disagree + 0.01 * dt)
        elif "localization" in sc and staged_ended(sc, "localization", t) and not self._located:
            self._located, self.disagree = True, 0.05
            log("world: (staged) the shrink-wrapped pallets are moved: the scan match locks on again")
        elif self.rng.random() < 0.05:
            self.disagree = min(0.12, max(0.02, self.disagree + self.rng.gauss(0, 0.01)))
        if staged(sc, "localization", t) and self.disagree > 0.2 and not getattr(self, "_loc_said", False):
            self._loc_said = True
            log("world: (staged) shrink-wrapped pallets in the aisles confuse the laser scan match")
        if self.loc_lost and t >= self.relock_at:
            self.loc_lost = False
            log(f"robot: (controller) the scan match finds the robot again, at {self.where()}")
        enc = staged(sc, "safestop", t)
        if enc != self.encoder_fail:
            log("world: (staged) the left wheel encoder's cable breaks: the controller gets no reading from it"
                if enc else "world: (staged) a technician replaces the encoder cable: the readings are back")
        self.encoder_fail = enc

        # Belt and braces: a motion accepted under one holder never goes on under another (13.2 rule 24.1).
        if self.epoch is not None and not self.still_allowed(self.epoch):
            self.control_changed()

        # The safety scanner: outside HEART. It limits every motion, whoever asked for it.
        d = self.world.person_d
        field = "protective" if d is not None and d < PROTECT_FIELD_M else "warning" if d is not None and d < WARN_FIELD_M else "clear"
        if field != self.field:
            moving = self.mode in ("working", "goto", "teleop", "pendant", "returning-home") and (self.path or self.cmd)
            if field == "warning" and self.field == "clear":
                self.emit("scanner.person-near", "info", f"A person is {d:.1f} m from the robot in {self.zone}: the "
                          f"scanner {'slows it to 0.3 m/s' if moving else 'watches'}.", distanceM=round(d, 1), zone=self.zone)
            elif field == "protective":
                self.emit("scanner.protective-stop", "warning", f"A person is {d:.1f} m from the robot in {self.zone}: "
                          "the scanner stops it (a protective stop, outside HEART).", distanceM=round(d, 1), zone=self.zone)
            elif field == "clear":
                self.emit("scanner.clear", "info", "Nobody near the robot: the scanner lets it go at full speed again.")
            self.field = field
        limit = MAX_SPEED
        if self.disagree > DISAGREE_SLOW_M:
            limit = SLOW                      # the controller does not trust where it is: it creeps
        if field == "warning":
            limit = min(limit, SLOW)
        if self.encoder_fail:
            limit = min(limit, SLOW)          # it cannot measure how far it drives: it creeps
        # The controller's own limits, its power mode and the speed zones it is in (module motion, power, zones).
        limit = min(limit, self.limits["maxSpeed"], MODE_CAP[self.power_mode], self.zone_cap())
        if field == "protective" or self.estop or self.halt is not None:
            limit = 0.0
        self.limit = limit
        if not (self.estop or self.halt is not None) and abs(self.lift_h - self.lift_target) > 1e-6:
            step = LIFT_RATE * dt
            self.lift_h = self.lift_target if abs(self.lift_target - self.lift_h) <= step else (
                self.lift_h + math.copysign(step, self.lift_target - self.lift_h))

        want = 0.0
        if self.path:
            want = min(limit, CRUISE if self.mode == "working" else 1.0, self.goal_speed or MAX_SPEED)
        elif self.cmd:
            want = min(limit, self.cmd[1])
        if want > 0 and self.battery <= 0.5:
            want = 0.0
        # A wheel blocked by a strap: the motor draws a lot and does not turn; the controller cuts it.
        if stall_now and want > 0 and not self.stall_latched:
            self.stall_try += dt
            self.currents = (9.5, 2.1)
            if self.stall_try >= STALL_LATCH_SEC:
                self.stall_latched, self.stall_since = True, t
                self.path, self.cmd, self.speed = [], None, 0.0
                log("robot: (controller) the left drive wheel is blocked: motors cut, the robot stays where it is")
        if self.stall_latched or (stall_now and want > 0):
            want = 0.0

        moved = 0.0
        if want > 0 and self.path:
            left = want * dt
            while left > 1e-9 and self.path:
                tx, ty = self.path[0]
                dd = dist((tx, ty), self.pos)
                if dd > 1e-9:
                    self.heading = ("east" if tx > self.x else "west") if abs(tx - self.x) > abs(ty - self.y) else (
                        "north" if ty > self.y else "south")
                if dd <= left:
                    self.x, self.y = tx, ty
                    left -= dd
                    moved += dd
                    self.path.pop(0)
                else:
                    self.x += (tx - self.x) * left / dd
                    self.y += (ty - self.y) * left / dd
                    moved += left
                    left = 0.0
            if not self.path:
                self.goal = None
                if self.mode == "returning-home":
                    self.mode = "charging" if self.battery < CHARGE_TO else "idle"
                    log(f"robot: (controller) back at the dock{', charging' if self.mode == 'charging' else ''}")
                elif self.mode in ("goto", "pendant"):
                    self.mode = "idle" if self.mode == "goto" else "pendant"
                    self.epoch = None if self.mode == "idle" else self.epoch
                else:
                    self.mode = "idle"
                if self.charge_on_arrival and dist(self.pos, DOCK) < 0.05:
                    self.mode, self.charge_on_arrival = "charging", False
                    log("robot: (controller) docked: charging")
        elif want > 0 and self.cmd:
            (ux, uy), _ = self.cmd
            nx = min(FLOOR_W, max(0.0, self.x + ux * want * dt))
            ny = min(FLOOR_D, max(0.0, self.y + uy * want * dt))
            if self.in_no_go((nx, ny)) and not self.in_no_go(self.pos):
                nx, ny = self.x, self.y               # the controller keeps out of a no-go zone
            moved = dist((nx, ny), self.pos)
            self.x, self.y = nx, ny
            self.heading = next(k for k, v in DIRECTIONS.items() if v == (ux, uy))
        self.speed = moved / dt if dt > 0 else 0.0
        self.odometer += moved
        if not (stall_now and want > 0):
            load = 0.3 + 2.4 * self.speed
            self.currents = (round(load + self.rng.gauss(0, 0.05), 2), round(load + self.rng.gauss(0, 0.05), 2))

        # The battery: driving, standing, an old cell losing charge by itself (lowbattery), the charger at the dock.
        drain = 0.0008 * dt + 0.003 * moved
        if staged(sc, "lowbattery", t):
            drain += 0.01 * dt
        if self.mode == "charging" and dist(self.pos, DOCK) < 0.05:
            drain -= (0.05 if staged(sc, "lowbattery", t) else 0.25) * dt
            if self.battery >= CHARGE_TO:
                self.mode = "idle"
        self.battery = min(100.0, max(0.0, self.battery - drain))
        self.battery_low = self.battery < BATTERY_LOW or (self.battery_low and self.battery < BATTERY_OK)
        if self.battery <= BATTERY_EMPTY and self.power_mode != "survival":
            self.power_mode = "survival"
            log("robot: (controller) the battery is nearly empty: survival mode, only the brakes, lights and radio")
        self.breached = self.in_no_go(self.pos) is not None

        # The black box: one sample per simulated second, the last RETENTION_SEC kept.
        if int(t) != self.box_t:
            self.box_t = int(t)
            d = self.world.person_d
            self.blackbox.append({"at": utc(ms=True), "t": round(t, 1), "x": round(self.x, 2), "y": round(self.y, 2),
                                  "speedMps": round(self.speed, 2), "mode": self.mode, "liftM": round(self.lift_h, 2),
                                  "batteryPct": round(self.battery, 1), "scanner": self.field,
                                  "estop": self.estop, "personM": None if d is None else round(d, 1)})
            del self.blackbox[:-RETENTION_SEC]

    # ---- the checks the HEART reads

    def stalled_long(self):
        return self.stall_latched and self.stall_since is not None and self.t - self.stall_since >= STALL_LOST_SEC

    def main_job_problem(self):
        """CHANGE for a product: None while the robot can do its main job (carry totes between aisles)."""
        if self.battery <= BATTERY_EMPTY:
            return "The battery is nearly empty: the robot cannot carry orders until it is charged or swapped."
        if self.stalled_long():
            return "The left drive wheel has been stalled for over two minutes: the robot cannot move at all."
        if self.encoder_fail:
            return ("The left wheel encoder gives no reading: the controller cannot measure how far the robot drives, "
                    "so it cannot carry orders safely.")
        return None


class Caller:
    """Who sends a request: a principal, an initiator kind (human, rule, peer, ai), whether it came through the
    local interface (the pendant, at the robot), its clearance (public, internal, private), and the qualifications
    its token carries (the heart_qual claim, API Standard 8.2)."""

    def __init__(self, principal, kind, local=False, clearance="public", quals=()):
        self.principal, self.kind, self.local, self.clearance, self.quals = principal, kind, local, clearance, quals

    @property
    def sees_internal(self):
        return self.clearance in ("internal", "private")


OWNER = Caller("owner", "human", False, "private", ("forklift",))       # the warehouse manager
OPERATOR = Caller("operator", "human", False, "internal", ("forklift",))
LEAD = Caller("lead", "human", False, "internal", ("forklift",))        # the shift lead
TEMP = Caller("temp", "human", False, "internal")                        # a temporary picker: no forklift licence
TECH = Caller("technician", "human", False, "internal")                  # a maintenance technician
PENDANT = Caller(None, "human", True, "private")
RUNNER = Caller("order-runner", "rule", False, "internal")
PEOPLE = {"owner": OWNER, "operator": OPERATOR, "lead": LEAD, "temp": TEMP, "technician": TECH}


# ------------------------------------------------------------------------------------------------ the HEART

class Authority:
    """Module authority: one control holder, leases on this process's monotonic clock, the link-loss policy, handover
    and reclaim. It follows the reference implementation (heart-core-rs, crates/heart-core/src/authority.rs). Control
    is never saved: after a restart nobody holds it. Always called with the HEART's lock held."""

    def __init__(self, heart):
        self.h = heart
        self.holder, self.offer, self.last_loss, self.epoch = None, None, None, 0

    @staticmethod
    def now():
        return time.monotonic()

    def alive(self, h):
        return h["kind"] == "local" or h["received"] <= self.now() < h["until"]

    def tick(self):
        """Ends an offer that closed, and a lease that ran out. Runs every 10 ms and before every request."""
        if self.offer and self.now() >= self.offer["until"]:
            self.offer = None
        h = self.holder
        if h and not self.alive(h):
            self.lose(h, f"The {h['kind']} control lease ran out without a renewal")

    def lose(self, h, why):
        """Ends a leased holder's control: the controller carries out the link-loss policy at once."""
        policy = ON_LINK_LOSS.get(h["kind"], "hold")
        if policy == "continue-mission":     # no mission with a stated end ever runs here
            policy = "hold"
        late = max(0.0, self.now() - h["until"])
        self.holder, self.offer = None, None
        self.epoch += 1
        outcome = self.h.robot.apply_policy(policy)
        self.last_loss = {"at": utc(ms=True), "kind": h["kind"], "policy": policy, "outcome": outcome[:500]}
        self.h.record("system.authority.lease-expired", "system", "warning", f"{why}: {policy}. {outcome}.",
                      attributes={"kind": h["kind"], "policy": policy})
        lease = "" if "Stop" in why else f" (a {h['leaseSec']:g} s lease, {h['leaseSec'] + late:.2f} s after its last renewal)"
        self.h.raise_now("connectivity.control-lost", "warning", "Control of the robot was lost",
                         f"{why}{lease}. The robot was asked to {policy}: {outcome}. Nobody holds control until "
                         "someone claims it again.")
        log(f"HEART control    {why}: the controller was asked to {policy} ({outcome})")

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
        return None, (409, "not-control-holder", "This needs control of the robot, and the caller does not hold it "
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
        d.update(kinds=list(KINDS), onLinkLoss=dict(ON_LINK_LOSS), leaseSec={"min": MIN_LEASE, "max": MAX_LEASE})
        if h:
            d["holder"]["since"] = utc(wall(h["since"]), ms=True)
            if h["kind"] != "local":
                d["holder"].update(principal=h["principal"], lease=h["lease"], leaseSec=h["leaseSec"],
                                   leaseUntil=utc(wall(h["until"]), ms=True), onLinkLoss=ON_LINK_LOSS[h["kind"]])
        if self.offer:
            d["offer"] = {"to": {"kind": self.offer["kind"], "principal": self.offer["principal"]},
                          "until": utc(wall(self.offer["until"]), ms=True)}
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
                "local": "local control is claimed only by a person on the local interface (the pendant), or taken "
                         "with POST /heart/v1/authority/reclaim there",
                "remote": "remote control is claimed by a person elsewhere",
                "fleet": "fleet control is claimed by a peer: a Gateway or fleet manager",
                "autonomy": "autonomy control is claimed by the robot's own rules or AI, never by a person"}[kind])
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
                return None, (409, "conflict", "A person at the robot holds control" if h["kind"] == "local"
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
        now = self.now()
        self.holder = {"kind": kind, "principal": None if kind == "local" else c.principal, "caller": c.kind,
                       "lease": None if kind == "local" else str(uuid.uuid4()), "leaseSec": sec, "received": now,
                       "until": now + sec, "since": now, "epoch": self.epoch}
        self.offer = None
        self.h.robot.control_changed()
        what = "system.authority.handed-over" if handover else "system.authority.claimed"
        self.h.record(what, "system", "info", f"Control taken: {kind}" + (f", a {sec:g} s lease" if sec else ""),
                      attributes={"kind": kind})
        self.h.resolve_code("connectivity.control-lost")
        log(f"HEART control    {'handed over to' if handover else 'claimed by'} {c.principal or 'the person at the robot'} "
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
        self.h.robot.control_changed()
        self.h.record("system.authority.released", "system", "info", "Control released")
        log(f"HEART control    released by {c.principal or 'the person at the robot'}: nobody holds control")
        return self.view(True), None

    def reclaim(self, body, c):
        bad = self.fields(body, ("reason",))
        if bad:
            return None, bad
        if not (c.local and c.kind == "human"):
            return None, (403, "capability-not-allowed", "Only a person at the robot can reclaim control: its pendant "
                                                         "(touch pendant.press) or its local interface (heart.sock)")
        self.reclaim_now("the local interface")
        return self.view(True), None

    def reclaim_now(self, how):
        """A person at the robot takes control at once from any holder, without the old holder's link-loss policy."""
        old = self.holder["kind"] if self.holder and self.alive(self.holder) else None
        self.epoch += 1
        now = self.now()
        self.holder = {"kind": "local", "principal": None, "caller": "human", "lease": None, "leaseSec": 0.0,
                       "received": now, "until": now, "since": now, "epoch": self.epoch}
        self.offer = None
        self.h.robot.control_changed()
        self.h.record("system.authority.reclaimed", "system", "warning", "A person at the robot took control"
                      + (f" from the {old} holder" if old else ""))
        self.h.resolve_code("connectivity.control-lost")
        log(f"HEART control    reclaimed by a person at the robot ({how})"
            + (f": the {old} holder lost control at once, without its link-loss policy" if old else ""))

    def stop_autonomy(self):
        """Stop ends an autonomy lease at once, with its policy (13.2 rule 24.9)."""
        h = self.holder
        if h and h["kind"] == "autonomy" and self.alive(h):
            self.lose(h, "Stop ended the robot's own control")


RULES = [
    # code, severity, condition, summary
    ("system.main-function-lost", "critical", lambda r: r.main_job_problem() is not None,
     "The robot cannot carry orders"),
    ("power.battery-low", "warning", lambda r: r.battery_low, "The battery is low"),
    ("actuators.stalled", "error", lambda r: r.stall_latched, "A drive wheel is stalled"),
    ("sensors.disagree", "warning", lambda r: r.disagree > DISAGREE_M,
     "The laser scan match and the wheel odometry disagree"),
    ("connectivity.link-lost", "warning", lambda r: r.wifi_down, "The robot's Wi-Fi link is lost"),
    ("sensors.no-reading", "error", lambda r: r.encoder_fail, "The left wheel encoder gives no reading"),
    ("system.zone-breach", "warning", lambda r: r.breached, "The robot is somewhere its zones do not allow"),
    ("sensors.localization-lost", "error", lambda r: r.loc_lost, "The robot no longer knows where it is"),
    ("power.budget-exceeded", "warning", lambda r: r.draw_w() > BUDGET_W, "The robot draws more power than its budget"),
    ("power.survival", "error", lambda r: r.power_mode == "survival", "The robot is in survival mode"),
]

EXPLAIN = {
    "system.main-function-lost": lambda r: r.main_job_problem() or "",
    "power.battery-low": lambda r: f"Battery {r.battery:.1f} %, below {BATTERY_LOW:.0f} %. The order runner sends the "
                                   "robot to its charger when it holds control; an old cell may need a swap.",
    "actuators.stalled": lambda r: "The left drive wheel draws 9.5 A and does not turn: something is caught in it. The "
                                   "controller cut the motors and the robot stays where it is. A technician must clear "
                                   "and reset the drive.",
    "sensors.disagree": lambda r: f"The laser scan match and the wheel odometry differ by {r.disagree:.2f} m (limit "
                                  f"{DISAGREE_M} m). The controller does not trust its position and creeps at "
                                  f"{SLOW} m/s. Shiny or wrapped goods often confuse the laser.",
    "connectivity.link-lost": lambda r: "The robot cannot reach the warehouse network. A remote operator's renewals "
                                        "cannot arrive, and HEART Hub hears nothing until the link is back. The robot "
                                        "itself keeps working under its own rules.",
    "sensors.no-reading": lambda r: "The left wheel encoder sends nothing: likely a broken cable. The controller cannot "
                                    f"measure how far the robot drives, so it creeps at {SLOW} m/s. A technician must "
                                    "replace the cable.",
    "system.zone-breach": lambda r: f"The robot is at {r.where()}, inside the no-go zone {r.in_no_go(r.pos)}. The "
                                    "controller keeps out of no-go zones itself, so it was moved there by hand or lost "
                                    "its way. Move it out.",
    "sensors.localization-lost": lambda r: "The laser scan match has lost the robot: it was moved without its drive, or "
                                           "the floor changed beyond what its map shows. The controller refuses every "
                                           "goal until it finds itself again, or a person resets its localisation.",
    "power.budget-exceeded": lambda r: f"The robot draws {r.draw_w()} W, over its {BUDGET_W} W budget"
                                       + (f": its battery heater takes {r.heater_w()} W at {r.world.temp:.0f} C"
                                          if r.heater_w() else "") + ". Eco mode lowers the draw.",
    "power.survival": lambda r: f"Power mode survival, battery {r.battery:.0f} %: only the brakes, lights and radio. "
                                "The robot cannot carry orders until it is charged or swapped.",
}

THETA = {"east": 0.0, "north": 1.571, "west": 3.142, "south": -1.571}
MAP = {"id": "hall-a", "version": "2026-11-01", "sha256": hashlib.sha256(b"hall-a 2026-11-01").hexdigest(),
       "updatedAt": "2026-11-01T06:00:00Z"}


class Heart:
    """Minimum Tending (notice, change status, raise, explain, escalate), the gate for requests, control authority
    and the small control module (Stop). No network or model is needed for any of it."""

    def __init__(self, robot, world):
        self.robot, self.world = robot, world
        self.lock = threading.RLock()
        self.sequence, self.status, self.alerts, self.since = 0, "unknown", [], {}
        self.owner_key, self.operator_key = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        self.lead_key, self.temp_key = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
        self.heart_stop = None                # the last stop HEART asked for (safety module)
        self.actions = []                     # every Action, newest last
        self.events, self.event_seq = [], 0   # Rhythm events, newest last
        self.auth = Authority(self)
        self.missions, self.missions_file = {}, None     # module mission: id -> mission, oldest first
        self.permits = {}                     # module permits: lockouts and tags placed through HEART
        self.tech_key = secrets.token_urlsafe(18)
        self.max, self.stopped_at, self.stop_reason = PROMISED_LEVEL, None, None
        self.t = 0.0
        robot.emit = self.scanner_event
        robot.still_allowed = self.auth.control_still

    # ---- noticing

    def tend(self, t):
        with self.lock:
            self.t = t
            self.sequence += 1
            for code, severity, cond, summary in RULES:
                hit = cond(self.robot)
                # A condition must hold for 5 simulated seconds before it is raised: one odd reading is not a fault.
                prev = self.since.get(code)
                self.since[code] = (t if prev is None else prev) if hit else None
                held = hit and t - self.since[code] >= 5
                open_ = self.open_alert(code)
                if held and open_ is None:
                    self.raise_now(code, severity, summary, EXPLAIN[code](self.robot))
                elif not hit and open_ is not None:
                    self.resolve_code(code)
            self.update_status()
            for a in self.actions:
                if a["status"] == "awaiting-approval" and a["_expires"] < time.time():
                    self.mark(a, "expired", error="expired: nobody approved it in time")
                    log(f"HEART action     {a.get('capability') or a.get('operation')} expired: nobody approved it")
            self.hazard_tick()
            self.mission_tick()

    def open_alert(self, code):
        return next((a for a in self.alerts if a["code"] == code and a["status"] != "resolved"), None)

    def update_status(self):
        sev = {a["severity"] for a in self.alerts if a["status"] != "resolved"}
        self.status = "failing" if "critical" in sev else "degraded" if sev else "healthy"

    def raise_now(self, code, severity, summary, explanation):
        if self.open_alert(code):
            return
        a = {"id": str(uuid.uuid4()), "code": code, "severity": severity, "status": "open", "detectedAt": utc(),
             "summary": summary, "explanation": explanation}
        self.alerts = (self.alerts + [a])[-100:]
        self.escalate(a)
        self.update_status()
        if severity == "critical":          # the black box keeps what happened (13.2 rule 27.7)
            self.freeze_now(f"critical alert {code}", "HEART")

    def resolve_code(self, code):
        a = self.open_alert(code)
        if a:
            a.update(status="resolved", resolvedAt=utc())
            log(f"HEART resolved   {code}: {a['summary'].lower()}")
            self.update_status()

    def escalate(self, a):
        """CHANGE for a product: the shift lead's handheld, the fleet dashboard. Here: the console."""
        a["status"] = "escalated"
        log(f"HEART {a['severity']:8} {a['code']}: {a['summary']}. {a['explanation']}")

    def record(self, name, category, severity, summary, privacy="internal", attributes=None):
        self.event_seq += 1
        e = {"sequence": self.event_seq, "name": name, "category": category, "severity": severity, "summary": summary,
             "attributes": {"at": utc(ms=True), **(attributes or {})}, "_privacy": privacy}
        self.events = (self.events + [e])[-300:]

    def scanner_event(self, name, severity, summary, **attrs):
        """The safety scanner's own sightings of people. Private: they show where workers walk, and when."""
        self.record(name, "domain", severity, summary, "private", attrs)
        log(f"PRIVATE  {name}: {summary} (the robot's own scanner; never to HEART Hub)")

    # ---- the gate

    def new_action(self, caller, what, args, physical, risk, op=False, valid_until=None):
        aid = str(uuid.uuid4())
        a = {"id": aid, "status": "running", "risk": risk, "createdAt": utc(), "updatedAt": utc(),
             "initiator": {"kind": caller.kind, "id": caller.principal or "pendant"}, "arguments": args,
             "physical": physical, ("operation" if op else "capability"): what, "_caller": caller,
             "_expires": time.time() + APPROVAL_TIMEOUT, "stages": [],
             "digest": hashlib.sha256(canonical({"system": SYSTEM_ID, "id": aid, "operation": what,
                                                 "arguments": args, "physical": physical}).encode()).hexdigest()}
        if valid_until is not None:                # it is never carried out later (6.3 rule 7)
            a["validUntil"], a["_valid_until"] = utc(valid_until, ms=True), valid_until
        self.actions = (self.actions + [a])[-500:]
        return a

    @staticmethod
    def mark(a, status, code=None, **fields):
        """Sets an Action's status, and records the stage it means (6.3 rule 8): accepted (checked and gated),
        started (sent to the robot), completed or failed (with the problem code that ended it), each with its time.
        It follows the reference implementation (heart-core-rs, crates/heart-core/src/timing.rs), and also ends a
        refused Action with a failed stage."""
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
        now = time.time()
        if until is not None and now >= until:
            return 409, "expired", "The request arrived after its Heart-Valid-Until: nothing was done"
        if not_before is not None and now < not_before:
            return 409, "conflict", "Not before Heart-Not-Before: send it again then", {
                "Retry-After": str(max(1, math.ceil(not_before - now)))}
        return None

    def wait_for_person(self, a, why):
        code = a["digest"][:6].upper()
        if (a.get("operation") or "").startswith("DELETE /heart/v1/permits/"):
            who = a["initiator"]["id"]
            how = (f"Only {who}, who placed it, removes it: their proof of presence for code {code} arms it for "
                   f"{ARM_WINDOW} s, and they fire it with fresh proof (in this simulator: echo {who} > presence.press).")
        elif a["risk"] == "hazardous":
            spec = CAPS.get(a.get("capability")) or {}
            two = spec.get("approvalsRequired", 1) == 2
            quals = spec.get("requiresQualification")
            how = (f"{'Two different people' if two else 'A person'}{' with the ' + ', '.join(quals) + ' qualification' if quals else ''}, "
                   f"not the one who asked, {'approve' if two else 'approves'} code {code} with proof of presence. That arms it for {ARM_WINDOW} s; "
                   f"{'the second approver' if two else 'the approver'} then fires it with fresh proof (in this "
                   "simulator: echo <name> > presence.press, with name owner, operator, lead or temp).")
        elif a["initiator"]["kind"] != "human":
            # The button proves presence only for a person's own request (Part 6, HC 6.3.6(2)(d)): an automatic
            # request is approved with proof over its digest, in the HEART app.
            how = (f"Waiting for a person to confirm code {code} with proof of presence over its digest, in the HEART "
                   f"app (in this simulator: echo {a['digest']} > app.approve). The button never approves it.")
        else:
            how = (f"Waiting for a person to confirm code {code} with proof of presence (in this simulator: touch "
                   "button.press).")
        a.update(status="awaiting-approval", expiresAt=utc(a["_expires"]), explanation=f"{why} {how}")
        log(f"HEART waiting    {a.get('capability') or a.get('operation')} {json.dumps(a['arguments'])}: {why} {how}")

    @staticmethod
    def presence_refusal(body):
        if "presence" in body and "actionId" not in body:
            return 400, "invalid-request", "presence needs actionId"
        if "presence" in body:
            return 403, "presence-invalid", ("This simulator verifies no passkeys: a person approves with the button "
                                             "(touch button.press in its working folder)")
        return None

    def invoke(self, caller, cap, body, valid_until=None, not_before=None):
        """POST /heart/v1/capabilities/{cap}/invoke. Returns (status, kind, payload). valid_until and not_before: the
        request's Heart-Valid-Until and Heart-Not-Before, as seconds since the epoch."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            bad = self.request_times(valid_until, not_before)
            if bad:
                log(f"HEART refused    {cap} from {caller.principal or 'the pendant'}: {bad[0]} {bad[1]}")
                return bad[0], "problem", bad[1:]
            if cap not in CAPS:
                return 403, "problem", ("capability-not-allowed", "This robot offers robot.drive, robot.goto and "
                                                                  "robot.lift only")
            extra = set(body) - {"arguments", "reason", "actionId", "presence", "dryRun"}
            args = body.get("arguments")
            if extra or not isinstance(args, dict):
                return 400, "problem", ("invalid-request", "The body is {\"arguments\": {...}}")
            bad = self.bad_arguments(cap, args)
            if bad:
                return bad[0], "problem", bad[1:]
            who = caller.principal or "the pendant"
            # A lockout refuses every physical request, before anyone is asked (13.2 rule 27.9).
            bad = self.lockout_refusal()
            if bad:
                log(f"HEART refused    {cap} from {who}: 409 locked-out")
                return bad[0], "problem", bad[1:]
            # Control first, before anyone is asked to approve (13.2 rule 24.1).
            epoch, bad = self.auth.control_for(caller)
            if bad:
                log(f"HEART refused    {cap} from {who}: 409 not-control-holder")
                return bad[0], "problem", bad[1:]
            # ... and it must say until when it is valid, a few seconds ahead at most (6.3 rule 7.3).
            if valid_until is None:
                log(f"HEART refused    {cap} from {who}: 400 invalid-request (no Heart-Valid-Until)")
                return 400, "problem", ("invalid-request", "A command that needs control must carry Heart-Valid-Until "
                                                           f"(at most {MAX_VALID_SEC} s ahead)")
            # At most maxValidSec ahead; a hazardous command may add the arm window (Part 8, Section 3 rule 2.4).
            ahead = MAX_VALID_SEC + (ARM_WINDOW if self.risk_now(CAPS[cap]) == "hazardous" else 0)
            if valid_until > time.time() + ahead:
                log(f"HEART refused    {cap} from {who}: 400 invalid-request (Heart-Valid-Until more than "
                    f"{ahead} s ahead)")
                return 400, "problem", ("invalid-request", f"Heart-Valid-Until may be at most {MAX_VALID_SEC} s ahead "
                                        "on this robot (limits.maxValidSec)" + (f"; {ahead} s for a hazardous command, "
                                        "with armWindowSec" if ahead > MAX_VALID_SEC else ""))
            why = self.robot.guard()
            if why:
                return 409, "problem", ("guard-failed", why)
            # The risk now, raised by riskWhen while a check holds or cannot be read (6.3 rule 6.5).
            spec = CAPS[cap]
            risk = self.risk_now(spec)
            if risk == "hazardous" and caller.kind == "rule":
                log(f"HEART refused    {cap} from {who}: 403 capability-not-allowed (a hazardous command is never "
                    "automatic)")
                return 403, "problem", ("capability-not-allowed", "A hazardous command is never automatic: a rule, "
                                                                  "Playbook, allowlist entry or schedule never reaches "
                                                                  "it. A person must ask.")
            bad = self.qualified(spec, caller)
            if bad:
                log(f"HEART refused    {cap} from {who}: 403 not-qualified")
                return bad[0], "problem", bad[1:]
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            a = self.new_action(caller, cap, args, True, risk, valid_until=valid_until)
            a["_epoch"] = epoch
            if risk == "hazardous":
                if caller.local:              # at the robot: the person's own request carries its proof
                    return self.begin_arm(a, "pendant")
                self.wait_for_person(a, "Hazardous: it could hurt a person." if spec["risk"] == "hazardous" else
                                     "Hazardous now: a person is within 3 m of the robot, or the scanner's reading "
                                     "cannot be read.")
                return 202, "heart.action", a
            if caller.local:
                a["explanation"] = "From the pendant at the robot: a person there, holding its enabling switch."
            elif cap == "robot.drive" and args["speed"] <= DRIVE_ENVELOPE_MPS:
                a["explanation"] = (f"Inside the human envelope the owner approved at commissioning (a person's own "
                                    f"drive command up to {DRIVE_ENVELOPE_MPS} m/s runs at once).")
            else:
                self.wait_for_person(a, "Physical, and outside the human envelope.")
                return 202, "heart.action", a
            return self.carry_out(a)

    def bad_arguments(self, cap, args):
        """The capability's arguments checked against its inputSchema. None, or (status, code, detail)."""
        if not isinstance(args, dict):
            return 400, "invalid-request", "arguments must be an object"
        if cap == "robot.drive":
            if set(args) != {"direction", "speed"} or args["direction"] not in DIRECTIONS or not number(args["speed"]):
                return 400, "invalid-request", "arguments: direction (north, south, east or west) and speed (m/s)"
            if not 0 <= args["speed"] <= MAX_SPEED:
                return 422, "out-of-range", f"speed is 0 to {MAX_SPEED} m/s"
        elif cap == "robot.lift":
            if set(args) != {"heightM"} or not number(args["heightM"]):
                return 400, "invalid-request", "arguments: heightM, the lift's height in metres"
            if not 0 <= args["heightM"] <= LIFT_MAX_M:
                return 422, "out-of-range", f"heightM is 0 to {LIFT_MAX_M} m"
        elif set(args) != {"to"} or args["to"] not in PLACES:
            return 400, "invalid-request", f"arguments.to is one of {', '.join(PLACES)}"
        return None

    def carry_out(self, a):
        """Just before a motion runs: its Heart-Valid-Until (6.3 rule 7.1), control again (rule 24.1), then the
        controller's own guard and the risk again. A mission's goto or lift stays running until it is reached."""
        c = a["_caller"]
        if a.get("_valid_until") is not None and time.time() >= a["_valid_until"]:
            self.mark(a, "expired", error="expired: its Heart-Valid-Until passed before it could be carried out. "
                                          "Nothing was sent.")
            log(f"HEART refused    {a['capability']} {json.dumps(a['arguments'])} just before it was sent: 409 expired "
                f"(valid until {a['validUntil']})")
            return 409, "problem", ("expired", a["error"][len("expired: "):])
        bad = self.lockout_refusal()                 # a lockout may have come while it waited (13.2 rule 27.9)
        if bad:
            self.mark(a, "failed", error=f"locked-out: {bad[2]}. Nothing was sent.")
            log(f"HEART refused    {a['capability']} {json.dumps(a['arguments'])} just before it was sent: 409 locked-out")
            return 409, "problem", ("locked-out", a["error"][len("locked-out: "):])
        if not (self.auth.control_still(a["_epoch"]) and self.auth.is_holder(c)):
            self.mark(a, "failed", error="not-control-holder: control changed hands, or its lease ended, before this "
                                         "could run")
            log(f"HEART refused    {a['capability']} from {c.principal or 'the pendant'} just before it ran: "
                "not-control-holder")
            return 409, "problem", ("not-control-holder", a["error"])
        why = self.robot.guard()
        if why:
            self.mark(a, "failed", error=f"guard-failed: {why}")
            return 409, "problem", ("guard-failed", why)
        # The risk again, on values read just before sending: if it rose since approval, refuse (6.3 rule 6.5).
        now = self.risk_now(CAPS[a["capability"]])
        if RISK_RANK[now] > RISK_RANK[a["risk"]]:
            self.mark(a, "failed",
                      error=f"precondition-failed: approved as {a['risk']}, now {now}: person_nearby_m < 3 holds (a "
                            "person is within 3 m of the robot, or the reading cannot be read). Nothing was sent.")
            log(f"HEART refused    {a['capability']} {json.dumps(a['arguments'])} just before it was sent: 409 "
                f"precondition-failed (approved as {a['risk']}, {now} now: a person is within 3 m)")
            return 409, "problem", ("precondition-failed", a["error"][len("precondition-failed: "):])
        r, args = self.robot, a["arguments"]
        before = {"mode": r.mode, "zone": r.zone}
        if a["capability"] == "robot.drive":
            r.drive(args["direction"], args["speed"], a["_epoch"], c.local)
        elif a["capability"] == "robot.lift":
            before = {"liftHeightM": round(r.lift_h, 2)}
            r.lift(args["heightM"])
        else:
            r.goto(args["to"], a["_epoch"], c.local)
        after = {"liftTargetM": r.lift_target} if a["capability"] == "robot.lift" else {"mode": r.mode}
        until_done = "missionId" in a and a["capability"] in ("robot.goto", "robot.lift")
        self.mark(a, "running" if until_done else "succeeded", result={"before": before, "after": after})
        return 200, "heart.action", a

    # ---- hazardous Actions (API Standard 6.3 rule 6; Part 6, Section 9.3)

    def read(self, signal):
        """The value a check reads now, straight from the robot and its scanner. None: it cannot be read."""
        w, r, name = self.world, self.robot, signal.rsplit(".", 1)[-1]
        if name in ("person_nearby_m", "people_in_zone") and w.unknown:
            return None
        if name == "person_nearby_m":
            return SCANNER_RANGE_M if w.person_d is None else round(w.person_d, 2)
        if name == "people_in_zone":
            return int(w.person_d is not None and w.person_d < WARN_FIELD_M)
        if name == "speed_mps":
            return round(r.speed, 2)
        if name == "battery_pct":
            return round(r.battery, 1)
        return None

    def check_holds(self, c):
        """True, False, or None when the check's value cannot be read."""
        v = self.read(c["signal"])
        return None if v is None else OPS[c["op"]](v, c["value"])

    def risk_now(self, spec):
        """A capability's risk now: its own, raised by every riskWhen whose check holds or cannot be read."""
        risk = spec["risk"]
        for rw in spec.get("riskWhen", []):
            if self.check_holds(rw["when"]) is not False and RISK_RANK[rw["risk"]] > RISK_RANK[risk]:
                risk = rw["risk"]
        return risk

    @staticmethod
    def qualified(spec, caller):
        for q in spec.get("requiresQualification", []):
            if q not in caller.quals:
                return 403, "not-qualified", (f"This needs the {q} qualification, and the token of "
                                              f"{caller.principal or 'the pendant'} does not carry it (heart_qual)")
        return None

    @staticmethod
    def target_hazardous(target):
        """True for a target that is always hazardous: no allowlist entry may name it (6.3 rule 6.1). A target that
        becomes hazardous only through riskWhen may be named, but no entry covers it while it is hazardous."""
        if " /" in target:
            path = target.split(" ", 1)[1]
            return (path.startswith("/heart/v1/safety/release") or path.endswith("/execute")
                    or target.startswith("DELETE /heart/v1/permits/") or target in MOBILE_ROBOT["hazardous"])
        name = target[len("property:"):] if target.startswith("property:") else target
        spec = CAPS.get(name)
        return bool(spec) and spec["risk"] == "hazardous"

    def arm_checks(self, a):
        """What must hold to arm or fire: a capability's preconditions, or for a release, that only HEART's own stop
        is in force. ([what failed], problem code), each read now; a value that cannot be read fails."""
        if a.get("operation") == RELEASE_OP:
            why = self.release_refusal()
            return ([why], "conflict") if why else ([], None)
        failed = []
        for c in (CAPS.get(a.get("capability")) or {}).get("preconditions", []):
            v = self.read(c["signal"])
            if v is None or not OPS[c["op"]](v, c["value"]):
                failed.append(f"{c['signal'].rsplit('.', 1)[-1]} {c['op']} {c['value']:g} (read: "
                              f"{'nothing, it cannot be read' if v is None else v})")
        return (failed, "precondition-failed") if failed else ([], None)

    def would_send(self, a):
        args = a["arguments"]
        if a.get("operation") == RELEASE_OP:
            cat = (self.heart_stop or {}).get("category")
            return {"to": "safety controller", "release": f"the category {cat} stop HEART asked for"}
        if a.get("operation") == LOCALIZATION_RESET:
            return {"to": "localisation", "reset": "start the scan match again"}
        if a.get("operation"):
            return {"to": "permits", "remove": a["operation"].rsplit("/", 1)[1]}
        if a["capability"] == "robot.lift":
            return {"to": "lift controller", "heightM": args["heightM"],
                    "move": "raise" if args["heightM"] > self.robot.lift_h else "lower"}
        if a["capability"] == "robot.drive":
            return {"to": "motion controller", "direction": args["direction"], "speedMps": args["speed"]}
        return {"to": "motion controller", "goto": args["to"]}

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
        until = time.monotonic() + ARM_WINDOW
        self.mark(a, "armed", armedUntil=utc(wall(until), ms=True), wouldSend=self.would_send(a))
        a.pop("expiresAt", None)
        a["_armed_until"], a["_armed_by"] = until, by
        self.record("tending.action.armed", "tending", "warning", f"A hazardous Action is armed for {ARM_WINDOW} s: "
                    f"{what}", attributes={"action": a["id"], "armedBy": by})
        log(f"HEART ARMED      {what} {json.dumps(a['arguments'])}: armed for {ARM_WINDOW} s. Would send "
            f"{json.dumps(a['wouldSend'])}. Only {by} may fire it, with fresh proof: POST /heart/v1/actions/{a['id']}"
            f"/execute (simulator: {'POST it on heart.sock' if by == 'pendant' else f'echo {by} > presence.press'})")
        return 202, "heart.action", a

    def hazard_tick(self):
        """An armed Action whose window ended lapses: nothing is sent."""
        now = time.monotonic()
        for a in self.actions:
            if a["status"] == "armed" and now >= a["_armed_until"]:
                self.mark(a, "expired", code="arm-expired", error="The arm window ended before it was fired: "
                                                                  "nothing was sent")
                a["_lapsed"] = True
                what = a.get("capability") or a.get("operation")
                self.record("tending.action.arm-expired", "tending", "info", f"An armed hazardous Action was not "
                            f"fired in time: {what}", attributes={"action": a["id"]})
                log(f"HEART lapsed     {what} {json.dumps(a['arguments'])}: not fired within {ARM_WINDOW} s. Nothing "
                    "was sent; it would need a new request and new approvals")

    def approve_hazardous(self, a, person):
        """A person's approval with proof of presence: qualification, never the one who asked, two different people
        where two are needed. The last approval arms it."""
        spec = CAPS.get(a.get("capability")) or {}
        what, who = a.get("capability") or a.get("operation"), person.principal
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
        # presence.press stands for this named person's passkey tap on their own device, over the Action's digest
        # (webauthn): the robot's button never approves another's request (Part 6, HC 6.3.6(2)(d)).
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
            what, who = a.get("capability") or a.get("operation"), "pendant" if caller.local else caller.principal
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
            bad = self.qualified(CAPS.get(a.get("capability")) or {}, caller)
            if bad:
                return bad[0], "problem", bad[1:]
            if not proved and not caller.local:
                if "presence" not in body:
                    return 403, "problem", ("presence-required", "Firing needs fresh proof of presence for this "
                                                                 f"Action's digest (in this simulator: echo {who} > "
                                                                 "presence.press)")
                return 403, "problem", ("presence-invalid", f"This simulator verifies no passkeys: echo {who} > "
                                                            "presence.press")
            # Fire: the checks are read again, now.
            failed, code = self.arm_checks(a)
            if failed:
                self.mark(a, "failed", error=f"{code}: {'; '.join(failed)}. Nothing was sent.")
                log(f"HEART refused    firing {what} by {who}: 409 {code}: {'; '.join(failed)}. Nothing was sent")
                return 409, "problem", (code, '; '.join(failed))
            if a.get("operation") == RELEASE_OP and self.lockout_refusal():
                bad = self.lockout_refusal()
                self.mark(a, "failed", error=f"locked-out: {bad[2]}. Nothing was sent.")
                log(f"HEART refused    firing {what} by {who}: 409 locked-out. Nothing was sent")
                return bad[0], "problem", bad[1:]
            self.mark(a, "running")
            log(f"HEART FIRED      {what} {json.dumps(a['arguments'])} by {who}, with fresh proof of presence")
            if a.get("operation") == RELEASE_OP:
                return self.release_now(a, who)
            if "_run" in a:
                return self.run_waiting(a)
            return self.carry_out(a)

    def presence_press(self, text):
        """The simulator's stand-in for one named person's proof of presence (a passkey tap): it approves or fires
        the newest hazardous Action that waits for that person, or the one named after the name ("owner <id>")."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            name, _, aid = text.partition(" ")
            aid = aid.strip()
            person = PEOPLE.get(name)
            if person is None:
                log(f"presence.press: who? Write owner, operator, lead, temp or technician (not {name[:20]!r})")
                return
            mine = [x for x in self.actions if not aid or x["id"] == aid]
            armed = next((x for x in reversed(mine) if x["status"] == "armed" and x["_armed_by"] == name), None)
            if armed:
                self.execute(person, armed["id"], {}, proved=True)
                return
            waiting = next((x for x in reversed(mine) if x["status"] == "awaiting-approval"
                            and x["risk"] == "hazardous"), None)
            if waiting:
                self.approve_hazardous(waiting, person)
                return
            late = next((x for x in reversed(mine) if x.get("_lapsed") and x["_armed_by"] == name
                         and not x.get("_late_told")), None)
            if late:
                late["_late_told"] = True
                self.execute(person, late["id"], {}, proved=True)
                return
            log(f"presence.press ({name}): nothing hazardous waits for {name}")

    # ---- the safety module (API Standard 13.2 rule 25; Part 6, Section 9.4)

    def safety_data(self, full):
        r, hs = self.robot, self.heart_stop
        protective = r.field == "protective"
        heart = bool(hs) and hs["state"] in ("requested", "stopped")
        d = {"stopped": r.estop or protective or heart}
        if not full:
            return d
        limits = [f"{MAX_SPEED} m/s top speed (the drive's own limit)"]
        if r.field == "warning":
            limits.append(f"{SLOW} m/s: a person within {WARN_FIELD_M:g} m (the scanner's warning field)")
        if protective:
            limits.append(f"stop: a person within {PROTECT_FIELD_M:g} m (the scanner's protective field)")
        d.update(estop=r.estop, protectiveStop={"active": protective, "source": "the robot's safety scanner"},
                 limits=limits, category=0 if r.estop else hs["category"] if heart else 1 if protective else None)
        if hs:
            d["heartStop"] = {k: v for k, v in hs.items() if v is not None}
        d["note"] = SAFETY_NOTE
        return d

    def safety_msg(self, full):
        with self.lock:
            return self.envelope("heart.safety", self.safety_data(full), "internal" if full else "public")

    def release_refusal(self):
        """Why a release cannot happen now: HEART never releases a stop the safety system raised itself."""
        r, hs = self.robot, self.heart_stop
        if r.estop:
            return "The emergency stop on the robot is pressed: it is reset at the robot, by its own key, never through HEART"
        if r.field == "protective":
            return ("The safety scanner's own protective stop is in force: only the scanner releases it, when nobody "
                    "is within 1 m")
        if not hs or hs["state"] not in ("requested", "stopped"):
            return "HEART asked for no stop that could be released"
        return None

    def safety_stop(self, caller, body):
        """POST /heart/v1/safety/stop: passed to the controller at once. No approval, no control, and it works however
        unwell the robot is and while automatic action is stopped. A request, not a safety function."""
        with self.lock:
            if set(body) - {"category", "reason"}:
                return 400, "problem", ("invalid-request", "Send {\"category\": 0, 1 or 2, \"reason\"}")
            cat = body.get("category", STOP_CATEGORY)   # the profile's stopCategory
            if cat not in (0, 1, 2) or isinstance(cat, bool) or not isinstance(cat, int):
                return 400, "problem", ("invalid-request", "category is 0, 1 or 2 (IEC 60204-1)")
            reason = body.get("reason")
            if reason is not None and (not isinstance(reason, str) or len(reason) > 500):
                return 400, "problem", ("invalid-request", "reason is text of at most 500 characters")
            by, status = caller.principal or "pendant", self.status
            holds = self.auth.is_holder(caller)
            self.heart_stop = {"state": "requested", "category": cat, "by": by, "at": utc(), "reason": reason}
            ok, said = self.robot.safety_stop(cat)
            self.heart_stop.update(state="stopped" if ok else "refused", controller=said[:500])
            self.freeze_now("stop request", by)          # the black box keeps what led to it (13.2 rule 27.7)
            self.record("system.safety.stop-requested", "system", "warning", f"A category {cat} stop was asked of the "
                        f"controller: {said}", attributes={"category": cat, "by": by, "status": status,
                                                           "holdsControl": holds, "controller": said[:500]})
            log(f"HEART SAFETY     {by} asks the controller to stop, category {cat}: no approval, "
                f"{'from the control holder' if holds else 'no control needed'}, HEART {status}. The controller: {said}")
            return 200, "heart.safety", self.safety_msg(True)

    def safety_release(self, caller, body):
        """POST /heart/v1/safety/release: hazardous. Refused while the e-stop or the scanner holds the robot."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            if set(body) - {"reason", "actionId", "presence"}:
                return 400, "problem", ("invalid-request", "release takes a reason")
            who = caller.principal or "the pendant"
            why = self.release_refusal()
            if why:
                log(f"HEART refused    release asked by {who}: 409 conflict ({why})")
                return 409, "problem", ("conflict", why)
            bad = self.lockout_refusal()
            if bad:
                log(f"HEART refused    release asked by {who}: 409 locked-out")
                return bad[0], "problem", bad[1:]
            if caller.kind != "human":
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic")
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            args = {k: v for k, v in body.items() if k not in ("actionId", "presence")}
            a = self.new_action(caller, RELEASE_OP, args, True, "hazardous", op=True)
            if caller.local:
                return self.begin_arm(a, "pendant")
            self.wait_for_person(a, "Releasing a stop HEART asked for is hazardous: the robot may move again.")
            return 202, "heart.action", a

    def release_now(self, a, who):
        ok, said = self.robot.safety_release()
        if not ok:
            self.mark(a, "failed", error=f"conflict: the controller did not release: {said}")
            return 409, "problem", ("conflict", f"The controller did not release: {said}")
        self.heart_stop.update(state="released", controller=said[:500])
        self.record("system.safety.released", "system", "warning", f"A stop HEART asked for was released: {said}",
                    attributes={"by": who})
        self.mark(a, "succeeded", result=self.safety_data(True))
        log(f"HEART SAFETY     the stop HEART asked for is released, fired by {who}. The controller: {said}")
        return 200, "heart.action", a

    def set_estop(self, pressed):
        """The red emergency stop on the robot (estop.press, estop.release): part of its safety system, not HEART.
        HEART only reads it."""
        with self.lock:
            r = self.robot
            if pressed == r.estop:
                return
            r.estop = pressed
            if pressed:
                r.stop_now()
                self.record("estop.pressed", "domain", "warning", "The emergency stop on the robot was pressed")
                log("robot: (safety system) the EMERGENCY STOP is pressed: drive and lift power cut at once (category "
                    "0). It is reset only at the robot")
            else:
                if r.mode == "stopped" and r.halt is None:
                    r.mode = "idle"
                self.record("estop.reset", "domain", "info", "The emergency stop was reset at the robot")
                log("robot: (safety system) the emergency stop is reset at the robot, by its key")

    def allowlist_put(self, target):
        """PUT /heart/v1/tending/allowlist/{target}: nothing automatic may reach a hazardous target (6.3 rule 6.1)."""
        if self.target_hazardous(target):
            log(f"HEART refused    an allowlist entry for {target}: 400 invalid-request (hazardous: never automatic)")
            return 400, "problem", ("invalid-request", f"{target} is hazardous: no allowlist entry or "
                                                       "human envelope may name it")
        return 403, "problem", ("capability-not-allowed", "This robot's allowlist was set at commissioning")

    def claim(self, caller, body):
        """POST /heart/v1/authority/claim. A local claim runs at once; remote, fleet and autonomy are destructive."""
        with self.lock:
            self.auth.tick()
            leased, bad = self.auth.claim_check(body, caller)
            if bad:
                return bad[0], "problem", bad[1:]
            if caller.kind in ("rule", "ai", "peer") and self.stopped_at:
                return 409, "problem", ("autonomy-stopped", "Automatic action is stopped: a person must start it again "
                                                            "(PUT /heart/v1/tending/autonomy)")
            if not leased:
                view, bad = self.auth.claim_run(body, caller)
                return (200, "heart.authority", view) if not bad else (bad[0], "problem", bad[1:])
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            args = {k: v for k, v in body.items() if k not in ("actionId", "presence")}
            a = self.new_action(caller, "POST /heart/v1/authority/claim", args, False, "destructive", op=True)
            self.wait_for_person(a, f"Taking {body['kind']} control of the robot is destructive.")
            return 202, "heart.action", a

    def authority_post(self, op, caller, body):
        """renew, handover, release and reclaim: no approval (13.2 rule 24)."""
        with self.lock:
            self.auth.tick()
            fn = {"renew": self.auth.renew, "handover": self.auth.handover, "release": self.auth.release,
                  "reclaim": self.auth.reclaim}[op]
            view, bad = fn(body, caller)
            return (200, "heart.authority", view) if not bad else (bad[0], "problem", bad[1:])

    def pendant_press(self, what):
        """The pendant's key on the robot: reclaim (any content) or release."""
        with self.lock:
            self.auth.tick()
            if what == "release":
                st, _, out = self.authority_post("release", PENDANT, {})
                if st != 200:
                    log(f"pendant: release refused: {out[1]}")
                return
            self.auth.reclaim_now("its pendant")

    def stop(self, caller, reason="Stop pressed"):
        """Stop (API Standard 13.4): automatic action stops; nothing waiting may start; the autonomy lease ends with
        its link-loss policy (13.2 rule 24.9). Needs no approval, and works whoever holds control."""
        with self.lock:
            self.auth.tick()
            self.max, self.stopped_at, self.stop_reason = min(self.max, 2), utc(), reason
            # A running mission pauses first (13.2 rule 26.5); then the robot's own control ends with its policy.
            for m in list(self.missions.values()):
                if m["status"] == "running":
                    self.mission_pause(m, "Stop paused the mission")
            for a in self.actions:
                if a["status"] in ("awaiting-approval", "armed"):
                    self.mark(a, "cancelled", decision={"decision": "cancel", "at": utc()},
                              error="Stop was pressed before it started")
            self.record("tending.stopped", "tending", "warning", f"Stop: {reason}")
            log(f"HEART STOP       ({caller.principal or 'the pendant'}): automatic action stopped")
            self.auth.stop_autonomy()
            return 200, "heart.control", self.control_view(True)

    def put_autonomy(self, caller, body):
        """PUT /heart/v1/tending/autonomy, the small control module (13.2 rule 10, Basic): max 0 to 2, or the
        promised level. Lower, or the same while running, is Stop; higher, or the same while stopped, starts again,
        which is destructive and waits for a person."""
        with self.lock:
            m = body.get("max")
            if set(body) - {"max", "reason", "actionId", "presence"} or not isinstance(m, int) or isinstance(m, bool) \
                    or m not in (0, 1, 2, PROMISED_LEVEL):
                return 400, "problem", ("invalid-request", "max is 0, 1 or 2 on this robot")
            if m < self.max or (m == self.max and not self.stopped_at):
                st, kind, out = self.stop(caller, body.get("reason") or "max lowered")
                self.max = m
                return st, kind, self.control_view(True)
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            a = self.new_action(caller, "PUT /heart/v1/tending/autonomy", {"max": m}, False, "destructive", op=True)
            self.wait_for_person(a, "Starting automatic action again is destructive.")
            return 202, "heart.action", a

    def decide(self, caller, aid, body):
        with self.lock:
            self.hazard_tick()
            a = next((x for x in self.actions if x["id"] == aid), None)
            if a is None:
                return 404, "problem", ("not-found", "No such Action")
            d = body.get("decision")
            if a["status"] == "armed" and d in ("deny", "cancel"):     # disarms it (6.3 rule 6.3)
                self.mark(a, "denied" if d == "deny" else "cancelled",
                          decision={"decision": d, "at": utc(), "by": caller.principal or "pendant"})
                log(f"HEART action     {a.get('capability') or a.get('operation')}: disarmed ({d})")
                return 200, "heart.action", a
            if a["status"] != "awaiting-approval":
                return 409, "problem", ("conflict", f"The Action is {a['status']}, not awaiting approval")
            if d in ("deny", "cancel"):
                self.mark(a, "denied" if d == "deny" else "cancelled",
                          decision={"decision": d, "at": utc(), "by": caller.principal or "pendant"})
                log(f"HEART action     {a.get('capability') or a.get('operation')}: {d}")
                return 200, "heart.action", a
            if d != "approve":
                return 400, "problem", ("invalid-request", "decision must be approve, deny or cancel")
            if a["risk"] == "hazardous":
                spec = CAPS.get(a.get("capability")) or {}
                if caller.kind != "human":
                    return 403, "problem", ("capability-not-allowed", "Only a person may decide")
                permit = (a.get("operation") or "").startswith("DELETE /heart/v1/permits/")
                if not permit and caller.principal is not None and caller.principal == a["initiator"]["id"]:
                    return 403, "problem", ("capability-not-allowed", "The one who asked never approves their own "
                                                                      "request")
                if permit and (caller.principal or "pendant") != a["initiator"]["id"]:
                    return 403, "problem", ("capability-not-allowed", "Only the person who placed the lockout may "
                                                                      "remove it")
                bad = self.qualified(spec, caller)
                if bad:
                    return bad[0], "problem", bad[1:]
                if any(x["by"] == caller.principal for x in a.get("approvals", [])):
                    return 403, "problem", ("capability-not-allowed", "The two approvals must come from two different "
                                                                      "people")
                if "presence" not in body:
                    return 403, "problem", ("presence-required", "This needs a person's proof of presence. The key "
                                                                 "alone cannot approve it (in this simulator: echo "
                                                                 f"{caller.principal} > presence.press).")
                return 403, "problem", ("presence-invalid", "This simulator verifies no passkeys: echo "
                                                            f"{caller.principal} > presence.press")
            if "presence" not in body or (isinstance(body["presence"], dict)
                                          and body["presence"].get("method") == "device-button"):
                # A button press proves presence only for a person's own request; as an approval of another's Action
                # it carries no proof (Part 6, HC 6.3.6(2)(d)).
                return 403, "problem", ("presence-required", "This needs a person's proof of presence. The key alone, "
                                                             "or a button press, cannot approve it (in this simulator: "
                                                             "touch button.press for a person's own request, "
                                                             "echo <digest> > app.approve otherwise).")
            return 403, "problem", ("presence-invalid", "This simulator verifies no passkeys: touch button.press")

    def button_press(self, aid=""):
        """The simulator's stand-in for the robot's button: proof of presence for a person's own request only (Part 6,
        HC 6.3.6(2)(d)). Approves the newest waiting Action a person asked for, or the one whose id is written in
        button.press. An automatic request (the order runner's) is never approved by it: see app_approve."""
        with self.lock:
            self.auth.tick()
            waiting = [x for x in self.actions if x["status"] == "awaiting-approval" and x["risk"] != "hazardous"
                       and (not aid or x["id"] == aid)]
            a = next((x for x in reversed(waiting) if x["initiator"]["kind"] == "human"), None) or \
                next(reversed(waiting), None)
            if a is not None and a["initiator"]["kind"] != "human":
                log(f"button pressed: {a.get('capability') or a.get('operation')} was asked by the "
                    f"{a['initiator'].get('id') or a['initiator']['kind']}, not by a person: the button proves presence "
                    f"only for a person's own request. Approve it in the HEART app: echo {a['digest']} > app.approve")
                return
            if a is None:
                if any(x["status"] == "awaiting-approval" for x in self.actions):
                    log("button pressed: only a hazardous Action waits, and it needs a named person with proof of "
                        "presence: echo <name> > presence.press")
                else:
                    log("button pressed: nothing is waiting")
                return
            # device-button, because that is what this simulator really checks: a file, not a passkey.
            self.approved(a, "device-button")

    def app_approve(self, said):
        """The HEART app (a file in the simulator): a person reads the waiting Action in the app and confirms it with a
        passkey whose assertion covers exactly its digest (method webauthn, Part 6 HC 6.3.6(2)). Here app.approve holds
        that digest; it approves only the waiting Action with that digest (not a hazardous one: those are armed by a
        named person, presence.press)."""
        with self.lock:
            self.auth.tick()
            a = next((x for x in self.actions if x["status"] == "awaiting-approval" and x["risk"] != "hazardous"
                      and x.get("digest") == said.strip().lower()), None)
            if a is None:
                log("app approval: it names no waiting Action's digest: nothing approved")
                return
            self.approved(a, "webauthn")

    def approved(self, a, method):
        """A person approved the waiting Action a with proof of presence (method): it runs now. Call with the lock."""
        self.mark(a, "approved", decision={"decision": "approve", "at": utc(), "by": "a person",
                                           "presenceMethod": method})
        what = a.get("capability") or a.get("operation")
        if what == "POST /heart/v1/authority/claim":
            view, bad = self.auth.claim_run(a["arguments"], a["_caller"])
            if bad:
                self.mark(a, "failed", error=f"{bad[1]}: {bad[2]}")
                log(f"HEART action     claim approved, but refused when it ran: {bad[1]}")
            else:
                self.mark(a, "succeeded", result=view)
        elif what == "PUT /heart/v1/tending/autonomy":
            self.max, self.stopped_at, self.stop_reason = a["arguments"]["max"], None, None
            self.record("tending.started", "tending", "info", "A person started automatic action again")
            self.mark(a, "succeeded", result={"max": self.max, "current": self.current, "mode": "observe"})
            log("HEART action     automatic action started again by a person")
        elif what == "POST /heart/v1/missions":
            m = self.mission_create(a)
            self.mark(a, "succeeded", result=self.mission_view(m, True))
            log(f"HEART mission    a person approved the whole plan once: {m['title']} ({len(m['steps'])} steps, "
                f"risk {m['risk']}, ends by {m['endsBy']}). Mission {m['id'][:8]}... is approved")
        elif what.startswith("POST /heart/v1/missions/"):
            m = self.missions.get(a.get("missionId"))
            st, _, out = self.mission_resume(m, a["_caller"]) if m else (404, "problem", ("not-found", "No such mission"))
            if st == 200:
                self.mark(a, "succeeded", result=self.mission_view(m, True))
            else:
                self.mark(a, "failed", error=f"{out[0]}: {out[1]}")
            log(f"HEART action     resuming the mission after a long pause, approved: "
                + ("resumed" if st == 200 else f"refused ({out[0]})"))
        elif "_run" in a:
            st, _, out = self.run_waiting(a)
            log(f"HEART action     {what} {json.dumps(a['arguments'])} approved: "
                + ("carried out" if st == 200 else f"refused ({out[0]})"))
        else:
            st, _, out = self.carry_out(a)
            log(f"HEART action     {what} {json.dumps(a['arguments'])} approved: "
                + ("carried out" if st == 200 else f"refused ({out[0]})"))

    # ---- missions (module mission, API Standard 13.2 rule 26; Part 6, Section 9.5)
    #
    # It follows the reference implementation (heart-core-rs, crates/heart-core/src/mission.rs): an upload is checked
    # whole, and one destructive approval creates the mission; it may be simulated on the robot's twin; start takes
    # autonomy control with a lease that ends at endsBy; each step, when due, is an Action that passes its own checks
    # (control, the controller's guard, the risk read again, its Heart-Valid-Until) but not the gate again, except a
    # hazardous step, which waits for its own people; Stop and a reclaim at the robot pause it; it is saved.

    def mission_check(self, body, caller):
        """Checks an upload whole, before anyone is asked (26.1, 26.2). (mission, None) or (None, refusal)."""
        def no(detail):
            return None, (400, "invalid-request", detail)
        extra = set(body) - set(MISSION_FIELDS)
        if extra:
            return no(f"Unknown field {sorted(extra)[0]}")
        title = body.get("title")
        if not isinstance(title, str) or not 1 <= len(title) <= 200:
            return no("title is required, at most 200 characters")
        ends = parse_time(body.get("endsBy")) if isinstance(body.get("endsBy"), str) else None
        if ends is None:
            return no("endsBy is required: an RFC 3339 time")
        if ends <= time.time():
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
        out, highest = [], "read"
        for st in steps:
            sid = st["id"]
            extra = set(st) - set(STEP_FIELDS)
            if extra:
                return no(f"Step {sid}: unknown field {sorted(extra)[0]}")
            spec = CAPS.get(st.get("capability"))
            if spec is None:
                return no(f"Step {sid}: this robot offers no capability {str(st.get('capability'))[:60]!r}")
            args = st.get("arguments", {})
            bad = self.bad_arguments(spec["name"], args)
            if bad:
                return None, (bad[0], bad[1], f"Step {sid}: {bad[2]}")
            # The caller may use it. A hazardous step is never run on anyone's behalf: it waits for its own people.
            if caller.kind not in spec["callers"] and spec["risk"] != "hazardous":
                return None, (403, "capability-not-allowed", f"Step {sid}: {spec['name']} is not offered to a "
                                                              f"{caller.kind} caller")
            if sum(k in st for k in ("at", "after", "when")) > 1:
                return no(f"Step {sid} has more than one trigger (at, after or when)")
            if "at" in st and (not isinstance(st["at"], str) or parse_time(st["at"]) is None):
                return no(f"Step {sid}: at must be an RFC 3339 time")
            if "after" in st and (st["after"] not in ids or st["after"] == sid):
                return no(f"Step {sid}: after must name another step")
            if "when" in st:
                w = st["when"]
                if not (isinstance(w, dict) and set(w) == {"signal", "op", "value"} and w["op"] in OPS
                        and number(w["value"]) and isinstance(w["signal"], str)
                        and w["signal"].startswith(SYSTEM_ID + ".")
                        and w["signal"].rsplit(".", 1)[1] in READABLE):
                    return no(f"Step {sid}: when must be a check (signal, op, value) on one of "
                              f"{', '.join(sorted(READABLE))}")
            for k in ("validForSec", "timeoutSec"):
                v = st.get(k, 1)
                if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 86400:
                    return no(f"Step {sid}: {k} is 1 to 86400")
            f = st.get("onFailure", "abort")
            if not (f in ("abort", "skip", "hold", "safe-mode") or (isinstance(f, str) and f.startswith("branch:")
                                                                   and f[7:] in ids and f[7:] != sid)):
                return no(f"Step {sid}: onFailure is abort, skip, hold, safe-mode or branch:<another step>")
            risk = spec["risk"]
            for rw in spec.get("riskWhen", []):
                risk = rw["risk"] if RISK_RANK[rw["risk"]] > RISK_RANK[risk] else risk
            highest = risk if RISK_RANK[risk] > RISK_RANK[highest] else highest
            step = json.loads(json.dumps(st))
            step.update(arguments=args, status="waiting")
            out.append(step)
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
                log(f"HEART refused    a mission from {caller.principal or 'the pendant'}: {bad[0]} {bad[1]} ({bad[2]})")
                return bad[0], "problem", bad[1:]
            plan = {k: v for k, v in m.items() if not k.startswith("_") and k not in ("risk", "current")}
            plan["steps"] = [{k: v for k, v in s.items() if k != "status"} for s in m["steps"]]
            a = self.new_action(caller, "POST /heart/v1/missions", plan, True, "destructive", op=True)
            a["_mission"] = m
            self.wait_for_person(a, f"A mission is a whole plan ({len(m['steps'])} steps, risk {m['risk']}): one "
                                    "approval covers every step, and it is destructive.")
            return 202, "heart.action", a

    def mission_create(self, a):
        """The approval of an upload creates the mission (status approved)."""
        m = a.pop("_mission")
        m.update(id=str(uuid.uuid4()), status="approved", actionId=a["id"])
        m["_author"] = a["_caller"].principal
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
            return {"status": m["status"]}            # public: whether the robot is on a mission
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
        with os.fdopen(fd, "w") as f:
            json.dump({"missions": list(self.missions.values())}, f)
        os.replace(tmp, self.missions_file)

    def mission_load(self, path):
        """At start: the saved missions. One that was running goes on from the step it was on (that step starts
        again, as a new Action), or that step fails by its onFailure if its validForSec ran out meanwhile."""
        self.missions_file = path
        if not os.path.exists(path):
            return
        try:
            with open(path) as f:
                saved = json.load(f)["missions"]
        except (OSError, ValueError, KeyError, TypeError):
            log(f"HEART mission    {path} could not be read: no missions loaded")
            return
        with self.lock:
            late = []
            for m in saved:
                self.missions[m["id"]] = m
                for s in m["steps"]:
                    if s["status"] in ("due", "running", "awaiting-approval", "armed"):
                        if s.get("validForSec") and time.time() > s.get("_due", 0) + s["validForSec"]:
                            late.append((m, s))
                        else:
                            s["status"] = "waiting"
                            for k in ("actionId", "_due", "_timeout"):
                                s.pop(k, None)
                if m["status"] in ("running", "paused"):
                    log(f"HEART mission    {m['title']} was {m['status']} when the HEART stopped: it goes on from step "
                        f"{m['current']}" + ("" if m["status"] == "running" else " when it is resumed"))
            for m, s in late:
                self.mission_step_failed(m, s, "its validForSec ran out while the HEART was stopped")
            self.mission_save()

    def mission_principal(self, m):
        return f"mission:{m['id']}"

    def mission_holds(self, m):
        h = self.auth.holder
        return bool(h) and h["principal"] == self.mission_principal(m) and self.auth.alive(h)

    def mission_take_control(self, m):
        """The mission takes autonomy control, with a lease that ends at endsBy and is never extended (26.4)."""
        a, h = self.auth, self.auth.holder
        if h and a.alive(h) and h["principal"] != self.mission_principal(m):
            return False
        left = m["_ends"] - time.time()
        if left <= 0:
            return False
        a.epoch += 1
        now = a.now()
        a.holder = {"kind": "autonomy", "principal": self.mission_principal(m), "caller": "rule", "lease": m["id"],
                    "leaseSec": round(left, 3), "received": now, "until": now + left, "since": now, "epoch": a.epoch}
        a.offer = None
        self.robot.control_changed()
        self.record("system.authority.claimed", "system", "info", "A mission took control: autonomy, until it must end",
                    attributes={"kind": "autonomy", "mission": m["id"]})
        self.resolve_code("connectivity.control-lost")
        log(f"HEART control    the mission {m['title']!r} takes control (autonomy, a lease to its endsBy, {left:.0f} s, "
            "never extended)")
        return True

    def mission_release(self, m):
        if self.mission_holds(m):
            self.auth.holder, self.auth.offer = None, None
            self.auth.epoch += 1
            self.robot.control_changed()
            self.record("system.authority.released", "system", "info", "A mission gave up control",
                        attributes={"mission": m["id"]})
            log("HEART control    the mission gives up control: nobody holds it")

    def mission_step_of(self, m, sid):
        return next((s for s in m["steps"] if s["id"] == sid), None)

    def mission_action(self, s):
        return next((x for x in self.actions if x["id"] == s.get("actionId")), None)

    def mission_reset_step(self, m, why):
        """The step in flight stops: its Action is cancelled, and the step starts again when the mission goes on."""
        s = self.mission_step_of(m, m.get("current"))
        if not s or s["status"] not in ("due", "running", "awaiting-approval", "armed"):
            return
        a = self.mission_action(s)
        if a and a["status"] in ("awaiting-approval", "armed", "approved", "running"):
            self.mark(a, "cancelled", error=why)
        s["status"] = "waiting"
        for k in ("actionId", "_due", "_timeout"):
            s.pop(k, None)

    def mission_pause(self, m, why):
        m.update(status="paused", pausedAt=utc())
        m["_paused"] = time.time()
        self.mission_reset_step(m, "The mission was paused: this step starts again when it resumes")
        self.mission_release(m)
        self.record("tending.mission.paused", "tending", "info", f"Mission paused: {why}", attributes={"mission": m["id"]})
        log(f"HEART mission    {m['title']!r} PAUSED: {why}. Resume within {m['resumeWithinSec']} s as a write; after "
            "that it needs a new approval")
        self.mission_save()

    def mission_end(self, m, status, reason=None):
        self.mission_reset_step(m, f"The mission ended ({status}) before this step finished")
        m.update(status=status, endedAt=utc())
        if reason:
            m["reason"] = reason[:500]
        self.mission_release(m)
        if status == "completed":
            self.record("tending.mission.completed", "tending", "info", f"Mission completed: {m['title']}",
                        attributes={"mission": m["id"]})
            self.resolve_code("system.mission-failed")
            log(f"HEART mission    {m['title']!r} COMPLETED: "
                + ", ".join(f"{s['id']} {s['status']}" for s in m["steps"]))
        else:
            why = reason or "The mission did not finish"
            self.record("tending.mission.aborted", "tending", "warning", why, attributes={"mission": m["id"]})
            log(f"HEART mission    {m['title']!r} ended {status.upper()}: {why}")
            self.raise_now("system.mission-failed", "warning", "A mission ended without finishing",
                           f"{m['title']}: {why}. Steps: " + ", ".join(f"{s['id']} {s['status']}" for s in m["steps"]))
        self.mission_save()

    def mission_advance(self, m):
        """The steps after the current one, in list order (13.2 rule 26.1)."""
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
            self.robot.stop_now()
            self.mission_end(m, "failed", f"Step {s['id']} failed ({why}); the controller was asked to stop and hold")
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
        """Carries running missions forward. Runs at every simulated step and request."""
        for m in list(self.missions.values()):
            for _ in range(8):
                if not self.mission_step(m):
                    break

    def mission_step(self, m):
        """One move of a running mission; True if it may move again at once."""
        if m["status"] != "running":
            return False
        if time.time() >= m["_ends"]:
            self.mission_end(m, "failed", "It reached endsBy before its last step")
            return False
        if not self.mission_holds(m):                # taken back after a restart; lost to anyone else, it pauses
            h = self.auth.holder
            free = not h or (h["kind"] != "local" and not self.auth.alive(h))
            if not (free and not self.stopped_at and self.mission_take_control(m)):
                self.mission_pause(m, "A person at the robot took control (reclaim)" if h and h["kind"] == "local"
                                   else "Someone else holds control of the robot")
                return False
        s = self.mission_step_of(m, m["current"])
        if s is None:
            self.mission_advance(m)
            return True
        if s["status"] == "waiting":
            if "at" in s:
                due = time.time() >= parse_time(s["at"])
            elif "after" in s:
                due = self.mission_step_of(m, s["after"])["status"] in ("done", "skipped")
            elif "when" in s:
                due = self.check_holds(s["when"]) is True
            else:
                due = True
            if not due:
                return False
            self.mission_start_step(m, s)
            return True
        if s["status"] in ("due", "running", "awaiting-approval", "armed"):
            return self.mission_watch(m, s)
        self.mission_advance(m)
        return True

    def mission_start_step(self, m, s):
        """A due step becomes an Action that passes its own checks, but not the gate again (26.3)."""
        spec, now = CAPS[s["capability"]], time.time()
        risk = self.risk_now(spec)
        vf = s.get("validForSec")
        a = self.new_action(Caller(self.mission_principal(m), "rule", False, "internal"), spec["name"], s["arguments"],
                            True, risk, valid_until=now + vf if vf else None)
        a["missionId"], a["_epoch"] = m["id"], self.auth.holder["epoch"] if self.mission_holds(m) else None
        s.update(actionId=a["id"], status="running", _due=now)
        if s.get("timeoutSec"):
            s["_timeout"] = now + s["timeoutSec"]
        bad = self.lockout_refusal()                 # missions included (13.2 rule 27.9)
        if bad:
            self.mark(a, "failed", error=f"locked-out: {bad[2]}")
            log(f"HEART mission    step {s['id']}: {spec['name']} {json.dumps(s['arguments'])} -> 409 locked-out")
            self.mission_save()
            return
        if risk == "hazardous":                      # it waits for its own approval, arming and firing (26.3)
            s["status"] = "awaiting-approval"
            self.wait_for_person(a, f"Step {s['id']} of the mission {m['title']!r} is hazardous: the plan's approval "
                                    "does not cover it.")
            self.record("tending.mission.step", "tending", "warning", f"Step {s['id']} is hazardous: it waits for a "
                        "person", attributes={"mission": m["id"], "step": s["id"]})
            self.mission_save()
            return
        why = self.robot.guard()
        if why:
            self.mark(a, "failed", error=f"guard-failed: {why}")
        else:
            st, _, out = self.carry_out(a)
            log(f"HEART mission    step {s['id']}: {spec['name']} {json.dumps(s['arguments'])} -> "
                + ("sent to the controller" if st < 300 else f"{st} {out[0]}"))
        self.mission_save()

    def mission_reached(self, s):
        """For a step that was sent: True when its effect is reached, False while it goes on, or why it never will."""
        r, args = self.robot, s["arguments"]
        if s["capability"] == "robot.goto":
            if dist(r.pos, place_xy(args["to"])) < 0.05 and not r.path:
                return True
            return False if r.path else f"the robot stopped at {r.where()} before it reached {args['to']}"
        if s["capability"] == "robot.lift":
            if abs(r.lift_h - args["heightM"]) < 1e-6:
                return True
            return False if abs(r.lift_target - args["heightM"]) < 1e-6 else "the lift was sent elsewhere"
        return True

    def mission_watch(self, m, s):
        a = self.mission_action(s)
        status = a["status"] if a else "failed"
        if status == "running" and a.get("result"):     # sent: is it there yet?
            got = self.mission_reached(s)
            if got is True:
                after = ({"liftHeightM": round(self.robot.lift_h, 2)} if s["capability"] == "robot.lift"
                         else {"zone": self.robot.zone})
                self.mark(a, "succeeded", result={**a["result"], "after": after})
                status = "succeeded"
            elif got:
                self.mark(a, "failed", error=f"guard-failed: {got}")
                status = "failed"
        if status == "succeeded":
            s["status"] = "done"
            self.record("tending.mission.step", "tending", "info", f"Step {s['id']} done",
                        attributes={"mission": m["id"], "step": s["id"]})
            log(f"HEART mission    step {s['id']} done ({s['capability']} {json.dumps(s['arguments'])})")
            self.mission_advance(m)
            self.mission_save()
            return True
        if status in ("failed", "refused", "expired", "denied", "cancelled"):
            self.mission_step_failed(m, s, (a or {}).get("error") or status)
            return True
        if status in ("armed", "awaiting-approval") and s["status"] != status:
            s["status"] = status
            self.mission_save()
        if s.get("_timeout") and time.time() >= s["_timeout"]:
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
            twin = Twin(self, m)
            for s in m["steps"]:
                s["expected"] = twin.expect(s)
                log(f"HEART twin       step {s['id']}: {'ok' if s['expected']['ok'] else 'NOT OK'}, "
                    f"{s['expected']['note']}")
            m["simulatedAt"] = utc()
            self.mission_save()
            return 200, "heart.mission", m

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
            who, st = caller.principal or "the pendant", m["status"]
            if control == "start":
                if st != "approved":
                    return 409, "problem", ("conflict", "Only an approved mission that has not run can start")
                if m["simulateFirst"] and "simulatedAt" not in m:
                    return 409, "problem", ("conflict", "This mission says simulateFirst: simulate it first "
                                                        f"(POST /heart/v1/missions/{mid}/simulate)")
                if time.time() >= m["_ends"]:
                    return 409, "problem", ("conflict", "This mission's endsBy has passed")
                if self.stopped_at:
                    return 409, "problem", ("autonomy-stopped", "Automatic action is stopped: a person must start it "
                                                                "again (PUT /heart/v1/tending/autonomy)")
                if not self.mission_take_control(m):
                    return 409, "problem", ("conflict", "Someone else holds control of the robot")
                m.update(status="running", startedAt=utc(), current=m["steps"][0]["id"])
                self.record("tending.mission.started", "tending", "info", f"Mission started: {m['title']}",
                            attributes={"mission": mid, "by": who})
                log(f"HEART mission    {m['title']!r} STARTED by {who}: steps "
                    + " -> ".join(f"{s['id']} ({s['capability']})" for s in m["steps"]))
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
                paused = time.time() - m.get("_paused", time.time())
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
        if time.time() >= m["_ends"]:
            self.mission_end(m, "failed", "It reached endsBy while paused")
            return 409, "problem", ("conflict", "This mission's endsBy has passed")
        if not self.mission_take_control(m):
            return 409, "problem", ("conflict", "Someone else holds control of the robot")
        m["status"] = "running"
        m.pop("pausedAt", None)
        m.pop("_paused", None)
        self.record("tending.mission.resumed", "tending", "info", f"Mission resumed by {caller.principal or 'the pendant'}",
                    attributes={"mission": m["id"]})
        log(f"HEART mission    {m['title']!r} resumed by {caller.principal or 'the pendant'}")
        self.mission_save()
        self.mission_tick()
        return 200, "heart.mission", m

    def mission_delete(self, mid):
        """DELETE /heart/v1/missions/{id}: a mission that is not running."""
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
    #
    # It follows the reference implementation (heart-core-rs, crates/heart-core/src/machine.rs): the robot reports each
    # module and reads answer it; a change is gated, then asked of the controller, which may refuse it. A lockout
    # refuses every physical request before anyone is asked and again just before it is sent. Loosening a zone or
    # raising a limit is destructive. Moving needs control and Heart-Valid-Until; hold needs neither. The black box
    # freezes itself after a critical alert or a stop request.

    def locked_out(self):
        return self.robot.keyswitch is not None or any(p["kind"] == "lockout" for p in self.permits.values())

    def lockout_refusal(self):
        """(409, locked-out, detail) while any lockout is in place, else None."""
        if not self.locked_out():
            return None
        held = [f"{p['id']} (by {p['placedBy']})" for p in self.permits.values() if p["kind"] == "lockout"]
        if self.robot.keyswitch:
            held.append("the key switch on the robot")
        return 409, "locked-out", ("A lockout is in place: nothing physical runs until it is removed. Held: "
                                   + ", ".join(held))

    def module_data(self, module, clearance):
        """A module's GET view, from the robot. public: its public fields only; internal: all but what is about a
        person; private: all."""
        r, w = self.robot, self.world
        full, priv = clearance in ("internal", "private"), clearance == "private"
        if module == "motion":
            h = self.auth.holder if self.auth.holder and self.auth.alive(self.auth.holder) else None
            d = {"state": r.motion_state(), "mode": "manual" if h and h["kind"] in ("local", "remote") else "auto"}
            if full:
                d.update(pose={"x": round(r.x, 2), "y": round(r.y, 2), "theta": THETA[r.heading], "frame": "warehouse"},
                         speed=round(r.speed, 2), goal=json.loads(json.dumps(r.goal)), limits=dict(r.limits),
                         places=list(PLACES))
        elif module == "zones":
            d = {"breached": r.breached}
            if full:
                d["zones"] = [json.loads(json.dumps(z)) for z in r.zones.values()] + [r.people_zone()]
        elif module == "maps":
            d = {"localization": r.localization()}
            if full:
                d.update(active=MAP["id"], maps=[dict(MAP)])
        elif module == "tools":
            d = {}
            if full:
                d["tools"] = [{"id": "forks", "kind": "pallet-forks", "attached": True,
                               "enabled": not (r.estop or r.halt is not None), "loaded": r.lift_h > 0.05,
                               "status": "healthy"}]
        elif module == "power":
            d = {"mode": r.power_mode}
            if full:
                old = "lowbattery" in r.sc and not r._swapped
                d.update(sources=[{"id": "battery", "kind": "li-ion", "socPct": round(r.battery, 1),
                                   "healthPct": 71 if old else 96, "charging": r.mode == "charging"}],
                         budgetW=BUDGET_W, drawW=r.draw_w(),
                         loads=[{"id": "drive", "shed": False, "priority": 1}, {"id": "lift", "shed": False, "priority": 1},
                                {"id": "battery-heater", "shed": r.power_mode == "survival", "priority": 2},
                                {"id": "lights", "shed": r.power_mode in ("eco", "survival"), "priority": 3}])
        elif module == "recorder":
            d = {"recording": True}
            if full:
                d.update(retentionSec=RETENTION_SEC, usedPct=round(100.0 * len(r.blackbox) / RETENTION_SEC, 1),
                         frozen=[{k: v for k, v in f.items() if not k.startswith("_")} for f in r.frozen])
        elif module == "operator":
            d = {"present": r.pendant_user is not None}
            if full:
                d["attention"] = "ok" if r.pendant_user else "unknown"
            if priv:
                d["operator"] = json.loads(json.dumps(r.pendant_user))
        elif module == "permits":
            d = {"lockedOut": self.locked_out()}
            if full:
                d["permits"] = [{k: v for k, v in p.items() if k != "placedBy" or priv} for p in self.permits.values()]
                if r.keyswitch:
                    d["permits"].append({"id": "key-switch", "kind": "physical", "at": r.keyswitch,
                                         "reason": "The key switch on the robot is turned to LOCKED"})
        else:
            d = {}
            if full:
                at = utc()
                d["readings"] = [{"name": "temperature", "value": round(w.temp, 1), "unit": "Cel", "at": at},
                                 {"name": "humidity", "value": round(w.humidity), "unit": "%", "at": at},
                                 {"name": "floor", "value": w.floor, "at": at}]
        return d

    def module_msg(self, module, clearance):
        with self.lock:
            level = "public" if clearance not in ("internal", "private") else (
                "private" if clearance == "private" and module in ("operator", "permits") else "internal")
            return self.envelope(f"heart.{module}", self.module_data(module, clearance), level)

    def machine_gate(self, caller, op, args, risk, physical, run, module, why, valid_until=None, epoch=None):
        """A change that passed its checks. It runs at once for a person at the robot (the pendant: being there is the
        proof) and for a write that is not physical; otherwise it is an Action that waits for a person. run(a) checks
        again what may have changed, then asks the controller; it returns None or (status, code, detail)."""
        who = caller.principal or "the pendant"
        if caller.local or (risk == "write" and not physical):
            bad = run(None)
            if bad:
                log(f"HEART refused    {op} from {who}: {bad[0]} {bad[1]}")
                return bad[0], "problem", bad[1:]
            return 200, f"heart.{module}", self.module_msg(module, caller.clearance)
        a = self.new_action(caller, op, args, physical, risk, op=True, valid_until=valid_until)
        a["_epoch"], a["_run"], a["_module"] = epoch, run, module
        self.wait_for_person(a, why)
        return 202, "heart.action", a

    def run_waiting(self, a):
        """An approved (or fired) machine Action: its own checks again, then the controller."""
        bad = a["_run"](a)
        if bad:
            self.mark(a, "expired" if bad[1] == "expired" else "failed", code=bad[1], error=f"{bad[1]}: {bad[2]}")
            log(f"HEART refused    {a['operation']} just before it was sent: {bad[0]} {bad[1]}")
            return bad[0], "problem", bad[1:]
        self.mark(a, "succeeded", result={a["_module"]: self.module_data(a["_module"], "internal")})
        return 200, "heart.action", a

    def still_ok(self, a, control=False):
        """Checked again just before a waiting change is sent: the lockout, Heart-Valid-Until, control, the guard."""
        if a is None:
            return None
        if a["physical"]:
            bad = self.lockout_refusal()
            if bad:
                return bad
        if a.get("_valid_until") is not None and time.time() >= a["_valid_until"]:
            return 409, "expired", "Its Heart-Valid-Until passed before it could be carried out. Nothing was sent."
        if control:
            if not (self.auth.control_still(a["_epoch"]) and self.auth.is_holder(a["_caller"])):
                return 409, "not-control-holder", "Control changed hands, or its lease ended, before this could run"
            why = self.robot.guard()
            if why:
                return 409, "guard-failed", why
        return None

    def first_checks(self, caller, what, body, allowed):
        """Fields, presence, then the lockout: (status, code, detail) or None."""
        extra = set(body) - set(allowed) - {"reason", "actionId", "presence"}
        if extra:
            return 400, "invalid-request", f"Unknown field: {sorted(extra)[0]}"
        r = body.get("reason")
        if r is not None and (not isinstance(r, str) or len(r) > 500):
            return 400, "invalid-request", "reason is text of at most 500 characters"
        bad = self.presence_refusal(body)
        if bad:
            return bad
        bad = self.lockout_refusal()
        if bad:
            log(f"HEART refused    {what} from {caller.principal or 'the pendant'}: 409 locked-out")
        return bad

    @staticmethod
    def goal_of(op, body):
        """The goal a motion request names: (goal, [points]) or (None, refusal)."""
        if op in ("home", "dock"):
            return {"place": "dock"}, [DOCK]
        named = [k for k in ("place", "pose", "waypoints") if k in body]
        if len(named) != 1:
            return None, (400, "invalid-request", "A goal is one of {\"place\"}, {\"pose\": {\"x\", \"y\"}} or "
                                                  "{\"waypoints\": [...]}, with maxSpeed if you like")
        items = body["waypoints"] if named[0] == "waypoints" else [body[named[0]]]
        if named[0] == "waypoints" and (not isinstance(items, list) or not 1 <= len(items) <= 20):
            return None, (400, "invalid-request", "waypoints lists 1 to 20 places or poses")
        pts = []
        for it in items:
            if isinstance(it, str):
                if it not in PLACES:
                    return None, (400, "invalid-request", f"A place is one of {', '.join(PLACES)}")
                pts.append(place_xy(it))
            elif isinstance(it, dict) and number(it.get("x")) and number(it.get("y")) and set(it) <= {"x", "y", "theta", "frame"}:
                if not (0 <= it["x"] <= FLOOR_W and 0 <= it["y"] <= FLOOR_D):
                    return None, (422, "out-of-range", f"A pose is on the floor: x 0 to {FLOOR_W:g}, y 0 to {FLOOR_D:g} m")
                pts.append((float(it["x"]), float(it["y"])))
            else:
                return None, (400, "invalid-request", "A pose is {\"x\", \"y\"} in metres, in the warehouse's frame")
        return {named[0]: body[named[0]]}, pts

    def motion_move(self, caller, op, body, valid_until=None, not_before=None):
        """POST /heart/v1/motion/goal, /motion/home and /power/dock: a goal, not a trajectory. The controller plans the
        path. Like robot.goto: lockout, control, Heart-Valid-Until, the guard; a person over the network confirms."""
        with self.lock:
            self.auth.tick()
            self.hazard_tick()
            path = "/heart/v1/power/dock" if op == "dock" else f"/heart/v1/motion/{op}"
            who = caller.principal or "the pendant"
            bad = self.request_times(valid_until, not_before) or self.first_checks(
                caller, f"POST {path}", body, ("place", "pose", "waypoints", "maxSpeed") if op == "goal" else ("maxSpeed",))
            if bad:
                return bad[0], "problem", bad[1:]
            goal, pts = self.goal_of(op, body)
            if goal is None:
                return pts[0], "problem", pts[1:]
            speed = body.get("maxSpeed")
            if speed is not None and (not number(speed) or not 0 < speed <= self.robot.limits["maxSpeed"]):
                return 422, "problem", ("out-of-range", f"maxSpeed is above 0, at most the robot's limit "
                                                        f"({self.robot.limits['maxSpeed']:g} m/s)")
            epoch, bad = self.auth.control_for(caller)
            if bad:
                log(f"HEART refused    POST {path} from {who}: 409 not-control-holder")
                return bad[0], "problem", bad[1:]
            if valid_until is None or valid_until > time.time() + MAX_VALID_SEC:
                return 400, "problem", ("invalid-request", "A command that moves the robot carries Heart-Valid-Until, "
                                                           f"at most {MAX_VALID_SEC} s ahead (limits.maxValidSec)")
            why = self.robot.guard() or next((f"The goal is inside the no-go zone {z}: the controller will not go there"
                                              for z in (self.robot.in_no_go(p) for p in pts) if z), None)
            if why:
                log(f"HEART refused    POST {path} from {who}: 409 guard-failed ({why})")
                return 409, "problem", ("guard-failed", why)

            def run(a):
                bad = self.still_ok(a, control=True)
                if bad:
                    return bad
                self.robot.go(goal, epoch, caller.local, speed, charge=op == "dock")
                log(f"HEART motion     POST {path} {json.dumps(body)} from {who}: sent to the controller, which plans "
                    "the path")
                return None
            return self.machine_gate(caller, f"POST {path}", body, "write", True, run, "motion",
                                     "Physical, and outside the human envelope.", valid_until, epoch)

    def motion_hold(self, caller, body):
        """POST /heart/v1/motion/hold: it lowers risk, so no approval and no control, and it passes whatever else is
        happening: a lockout, Stop, someone else holding control (13.2 rule 27.1)."""
        with self.lock:
            if set(body) - {"reason"}:
                return 400, "problem", ("invalid-request", "hold takes only a reason")
            self.robot.hold()
            log(f"HEART motion     POST /heart/v1/motion/hold from {caller.principal or 'the pendant'}: no approval, no "
                f"control. The controller stops and keeps position at {self.robot.where()}")
            return 200, "heart.motion", self.module_msg("motion", caller.clearance)

    def motion_limits(self, caller, body):
        """PUT /heart/v1/motion/limits: lowering a limit is a write, raising one destructive (13.2 rule 27.1)."""
        with self.lock:
            bad = self.first_checks(caller, "PUT /heart/v1/motion/limits", body, tuple(LIMITS))
            if bad:
                return bad[0], "problem", bad[1:]
            new = {k: body[k] for k in LIMITS if k in body}
            if not new or not all(number(v) and v >= 0 for v in new.values()):
                return 400, "problem", ("invalid-request", "Send maxSpeed (m/s), maxAccel (m/s2) or maxForce (N): "
                                                           "numbers, 0 or more")
            if new.get("maxSpeed", 0) > MAX_SPEED:
                return 422, "problem", ("out-of-range", f"The drive can do at most {MAX_SPEED} m/s")
            r = self.robot
            raise_ = any(v > r.limits[k] for k, v in new.items())

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                r.limits.update(new)
                log(f"HEART motion     limits now {json.dumps(r.limits)} ({'raised' if raise_ else 'lowered'})")
                return None
            return self.machine_gate(caller, "PUT /heart/v1/motion/limits", new, "destructive" if raise_ else "write",
                                     True, run, "motion", "Raising a limit loosens it: destructive." if raise_ else
                                     "Physical: a person confirms the lower limit.")

    def zone_put(self, caller, zid, body):
        """PUT /heart/v1/zones/{id}: adding a zone or lowering a speed zone's maxSpeed is a write; changing its shape
        or kind, raising its maxSpeed or making it inactive is destructive. The scanner's zone is the robot's own."""
        with self.lock:
            if not ZONE_ID.match(zid):
                return 400, "problem", ("invalid-request", "A zone's id is 1 to 64 letters, digits, dots, colons, "
                                                           "dashes or underscores")
            if zid == MACHINE_ZONE:
                log(f"HEART refused    PUT /heart/v1/zones/{zid} from {caller.principal or 'the pendant'}: 409 conflict "
                    "(the robot's own scanner keeps it)")
                return 409, "problem", ("conflict", "The robot's own safety scanner keeps this zone (source machine): "
                                                    "it is never changed through HEART")
            extra = set(body) - {"id", "kind", "shape", "maxSpeed", "active", "source", "reason", "actionId", "presence"}
            shape = body.get("shape")
            ring = shape.get("coordinates", [None])[0] if isinstance(shape, dict) and isinstance(
                shape.get("coordinates"), list) and shape["coordinates"] else None
            if (extra or body.get("id", zid) != zid or body.get("kind") not in ZONE_KINDS
                    or body.get("source", "owner") != "owner" or not isinstance(shape, dict)
                    or shape.get("type") != "Polygon" or set(shape) - {"type", "coordinates", "frame"}
                    or not isinstance(ring, list) or len(ring) < 4
                    or not all(isinstance(q, list) and len(q) == 2 and all(number(v) for v in q) for q in ring)
                    or ("maxSpeed" in body and (not number(body["maxSpeed"]) or body["maxSpeed"] < 0))
                    or not isinstance(body.get("active", True), bool)):
                return 400, "problem", ("invalid-request", "A zone is {\"kind\": no-go, speed, cell or people, \"shape\": "
                                                           "{\"type\": \"Polygon\", \"coordinates\": [[[x, y], ...]]}, "
                                                           "\"maxSpeed\"?, \"active\"?}, with the id of its path")
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]
            zone = {k: json.loads(json.dumps(body[k])) for k in ("kind", "shape", "maxSpeed", "active") if k in body}
            zone = {"id": zid, **zone, "source": "owner"}
            old = self.robot.zones.get(zid)
            loosens = old is not None and (old["kind"] != zone["kind"] or old["shape"] != zone["shape"]
                                           or zone.get("active", True) is False
                                           or ("maxSpeed" in old and zone.get("maxSpeed", math.inf) > old["maxSpeed"]))

            def run(a):
                self.robot.zones[zid] = zone
                what = "added" if old is None else "changed"
                self.record("system.zone.changed", "system", "info", f"Zone {zid} {what}: {zone['kind']}"
                            + (f", {zone['maxSpeed']:g} m/s" if "maxSpeed" in zone else ""), attributes={"zone": zid})
                log(f"HEART zones      zone {zid} {what} ({zone['kind']}"
                    + (f", {zone['maxSpeed']:g} m/s" if "maxSpeed" in zone else "") + "): the controller keeps to it")
                return None
            return self.machine_gate(caller, f"PUT /heart/v1/zones/{zid}", zone, "destructive" if loosens else "write",
                                     False, run, "zones", "Loosening a zone (a higher speed, another shape or kind, or "
                                                          "inactive) is destructive.")

    def zone_delete(self, caller, zid):
        """DELETE /heart/v1/zones/{id}: destructive. The scanner's zone is the robot's own."""
        with self.lock:
            if zid == MACHINE_ZONE:
                return 409, "problem", ("conflict", "The robot's own safety scanner keeps this zone: it is never "
                                                    "removed through HEART")
            if zid not in self.robot.zones:
                return 404, "problem", ("not-found", "No such zone")

            def run(a):
                if self.robot.zones.pop(zid, None) is None:
                    return 409, "conflict", "The zone is gone already"
                self.record("system.zone.changed", "system", "warning", f"Zone {zid} removed", attributes={"zone": zid})
                log(f"HEART zones      zone {zid} removed")
                return None
            return self.machine_gate(caller, f"DELETE /heart/v1/zones/{zid}", {}, "destructive", False, run, "zones",
                                     "Removing a zone is destructive.")

    def power_mode(self, caller, body):
        """PUT /heart/v1/power/mode: a write, and physical (13.2 rule 27.5)."""
        with self.lock:
            bad = self.first_checks(caller, "PUT /heart/v1/power/mode", body, ("mode",))
            if bad:
                return bad[0], "problem", bad[1:]
            mode = body.get("mode")
            if mode not in POWER_MODES:
                return 400, "problem", ("invalid-request", "mode is performance, balanced, eco or survival")
            r = self.robot

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                if r.battery <= BATTERY_EMPTY and mode != "survival":
                    return 409, "guard-failed", "The battery is nearly empty: the controller stays in survival mode"
                r.power_mode = mode
                log(f"HEART power      power mode {mode}: the controller caps the speed at {MODE_CAP[mode]:g} m/s"
                    + (", lights off, the battery heater on low" if mode == "eco" else ""))
                return None
            return self.machine_gate(caller, "PUT /heart/v1/power/mode", {"mode": mode}, "write", True, run, "power",
                                     "Physical: a person confirms the power mode.")

    def localization_reset(self, caller, body):
        """POST /heart/v1/localization/reset: start localising again (VDA 5050 initPosition). Physical, and hazardous
        under the mobile-robot profile: a wrong position makes the robot drive where it believes the way is clear. It
        is never automatic; a person, not the one who asked, approves it with proof of presence, which arms it, and
        fires it. At the pendant the request carries its own proof: armed at once, fired on the local interface."""
        with self.lock:
            self.hazard_tick()
            bad = self.first_checks(caller, LOCALIZATION_RESET, body, ())
            if bad:
                return bad[0], "problem", bad[1:]
            if caller.kind != "human":
                log(f"HEART refused    {LOCALIZATION_RESET} from {caller.principal}: 403 capability-not-allowed (a "
                    "hazardous request is never automatic)")
                return 403, "problem", ("capability-not-allowed", "A hazardous request is never automatic")

            def run(a):
                bad = self.still_ok(a)
                if bad:
                    return bad
                self.robot.loc_lost = False
                log(f"HEART maps       localisation reset: the scan match starts again at {self.robot.where()}")
                return None
            a = self.new_action(caller, LOCALIZATION_RESET, {}, True, "hazardous", op=True)
            a["_run"], a["_module"] = run, "maps"
            if caller.local:
                return self.begin_arm(a, "pendant")
            self.wait_for_person(a, "A localisation reset is hazardous (profile mobile-robot): a wrong position makes "
                                    "the robot drive where it believes the way is clear.")
            return 202, "heart.action", a

    def freeze_now(self, reason, by):
        e = self.robot.freeze(reason)
        self.record("system.recorder.frozen", "system", "warning", f"The black box was frozen: {reason}",
                    attributes={"freeze": e["id"], "by": by})
        log(f"HEART recorder   the black box is frozen ({e['id']}, {reason}): the last {RETENTION_SEC} s are kept, "
            "never erased through HEART")
        return e

    def recorder_freeze(self, caller, body):
        """POST /heart/v1/recorder/freeze: no approval (13.2 rule 27.7)."""
        with self.lock:
            reason = body.get("reason", "Frozen by a person")
            if set(body) - {"reason"} or not isinstance(reason, str) or len(reason) > 500:
                return 400, "problem", ("invalid-request", "freeze takes a reason, text of at most 500 characters")
            self.freeze_now(reason, caller.principal or "pendant")
            return 200, "heart.recorder", self.module_msg("recorder", caller.clearance)

    def recorder_export(self, caller, fid):
        """GET /heart/v1/recorder/export: a frozen stretch, through the Valve. Internal: no sightings of people;
        private: all of it. Never public."""
        with self.lock:
            if not caller.sees_internal:
                return 403, "problem", ("insufficient-clearance", "The black box is internal, and private where it saw "
                                                                  "people: send a key")
            f = next((x for x in reversed(self.robot.frozen) if not fid or x["id"] == fid), None)
            if f is None:
                return 404, "problem", ("not-found", "No frozen recording" + (f" {fid}" if fid else ""))
            priv = caller.clearance == "private"
            samples = [dict(x) if priv else {k: v for k, v in x.items() if k != "personM"} for x in f["_samples"]]
            out = {"export": {**{k: v for k, v in f.items() if not k.startswith("_")}, "samples": samples},
                   "privacy": "private" if priv else "internal", "redacted": not priv}
            return 200, "export", out

    def operator_sign(self, caller, op, body):
        """POST /heart/v1/operator/sign-in, /sign-out: a write. Only at the pendant here: a sign-in on the local
        interface is a person at the robot (13.2 rule 24.2). Everything about the person is private."""
        with self.lock:
            if not caller.local:
                return 403, "problem", ("capability-not-allowed", "Sign in and out at the robot's pendant (its local "
                                                                  "interface, heart.sock)")
            r = self.robot
            if op == "sign-out":
                if set(body) - {"reason"}:
                    return 400, "problem", ("invalid-request", "sign-out takes only a reason")
                r.pendant_user = None
                log("HEART operator   the person at the pendant signs out")
            else:
                pid, quals = body.get("id"), body.get("qualifications", [])
                if (set(body) - {"id", "qualifications"} or not isinstance(pid, str) or not 1 <= len(pid) <= 128
                        or not isinstance(quals, list) or len(quals) > 8
                        or not all(isinstance(q, str) and 1 <= len(q) <= 64 for q in quals)):
                    return 400, "problem", ("invalid-request", "sign-in takes id (a badge, at most 128 characters) and "
                                                               "qualifications (a list)")
                r.pendant_user = {"id": pid, "since": utc(), "qualifications": quals}
                log("HEART operator   a person signs in at the pendant (who they are is private)")
            return 200, "heart.operator", self.module_msg("operator", caller.clearance)

    def permit_post(self, caller, body):
        """POST /heart/v1/permits: a lockout or tag. It lowers risk: no approval (13.2 rule 27.9)."""
        with self.lock:
            kind, pid, reason = body.get("kind", "lockout"), body.get("id"), body.get("reason")
            if set(body) - {"id", "kind", "reason"} or kind not in ("lockout", "tagout"):
                return 400, "problem", ("invalid-request", "A permit is {\"kind\": lockout or tagout, \"id\"?, \"reason\"?}. "
                                                           "A lock on the robot itself is the robot's own")
            if pid is None:
                pid = f"permit-{len(self.permits) + 1}-{secrets.token_hex(2)}"
            if not isinstance(pid, str) or not ZONE_ID.match(pid) or pid == "key-switch":
                return 400, "problem", ("invalid-request", "id is 1 to 64 letters, digits, dots, colons, dashes or "
                                                           "underscores")
            if reason is not None and (not isinstance(reason, str) or len(reason) > 500):
                return 400, "problem", ("invalid-request", "reason is text of at most 500 characters")
            if pid in self.permits:
                return 409, "problem", ("conflict", "A permit with that id is in place")
            by = caller.principal or "pendant"
            self.permits[pid] = {"id": pid, "kind": kind, "placedBy": by, "at": utc(), **({"reason": reason} if reason else {})}
            self.record("system.permit.placed", "system", "warning", f"A {kind} was placed: {pid}"
                        + (f" ({reason})" if reason else ""), attributes={"permit": pid, "by": by})
            log(f"HEART permits    {by} places a {kind} ({pid}): no approval. "
                + ("Every physical request now answers 409 locked-out" if kind == "lockout" else "A tag, for information"))
            return 200, "heart.permits", self.module_msg("permits", caller.clearance)

    def permit_delete(self, caller, pid, body):
        """DELETE /heart/v1/permits/{id}: hazardous, and only by the person who placed it (403 otherwise). A lock on
        the robot itself is never removed through HEART."""
        with self.lock:
            self.hazard_tick()
            by = caller.principal or "pendant"
            if pid == "key-switch" and self.robot.keyswitch:
                log(f"HEART refused    DELETE /heart/v1/permits/key-switch from {by}: 409 conflict (a lock on the robot "
                    "itself)")
                return 409, "problem", ("conflict", "A lock on the robot itself is never removed through HEART: turn "
                                                    "its key, at the robot")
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
            bad = self.presence_refusal(body)
            if bad:
                return bad[0], "problem", bad[1:]

            def run(a):
                q = self.permits.pop(pid, None)
                if q is None:
                    return 409, "conflict", "The permit is gone already"
                self.record("system.permit.removed", "system", "warning", f"A {q['kind']} was removed by the person "
                            f"who placed it: {pid}", attributes={"permit": pid, "by": by})
                log(f"HEART permits    {pid} removed by {by}, who placed it"
                    + ("" if self.locked_out() else ": physical requests run again"))
                return None
            a = self.new_action(caller, f"DELETE /heart/v1/permits/{pid}", {}, True, "hazardous", op=True)
            a["_run"], a["_module"] = run, "permits"
            if caller.local:
                return self.begin_arm(a, "pendant")
            self.wait_for_person(a, "Removing a lockout is hazardous: the robot may move again.")
            return 202, "heart.action", a

    def set_keyswitch(self, locked):
        """The key switch on the robot (keyswitch.lock): the machine reports it; HEART can never turn it."""
        with self.lock:
            r = self.robot
            if locked == (r.keyswitch is not None):
                return
            r.keyswitch = utc() if locked else None
            self.record("system.permit.placed" if locked else "system.permit.removed", "system", "warning",
                        "The key switch on the robot was turned to " + ("LOCKED" if locked else "RUN"),
                        attributes={"permit": "key-switch", "by": "the robot"})
            log("robot: (key switch) turned to " + ("LOCKED at the robot: a physical lock, which HEART reports and can "
                                                     "never remove" if locked else "RUN at the robot"))

    def custom_defs(self, clearance):
        """GET /heart/v1/custom: the front camera's definition is private (it may show people, and is not blurred)."""
        return [self.envelope("heart.custom", json.loads(json.dumps(CAMERA_DEF)), "private")] if clearance == "private" else []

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
        """An answer for the API: a heart.action, heart.mission, heart.authority or heart.control envelope."""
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
                d["reconnaissance"] = {"state": self.robot.mode}
                d["autonomy"] = {"current": self.current, "max": self.max}
                if self.current < PROMISED_LEVEL:
                    d["autonomy"]["limitedBy"] = "stopped"
                d["tending"] = {"openIssues": sum(a["status"] != "resolved" for a in self.alerts)}
        return self.envelope("heart.pulse", d, "internal" if full else "public")

    def public_alerts(self, n=16):
        with self.lock:
            keep = ("id", "code", "severity", "status", "detectedAt", "resolvedAt")
            return [self.envelope("heart.arrhythmia", {k: a[k] for k in keep if k in a}) for a in reversed(self.alerts[-n:])]

    def properties(self, clearance):
        r, w = self.robot, self.world
        with self.lock:
            order = RUNNER_REF.order if RUNNER_REF else None
            items = [  # name, value, unit, privacy
                ("battery_pct", round(r.battery, 1), "%", "public"),
                ("battery_status", "empty" if r.battery <= BATTERY_EMPTY else "low" if r.battery_low else "ok", None, "public"),
                ("robot_mode", r.mode, None, "internal"),
                ("zone", r.zone, None, "internal"),
                ("position_x_m", round(r.x, 2), "m", "internal"),
                ("position_y_m", round(r.y, 2), "m", "internal"),
                ("heading", r.heading, None, "internal"),
                ("speed_mps", round(r.speed, 2), "m/s", "internal"),
                ("speed_limit_mps", r.limit, "m/s", "internal"),
                ("scanner_field", r.field, None, "internal"),
                ("localization_disagree_m", round(r.disagree, 2), "m", "internal"),
                ("left_wheel_current_a", r.currents[0], "A", "internal"),
                ("right_wheel_current_a", r.currents[1], "A", "internal"),
                ("drive_stalled", r.stall_latched, None, "internal"),
                ("wifi", "down" if r.wifi_down else "up", None, "internal"),
                ("odometer_m", round(r.odometer, 1), "m", "internal"),
                ("lift_height_m", round(r.lift_h, 2), "m", "internal"),
                ("orders_waiting", len(w.orders), "1", "internal"),
                ("order_current", f"{order['id']} aisle-{order['aisle']}" if order else None, None, "internal"),
                ("orders_done", RUNNER_REF.done if RUNNER_REF else 0, "1", "internal"),
                ("person_nearby_m", None if w.person_d is None else round(w.person_d, 1), "m", "private"),
                ("people_in_zone", self.read("people_in_zone"), "1", "private"),
                ("front_camera", CAMERA, None, "private"),             # a stream that may show people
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
             "shares": {"pulse": "public", "arrhythmia": "public", "property": "private", "rhythm": "private",
                        "action": "internal", "control": "public", "authority": "public", "safety": "public",
                        "mission": "public", **{m: "public" for m in MACHINE_MODULES}, "custom": "private"},
             "limits": {"minLeaseSec": MIN_LEASE, "maxLeaseSec": MAX_LEASE, "armWindowSec": ARM_WINDOW,
                        "maxValidSec": MAX_VALID_SEC},
             "autonomy": {"level": PROMISED_LEVEL}, "template": TEMPLATE}
        if caller.sees_internal:
            d["capabilities"] = CAPABILITIES     # internal: shown only to a caller with that clearance
            d["authority"] = {"kinds": list(KINDS), "onLinkLoss": dict(ON_LINK_LOSS)}
        return self.envelope("heart.card", d)


CAPABILITIES = [
    {"name": "robot.drive", "title": "Drive (teleoperation)", "kind": "product", "risk": "write", "privacy": "internal",
     "physical": True, "needsAuthority": True, "callers": ["human"], "reversible": False, "idempotent": True,
     "description": "Drive the robot in one direction at a set speed, until the next drive command (speed 0 stops it). "
                    "Only the control holder may, with Heart-Valid-Until at most 2 s ahead (as for every command "
                    "here). Up to 1.0 m/s a person's command runs at once (the owner's human "
                    "envelope); faster needs proof of presence. While a person is within 3 m it is hazardous: it is "
                    "armed by a person's approval and then fired. The safety scanner still slows and stops it.",
     "inputSchema": {"type": "object", "properties": {"direction": {"enum": list(DIRECTIONS)},
                                                      "speed": {"type": "number", "minimum": 0, "maximum": MAX_SPEED}},
                     "required": ["direction", "speed"], "additionalProperties": False},
     "riskWhen": [{"when": {"signal": f"{SYSTEM_ID}.person_nearby_m", "op": "<", "value": WARN_FIELD_M},
                   "risk": "hazardous"}]},
    {"name": "robot.goto", "title": "Go to a place", "kind": "product", "risk": "write", "privacy": "internal",
     "physical": True, "needsAuthority": True, "callers": ["human", "rule"], "reversible": False, "idempotent": True,
     "description": "Send the robot to the dock, the pack station or an aisle entrance, along its own path. Only the "
                    "control holder may, and it needs proof of presence (from the pendant, at once). A step of a "
                    "mission is done when the robot is there.",
     "inputSchema": {"type": "object", "properties": {"to": {"enum": PLACES}}, "required": ["to"],
                     "additionalProperties": False}},
    {"name": "robot.lift", "title": "Lift a pallet", "kind": "product", "risk": "hazardous", "privacy": "internal",
     "physical": True, "needsAuthority": True, "callers": ["human"], "reversible": False, "idempotent": True,
     "description": "Raise or lower the robot's pallet lift to a height. Hazardous: a load overhead can fall on a "
                    "person. Only the control holder may ask. Two different people with the forklift qualification "
                    "approve it with proof of presence, which arms it; the second approver fires it within the arm "
                    "window. Nobody may be within 3 m and the robot must stand still, when armed and when fired.",
     "inputSchema": {"type": "object", "properties": {"heightM": {"type": "number", "minimum": 0, "maximum": LIFT_MAX_M}},
                     "required": ["heightM"], "additionalProperties": False},
     "preconditions": [{"signal": f"{SYSTEM_ID}.people_in_zone", "op": "==", "value": 0},
                       {"signal": f"{SYSTEM_ID}.speed_mps", "op": "==", "value": 0}],
     "approvalsRequired": 2, "requiresQualification": ["forklift"]},
]
CAPS = {c["name"]: c for c in CAPABILITIES}

# The front camera: a stream that may show people, not blurred on the robot, so private (13.2 rule 27.11). It is
# never sent to a monitor site.
CAMERA_DEF = {"name": f"{SYSTEM_ID}.front_camera", "kind": "property", "title": "Front camera",
              "description": "The robot's front camera, a video stream for a person looking at the aisle ahead. It may "
                             "show people and is not blurred on the robot, so it is private. Never sent to HEART Hub.",
              "valueSchema": {"type": "string", "format": "uri"}, "writable": False, "privacy": "private",
              "stream": True, "mayShowPeople": True, "redaction": "none",
              "native": {"protocol": "rtsp", "target": CAMERA, "request": {"stream": "front"}}}


class Twin:
    """The robot's twin: a copy of where the robot is, its battery and its lift, that predicts what each step of a
    mission would do, touching nothing (API Standard 13.2 rule 26.7). Its times are real seconds at this run's
    --speed, so they can be set against endsBy."""

    def __init__(self, heart, mission):
        r = heart.robot
        self.h, self.pos, self.lift, self.battery, self.guard = heart, r.pos, r.lift_h, r.battery, r.guard()
        self.ends, self.sec = mission["_ends"], 0.0

    def expect(self, step):
        cap, args = step["capability"], step.get("arguments", {})
        if self.guard:
            return {"ok": False, "note": f"refused now by the controller: {self.guard}"}
        if cap == "robot.goto":
            to = place_xy(args["to"])
            d = route_length(self.pos, to)
            sim = d / 1.0                                  # the controller drives a goto at 1.0 m/s
            self.pos, self.battery = to, self.battery - 0.003 * d - 0.0008 * sim
            out = {"ok": True, "note": f"drives {d:.1f} m to {args['to']}", "distanceM": round(d, 1),
                   "batteryPct": round(self.battery, 1)}
        elif cap == "robot.lift":
            dh = args["heightM"] - self.lift
            sim, self.lift = abs(dh) / LIFT_RATE, args["heightM"]
            clear = self.h.read("people_in_zone") == 0
            out = {"ok": clear, "note": f"{'raises' if dh >= 0 else 'lowers'} the lift {abs(dh):.1f} m to "
                                        f"{args['heightM']} m. Hazardous: it waits for two people with the forklift "
                                        "qualification, then is armed and fired"
                                        + ("" if clear else ". Someone is within 3 m now: it would be refused"),
                   "waitsForPeople": 2}
        else:
            sim = 0.0
            out = {"ok": True, "note": f"drives {args['direction']} at {args['speed']} m/s until the next command"}
        self.sec += sim / SPEED
        out.update(durationSec=round(sim / SPEED, 1), doneAfterSec=round(self.sec, 1))
        if time.time() + self.sec > self.ends:
            out.update(ok=False, note=out["note"] + ". It would not be done before endsBy")
        return out


# ------------------------------------------------------------------------------------------------ the product's own software

class OrderRunner:
    """The robot's own order software (the product, not HEART). It holds control as autonomy, with a 1 s lease it
    renews every 0.25 s (keep_alive, from the 10 ms lease watch), and only after a person approved its claim. It carries one tote order at a time: to the shelf,
    pick, to the pack station, drop. Each leg is accepted under the control epoch it was given, so a leg never goes on
    under another holder. A PALLET order needs the hazardous lift, so it runs as a MISSION (module mission): the
    runner uploads the plan, a person approves it once, the twin predicts it, and the runner gives up its own control
    and starts it. While a mission runs or is paused, the runner does not claim control."""

    def __init__(self, heart, robot, world):
        self.h, self.r, self.w = heart, robot, world
        self.order, self.stage, self.target, self.dwell = None, None, None, 0.0
        self.claim_id, self.ask_after, self.last_renew, self.done = None, 0.0, 0.0, 0
        self.said_stopped, self.said_locked = False, False
        self.mjob, self.start_after = None, 0.0      # the pallet order in hand: its upload Action and mission

    def step(self, t):
        h, a = self.h, self.h.auth
        a.tick()
        self.keep_alive()
        if self.pallet(t):
            return
        if a.is_holder(RUNNER):
            self.said_stopped = False
            self.work(t)
            return
        if self.order:                                # control went elsewhere: the order waits for later
            self.w.orders.insert(0, self.order)
            self.order, self.stage = None, None
        self.stage = None if self.stage != "charging" else self.stage
        if self.claim_id:
            act = next((x for x in h.actions if x["id"] == self.claim_id), None)
            if act and act["status"] == "awaiting-approval":
                return
            if act and act["status"] == "succeeded":
                self.last_renew = time.monotonic()
            if act and act["status"] in ("denied", "expired"):
                self.ask_after = t + 600
            self.claim_id = None
        if a.holder is None and t >= self.ask_after and not any(
                m["status"] in ("running", "paused") for m in h.missions.values()):
            st, _, out = h.claim(RUNNER, {"kind": "autonomy", "leaseSec": RUNNER_LEASE,
                                          "reason": "Carry the warehouse orders"})
            if st == 202:
                self.claim_id = out["id"]
                log(f"robot: the order runner asks to take control (autonomy, {RUNNER_LEASE:g} s lease, renewed every "
                    f"{RUNNER_RENEW:g} s). A person must approve in the HEART app: echo {out['digest']} > app.approve")
            elif out[0] == "autonomy-stopped":
                if not self.said_stopped:
                    log("robot: the order runner may not take control: automatic action is stopped (409 autonomy-stopped)")
                    self.said_stopped = True
                self.ask_after = t + 10
            else:
                self.ask_after = t + 30

    def keep_alive(self):
        """Renews the runner's lease well inside its 1 s (the profile's maxLeaseSec). Called with the HEART's lock
        held, every 10 ms by the lease watch and at every step."""
        a = self.h.auth
        if a.is_holder(RUNNER) and time.monotonic() - self.last_renew >= RUNNER_RENEW:
            a.renew({"lease": a.holder["lease"]}, RUNNER)
            self.last_renew = time.monotonic()

    def pallet(self, t):
        """A pallet order as a mission. True while one is in hand (the runner then does nothing else)."""
        h, j = self.h, self.mjob
        if j is None:
            o = next((x for x in self.w.orders if x.get("kind") == "pallet"), None)
            if o is None or h.stopped_at:
                return False
            if any(m["status"] in ("running", "paused") for m in h.missions.values()):
                return False
            self.w.orders.remove(o)
            if self.order:                               # the tote order waits for later
                self.w.orders.insert(0, self.order)
                self.order, self.stage = None, None
            body = {"title": f"{o['id']}: a pallet from aisle {o['aisle']} to the dock",
                    "steps": [{"id": "aisle", "capability": "robot.goto", "arguments": {"to": f"aisle-{o['aisle']}"},
                               "timeoutSec": 600},
                              {"id": "lift", "capability": "robot.lift", "arguments": {"heightM": o["heightM"]},
                               **({"onFailure": o["onFailure"]} if o["onFailure"] != "abort" else {})},
                              {"id": "dock", "capability": "robot.goto", "arguments": {"to": "dock"}, "timeoutSec": 600}],
                    "endsBy": utc(time.time() + 900), "simulateFirst": True, "resumeWithinSec": o["resumeWithinSec"]}
            st, _, out = h.mission_post(RUNNER, body)
            if st != 202:
                log(f"robot: the order runner's mission for {o['id']} was refused: {st} {out[0]}")
                return False
            self.mjob = {"order": o, "action": out["id"], "mission": None}
            log(f"robot: the order runner plans pallet order {o['id']} as a mission: go to aisle-{o['aisle']}, lift to "
                f"{o['heightM']} m, go to the dock (onFailure of the lift: {o['onFailure']}). POST /heart/v1/missions -> "
                f"202: a person approves the whole plan once, in the HEART app (echo {out['digest']} > app.approve)")
            return True
        if j["mission"] is None:
            act = next((x for x in h.actions if x["id"] == j["action"]), None)
            if act and act["status"] == "awaiting-approval":
                return True
            if not act or act["status"] != "succeeded":
                log(f"robot: the plan for {j['order']['id']} was not approved ({act and act['status']}): the order waits")
                self.w.orders.append(j["order"])
                self.mjob = None
                return False
            j["mission"] = act["missionId"]
            st, _, m = h.mission_simulate(RUNNER, j["mission"])
            log("robot: the order runner asks the twin first (POST /heart/v1/missions/{id}/simulate): "
                + "; ".join(f"{x['id']} {'ok' if x['expected']['ok'] else 'NOT OK'} ({x['expected']['durationSec']} s)"
                            for x in m["steps"]))
        m = h.missions.get(j["mission"])
        if m is None:
            self.mjob = None
            return False
        if m["status"] == "approved":
            if t < self.start_after:
                return True
            if h.auth.is_holder(RUNNER):                # the mission takes control itself: give it up first
                h.authority_post("release", RUNNER, {"lease": h.auth.holder["lease"]})
            st, _, out = h.mission_control(RUNNER, m["id"], "start", {})
            log(f"robot: the order runner starts the mission (POST /heart/v1/missions/{{id}}/start) -> {st}"
                + ("" if st == 200 else f" {out[0]}: trying again in 10 s"))
            if st != 200:
                self.start_after = t + 10
            return True
        if m["status"] in ("running", "paused"):
            return True
        steps = {s["id"]: s["status"] for s in m["steps"]}
        if m["status"] == "completed" and all(v == "done" for v in steps.values()):
            self.done += 1
            log(f"robot: pallet order {j['order']['id']} delivered to the dock by its mission ({self.done} today)")
        else:
            log(f"robot: pallet order {j['order']['id']} not done: its mission ended {m['status']} "
                f"({', '.join(f'{k} {v}' for k, v in steps.items())}). A person will plan it again")
        self.mjob = None
        return False

    def leg(self, to):
        self.target = to
        # The runner asks before it drives on; a lockout refuses it (13.2 rule 27.9). It waits.
        if self.h.lockout_refusal():
            if not self.said_locked:
                log("robot: the order runner asks to drive on -> 409 locked-out: it waits until the lockout is removed")
                self.said_locked = True
            return
        if self.said_locked:
            log("robot: no lockout any more: the order runner drives on")
            self.said_locked = False
        epoch, _ = self.h.auth.control_for(RUNNER)
        self.r.follow(to, epoch)

    def work(self, t):
        r = self.r
        if r.guard():
            return
        if r.mode == "returning-home":                # a policy is being carried out: it finishes first
            return
        if r.t < r.hold_until:                        # a hold asked through HEART: it waits a while
            return
        if self.stage in ("picking", "dropping"):
            if t < self.dwell:
                return
            if self.stage == "picking":
                self.stage = "to-pack"
                self.leg(PACK)
            else:
                self.done += 1
                log(f"robot: order {self.order['id']} delivered to the pack station ({self.done} today)")
                self.order, self.stage = None, None
            return
        if self.stage in ("to-pick", "to-pack", "to-charge", "to-dock"):
            if r.path and r.mode == "working" and r.epoch is not None:
                return
            if dist(r.pos, self.target) > 0.05:      # stopped on the way (control changed, a stall): go on
                self.leg(self.target)
                return
            if self.stage == "to-pick":
                self.stage, self.dwell = "picking", t + PICK_SEC
            elif self.stage == "to-pack":
                self.stage, self.dwell = "dropping", t + DROP_SEC
            elif self.stage == "to-charge":
                self.stage, r.mode = "charging", "charging"
            else:
                self.stage = None
                if r.battery < CHARGE_TO:
                    r.mode = "charging"
            return
        if self.stage == "charging":
            if r.battery >= CHARGE_TO or (r.battery > BATTERY_OK + 3 and self.w.orders and r.battery > 60):
                self.stage = None
                r.mode = "idle"
            elif r.mode != "charging":
                r.mode = "charging" if dist(r.pos, DOCK) < 0.05 else r.mode
            return
        if r.battery < BATTERY_LOW:
            self.stage = "to-charge"
            log("robot: the order runner sends the robot to its charger")
            self.leg(DOCK)
        elif any(o.get("kind") != "pallet" for o in self.w.orders):
            self.order = next(o for o in self.w.orders if o.get("kind") != "pallet")
            self.w.orders.remove(self.order)
            self.stage = "to-pick"
            self.leg((4.0 * self.order["aisle"], self.order["depthM"]))
        elif dist(r.pos, DOCK) > 0.05:
            self.stage = "to-dock"
            self.leg(DOCK)
        elif r.battery < CHARGE_TO and r.mode != "charging":
            r.mode = "charging"


RUNNER_REF = None


class Operator:
    """A simulated REMOTE OPERATOR in a control room (scenario teleop). It goes through the very same functions as
    the HTTP API: it claims remote control with a 0.5 s lease, waits for its claim to be approved, then renews every
    0.2 s and sends a drive command about once a second. When the robot's Wi-Fi fails (scenario network), nothing it
    sends arrives; when the link is back, its last drive command arrives late and is refused: its Heart-Valid-Until
    (2 s after it was sent) has passed, so it is 409 expired. A fresh command is refused too: the operator no longer
    holds control (409 not-control-holder)."""

    PATTERN = [("south", 0.6), ("south", 0.6), ("east", 0.8), ("east", 0.8), ("east", 0.8), ("north", 0.5),
               ("west", 0.7), ("west", 0.7)]

    def __init__(self, heart, robot):
        self.h, self.r = heart, robot
        self.go, self.finish = threading.Event(), threading.Event()
        self.claim_id = None

    def begin(self):
        self.go.set()
        return True

    def run(self, stop):
        while not self.go.is_set():
            if stop.wait(0.1):
                return
        h = self.h
        st, _, a = h.claim(OPERATOR, {"kind": "remote", "leaseSec": TELEOP_LEASE,
                                      "reason": "A tote fell in the aisle: drive the robot clear by hand"})
        log(f"operator (remote): POST /heart/v1/authority/claim remote, leaseSec {TELEOP_LEASE} -> {st}")
        if st != 202:
            return
        self.claim_id = a["id"]
        lease = None
        while not stop.is_set():
            with h.lock:
                status = a["status"]
                if status == "succeeded":
                    lease = a["result"]["holder"]["lease"]
            if lease or status in ("failed", "denied", "cancelled", "expired"):
                break
            time.sleep(0.02)
        if not lease:
            log(f"operator (remote): my claim ended {status}")
            return
        log("operator (remote): I hold control. Renewing every 0.2 s, driving about once a second")
        n, last_cmd, cut, cmd = 0, 0.0, False, self.PATTERN[0]
        while not stop.is_set():
            time.sleep(TELEOP_RENEW)
            if self.finish.is_set():
                h.invoke(OPERATOR, "robot.drive", {"arguments": {"direction": "east", "speed": 0}},
                         valid_until=time.time() + TELEOP_VALID)
                st, _, _ = h.authority_post("release", OPERATOR, {"lease": lease})
                log(f"operator (remote): done, robot stopped; POST /heart/v1/authority/release -> {st}")
                return
            if time.monotonic() - last_cmd >= 1.0:
                cmd = self.PATTERN[n % len(self.PATTERN)]
            if self.r.wifi_down:
                if not cut:
                    cut, late_until = True, time.time() + TELEOP_VALID   # the command sent as the link failed
                    log(f"operator (remote): my renewals and drive commands no longer reach the robot (my last drive "
                        f"command is on its way, valid until {utc(late_until, ms=True)})")
                continue
            if cut:
                st, _, out = h.invoke(OPERATOR, "robot.drive", {"arguments": {"direction": cmd[0], "speed": cmd[1]}},
                                      valid_until=late_until)
                log(f"operator (remote): the link is back. My drive command, delayed on the way, arrives late: "
                    f"{st} {out[0] if st >= 300 else 'accepted'}")
                st, _, out = h.invoke(OPERATOR, "robot.drive", {"arguments": {"direction": cmd[0], "speed": cmd[1]}},
                                      valid_until=time.time() + TELEOP_VALID)
                log(f"operator (remote): a fresh drive command -> {st} {out[0] if st >= 300 else 'accepted'}")
                st, _, out = h.authority_post("renew", OPERATOR, {"lease": lease})
                log(f"operator (remote): POST /heart/v1/authority/renew -> {st} {out[0] if st >= 300 else ''}. Control "
                    "is gone; I would have to claim it again.")
                return
            st, _, out = h.authority_post("renew", OPERATOR, {"lease": lease})
            if st != 200:
                log(f"operator (remote): renew -> {st} {out[0]}: I no longer hold control")
                return
            if time.monotonic() - last_cmd >= 1.0:
                last_cmd = time.monotonic()
                n += 1
                st, _, out = h.invoke(OPERATOR, "robot.drive", {"arguments": {"direction": cmd[0], "speed": cmd[1]}},
                                      valid_until=time.time() + TELEOP_VALID)
                if st >= 300:
                    log(f"operator (remote): drive {cmd[0]} {cmd[1]} m/s -> {st} {out[0]}")


class Seq:
    """Staged steps in order. A step runs once the one before it has run and `wait` more simulated seconds have
    passed; while it returns False it is tried again at the next step (it waits for something to happen)."""

    def __init__(self, start, steps):
        self.steps, self.i, self.last = steps, 0, start

    def step(self, t):
        while self.i < len(self.steps):
            wait, fn = self.steps[self.i]
            if t < self.last + wait or fn() is False:
                return
            self.i, self.last = self.i + 1, t


CREW_LEASE, CREW_RENEW = 1.0, 0.25      # the remote operator's lease for a lift or a careful drive


class Stage:
    """The staged day (--scenario): what the people in the warehouse do, at set simulated times. Every approval here
    is a person's press of the button for a person's own request (it touches button.press, as you would), a person's
    approval in the HEART app over the digest for the order runner's requests (it writes the digest to app.approve:
    the button never approves an automatic request, Part 6 HC 6.3.6(2)(d)), or, for a hazardous command, a named
    person's proof of presence (it writes their name to presence.press)."""

    def __init__(self, heart, robot, operator, scenarios):
        self.h, self.r, self.op, self.sc, self.done = heart, robot, operator, scenarios, set()
        self.crew_lease, self.crew_renewed, self.crew_wanted, self.jobs = None, 0.0, False, {}
        ev = []
        if scenarios:
            ev.append(("shift", 5, lambda: self.press("rule", "the shift lead lets the order runner take control")))
        if "teleop" in scenarios:
            ev += [("teleop", 600, self.teleop),
                   ("teleop-ok", 603, lambda: self.press("operator", "the operator confirms with their passkey"))]
            if "network" in scenarios:
                ev += [("pendant", 760, lambda: self.pendant("", "the shift lead walks to the robot and turns the key "
                                                                 "on its pendant: reclaim")),
                       ("pendant-release", 790, lambda: self.pendant("release", "the shift lead hands the robot back "
                                                                                "to its orders: release")),
                       ("runner-back", 795, lambda: self.press("rule", "the shift lead lets the order runner take "
                                                                       "control again"))]
            else:
                ev += [("teleop-end", 700, self.teleop_end),
                       ("runner-back", 705, lambda: self.press("rule", "the shift lead lets the order runner take "
                                                                       "control again"))]
        if "stop" in scenarios:
            ev += [("stop", 1100, lambda: bool(self.h.stop(OWNER, "The shift lead pressed Stop"))),
                   ("start", 1190, self.start_again),
                   ("start-ok", 1195, lambda: self.press("PUT", "the shift lead confirms starting again")),
                   ("runner-back-2", 1205, lambda: self.press("rule", "the shift lead lets the order runner take "
                                                                      "control again"))]
        self.events = ev
        self.seqs = []
        if "walkin" in scenarios:
            self.seqs.append(Seq(STAGED["walkin"][0][0], self.walkin_steps()))
        if "safestop" in scenarios:
            self.seqs.append(Seq(STAGED["safestop"][0][0], self.safestop_steps()))
        if "lift" in scenarios:
            self.seqs.append(Seq(STAGED["lift"][0][0], self.lift_steps()))
        if "estop" in scenarios:
            self.seqs.append(Seq(STAGED["estop"][0][0], self.estop_steps()))
        if "mission" in scenarios:
            self.seqs.append(Seq(STAGED["mission"][0][0], self.mission_steps()))
        if "missionbranch" in scenarios:
            self.seqs.append(Seq(STAGED["missionbranch"][0][0], self.branch_steps()))
        if "missionpause" in scenarios:
            self.seqs.append(Seq(STAGED["missionpause"][0][0], self.pause_steps()))
        for name, steps in (("coldstore", self.coldstore_steps), ("busyaisle", self.busyaisle_steps),
                            ("lockout", self.lockout_steps)):
            if name in scenarios:
                self.seqs.append(Seq(STAGED[name][0][0], steps()))

    def step(self, t):
        for key, at, fn in self.events:
            if key not in self.done and t >= at and fn() is not False:
                self.done.add(key)
        self.keep_alive()
        for s in self.seqs:
            s.step(t)

    # ---- the remote operator's careful jobs (walkin, lift): take control, keep the lease, give it back

    def crew_take(self, why):
        a = self.h.auth
        if a.is_holder(OPERATOR):
            return True
        if a.is_holder(RUNNER):
            log(f"world: (staged) {why}. The order runner hands control over to the remote operator "
                "(POST /heart/v1/authority/handover)")
            a.handover({"lease": a.holder["lease"], "to": {"kind": "remote", "principal": "operator"},
                        "withinSec": 120}, RUNNER)
        elif a.holder is not None and a.alive(a.holder):
            return False                          # someone else holds control: wait
        else:
            log(f"world: (staged) {why}. The remote operator will take control")
        self.crew_wanted = True                   # keep_alive renews the 1 s lease once it is granted
        st, _, _ = self.h.claim(OPERATOR, {"kind": "remote", "leaseSec": CREW_LEASE, "reason": why})
        log(f"operator (remote): POST /heart/v1/authority/claim remote, leaseSec {CREW_LEASE:g} -> {st}")
        return st == 202

    def crew_holds(self):
        self.keep_alive()
        return bool(self.crew_lease)

    def keep_alive(self):
        """The staged operator's renewals: every 0.25 s, well inside the 1 s lease (the profile's maxLeaseSec).
        Called with the HEART's lock held, every 10 ms by the lease watch and at every step."""
        a = self.h.auth
        if self.crew_wanted and not self.crew_lease and a.is_holder(OPERATOR) and a.holder["kind"] == "remote":
            self.crew_lease, self.crew_renewed = a.holder["lease"], time.monotonic()   # the claim was granted
        if not self.crew_lease:
            return
        if not a.is_holder(OPERATOR) or a.holder["lease"] != self.crew_lease:
            self.crew_lease, self.crew_wanted = None, False
        elif time.monotonic() - self.crew_renewed >= CREW_RENEW:
            a.renew({"lease": self.crew_lease}, OPERATOR)
            self.crew_renewed = time.monotonic()

    def crew_give_back(self):
        self.crew_wanted = False
        if self.crew_lease:
            st, _, _ = self.h.authority_post("release", OPERATOR, {"lease": self.crew_lease})
            log(f"operator (remote): done; POST /heart/v1/authority/release -> {st}. The order runner may ask again")
            self.crew_lease = None
        return True

    def say(self, what):
        log(f"world: (staged) {what}")
        return True

    def presence(self, name, what, job):
        """A named person's proof of presence for one staged job's Action: their passkey tap (here, their name and
        the Action's id in presence.press)."""
        if os.path.exists("presence.press"):
            return False                          # the last one is not read yet
        aid = self.jobs.get(job, "")
        log(f"world: (staged) {what}: echo {name} {aid[:8]}... > presence.press")
        with open("presence.press", "w") as f:
            f.write(f"{name} {aid}")
        return True

    def job_is(self, job, test):
        with self.h.lock:
            a = next((x for x in self.h.actions if x["id"] == self.jobs.get(job)), None)
            return bool(a) and test(a)

    def op_invoke(self, job, cap, args, note=""):
        """The operator's command, valid for maxValidSec (2 s); a lift, hazardous, also for the arm window."""
        ahead = MAX_VALID_SEC + (ARM_WINDOW if CAPS[cap]["risk"] == "hazardous" else 0)
        st, _, out = self.h.invoke(OPERATOR, cap, {"arguments": args}, valid_until=time.time() + ahead)
        if st < 300:
            self.jobs[job] = out["id"]
        log(f"operator (remote): {cap} {json.dumps(args)}{note} -> {st} "
            + (f"{out['status']}, risk {out['risk']}" if st < 300 else f"{out[0]}"))
        return True

    def person_at(self, d, what):
        self.h.world.override = d
        log(f"world: (staged) {what}")
        return True

    def walkin_steps(self):
        """A drive approved while nobody was near is refused before it is sent, because a person walked in."""
        return [
            (0, lambda: self.crew_take("A pallet blocks the corridor: the remote operator will drive the robot round it")),
            (2, lambda: self.press("operator", "the operator confirms with their passkey")),
            (0, self.crew_holds),
            (3, lambda: self.op_invoke("walkin", "robot.drive", {"direction": "east", "speed": 1.2},
                                       " (faster than the human envelope; nobody near; valid for 2 s)")),
            (0, lambda: self.person_at(2.5, "a picker steps out from behind the pallet, 2.5 m from the robot")),
            (1, lambda: self.press("drive", "the shift lead approves the operator's fast drive a second later, not yet "
                                            "seeing the picker")),
            (0, lambda: self.job_is("walkin", lambda a: a["status"] != "awaiting-approval")),
            (3, lambda: self.op_invoke("walkin", "robot.drive", {"direction": "east", "speed": 0.5},
                                       " (inside the human envelope, but the picker is still near)")),
            (3, lambda: self.h.decide(OPERATOR, self.jobs.get("walkin"), {"decision": "cancel"}) and log(
                "operator (remote): I cancel it and wait for the picker to pass")),
            (4, lambda: self.person_at(None, "the picker walks on")),
            (3, self.crew_give_back),
            (2, lambda: self.press("rule", "the shift lead lets the order runner take control again")),
        ]

    def safestop_steps(self):
        """A supervisor's category-1 stop request while the robot is failing, then a release: arm, then fire."""
        def stop():
            log("world: (staged) the shift lead sees the robot is failing and asks it to stop, category 1, from their "
                "handheld (POST /heart/v1/safety/stop). They hold no control, and no approval is needed")
            self.h.safety_stop(LEAD, {"category": 1, "reason": "The robot is failing: its wheel encoder gives no reading"})
            return True

        def release():
            st, _, out = self.h.safety_release(LEAD, {"reason": "The encoder cable is replaced"})
            log(f"shift lead: POST /heart/v1/safety/release -> {st} " + (out["status"] if st < 300 else out[0]))
            if st < 300:
                self.jobs["safestop"] = out["id"]
            return True
        return [
            (15, stop),
            (37, release),
            (4, lambda: self.presence("owner", "the warehouse manager checks the robot and approves the release with "
                                              "their passkey", "safestop")),
            (0, lambda: self.job_is("safestop", lambda a: a["status"] == "armed")),
            (4, lambda: self.presence("owner", "the warehouse manager fires the release", "safestop")),
        ]

    def lift_steps(self):
        """Never automatic; two people; a fire that comes too late lapses; then a lift that is fired in time."""
        def runner_asks():
            if not self.h.auth.is_holder(RUNNER):
                return False
            log("robot: the order runner needs a pallet raised onto rack 4 and asks HEART for robot.lift")
            st, _, out = self.h.invoke(RUNNER, "robot.lift", {"arguments": {"heightM": 1.2}},
                                       valid_until=time.time() + MAX_VALID_SEC)
            log(f"robot: the order runner's robot.lift -> {st} {out[0]}: a hazardous command is never automatic. "
                "It calls a person")
            return True

        def lead_fires_early():
            st, _, out = self.h.execute(LEAD, self.jobs.get("lift"), {"presence": {"method": "webauthn"}})
            log(f"shift lead: POST /heart/v1/actions/{self.jobs.get('lift')}/execute -> {st} {out[0]}: only the second approver "
                "fires it")
            return True

        def ready():
            r = self.r
            return not r.estop and r.halt is None and self.h.read("people_in_zone") == 0 and r.speed == 0
        return [
            (0, runner_asks),
            (2, lambda: self.crew_take("A forklift-qualified operator will do the lift")),
            (2, lambda: self.press("operator", "the operator confirms with their passkey")),
            (0, self.crew_holds),
            (3, ready),
            (0, lambda: self.op_invoke("lift", "robot.lift", {"heightM": 1.2})),
            (4, lambda: self.presence("lead", "the shift lead approves the lift on their handheld", "lift")),
            (0, lambda: self.job_is("lift", lambda a: len(a.get("approvals", [])) == 1)),
            (4, lambda: self.presence("owner", "the warehouse manager approves it too: two people", "lift")),
            (0, lambda: self.job_is("lift", lambda a: a["status"] == "armed")),
            (4, lead_fires_early),
            (1, lambda: self.say("the warehouse manager is called away to the dock before firing the lift")),
            (0, lambda: self.job_is("lift", lambda a: a["status"] != "armed")),
            (2, lambda: self.presence("owner", "the warehouse manager comes back and fires the lift, too late", "lift")),
            (4, ready),
            (0, lambda: self.op_invoke("lift", "robot.lift", {"heightM": 1.2}, f" (asked again, valid for {MAX_VALID_SEC + ARM_WINDOW} s: "
                                       f"{MAX_VALID_SEC} s and the {ARM_WINDOW} s arm window)")),
            (3, lambda: self.presence("lead", "the shift lead approves the new request", "lift")),
            (0, lambda: self.job_is("lift", lambda a: len(a.get("approvals", [])) == 1)),
            (3, lambda: self.presence("owner", "the warehouse manager approves it, and stays this time", "lift")),
            (0, lambda: self.job_is("lift", lambda a: a["status"] == "armed")),
            (2, lambda: self.presence("owner", "the warehouse manager fires the lift", "lift")),
            (0, lambda: self.job_is("lift", lambda a: a["status"] not in ("armed", "running"))),
            (10, self.crew_give_back),
            (2, lambda: self.press("rule", "the shift lead lets the order runner take control again")),
        ]

    # ---- missions (mission, missionbranch, missionpause): pallet orders the order runner runs as missions

    def mission_now(self):
        """The newest mission, or None."""
        return next(reversed(self.h.missions.values()), None) if self.h.missions else None

    def mission_is(self, *statuses):
        m = self.mission_now()
        return bool(m) and m["status"] in statuses and m["id"] == self.jobs.get("mission")

    def step_waits(self, sid, job):
        """True once a mission step waits for people; its Action becomes the job."""
        with self.h.lock:
            m = self.mission_now()
            s = m and self.h.mission_step_of(m, sid)
            if not (s and s["status"] == "awaiting-approval" and m["id"] == self.jobs.get("mission")):
                return False
            self.jobs[job] = s["actionId"]
        return True

    def runner_free(self):
        """Nothing else is going on: no mission in hand, and the order runner holds control or asks for it."""
        h = self.h
        return (RUNNER_REF is None or RUNNER_REF.mjob is None) and not any(
            m["status"] in ("running", "paused", "approved") for m in h.missions.values()) and not h.stopped_at

    def pallet(self, aisle, height, on_failure, what, resume_within=RESUME_WITHIN):
        if not self.runner_free():
            return False
        o = self.h.world.pallet_order(aisle, height, on_failure, resume_within)
        log(f"world: (staged) {what}: pallet order {o['id']}, aisle {aisle}, rack height {height} m")
        return True

    def plan_waits(self):
        """The order runner uploaded its plan, and the upload waits for a person."""
        with self.h.lock:
            a = next((x for x in reversed(self.h.actions) if x.get("operation") == "POST /heart/v1/missions"
                      and x["status"] == "awaiting-approval"), None)
        return bool(a)

    def got_mission(self):
        m = self.mission_now()
        if not m or m["status"] != "running" or m["id"] == self.jobs.get("done"):
            return False
        self.jobs["mission"] = m["id"]
        return True

    def ended(self):
        m = self.mission_now()
        if not m or m["status"] not in ("completed", "aborted", "failed"):
            return False
        self.jobs["done"] = m["id"]
        return True

    def control(self, who, what, control):
        st, _, out = self.h.mission_control(who, self.jobs.get("mission"), control, {"reason": what})
        log(f"{'shift lead' if who is LEAD else who.principal}: POST /heart/v1/missions/{{id}}/{control} -> {st} "
            + (out["status"] if st == 200 else out["status"] if st == 202 else out[0]))
        return True

    def lift_people(self, job):
        """The lift step: two people with the forklift qualification approve; the second one fires it."""
        return [
            (3, lambda: self.presence("lead", "the shift lead approves the mission's lift step on their handheld", job)),
            (0, lambda: self.job_is(job, lambda a: len(a.get("approvals", [])) >= 1 or a["status"] != "awaiting-approval")),
            (3, lambda: self.presence("owner", "the warehouse manager approves it too", job)),
        ]

    def mission_steps(self):
        """A pallet order as a mission: one approval for the plan, the twin first, the lift armed and fired."""
        return [
            (0, lambda: self.pallet(3, 1.6, "abort", "a pallet must go from rack level 3 in aisle 3 to the dock")),
            (0, self.plan_waits),
            (3, lambda: self.press("mission", "the shift lead reads the plan and approves it once")),
            (0, self.got_mission),
            (0, lambda: self.step_waits("lift", "mlift")),
        ] + self.lift_people("mlift") + [
            (0, lambda: self.job_is("mlift", lambda a: a["status"] == "armed")),
            (2, lambda: self.presence("owner", "the warehouse manager fires the lift", "mlift")),
            (0, self.ended),
            (2, lambda: self.press("rule", "the shift lead lets the order runner take control again")),
        ]

    def branch_steps(self):
        """A picker walks in at the lift: its precondition fails, and the mission branches back to the dock."""
        return [
            (0, lambda: self.pallet(2, 0.8, "branch:dock", "another pallet, from aisle 2: if the lift fails, go back to "
                                                           "the dock")),
            (0, self.plan_waits),
            (3, lambda: self.press("mission", "the shift lead approves the plan once")),
            (0, self.got_mission),
            (0, lambda: self.step_waits("lift", "blift")),
            (0, lambda: self.person_at(2.0, "a picker steps into aisle 2 beside the robot to fetch a carton, 2 m away")),
        ] + self.lift_people("blift") + [
            (0, lambda: self.job_is("blift", lambda a: a["status"] != "awaiting-approval")),
            (3, lambda: self.person_at(None, "the picker walks on")),
            (0, self.ended),
            (2, lambda: self.press("rule", "the shift lead lets the order runner take control again")),
        ]

    def pause_steps(self):
        """Stop and a reclaim at the robot pause a mission; a quick resume is a write, a late one needs approval; the
        lift's precondition fails and the mission holds; the shift lead aborts it: system.mission-failed."""
        def stop():
            self.h.stop(LEAD, "The shift lead pressed Stop")
            return True

        def long_pause():
            m = self.mission_now()
            return bool(m) and m["status"] == "paused" and time.time() - m.get("_paused", time.time()) >                 m["resumeWithinSec"] + 0.5
        return [
            (0, lambda: self.pallet(6, 0.4, "hold", "a pallet from aisle 6: if the lift fails, hold for a person",
                                    resume_within=10)),
            (0, self.plan_waits),
            (3, lambda: self.press("mission", "the shift lead approves the plan once")),
            (0, self.got_mission),
            (4, lambda: self.say("the shift lead sees a spill near aisle 6 and presses Stop")),
            (0, stop),
            (0, lambda: self.mission_is("paused")),
            (3, self.start_again),
            (2, lambda: self.press("PUT", "the shift lead confirms starting again")),
            (0, lambda: not self.h.stopped_at),
            (1, lambda: self.control(LEAD, "The spill is cleaned up", "resume")),
            (0, lambda: self.mission_is("running")),
            (4, lambda: self.pendant("", "a technician at the robot turns the key on its pendant: reclaim")),
            (0, lambda: self.mission_is("paused")),
            (2, lambda: self.pendant("release", "the technician checks a wheel and releases the robot")),
            (0, long_pause),
            (0, lambda: self.control(LEAD, "Go on with the pallet", "resume")),
            (2, lambda: self.press("resume", "the paused mission waited longer than 10 s: the shift lead approves "
                                             "resuming it")),
            (0, lambda: self.mission_is("running")),
            (0, lambda: self.step_waits("lift", "plift")),
            (0, lambda: self.person_at(1.8, "a picker walks into aisle 6, 1.8 m from the robot")),
        ] + self.lift_people("plift") + [
            (0, lambda: self.mission_is("paused")),
            (3, lambda: self.person_at(None, "the picker walks on")),
            (2, lambda: self.control(LEAD, "Plan it again later", "abort")),
            (0, self.ended),
            (2, lambda: self.press("rule", "the shift lead lets the order runner take control again")),
        ]

    # ---- machine modules (coldstore, busyaisle, lockout): API Standard 13.2 rule 27

    def coldstore_steps(self):
        """The cold store: the battery heater takes the robot over its power budget; eco mode brings it back."""
        def cold(on, what):
            self.h.world.cold = on
            return self.say(what)

        def mode(m, why):
            st, _, out = self.h.power_mode(LEAD, {"mode": m, "reason": why})
            log(f"shift lead: PUT /heart/v1/power/mode {m} -> {st} "
                + (f"{out['status']}, risk {out['risk']}" if st == 202 else out[0] if st >= 300 else "done"))
            return True
        return [
            (0, lambda: cold(True, "the next orders are in the cold store, at -22 C: the robot drives in. Below 5 C "
                                   "its battery heater switches on")),
            (0, lambda: self.h.open_alert("power.budget-exceeded") is not None),
            (3, lambda: mode("eco", "The battery heater takes too much in the cold store")),
            (2, lambda: self.press("power", "the shift lead confirms eco mode")),
            (0, lambda: self.h.open_alert("power.budget-exceeded") is None),
            (15, lambda: cold(False, "the cold-store orders are done: the robot comes back out to the warm floor")),
            (20, lambda: mode("balanced", "Back on the warm floor")),
            (2, lambda: self.press("power", "the shift lead confirms balanced mode")),
        ]

    def busyaisle_steps(self):
        """A speed zone added at once (a write); raising it waits for a person (destructive), and is denied; removing
        it (destructive) is approved. A near miss: the shift lead freezes the black box, with no approval."""
        shape = box(18.0, 1.5, 22.0, 31.0)

        def zone(who, name, speed):
            st, _, out = self.h.zone_put(who, "aisle-5-busy", {"kind": "speed", "maxSpeed": speed, "shape": shape})
            if st == 202:
                self.jobs["zone"] = out["id"]
            log(f"{name}: PUT /heart/v1/zones/aisle-5-busy (speed zone, {speed:g} m/s) -> {st} "
                + (f"{out['status']}, risk {out['risk']}" if st == 202 else out[0] if st >= 300 else "done at once"))
            return True

        def freeze():
            st, _, _ = self.h.recorder_freeze(LEAD, {"reason": "A picker reports a near miss with the robot in aisle 5"})
            log(f"shift lead: POST /heart/v1/recorder/freeze -> {st}, no approval")
            return True

        def deny():
            st, _, out = self.h.decide(LEAD, self.jobs.get("zone"), {"decision": "deny"})
            log(f"shift lead: POST /heart/v1/actions/{{id}}/decision deny -> {st} "
                + (out["status"] if st == 200 else out[0]) + ": the pickers are still in aisle 5")
            return True

        def remove():
            st, _, out = self.h.zone_delete(LEAD, "aisle-5-busy")
            log(f"shift lead: DELETE /heart/v1/zones/aisle-5-busy -> {st} "
                + (f"{out['status']}, risk {out['risk']}" if st == 202 else out[0]))
            return True
        return [
            (0, lambda: self.say("a rush of pickers in aisle 5: the shift lead adds a speed zone there, 0.5 m/s")),
            (0, lambda: zone(LEAD, "shift lead", 0.5)),
            (5, freeze),
            (8, lambda: zone(OPERATOR, "operator (remote)", 1.2)),
            (6, deny),
            (15, lambda: self.say("the rush in aisle 5 is over: the shift lead removes the speed zone")),
            (0, remove),
            (3, lambda: self.press("zone", "the warehouse manager approves removing the speed zone")),
        ]

    def lockout_steps(self):
        """A wheel change under lockout: every physical request is refused, hold still passes, only the technician
        removes it (arm, then fire). The key switch on the robot is a lock HEART can never remove. Pushed by hand, the
        robot loses its localisation, and stands in the fire-exit lane, a no-go zone."""
        h = self.h

        def ready():
            return (self.runner_free() and h.auth.is_holder(RUNNER) and not h.world.cold
                    and self.r.power_mode == "balanced"
                    and not any(a["status"] == "awaiting-approval" and a.get("operation") == "PUT /heart/v1/power/mode"
                                for a in h.actions))

        def hold(who, name):
            st, _, _ = h.motion_hold(who, {"reason": "Wheel change"})
            log(f"{name}: POST /heart/v1/motion/hold -> {st}, no approval, no control"
                + (", during the lockout" if h.locked_out() else ""))
            return True

        def lock():
            st, _, out = h.permit_post(TECH, {"id": "loto-wheel", "kind": "lockout",
                                              "reason": "Changing the left drive wheel"})
            log(f"technician: POST /heart/v1/permits loto-wheel -> {st}, lockedOut "
                + str(out["data"]["lockedOut"] if st == 200 else out[0]).lower())
            return True

        def sign(op):
            st, _, _ = h.operator_sign(PENDANT, op, {"id": "badge-0412", "qualifications": ["drive-maintenance"]}
                                       if op == "sign-in" else {})
            log(f"technician: POST /heart/v1/operator/{op} at the pendant -> {st}")
            return True

        def key(on, what):
            if on:
                open(KEYSWITCH, "w").close()
            elif os.path.exists(KEYSWITCH):
                os.unlink(KEYSWITCH)
            return self.say(what)

        def lead_home():
            st, _, out = h.motion_move(LEAD, "home", {}, valid_until=time.time() + MAX_VALID_SEC)
            log(f"shift lead: POST /heart/v1/motion/home -> {st} {out[0] if st >= 300 else out.get('status')}: "
                "they did not see the lockout tag")
            return True

        def lead_delete(pid):
            st, _, out = h.permit_delete(LEAD, pid, {})
            log(f"shift lead: DELETE /heart/v1/permits/{pid} -> {st} {out[0] if st >= 300 else out.get('status')}")
            return True

        def push(x, y, lose, what):
            self.r.push_to(x, y)
            self.r.loc_lost = lose
            return self.say(what)

        def tech_delete():
            st, _, out = h.permit_delete(TECH, "loto-wheel", {"reason": "The new wheel is on"})
            if st == 202:
                self.jobs["loto"] = out["id"]
            log(f"technician: DELETE /heart/v1/permits/loto-wheel -> {st} "
                + (f"{out['status']}, risk {out['risk']}" if st == 202 else out[0]))
            return True
        return [
            (0, ready),
            (0, lambda: self.say("the left drive wheel's tread is worn through: a technician comes to change it")),
            (0, lambda: hold(TECH, "technician")),
            (0, lock),
            (2, lambda: sign("sign-in")),
            (2, lambda: key(True, "the technician also turns the key switch on the robot to LOCKED: touch "
                                  "keyswitch.lock")),
            (3, lead_home),
            (2, lambda: lead_delete("loto-wheel")),
            (1, lambda: lead_delete("key-switch")),
            (2, lambda: push(36.0, 8.0, True, "the technician releases the brakes and pushes the robot by hand into "
                                              "the fire-exit lane, the only clear floor, to reach the wheel")),
            (10, lambda: hold(LEAD, "shift lead")),
            (25, lambda: push(33.0, 0.0, False, "the new wheel is on: the technician pushes the robot slowly back to "
                                                "the corridor, and the scan match follows")),
            (3, lambda: key(False, "the technician turns the key switch back to RUN: rm keyswitch.lock")),
            (1, lambda: sign("sign-out")),
            (1, tech_delete),
            (2, lambda: self.presence("technician", "the technician approves the removal with their passkey", "loto")),
            (0, lambda: self.job_is("loto", lambda a: a["status"] == "armed")),
            (2, lambda: self.presence("technician", "the technician fires it", "loto")),
            (0, lambda: self.job_is("loto", lambda a: a["status"] not in ("armed", "running"))),
        ]

    def estop_steps(self):
        """The robot's own emergency stop: HEART reads it and can never release it."""
        def touch(name, what):
            log(f"world: (staged) {what}: touch {name}")
            open(name, "w").close()
            return True

        def lead_asks():
            st, _, out = self.h.safety_release(LEAD, {"reason": "Get the robot going again"})
            log(f"shift lead: POST /heart/v1/safety/release -> {st} {out[0] if st >= 300 else out['status']}")
            return True
        return [
            (0, lambda: touch("estop.press", "a picker hits the red emergency stop on the robot")),
            (6, lead_asks),
            (24, lambda: touch("estop.release", "a technician checks the robot and resets the emergency stop with its "
                                                "key, at the robot")),
        ]

    def press(self, which, what):
        """A person's press of the button, for the newest Action of one kind that waits (its id in button.press)."""
        if os.path.exists("button.press"):
            return False                          # the last one is not read yet
        with self.h.lock:
            waiting = [a for a in self.h.actions if a["status"] == "awaiting-approval" and a["risk"] != "hazardous" and (
                (which == "rule" and a.get("operation") == "POST /heart/v1/authority/claim"
                 and a["initiator"]["kind"] == "rule")
                or (which == "operator" and a["initiator"]["id"] == "operator" and a.get("capability") is None)
                or (which == "drive" and a.get("capability") == "robot.drive")
                or (which == "PUT" and a.get("operation") == "PUT /heart/v1/tending/autonomy")
                or (which == "mission" and a.get("operation") == "POST /heart/v1/missions")
                or (which == "resume" and (a.get("operation") or "").endswith("/resume"))
                or (which == "zone" and (a.get("operation") or "").split(" /heart/v1/")[-1].startswith("zones/"))
                or (which == "power" and a.get("operation") == "PUT /heart/v1/power/mode"))]
        if not waiting:
            return False                          # not yet: try again at the next step
        a = waiting[-1]
        if a["initiator"]["kind"] != "human":     # not a person's own request: the HEART app, over its digest
            if os.path.exists("app.approve"):
                return False
            log(f"world: (staged) {what}, in the HEART app: echo {a['digest']} > app.approve")
            with open("app.approve", "w") as f:
                f.write(a["digest"])
            return True
        log(f"world: (staged) {what}: touch button.press")
        with open("button.press", "w") as f:
            f.write(a["id"])
        return True

    def pendant(self, content, what):
        log(f"world: (staged) {what}: echo '{content}' > pendant.press")
        with open("pendant.press", "w") as f:
            f.write(content)
        return True

    def teleop(self):
        with self.h.lock:
            a = self.h.auth
            if a.is_holder(RUNNER):
                log("world: (staged) a tote fell in the aisle. The order runner hands control over to the remote "
                    "operator (POST /heart/v1/authority/handover)")
                a.handover({"lease": a.holder["lease"], "to": {"kind": "remote", "principal": "operator"},
                            "withinSec": 120}, RUNNER)
            else:
                log("world: (staged) a tote fell in the aisle. A remote operator will drive the robot clear")
        return self.op.begin()

    def teleop_end(self):
        log("world: (staged) the aisle is clear: the operator stops driving and releases control")
        self.op.finish.set()
        return True

    def start_again(self):
        log("world: (staged) the shift lead starts automatic action again (PUT /heart/v1/tending/autonomy max 1)")
        self.h.put_autonomy(OWNER, {"max": PROMISED_LEVEL})
        return True


# ------------------------------------------------------------------------------------------------ HEART Hub

def identity(path, url, new=False):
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
  HEART Hub: register this simulated warehouse robot
    1. Sign in at {url}/login with your email (a 6-digit code is sent to you).
    2. Open {url}/register?id={ident['id']}
    3. Enter the claim code  {code}
    4. Watch it at {url}/device/{ident['id']}  (private to you until you share it)
""", file=sys.stderr, flush=True)


def post(url, path, body, key=None):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "heart-warehouse-robot-simulator/1.0",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def monitor(heart, robot, url, path, stop):
    """Outbound only. Reports at most every 10 seconds, at once when something changes, and never while the robot's
    Wi-Fi is down: then the site shows a Flatline after three missed intervals. Only the public Pulse and public
    alerts are sent: never who holds control, a position, an order or a reading."""
    host = url.split("://", 1)[-1].split("/")[0].split(":")[0]
    if not url.startswith("https://") and host not in ("127.0.0.1", "localhost"):
        log("HEART Hub: refusing a site without https")
        return
    ident, phase, next_at, last, sent, backoff, claimed = identity(path, url), "hello", 0.0, 0.0, None, 0, None
    show_claim(ident, url)
    while not stop.is_set():
        with heart.lock:
            seen = (heart.status, tuple((a["code"], a["status"]) for a in heart.alerts[-16:]))
        due = time.time() >= next_at or (phase == "report" and seen != sent and time.time() - last >= 10)
        if not due or robot.wifi_down:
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
                    ident = identity(path, url, new=True)
                    show_claim(ident, url)
                else:
                    log(f"HEART Hub: hello answered {status}; trying again in 10 minutes")
                    next_at = time.time() + 600
                continue
            last, sent = time.time(), seen
            status, reply = post(url, f"/v1/devices/{ident['id']}/report",
                                 {"pulse": heart.pulse(), "alerts": heart.public_alerts()}, ident["key"])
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

def handler(heart, port, local=False):
    """The HEART API. local=True: the pendant's local interface (heart.sock): a person at the robot."""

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
            """Heart-Valid-Until and Heart-Not-Before (Part 4, Section 4.3): (until, not_before, None) or a refusal."""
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
                return PENDANT
            auth = self.headers.get("Authorization", "")
            for key, who in ((heart.owner_key, OWNER), (heart.operator_key, OPERATOR), (heart.lead_key, LEAD),
                             (heart.temp_key, TEMP), (heart.tech_key, TECH)):
                if secrets.compare_digest(auth, f"Bearer {key}"):
                    return who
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
                        return self.send(200, {"items": [heart.envelope("heart.arrhythmia", dict(a), "internal")
                                                         for a in reversed(heart.alerts)]}, "application/json")
                return self.send(200, {"items": heart.public_alerts(100)}, "application/json")
            if path == "/heart/v1/properties":
                return self.send(200, {"items": heart.properties(c.clearance)}, "application/json")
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
                    return self.problem(403, "insufficient-clearance", "Events are internal or private: send a key")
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
            if path.startswith("/heart/v1/") and path.split("/")[3] in MACHINE_MODULES and len(path.split("/")) == 4:
                return self.send(200, heart.module_msg(path.split("/")[3], c.clearance))
            if path == "/heart/v1/recorder/export":
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                return self.answer(*heart.recorder_export(c, (q.get("id") or [""])[0]), c)
            if path == "/heart/v1/custom":
                return self.send(200, {"items": heart.custom_defs(c.clearance)}, "application/json")
            if path.startswith("/heart/v1/custom/") and len(path.split("/")) == 5:
                if path.split("/")[4] != CAMERA_DEF["name"]:
                    return self.problem(404, "not-found", "No such definition")
                if c.clearance != "private":
                    return self.problem(403, "insufficient-clearance", "This definition is private: it is a stream that "
                                                                       "may show people")
                return self.send(200, heart.custom_defs("private")[0])
            return self.problem(404, "not-found", "Try /heart/v1/authority, /safety, /missions, /pulse, /arrhythmias, "
                                                  "/properties, /rhythm, /actions, /tending/autonomy, /custom or a "
                                                  "machine module: /" + ", /".join(MACHINE_MODULES))

        def do_POST(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            parts = path.split("/")
            if c.kind is None:
                return self.problem(401, "unauthenticated", "Send the owner key or the operator key")
            body = self.body()
            if body is None:
                return self.problem(400, "invalid-request", "The body must be a JSON object")
            until, not_before, bad = self.times()
            bad = bad or heart.request_times(until, not_before)   # a changing request may expire (6.3 rule 7)
            if bad:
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
                st, _, msg = heart.stop(c, body.get("reason") or f"Stop pressed by {c.principal or 'the pendant'}")
                return self.send(st, msg)
            if path.startswith("/heart/v1/actions/") and path.endswith("/decision") and len(parts) == 6:
                return self.answer(*heart.decide(c, parts[4], body), c)
            if path.startswith("/heart/v1/actions/") and path.endswith("/execute") and len(parts) == 6:
                return self.answer(*heart.execute(c, parts[4], body), c)
            if path == "/heart/v1/safety/stop":
                st, kind, out = heart.safety_stop(c, body)
                return self.send(st, out) if kind == "heart.safety" else self.problem(st, *out)
            if path == "/heart/v1/safety/release":
                return self.answer(*heart.safety_release(c, body), c)
            if path in ("/heart/v1/motion/goal", "/heart/v1/motion/home", "/heart/v1/power/dock"):
                return self.answer(*heart.motion_move(c, parts[4] if parts[3] == "motion" else "dock", body, until,
                                                      not_before), c)
            if path == "/heart/v1/motion/hold":
                return self.answer(*heart.motion_hold(c, body), c)
            if path == "/heart/v1/motion/jog":
                return self.problem(403, "capability-not-allowed", "This robot has no teach mode: it takes goals, not jogs")
            if path == "/heart/v1/localization/reset":
                return self.answer(*heart.localization_reset(c, body), c)
            if path == "/heart/v1/recorder/freeze":
                return self.answer(*heart.recorder_freeze(c, body), c)
            if path in ("/heart/v1/operator/sign-in", "/heart/v1/operator/sign-out"):
                return self.answer(*heart.operator_sign(c, parts[4], body), c)
            if path == "/heart/v1/permits":
                return self.answer(*heart.permit_post(c, body), c)
            self.refuse()

        def do_PUT(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            until, not_before, bad = self.times()
            bad = bad or heart.request_times(until, not_before)
            if bad and c.kind is not None:
                return self.problem(*bad)
            if path.startswith("/heart/v1/tending/allowlist/") and len(path.split("/")) == 6:
                if c.kind is None:
                    return self.problem(401, "unauthenticated", "Send the owner key")
                if self.body() is None:
                    return self.problem(400, "invalid-request", "The body must be a JSON object")
                st, _, (code, detail) = heart.allowlist_put(urllib.parse.unquote(path.split("/")[5]))
                return self.problem(st, code, detail)
            if path == "/heart/v1/tending/autonomy":
                if c.kind is None:
                    return self.problem(401, "unauthenticated", "Send the owner key")
                body = self.body()
                if body is None:
                    return self.problem(400, "invalid-request", "The body must be a JSON object")
                st, kind, out = heart.put_autonomy(c, body)
                return self.send(st, out) if kind == "heart.control" else self.answer(st, kind, out, c)
            parts = path.split("/")
            machine = (path in ("/heart/v1/motion/limits", "/heart/v1/power/mode")
                       or (len(parts) == 5 and parts[1:4] == ["heart", "v1", "zones"]))
            if not machine:
                return self.refuse()
            if c.kind is None:
                return self.problem(401, "unauthenticated", "Send a key")
            body = self.body()
            if body is None:
                return self.problem(400, "invalid-request", "The body must be a JSON object")
            if path == "/heart/v1/motion/limits":
                return self.answer(*heart.motion_limits(c, body), c)
            if path == "/heart/v1/power/mode":
                return self.answer(*heart.power_mode(c, body), c)
            return self.answer(*heart.zone_put(c, urllib.parse.unquote(parts[4]), body), c)

        def refuse(self):
            self.problem(403, "capability-not-allowed",
                         "This robot takes control requests (POST /heart/v1/authority/{claim, renew, handover, release, "
                         "reclaim}), robot.drive, robot.goto and robot.lift from the control holder, missions "
                         "(/heart/v1/missions), Stop, stop requests and their release (POST /heart/v1/safety/{stop, "
                         "release}), approvals and firing, and the machine modules: motion (goal, home, hold, limits), "
                         "zones, power (mode, dock), localization reset, recorder freeze, operator sign-in at the "
                         "pendant, and permits. Its safety scanner, emergency stop, maps, forks and loads are set in the "
                         "robot, not through HEART.")

        def do_DELETE(self):
            path, c = self.path.split("?")[0].rstrip("/"), self.caller()
            parts = path.split("/")
            if len(parts) == 5 and parts[1:4] in (["heart", "v1", "zones"], ["heart", "v1", "permits"]):
                if c.kind is None:
                    return self.problem(401, "unauthenticated", "Send a key")
                body = self.body()
                if body is None:
                    return self.problem(400, "invalid-request", "The body must be a JSON object")
                name = urllib.parse.unquote(parts[4])
                if parts[3] == "zones":
                    return self.answer(*heart.zone_delete(c, name), c)
                return self.answer(*heart.permit_delete(c, name, body), c)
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

        do_PATCH = lambda self: self.refuse()

        def log_message(self, *a):
            pass
    return H


class UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


# ------------------------------------------------------------------------------------------------ main

INSTANCE = "sim"


def profile_problems():
    """What breaks the mobile-robot profile the Card claims (Part 8, Section 3 rule 2): [(requirement, value)].
    Nothing is clamped to fit: a setting that breaks it stops the simulator at start (rule 3)."""
    out = [(f"requiredModules: card.modules lists {m}", "missing") for m in MOBILE_ROBOT["requiredModules"]
           if m not in CARD_MODULES]
    for k, v in (("maxLeaseSec", MAX_LEASE), ("maxValidSec", MAX_VALID_SEC), ("armWindowSec", ARM_WINDOW)):
        if v > MOBILE_ROBOT["limits"][k]:
            out.append((f"limits.{k} at most {MOBILE_ROBOT['limits'][k]}", f"{v:g}"))
    for who, lease, renew in (("the order runner", RUNNER_LEASE, RUNNER_RENEW), ("the remote operator", TELEOP_LEASE,
                                                                                TELEOP_RENEW),
                              ("the staged operator", CREW_LEASE, CREW_RENEW)):
        if not (MIN_LEASE <= lease <= MAX_LEASE and renew < lease / 2):
            out.append((f"{who}'s lease within limits.maxLeaseSec, renewed well inside it", f"{lease:g} s / {renew:g} s"))
    if STOP_CATEGORY != MOBILE_ROBOT["stopCategory"]:
        out.append(("stopCategory: a stop request with no category asks for 1", str(STOP_CATEGORY)))
    if "brain" in CARD_MODULES:
        out.append(("brain: this simulator has no brain, so it checks no brain limits", "brain listed"))
    return out


def main():
    global INSTANCE, RUNNER_REF, ARM_WINDOW, SPEED
    ap = argparse.ArgumentParser(description="A simulated warehouse robot with a HEART, reporting to HEART Hub. Demo only.")
    ap.add_argument("--monitor-url", default=os.environ.get("HEART_MONITOR_URL", "https://heartcortex.ai"))
    ap.add_argument("--no-monitor", action="store_true", help="do not report to a monitor site")
    ap.add_argument("--state-file", default="warehouse-robot-monitor.json", help="the device ID, claim code and key")
    ap.add_argument("--missions-file", default=MISSIONS_FILE, help="where missions are saved, to go on after a restart")
    ap.add_argument("--port", type=int, default=43282, help="local HEART API port (0: none, and no pendant socket)")
    ap.add_argument("--scenario", default="", help=",".join(SCENARIOS) + " or all")
    ap.add_argument("--speed", type=float, default=1.0, help="simulated seconds per real second (default 1)")
    ap.add_argument("--seed", type=int, default=None, help="random seed, to repeat a run")
    ap.add_argument("--duration", type=float, default=0, help="stop after this many real seconds (0: run until Ctrl-C)")
    ap.add_argument("--arm-window", type=int, default=ARM_WINDOW,
                    help="real seconds an approved hazardous Action stays armed, 5 to 30 (default 30; the "
                         "mobile-robot profile allows at most 30)")
    args = ap.parse_args()
    scenarios = set(SCENARIOS) if args.scenario == "all" else {s for s in args.scenario.split(",") if s}
    unknown = scenarios - set(SCENARIOS)
    if unknown:
        ap.error(f"unknown scenario: {', '.join(sorted(unknown))}")
    if args.speed <= 0:
        ap.error("--speed must be above 0")
    if not 5 <= args.arm_window <= 300:
        ap.error("--arm-window must be 5 to 300 seconds (at most 30 under the mobile-robot profile)")
    ARM_WINDOW, SPEED = args.arm_window, args.speed
    bad = profile_problems()
    if bad:                                  # it fails closed: never started with a profile it breaks
        sys.exit("The Card claims the profile mobile-robot, and this setting breaks it (Part 8, Section 3):\n"
                 + "\n".join(f"  {req}: {val}" for req, val in bad))

    rng = random.Random(args.seed)
    world = Warehouse(rng, scenarios)
    robot = Robot(rng, scenarios, world)
    heart = Heart(robot, world)
    heart.mission_load(args.missions_file)
    runner = OrderRunner(heart, robot, world)
    RUNNER_REF = runner
    operator = Operator(heart, robot)
    stage = Stage(heart, robot, operator, scenarios)
    if not args.no_monitor and os.path.exists(args.state_file):
        with open(args.state_file) as f:
            INSTANCE = json.load(f).get("id", INSTANCE)
    elif not args.no_monitor:
        INSTANCE = identity(args.state_file, args.monitor_url)["id"]

    print(f"""
  {NAME}
  DEMONSTRATION ONLY. Simulated warehouse, robot and people. Not safety equipment; never connect it to a real machine.
  HEART watches the robot's health and says who is in control. Its own safety scanner stays outside HEART.
  Only the control holder may move it; claiming remote or autonomy control needs a person (touch button.press for
  a person's own claim; the order runner's claim and plans in the HEART app: echo <digest> > app.approve);
  a person at the robot takes control at once (echo > pendant.press, or the local interface heart.sock).
  Hazardous commands (robot.lift, or a drive with a person within 3 m) are armed by a named person's proof of
  presence and then fired (echo owner > presence.press). The robot's e-stop: touch estop.press, estop.release.
  Every command that needs control carries Heart-Valid-Until (at most 2 s ahead). A pallet order is a mission:
  one approval for the plan (POST /heart/v1/missions), simulated on the twin, the lift still armed and fired.
  Machine modules: /heart/v1/motion, zones, maps, tools, power, recorder, operator, permits, environment. A lockout
  (POST /heart/v1/permits) refuses everything physical; the key switch on the robot: touch keyswitch.lock.
  Profile mobile-robot: leases at most 1 s, Heart-Valid-Until at most 2 s, a localisation reset armed and fired.
  Scenarios: {', '.join(sorted(scenarios)) or 'none (random life only)'} · speed {args.speed}x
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
        log(f"HEART API on http://127.0.0.1:{port}/heart/v1/authority  (owner key for private views: {heart.owner_key})")
        log(f"Remote operator key (internal views; may claim remote control): {heart.operator_key}")
        log(f"Shift lead key (internal views; forklift qualification): {heart.lead_key}")
        log(f"Temporary picker key (internal views; no forklift qualification): {heart.temp_key}")
        log(f"Technician key (internal views; places and removes their own lockouts): {heart.tech_key}")
        if hasattr(socket, "AF_UNIX"):
            if os.path.exists(SOCKET_NAME):
                os.unlink(SOCKET_NAME)
            old = os.umask(0o177)                  # the pendant's socket: only this user may connect (mode 600)
            try:
                usrv = UnixHTTPServer(SOCKET_NAME, handler(heart, port, local=True))
            finally:
                os.umask(old)
            servers.append(usrv)
            log(f"Pendant (the local interface, a person at the robot): curl --unix-socket {SOCKET_NAME} "
                "http://localhost/heart/v1/authority")
        for s in servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()
    if not args.no_monitor:
        threading.Thread(target=monitor, args=(heart, robot, args.monitor_url, args.state_file, stop), daemon=True).start()
    threading.Thread(target=operator.run, args=(stop,), daemon=True).start()

    def watch_leases():
        """Leases are counted on the monotonic clock, so a lost one is noticed within 10 ms."""
        while not stop.wait(0.01):
            with heart.lock:
                runner.keep_alive()                  # the order runner's and the operator's short leases
                stage.keep_alive()
                heart.auth.tick()
                heart.hazard_tick()
    threading.Thread(target=watch_leases, daemon=True).start()

    t, wall0, last_print, tick = 0.0, time.time(), 0.0, 0.2
    try:
        while not stop.is_set():
            left = args.speed * tick
            while left > 1e-9:
                dt = min(1.0, left)
                left -= dt
                t += dt
                with heart.lock:
                    world.step(t, dt)
                    robot.step(t, dt)
                    stage.step(t)
                    runner.step(t)
                heart.tend(t)
            if os.path.exists("button.press"):               # a person's press; or an Action's id in it
                with open("button.press") as f:
                    which = f.read().strip()
                os.unlink("button.press")
                heart.button_press(which)
            if os.path.exists("app.approve"):             # the HEART app: a passkey over a waiting Action's digest
                with open("app.approve") as f:
                    said = f.read().strip()
                os.unlink("app.approve")
                heart.app_approve(said)
            if os.path.exists("pendant.press"):
                with open("pendant.press") as f:
                    what = f.read().strip()
                os.unlink("pendant.press")
                heart.pendant_press(what)
            if os.path.exists("presence.press"):        # a named person's proof of presence (a passkey tap)
                with open("presence.press") as f:
                    who = f.read().strip()
                # Empty: still being written (echo name > presence.press), so read it again next tick; an empty
                # file older than a second is a mistake, and is dropped with a word.
                if who or time.time() - os.path.getmtime("presence.press") > 1.0:
                    os.unlink("presence.press")
                    heart.presence_press(who)
            heart.set_keyswitch(os.path.exists(KEYSWITCH))   # the key switch on the robot: LOCKED while the file is there
            for name, pressed in (("estop.press", True), ("estop.release", False)):
                if os.path.exists(name):                 # the robot's own emergency stop, and its reset at the robot
                    os.unlink(name)
                    heart.set_estop(pressed)
            if os.path.exists("person.at"):              # put a simulated person near the robot: metres, unknown, none
                with open("person.at") as f:
                    at = f.read().strip().lower()
                os.unlink("person.at")
                try:
                    world.override = None if at in ("", "none") else "unknown" if at == "unknown" else max(0.0, float(at))
                    log(f"world: person.at: {'nobody placed by hand' if world.override is None else 'the scanner reading cannot be read' if at == 'unknown' else f'a person stands {world.override:g} m from the robot'}")
                except ValueError:
                    log("person.at: write a distance in metres, unknown, or none")
            if time.time() - last_print >= 15:
                last_print = time.time()
                with heart.lock:
                    v = heart.auth.view(True)
                    ctl = f"{v['holder']['kind']}" + (f" ({v['holder'].get('principal')})" if v["holder"].get("principal")
                                                      else "") if v["state"] == "held" else "nobody"
                    r = robot
                    log(f"T+{int(t) // 60:02d}:{int(t) % 60:02d} robot {r.mode} at {r.where()} {r.speed:.1f} m/s · "
                        f"control {ctl}{' · STOPPED' if heart.stopped_at else ''}"
                        + "".join(f" · mission {m['status']} at {m['current']}" for m in heart.missions.values()
                                  if m["status"] in ("running", "paused"))
                        + f" · orders waiting {len(world.orders)}, "
                        f"done {runner.done} · battery {r.battery:4.1f} % · scanner {r.field} · "
                        f"Wi-Fi {'down' if r.wifi_down else 'up'} · HEART {heart.status}"
                        f"{' · E-STOP' if r.estop else ''}{' · stop requested' if r.halt is not None else ''}"
                        f"{' · LOCKED OUT' if heart.locked_out() else ''}"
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
    log("stopped. Control is never saved: after a restart nobody holds it. The monitor site will show a Flatline if "
        "this robot stays silent for three Pulse intervals.")


if __name__ == "__main__":
    main()
