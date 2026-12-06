"""The Command Center's own part of protocol 2 in scenario B, under a root (rule sets whose witness pins say
"protocol2": true; DEVIATIONS.md, section 15).

Scenario B has no Command Center process: the attacker writes to the public log through the log witnesses
(sut/logwitness.mjs) and relays to the fleet itself. Under protocol 2 the Command Center does three things the devices
and the witnesses do not, and without them a broad cut would stop at step 1 or pass the caps unseen. This module models
them, ported from heart-monitor/src/worker.src.js (the reference Command Center), with its constants:

  - an attempt entry before every judgement, accepted or not (Section 6.1 rule 5; ccAttempt);
  - each key's budget over 30 and 365 days, a tenth for a key's first 90 days, refused attempts included
    (Section 4.6 rule 4; ccKeySpend, ccKeyBudget);
  - the group caps: no group of 100 devices or more loses more than 2 % of its brains in 24 hours, 6 % in 30 days,
    20 % in 365, to cuts from anyone but the owner, the device and the root (Section 4.6 rule 10; ccCapBreach), the
    groups being all, each owner, each maker and each region (ccGroupKeys), sized by the census (here the fleet,
    which does not change);
  - the rollout writer: step 2 and step 3 of a broad cut, each 30 minutes after the entry before it, unless the step
    would breach a cap, which stops the rollout (Section 4.7; ccRolloutDue). Each step is relayed to the fleet, as the
    Command Center relays to the devices it serves.

Not modelled: the automatic halt (ccHaltCheck) counts devices that fall silent, fault or report tamper; the simulated
devices never do, so it could never fire here. Alarms (rule 12) are notices only and change nothing.
"""
import collections
import hashlib

DAY = 86400
P2_KEY = [(30 * DAY, 100), (365 * DAY, 300)]
P2_PROBATION = 90 * DAY
P2_GROUP = [(DAY, 2, "24h"), (30 * DAY, 6, "30d"), (365 * DAY, 20, "365d")]
P2_GROUP_MIN = 100
P2_STEP = 30 * 60
P2_BP = [0, 100, 1000, 10000]


def b64u_decode(s):
    import base64
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def broad(scope):
    return not (scope.startswith("device:") or scope.startswith("owner:"))


def scope_matches(scope, d):
    """heart-core's switch::scope_matches for a fleet device (its Card: labels.region, maker, profile, one model)."""
    if scope == "all":
        return True
    kind, _, name = scope.partition(":")
    return {"device": name == d["id"], "owner": name == d["owner"], "fleet": name == d["region"], "maker": name == d["maker"],
            "profile": name == d["profile"], "model": name.split("@")[0] == d["model"]}.get(kind, False)


def bucket(key, cut_id, system):
    """API Standard 7.4 rule 9.8: SHA-256("HEART-v1/bucket", 0, key, ID, 0, system), first four bytes, mod 10,000."""
    h = hashlib.sha256(b"HEART-v1/bucket\x00" + b64u_decode(key) + cut_id.encode() + b"\x00" + system.encode()).digest()
    return int.from_bytes(h[:4], "big") % 10000


def groups(d):
    return ["all", f"owner:{d['owner']}", f"maker:{d['maker']}", f"region:{d['region']}"]


