#!/usr/bin/env python3
"""Show the telling fields of the greenhouse's private Tending views, one line each.

Usage: python3 peek.py consultations | proposals | trials | rules

It reads the owner key and the API port from $WORK/greenhouse.log (the log start.sh
writes), calls the local HEART API with that key, and prints a short summary.
Standard library only. Nothing leaves your computer: the API is on 127.0.0.1.
"""
import json, os, re, sys, urllib.request

WORK = os.environ.get("WORK", "/tmp/hc-greenhouse")
log = open(os.path.join(WORK, "greenhouse.log"), encoding="utf-8").read()
port = re.search(r"HEART API on http://127\.0\.0\.1:(\d+)", log).group(1)
key = re.search(r"owner key for private views: ([A-Za-z0-9_-]+)", log).group(1)


def get(path):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": f"Bearer {key}"})
    return json.load(urllib.request.urlopen(req))["items"]


def minutes(args):
    return args.get("minutes_per_day")


what = sys.argv[1] if len(sys.argv) > 1 else "trials"
if what == "consultations":
    # Step 3, Summarize: what the HEART sent the brain.
    for c in get("/heart/v1/tending/consultations"):
        print("problem:  ", c["problem"]["code"], "-", c["problem"]["summary"])
        for f in c["features"]:
            stats = ", ".join(f"{k} {v}" for k, v in f["stats"].items())
            print("feature:  ", f["signal"], f"({f['windowSec']} s):", stats)
        for k in c["candidates"]:
            env = k["envelope"]["arguments"]["minutes_per_day"]
            print("candidate:", k["target"], "current", minutes(k["current"]),
                  f"range {k['range']['minutes_per_day']['min']}-{k['range']['minutes_per_day']['max']}",
                  f"envelope {env['min']}-{env['max']} step<={env['maxStep']}", "physical" if k["physical"] else "")
        print("door sensor sent:", "yes" if "door" in json.dumps(c) else "no")
elif what == "proposals":
    # Step 4, Propose: what the brain answered.
    for e in get("/heart/v1/tending/proposals"):
        p = e["data"]
        steps = p.get("steps", [{"arguments": p["arguments"]}])
        print("target:   ", p["target"], "steps", " -> ".join(str(minutes(s["arguments"])) for s in steps))
        for x in p["expect"]:
            print("expect:   ", x["signal"], x["feature"], x["op"], x["value"], f"within {x['withinSec']} s")
        for x in p["undoIf"]["any"]:
            print("undoIf:   ", x["signal"], x["op"], x["value"])
        print("fields:   ", ", ".join(p))   # look for a value to restore: there is none
elif what == "trials":
    # Steps 6 and 7, Try and Verify: each Trial, and how it ended.
    for e in get("/heart/v1/tending/trials"):
        t = e["data"]
        print(t["target"] + ":", t["state"],
              "| restore", minutes(t["previous"]), "(read by the Core)",
              "| plan", " -> ".join(str(minutes(s)) for s in t["plan"]),
              "| applied", " -> ".join(str(minutes(s["arguments"])) for s in t["steps"]) or "none")
        print("   history:", " > ".join(t["ext"]["org.heartaispec.demo.greenhouse"]["history"])
              + (" | " + t["reason"] if t.get("reason") else ""))
elif what == "rules":
    # Step 8, Remember: learned Playbooks.
    for e in get("/heart/v1/tending/rules"):
        r = e["data"]
        print(r["id"] + ":", "status", r["status"], "| enabled", str(r["enabled"]).lower())
        print("   ", r["description"])
else:
    sys.exit("Usage: python3 peek.py consultations | proposals | trials | rules")
