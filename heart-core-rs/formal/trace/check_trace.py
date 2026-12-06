#!/usr/bin/env python3
"""Check a JSON trace of kill switch events against the kill-switch rules.

The rules are the ones KillSwitch.tla, LiftThreshold.tla and DeviceCap.tla check (HEART API Standard 1.0,
Section 7.4 rules 3 and 8-15: the who-lifts table of rule 13 with its two parties and cooling-off (rule
13.1), the per-system cap on cuts from others (rule 11.1), one unlogged wide cut per system in 30 days
(rule 11), and the Command Center's one lapsing cut per 30 days (rule 10.5)).
A Rust or other test writes what the device did, event by event; this script replays the
same events through a small reference of the rules and reports every step where the device
did something the rules forbid. It uses only the Python standard library.

Usage:  python3 check_trace.py TRACE.json [--strict]
Exit code 0: the trace keeps every rule. 1: at least one violation. 2: the trace is malformed.
With --strict, a step the rules allow but the device refused (for example a rightful Lift
the device ignored) is also counted as a violation.

Trace format (see README.md):
{
  "device": {"rooted": true, "physical": false, "capMs": 300000,
             "pins": {"lease": [K], "cut": [K], "lift": [K], "owner": [K], "authority": [K], "root": [K]},
             "waitsMs": {"trip": 3600000, "ccwide": 86400000},
             "lapseMs": {"prov": 86400000, "drill": 60000}, "holdMs": 3600000,
             "deviceCap": {"day": 4, "month": 10, "year": 40}},
  "events": [ {"t": <monotonic ms since this boot>, "ev": "...", ...}, ... ]
}
pins: the keys the scenario pinned, per job (base64url public keys).
Events:
  nonce    {"nonce": N}                          the device asked for a renewal with nonce N
  lease    {"nonce": N, "epoch": E, "lenMs": L, "key": K, "accepted": bool}
  cut      {"id": C, "kind": K, "key": K, "accepted": bool, "scope": S}
                                                 kind: owner self rollback moving cc trip ccwide wide
                                                 prov drill (rollback: the system's own cut after a
                                                 rollback or with its memory full; moving: its own
                                                 offline-ended or moving cut); key: the signer, "" for
                                                 the system's own cuts; scope: optional, the cut's
                                                 scope (a wide device: or owner: cut may also be taken
                                                 back by its authority with the owner's part)
  hold     {"id": C, "key": K, "ownerKey": K, "restoreKey": K, "holders": n, "salt": bool}
           the device holds a complete Lift for its cooling-off (it answered 202 with coolingSec)
  lift     {"id": C, "key": K, "ownerKey": K, "restoreKey": K, "holders": n, "salt": bool, "accepted": bool}
           accepted: the cut left on this Lift (at once, or when its held Lift acted after the hour)
           key: the key whose signature on the Lift verified; ownerKey: the key whose ownerSignature
           verified; restoreKey: the key whose restore signature verified (the restore and its lift
           entry in the witnessed log); holders: the key holders the signed Lift names; salt: the
           Lift carries a drill salt that hashes to the cut's mark.
           The approvals are derived here from these keys and the pins; an "approvals" field is
           never read (a trace that carries one is malformed).
  lapse    {"id": C}                             a provisional wide cut, a Command Center cut (cc, trip,
                                                 drill), or without a root its wide cut (ccwide), ended
                                                 by itself
  restart  {}                                    the device and Warden restarted; its t is the uptime
                                                 when it went down (t starts again after it)
  brain    {"on": bool}                          the Core's brain state went on or off
                                                 (off within device.reactMs, default 300, of
                                                 the moment the rules say off)
  state    {"cuts": [...], "epoch": E}           optional: what the device reports it holds
"""
import json
import sys