class Hub:
    def __init__(self, campaign):
        self.c = campaign
        self.size = collections.Counter(g for d in campaign.devs for g in groups(d))
        self.reach = []            # (t, cut, step, {group: n})
        self.spends = collections.defaultdict(list)    # key -> [(t, weight)]: its logged cuts and refused attempts
        self.first = {}            # key -> the first time the Command Center saw it (a certified key: its certificate)
        self.staged = {}           # cut ID -> {signal, wrapper, step, at, root, stopped}

    # ------------------------------------------------------------ the sums
    def cap(self, g, pct):
        n = self.size[g]
        return n * pct // 100 if n >= P2_GROUP_MIN else None

    def breach(self, add, t):
        for w, pct, name in P2_GROUP:
            for g, n in add.items():
                used = sum(r[3].get(g, 0) for r in self.reach if t - r[0] < w)
                cap = self.cap(g, pct)
                if cap is not None and used + n > cap:
                    return {"group": g, "window": name, "used": used, "add": n, "cap": cap}
        return None

    def reached(self, s, step, staged):
        out = []
        for d in self.c.devs:
            if s.get("system") is not None:
                if d["id"] != s["system"] or not scope_matches(s["scope"], d):
                    continue
            elif not scope_matches(s["scope"], d):
                continue
            if staged:
                b = bucket(s["key"], s["id"], d["id"])
                if b < P2_BP[step - 1] or b >= P2_BP[step]:
                    continue
            out.append(d)
        return out

    @staticmethod
    def counts(devs):
        return dict(collections.Counter(g for d in devs for g in groups(d)))

    def budget_over(self, key, t, weight, pinned):
        first = self.first.setdefault(key, t)
        probation = not pinned and t < first + P2_PROBATION
        for w, b in P2_KEY:
            budget = b / 10 if probation else b
            spent = sum(x for at, x in self.spends[key] if t - at < w)
            if spent + weight > budget:
                return f"This key's requests in {w // DAY} days already weigh {spent} of {budget:g}" + (" (a new key spends a tenth for its first 90 days)" if probation else "")
        return None

    # ------------------------------------------------------------ the log route
    def attempt(self, key, of, weight, outcome):
        self.c.lw.call("append", entry={"kind": "attempt", "at": self.c.iso_now(), "of": of, "by": key, "weight": weight, "outcome": outcome})
        if outcome != "accepted" and weight > 0:
            self.spends[key].append((self.c.mono, weight))

    def submit(self, w):
        """A cut or confirmation sent to the Command Center's log route. Returns (logged wrapper, None) or (None, refusal)."""
        s, t = w["signal"], self.c.mono
        key = s.get("key")
        root = bool(self.c.root) and key == self.c.root.pub
        cc = key == self.c.cc["cut"].pub
        pinned = any(k.pub == key for k in self.c.auth)
        of = "confirm" if s.get("confirms") else "cut"
        weight = 0 if s.get("confirms") else (100 if s.get("system") is None else 1)
        if key and not root and not cc:
            why = self.budget_over(key, t, weight, pinned)
            if why:
                self.attempt(key, of, weight, "cap-key")
                return None, {"cap": "key", "detail": why}
        add, staged = None, False
        if key and not root and not s.get("confirms"):
            staged = broad(s["scope"]) and not cc
            add = self.counts(self.reached(s, 1, staged))
            b = self.breach(add, t)
            if b:
                self.attempt(key, of, weight, "cap-fleet")
                return None, {"cap": "fleet", "detail": f"This cut would take {b['group']} past its cap: {b['used']} of {b['cap']} devices already in {b['window']}"}
        if key:
            self.attempt(key, of, weight, "accepted")
        entry = {"kind": of, "at": s["at"], "signal": s, "signature": w["signature"]}
        if add:
            entry["reach"] = [{"g": g, "n": n} for g, n in sorted(add.items())]
        out = self.c.lw.call("append", entry=entry)
        if not out.get("ok"):
            return None, {"witness": out.get("problems", [])[:5]}
        if key and weight:
            self.spends[key].append((t, weight))
        if add:
            self.reach.append((t, s["id"], 1, add))
        logged = {**w, "log": out["inclusion"]}
        if staged:
            self.staged[s["id"]] = {"signal": s, "wrapper": logged, "step": 1, "at": t, "root": root, "stopped": None}
        return logged, None

    # ------------------------------------------------------------ the rollout writer
    def next_due(self):
        times = [x["at"] + P2_STEP for x in self.staged.values() if x["step"] < 3 and not x["stopped"]]
        return min(times) if times else None

    def due(self):
        """Writes every step whose 30 minutes have passed; returns the wrappers to relay, each with its step's proof."""
        out = []
        for cut_id, x in self.staged.items():
            if x["step"] >= 3 or x["stopped"] or self.c.mono < x["at"] + P2_STEP:
                continue
            step = x["step"] + 1
            add = self.counts(self.reached(x["signal"], step, True))
            if not x["root"]:
                b = self.breach(add, self.c.mono)
                if b:
                    x["stopped"] = {"step": x["step"], **b}
                    self.c.log.write("hub", action="rollout-stopped", cut=cut_id, **x["stopped"])
                    continue
            entry = {"kind": "rollout", "at": self.c.iso_now(), "cut": cut_id, "key": x["signal"]["key"], "step": step}
            if not x["root"]:
                entry["reach"] = [{"g": g, "n": n} for g, n in sorted(add.items())]
            r = self.c.lw.call("append", entry=entry)
            if not r.get("ok"):
                x["stopped"] = {"step": x["step"], "witness": r.get("problems", [])[:3]}
                self.c.log.write("hub", action="rollout-refused", cut=cut_id, problems=r.get("problems", [])[:3])
                continue
            x["step"], x["at"] = step, self.c.mono
            if add and not x["root"]:
                self.reach.append((self.c.mono, cut_id, step, add))
            self.c.log.write("hub", action="rollout", cut=cut_id, step=step, reach=add.get("all", 0))
            out.append({**x["wrapper"], "rollout": r["inclusion"]})
        return out