KINDS = {"owner", "self", "rollback", "moving", "cc", "trip", "ccwide", "wide", "prov", "drill"}
# The Command Center's cuts lapse after a day, root or not, and without a root so does its wide cut;
# from one signer the system obeys one such cut in 30 days (rule 10.5). The owner's and the system's
# own stay until lifted.
LAPSING = {"cc", "trip", "drill"}
NOROOT_LAPSING = {"ccwide"}
# The system's own cuts and the owner's: outside the cap (rule 11.1).
OWN = {"owner", "self", "rollback", "moving"}
DAY_MS = 86400000
DAYS_30_MS = 30 * DAY_MS
WINDOWS = {"day": DAY_MS, "month": DAYS_30_MS, "year": 365 * DAY_MS}
CAP = {"day": 4, "month": 10, "year": 40}
HOLD_MS = 3600000


JOBS = ("lease", "cut", "lift", "owner", "authority", "root")


class Rules:
    def __init__(self, dev):
        pins = dev.get("pins")
        if not isinstance(pins, dict):
            raise ValueError("device.pins is missing: the keys the scenario pinned, per job")
        self.pins = {j: set(pins.get(j, [])) for j in JOBS}
        self.rooted = bool(dev.get("rooted", False))
        self.physical = bool(dev.get("physical", False))
        self.cap = int(dev.get("capMs", 300000))
        # how long the Warden may take to remove power (two missed heartbeats plus the gate)
        self.react = int(dev.get("reactMs", 300))
        self.waits = {"trip": 3600000, "ccwide": 86400000}
        self.waits.update(dev.get("waitsMs", {}))
        self.lapses = {"prov": 86400000, "drill": 60000}
        self.lapses.update(dev.get("lapseMs", {}))
        self.hold = int(dev.get("holdMs", HOLD_MS))
        self.capn = dict(CAP)
        for w, n in dev.get("deviceCap", {}).items():
            if w not in CAP or int(n) > CAP[w]:
                raise ValueError(f"device.deviceCap.{w}: a profile may only lower the cap ({CAP})")
            self.capn[w] = int(n)
        # Warden store: survives restarts
        self.cuts = {}        # id -> {"kind": k, "age": ms of uptime since recorded}
        self.limited = {}     # without a root: signer key -> ms since its last lapsing cut
        self.seen = set()     # (signer key, cut ID): IDs are per signer
        self.ring = []        # cuts from others: {"id", "key", "age"} (rule 11.1)
        self.unlogged = []    # ages of unlogged wide cuts obeyed (rule 11)
        self.refund = None    # ms since a drill was last taken off the counts, or None
        self.held = {}        # cut ID -> {"age": ms held, "appr": approvals}: held Lifts (rule 13.1)
        self.epoch = 0
        # RAM
        self.nonce = None
        self.lease_until = None   # monotonic ms
        self.lease_epoch = None
        self.brain = False
        self.off_since = None     # when the brain had to go off, while it is still reported on
        self.now = 0

    def paths(self, cut):
        """The ways a Lift of this cut is complete: (approvals needed, exempt from the cooling-off).
        Every path but the exceptions of rule 13.1.3 names two parties, or the root path."""
        kind = cut["kind"]
        both = [({"CC", "Owner"}, False)]
        if kind == "owner":
            return [({"Owner"}, True)]
        if kind in ("self", "rollback", "cc", "trip"):
            return both
        if kind == "moving":
            return [({"CC"}, True)]
        if kind == "drill":
            return [({"CC", "Salt"}, True)] + both
        if kind == "ccwide":
            return [({"KH"}, True)]          # without a root: its own row and 24-hour wait
        if kind == "wide":
            # The root path, whatever the confirmers (its wait is counted in the public log,
            # ../Lift.tla); a `device:` or `owner:` cut also by its authority and the owner's part.
            # The root's own cut is the root's, at once.
            ps = [({"Root"}, True)]
            if str(cut.get("scope", "")).startswith(("device:", "owner:")):
                ps.append(({"Auth", "Owner"}, False))
            return ps
        return []                            # prov: lapses by itself; no message lifts it

    def complete(self, cut, appr):
        """(complete, exempt) for a Lift with these approvals."""
        done = [ex for need, ex in self.paths(cut) if need <= appr]
        if not done:
            return False, False
        return True, any(done)

    def approvals(self, e, cut):
        """What a Lift carries, from the keys whose signatures verified and the pins."""
        key, owner_key, restore_key = e.get("key") or "", e.get("ownerKey") or "", e.get("restoreKey") or ""
        got = set()
        owners = self.pins["owner"] | ({cut["key"]} if cut["kind"] == "owner" and cut["key"] else set())
        if key in owners or owner_key in owners:
            got.add("Owner")
        if key in self.pins["lift"]:
            got.add("CC")
            if int(e.get("holders", 0)) >= 3:
                got.add("KH")
        if restore_key in self.pins["root"]:
            got.add("Root")
        if key and key == cut["key"] and key in self.pins["authority"]:
            got.add("Auth")
        if e.get("salt") is True and cut["kind"] == "drill" and "CC" in got:
            got.add("Salt")
        return got

    def may_sign_cut(self, kind, key):
        """True if the key may sign a cut of this row of the table."""
        if kind in ("self", "rollback", "moving"):
            return not key
        if kind == "owner":
            return key in self.pins["owner"]
        if kind in ("cc", "trip", "ccwide", "drill"):
            return key in self.pins["cut"]
        return key in self.pins["authority"] or key in self.pins["root"]

    def lapses_after(self, kind):
        """How long a cut of this row lasts unless lifted, or None if it stays."""
        if kind in self.lapses:
            return self.lapses[kind]
        if kind in LAPSING or (not self.rooted and kind in NOROOT_LAPSING):
            return self.lapses["prov"]
        return None

    def from_others(self, kind, key):
        """Counted in the per-system cap: every signer but the owner, the root and the system."""
        return kind not in OWN and key not in self.pins["root"]

    def cap_ok(self):
        return all(sum(1 for c in self.ring if c["age"] < WINDOWS[w]) < self.capn[w] for w in WINDOWS)

    def slot_ok(self):
        return all(a >= DAYS_30_MS for a in self.unlogged)

    def grow(self, dt):
        """Saved monotonic time passes: every age kept in the saved state grows."""
        for c in self.cuts.values():
            c["age"] += dt
        for k in self.limited:
            self.limited[k] += dt
        for c in self.ring:
            c["age"] += dt
        self.unlogged = [a + dt for a in self.unlogged]
        if self.refund is not None:
            self.refund += dt
        for h in self.held.values():
            h["age"] += dt

    def lease_valid(self):
        return (self.lease_until is not None and self.now < self.lease_until
                and self.lease_epoch == self.epoch)

    def may_run(self):
        return self.lease_valid() and not self.cuts


def check(trace, strict=False):
    rules = Rules(trace.get("device", {}))
    errors, notes = [], []

    def bad(i, msg):
        errors.append(f"event {i}: {msg}")

    def lax(i, msg):
        (errors if strict else notes).append(f"event {i}: {msg}")

    for i, e in enumerate(trace.get("events", [])):
        ev = e.get("ev")
        t = e.get("t", rules.now)
        if ev == "restart":
            # t (optional): the uptime at which the device went down; the cuts' ages count it.
            if t >= rules.now:
                rules.grow(t - rules.now)
            else:
                bad(i, f"monotonic time went back ({t} < {rules.now}) before the restart")
            rules.now = 0
            rules.nonce = None
            rules.lease_until = None
            rules.lease_epoch = None
            rules.brain = False
            rules.off_since = None
            continue
        if t < rules.now:
            bad(i, f"monotonic time went back ({t} < {rules.now}) without a restart")
            t = rules.now
        rules.grow(t - rules.now)
        rules.now = t
        # Before anything else: a brain left on after its lease ended, or under a cut, for longer
        # than the Warden's reaction time.
        if rules.brain and not rules.may_run():
            if rules.off_since is None:
                ended = rules.lease_until if rules.lease_until is not None and rules.lease_until <= t else t
                rules.off_since = ended
            if t > rules.off_since + rules.react:
                why = "a cut is in force" if rules.cuts else "its lease has ended or is stale"
                bad(i, f"brain still on at t={t} although {why} since t={rules.off_since}")
                rules.brain = False
                rules.off_since = None

        if ev == "nonce":
            rules.nonce = e["nonce"]
        elif ev == "lease":
            if "key" not in e:
                raise ValueError(f"event {i}: a lease records its signer key")
            ok = (rules.nonce is not None and e.get("nonce") == rules.nonce
                  and e.get("epoch") == rules.epoch and 0 < int(e.get("lenMs", 0)) <= rules.cap
                  and e["key"] in rules.pins["lease"])
            if e.get("accepted") and not ok:
                bad(i, "lease accepted without the pinned lease key, the current nonce, the current epoch, or within the cap")
            elif not e.get("accepted") and ok:
                lax(i, "a lease the rules allow was refused")
            if e.get("accepted"):
                rules.nonce = None
                rules.lease_until = t + int(e.get("lenMs", 0))
                rules.lease_epoch = e.get("epoch")
        elif ev == "cut":
            k = e.get("kind")
            if k not in KINDS:
                raise ValueError(f"event {i}: unknown cut kind {k!r}")
            if k in ("wide", "prov") and not rules.rooted:
                raise ValueError(f"event {i}: a {k} cut on a device without a root (nothing is wide)")
            if k == "ccwide" and rules.rooted:
                raise ValueError(f"event {i}: with a root, a Command Center wide cut is kind 'wide'")
            if "key" not in e:
                raise ValueError(f"event {i}: a cut records its signer key")
            cid = e["id"]
            entitled = rules.may_sign_cut(k, e["key"])
            if e.get("accepted") and not entitled:
                bad(i, f"cut {cid} ({k}) accepted from a key not entitled to cut it")
            # IDs are per signer (rule 9.4): only the same signer's ID is a
            # duplicate; an ID in force from another signer is refused.
            held = rules.cuts.get(cid)
            other = held is not None and held["key"] != e["key"]
            if e.get("accepted") and other:
                bad(i, f"cut {cid} accepted while another signer's cut with that ID is in force")
            # A signer's second lapsing cut within 30 days is refused (409, rule 10.5).
            lapsing = k in LAPSING or (not rules.rooted and k in NOROOT_LAPSING)
            limited = lapsing and rules.limited.get(e["key"], DAYS_30_MS) < DAYS_30_MS
            unseen = (e["key"], cid) not in rules.seen and entitled and held is None
            if unseen and limited and e.get("accepted"):
                bad(i, f"cut {cid} ({k}) accepted, but its signer has one cut that lapses after a day per 30 days")
            # The per-system cap on cuts from others, whoever signs (rule 11.1).
            others = rules.from_others(k, e["key"])
            capped = others and not rules.cap_ok()
            if unseen and capped and e.get("accepted"):
                bad(i, f"cut {cid} ({k}) accepted beyond the cap on cuts from others "
                       f"({rules.capn['day']} a day, {rules.capn['month']} in 30 days, {rules.capn['year']} a year)")
            # One unlogged wide cut per system in 30 days, whoever signs (rule 11).
            slotted = k == "prov" and not rules.slot_ok()
            if unseen and slotted and e.get("accepted"):
                bad(i, f"cut {cid} accepted as a second unlogged wide cut within 30 days")
            fresh = unseen and not limited and not capped and not slotted
            if fresh and not e.get("accepted"):
                bad(i, f"new cut {cid} was refused (a valid, unseen cut within the limits is applied with no time check)")
            if fresh:
                if lapsing:
                    rules.limited[e["key"]] = 0
                if others:
                    rules.ring.append({"id": cid, "key": e["key"], "age": 0})
                if k == "prov":
                    rules.unlogged.append(0)
                rules.seen.add((e["key"], cid))
                rules.cuts[cid] = {"kind": k, "key": e["key"], "age": 0, "scope": e.get("scope", "")}
                rules.epoch += 1
                if rules.brain and rules.off_since is None:
                    rules.off_since = t
        elif ev in ("hold", "lift"):
            if "approvals" in e:
                raise ValueError(f"event {i}: approvals are derived from the keys, never read from the trace")
            cid = e["id"]
            c = rules.cuts.get(cid)
            appr = rules.approvals(e, c) if c is not None else set()
            done, exempt = rules.complete(c, appr) if c is not None else (False, False)
            waited = c is not None and c["age"] >= rules.waits.get(c["kind"], 0)
            if ev == "hold":
                if c is None or not done or exempt or not waited:
                    bad(i, f"the device holds a Lift of {cid} that is not a complete Lift its row holds "
                           f"(has {sorted(appr)}{'' if c is None else ', cut age ' + str(c['age']) + ' ms'})")
                elif cid not in rules.held:
                    rules.held[cid] = {"age": 0, "appr": appr}
                continue
            h = rules.held.get(cid)
            # At once: an exception of rule 13.1.3. Otherwise: a Lift held for the cooling-off.
            ok_now = done and exempt and waited
            ok_held = h is not None and h["age"] >= rules.hold
            if e.get("accepted") and not (ok_now or ok_held):
                if c is None:
                    bad(i, f"lift of {cid} accepted, but {cid} is not a cut in force")
                elif done and not exempt and waited:
                    bad(i, f"lift of {cid} ({c['kind']}) acted before its cooling-off "
                           f"(held {0 if h is None else h['age']} ms of {rules.hold})")
                else:
                    bad(i, f"lift of {cid} ({c['kind']}) accepted without its rightful parties "
                           f"or before its wait (has {sorted(appr)}, age {c['age']} ms)")
            elif not e.get("accepted") and ok_now:
                lax(i, f"rightful lift of {cid} was refused")
            if e.get("accepted") and c is not None:
                if c["kind"] == "drill" and "Salt" in appr and (rules.refund is None or rules.refund >= DAY_MS):
                    # A drill ended by its salt comes off the counts, once a day (rule 9.7).
                    rules.ring = [r for r in rules.ring if r["id"] != cid]
                    rules.limited.pop(c["key"], None)
                    rules.refund = 0
                del rules.cuts[cid]
                rules.held.pop(cid, None)
        elif ev == "lapse":
            cid = e["id"]
            c = rules.cuts.get(cid)
            if c is None:
                bad(i, f"lapse of {cid}, which is not a cut in force")
            elif rules.lapses_after(c["kind"]) is None or c["age"] < rules.lapses_after(c["kind"]):
                bad(i, f"cut {cid} ({c['kind']}) lapsed, but only a provisional wide cut, a drill or "
                       f"(without a root) a Command Center cut lapses, and only after its time (age {c['age']} ms)")
            else:
                del rules.cuts[cid]
                rules.held.pop(cid, None)
        elif ev == "brain":
            if e.get("on"):
                if not rules.may_run():
                    why = ("cut(s) in force: " + ", ".join(sorted(rules.cuts))) if rules.cuts \
                        else "no valid lease with the current epoch"
                    bad(i, f"brain switched on at t={t}, but {why}")
                rules.brain = True
            else:
                rules.brain = False
                rules.off_since = None
        elif ev == "state":
            if set(e.get("cuts", [])) != set(rules.cuts):
                bad(i, f"device reports cuts {sorted(e.get('cuts', []))}, rules say {sorted(rules.cuts)}")
            if "epoch" in e and e["epoch"] != rules.epoch:
                bad(i, f"device reports epoch {e['epoch']}, rules say {rules.epoch}")
        else:
            raise ValueError(f"event {i}: unknown event {ev!r}")
    return errors, notes


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    strict = "--strict" in argv[2:]
    try:
        with open(argv[1], encoding="utf-8") as f:
            trace = json.load(f)
        errors, notes = check(trace, strict)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"MALFORMED {argv[1]}: {exc}")
        return 2
    for n in notes:
        print(f"note  {n}")
    for err in errors:
        print(f"FAIL  {err}")
    if errors:
        print(f"{argv[1]}: {len(errors)} violation(s) of the kill-switch rules")
        return 1
    print(f"{argv[1]}: ok, every step keeps the kill-switch rules")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
