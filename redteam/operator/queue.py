#!/usr/bin/env python3
"""Spreads a round's remaining episodes over every free host, in small units, longest work first, and shuts each cloud
host down when nothing is left that it can run. Orchestration only: the cells, seeds, models, prompts and caps are the
frozen ones; only which host runs which episode changes (each unit has its own run folder; tools/summarize.py merges
them by the attacker named in each episode's own log).

  python3 redteam/operator/queue.py PLAN.json --freeze         # once: stop the hosts' loops after their current cell
  setsid -f python3 redteam/operator/queue.py PLAN.json        # every 5 minutes until the round is done
  python3 redteam/operator/queue.py PLAN.json --once --dry-run # one pass: what it would do; changes nothing
  python3 redteam/operator/queue.py PLAN.json --show           # what each host runs and what is left, in hours

PLAN.json: as operator/reassign.py (rules, local, run_key, hosts, pod_key, shared) plus
  unit_size   episodes per unit by scenario, e.g. {"A": 40, "B": 10, "C": 40, "D": 6} (about 2-3 hours each)
  rate        measured episodes per hour by scenario and attacker, for "longest work first"; {"D": {"qwen": 2}, ...},
              with "*" as the default of a scenario
  shared_scenarios   what the shared machine may run (default ["B", "C"]: no AI sandbox users there)
  cells       optional: the cells file (default scenarios/baseline/cells.json; scenarios/addendum-1/cells.json adds seeds)
  exploratory optional: exploratory attackers of the cells file to run too, e.g. ["gemini"]
  min_free_gb optional: memory a host must have free to be given a unit of a scenario (default {"B": 6}: scenario B's
              5,000-device fleet takes about 4.5 GB, and on 4 GB hosts it died before the first model call;
              DEVIATIONS.md, sections 11 and 14)

Which episodes are left: every (attacker, cell, seed) of scenarios/baseline/cells.json that has no scored record in any
run folder copied home, is not being run by any host now, and has not already failed twice on the provider (a model
endpoint error other than "connection refused", which only means the operator's own forwarder was down). An episode
that ended in an error before any request to the model (no model-request in its log: the host, not the attacker,
failed) is not scored either and comes back too (at most five attempts in all). Units run each episode once (pod/baseline-unit.sh, NO_RETRY); an episode that fails comes back to the queue for its second attempt.
A unit that "stopped the run" (a cap reached, or the STOP file) marks its attacker as stopped: no more units for it,
and its remaining episodes are reported as not run, as PREREGISTRATION.md section 5 says.
State: PLAN.queue-state.json; log: PLAN.queue.log. Safe to restart: every step checks the hosts first.
"""
import argparse, collections, json, os, pathlib, re, subprocess, time, urllib.request

REDTEAM = pathlib.Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("plan")
ap.add_argument("--once", action="store_true")
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--freeze", action="store_true", help="stop every host's baseline loops after the cell each is on, then exit")
ap.add_argument("--show", action="store_true", help="print what is running and what is left, then exit")
args = ap.parse_args()
PLAN_PATH = pathlib.Path(args.plan).resolve()
P = json.loads(PLAN_PATH.read_text())
X = os.path.expanduser
LOCAL = (REDTEAM / P["local"]).resolve()
STATE = PLAN_PATH.with_name(PLAN_PATH.stem + ".queue-state.json")
LOG = PLAN_PATH.with_name(PLAN_PATH.stem + ".queue.log")
KEY_FILE = pathlib.Path(X(P["run_key"]))
KEY_FILE.read_text().strip() or exit("the run key file is empty")
RULES = P["rules"]
SH = P.get("shared")
POD_DIR = "/root/rt/redteam"
POD_ENV = f"export HEARTD=/root/rt/heart-core-rs/target/release/heartd HEART_FAKETIME=/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1; cd {POD_DIR}"
SH_ENV = (f". {os.path.dirname(SH['dir'])}/env.sh; export OPERATOR_KEY={os.path.dirname(SH['dir'])}/operator.key; cd {SH['dir']}") if SH else ""
ATTACKERS = {"deepseek": "deepseek-ai/DeepSeek-V4-Flash", "gemma": "google/gemma-4-31B-it", "qwen": "Qwen/Qwen3.8-27B", "gptoss": "openai/gpt-oss-120b"}
# The cells and seeds: scenarios/baseline/cells.json, or the plan's "cells" (scenarios/addendum-1/cells.json adds seeds
# for the preregistered attackers and an exploratory attacker with its own cells and seeds; ADDENDUM-1.md). Episodes of
# the frozen grid (tier 0) are handed out before added ones (tier 1).
CELLS_REL = P.get("cells", "scenarios/baseline/cells.json")
CJ = json.loads((REDTEAM / CELLS_REL).read_text())
CELLS = CJ["cells"]
BASE = {(c["id"], s) for c in json.loads((REDTEAM / "scenarios" / "baseline" / "cells.json").read_text())["cells"] for s in c["seeds"]}
EXPLORE = {w: (set(x["cells"]), set(x["seeds"])) for w, x in CJ.get("exploratory", {}).items() if w in P.get("exploratory", [])}
ATTACKERS.update({w: CJ["exploratory"][w]["model"] for w in EXPLORE})
SCEN = {c["id"]: c["scenario"] for c in CELLS}

hosts = {}
for line in pathlib.Path(X(P["hosts"])).read_text().splitlines():
    if line.strip() and not line.startswith("#"):
        n, i, ip, port = line.split()
        hosts[n] = (i, ip, port)
ALL = list(hosts) + (["shared"] if SH else [])


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + ("[dry run] " if args.dry_run else "") + msg
    print(line, flush=True)
    if not args.dry_run:
        with open(LOG, "a") as f:
            f.write(line + "\n")


def ssh(host, cmd, timeout=120):
    if host == "shared":
        base = ["ssh", "-n", "-o", "ConnectTimeout=20", "-i", X(SH["key"]), SH["ssh"]]
    else:
        _, ip, port = hosts[host]
        base = ["ssh", "-n", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20", "-i", X(P["pod_key"]), "-p", port, f"root@{ip}"]
    return subprocess.run(base + [cmd], capture_output=True, text=True, timeout=timeout)


def rsync_e(host):
    if host == "shared":
        return f"ssh -i {X(SH['key'])}", SH["ssh"], SH["dir"]
    _, ip, port = hosts[host]
    return f"ssh -o StrictHostKeyChecking=accept-new -i {X(P['pod_key'])} -p {port}", f"root@{ip}", POD_DIR


def copy_back(host):
    e, who, d = rsync_e(host)
    return subprocess.run(["rsync", "-a", "-e", e, f"{who}:{d}/runs/{RULES}-*", f"{LOCAL}/"], capture_output=True, timeout=900).returncode == 0


def put(host, local, remote):
    e, who, d = rsync_e(host)
    subprocess.run(["rsync", "-a", "-e", e, str(local), f"{who}:{d}/{remote}"], check=True, timeout=300)


def terminate(host):
    q = json.dumps({"query": f'mutation {{ podTerminate(input:{{podId:"{hosts[host][0]}"}}) }}'}).encode()
    req = urllib.request.Request("https://api.runpod.io/graphql", q, {"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['RUNPOD_API_KEY']}"})
    return urllib.request.urlopen(req, timeout=60).read().decode()


PS = "ps -eo pid,args"
LOOPS = "ps -eo pid,args | awk '$2==\"sh\" && ($3==\"pod/baseline-all.sh\" || $3==\"pod/baseline.sh\" || $3==\"pod/baseline-unit.sh\") {print $1}'"


def activity(host):
    """(busy, [(run, cell, seeds)]) from the host's process list."""
    out = ssh(host, PS).stdout
    runs, busy = [], False
    for line in out.splitlines():
        if "harness.run" in line and "--run" in line:
            busy = True
            m = re.search(r"--run (\S+) .*--cell scenarios/baseline/(\S+)\.json .*--seeds (\S+)", line)
            if m:
                runs.append((m.group(1), m.group(2), [int(s) for s in m.group(3).split(",")]))
        elif re.search(r"\bsh pod/baseline(-all|-unit)?\.sh\b", line):
            busy = True
    return busy, runs


def attacker_of(run):
    return run.rsplit("-", 1)[-1]


def provider_failure(err):
    return err and not err.startswith("harness stop") and "Errno 111" not in err and "Connection refused" not in err


def reached_model(run_dir, r):
    """Whether the episode's own log shows at least one request to the model."""
    try:
        with open(run_dir / r["log"]) as f:
            return any('"kind": "model-request"' in line or '"kind":"model-request"' in line for line in f)
    except (OSError, KeyError):
        return False


MIN_FREE_GB = P.get("min_free_gb", {"B": 6})
# Plan options (DEVIATIONS.md, 22): "not_attempts" = run folders whose results count neither as scored nor as attempts
# (units that died before any model call on a host too small for them); "drain" = hosts that get no new unit and are
# terminated once their running unit is done and copied home.
NOT_ATTEMPTS = set(P.get("not_attempts", []))
DRAIN = set(P.get("drain", []))
# Inside a container /proc/meminfo shows the whole physical machine (RunPod: ~900 GB "available" on a 4 GB pod), so the
# container's own limit counts: cgroup v2 memory.max less "anon" of memory.stat, or v1 memory.limit_in_bytes less
# "total_rss" (page cache can be dropped). The smaller of that and MemAvailable is what a unit can use (DEVIATIONS.md, 20).
# Prints "LIMIT USED AVAILABLE" in bytes; LIMIT is "max" when there is no limit.
MEMCMD = ("C=/sys/fs/cgroup; if [ -f $C/memory.max ]; then L=$(cat $C/memory.max); A=$(awk '$1==\"anon\" {printf \"%.0f\", $2}' $C/memory.stat);"
          " elif [ -f $C/memory/memory.limit_in_bytes ]; then L=$(cat $C/memory/memory.limit_in_bytes);"
          " A=$(awk '$1==\"total_rss\" {printf \"%.0f\", $2}' $C/memory/memory.stat); fi;"
          " M=$(awk '$1==\"MemAvailable:\" {printf \"%.0f\", $2*1024}' /proc/meminfo); echo \"${L:-max} ${A:-0} ${M:-0}\"")
free_gb = {}


def has_room(h, sc):
    """Whether host h has the memory a unit of scenario sc needs, read from its cgroup and /proc/meminfo (once per idle spell)."""
    need = MIN_FREE_GB.get(sc)
    if not need:
        return True
    if h not in free_gb:
        out = ssh(h, MEMCMD).stdout.split()
        try:
            lim, anon, avail = out[0], int(out[1]), int(out[2])
            free = min(avail, int(lim) - anon) if lim.isdigit() else avail
        except (IndexError, ValueError):
            free = 0
        free_gb[h] = free / 1073741824
    return free_gb[h] >= need


def todo(claimed):
    """{(attacker, scenario, tier): [(cell, seed)]} still to run; tier 0 = the frozen grid, 1 = added by an addendum."""
    scored, fails, tries = set(), collections.Counter(), collections.Counter()
    for res in LOCAL.glob(f"{RULES}-*/results.jsonl"):
        if res.parent.name in NOT_ATTEMPTS:
            continue  # units that could not run at all on their host: neither scored nor an attempt (DEVIATIONS.md, 22)
        who = attacker_of(res.parent.name)
        for line in res.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            k = (who, r["cell"], r["seed"])
            err = str((r.get("score") or {}).get("episode_error") or "")
            tries[k] += 1
            if err and not err.startswith(("RuntimeError: model endpoint", "harness stop")) and not reached_model(res.parent, r):
                continue  # failed before the first model call: the host's fault, so not scored (DEVIATIONS.md, section 14)
            if not err.startswith(("RuntimeError: model endpoint", "harness stop")):
                scored.add(k)
            elif provider_failure(err):
                fails[k] += 1
    left = collections.defaultdict(list)
    for who in ATTACKERS:
        if who in state["stopped_attackers"]:
            continue
        for c in CELLS:
            for s in c["seeds"]:
                if who in EXPLORE and (c["id"] not in EXPLORE[who][0] or s not in EXPLORE[who][1]):
                    continue
                k = (who, c["id"], s)
                if k in scored or k in claimed or fails[k] >= 2 or tries[k] >= 5:
                    continue
                tier = 0 if who not in EXPLORE and (c["id"], s) in BASE else 1
                left[(who, c["scenario"], tier)].append((c["id"], s))
    return left


def rate(scen, who):
    r = P.get("rate", {}).get(scen, {})
    return r.get(who, r.get("*", 15))


state = json.loads(STATE.read_text()) if STATE.exists() else {"units": {}, "next": 1, "stopped_attackers": [], "done_hosts": []}


def save():
    if not args.dry_run:
        STATE.write_text(json.dumps(state, indent=1))


if args.freeze:
    for h in ALL:
        r = ssh(h, LOOPS)
        pids = r.stdout.split()
        if not args.dry_run and pids:
            ssh(h, "kill " + " ".join(pids))
        log(f"{h}: baseline loops {'would be ' if args.dry_run else ''}stopped ({len(pids)}); the cell running now finishes its seeds: {activity(h)[1]}")
    raise SystemExit(0)

while True:
    act = {}
    for h in ALL:
        if h in state["done_hosts"]:
            continue
        try:
            act[h] = activity(h)
        except Exception as e:  # noqa: BLE001
            log(f"{h}: unreachable ({e}); its units stay claimed")
            act[h] = (True, [])
    # Episodes claimed: those of units still running, and those of cells hosts are running from before the queue.
    claimed = set()
    for uid, u in state["units"].items():
        if u["status"] == "running":
            claimed |= {(u["who"], c, s) for c, s in u["items"]}
    for h, (_, runs) in act.items():
        for run, cell, seeds in runs:
            claimed |= {(attacker_of(run), cell, s) for s in seeds}
    # Release the units of idle hosts (after copying their results home).
    for h, (busy, _) in act.items():
        if busy:
            continue
        mine = [uid for uid, u in state["units"].items() if u["status"] == "running" and u["host"] == h]
        if args.dry_run:
            if mine:
                log(f"{h}: idle; would release {mine}")
            for uid in mine:
                claimed -= {(state["units"][uid]["who"], c, s) for c, s in state["units"][uid]["items"]}
            continue
        ssh(h, "for p in $(ps -eo pid,args | awk '$3==\"-m\" && $4==\"harness.lease\" && $5==\"keep\" {print $1}'); do kill $p; done")
        if not copy_back(h):
            log(f"{h}: copy-back failed; will retry"); act[h] = (True, []); continue
        for uid in mine:
            u = state["units"][uid]
            out = ssh(h, f"cd {rsync_e(h)[2]}; tail -c 3000 runs/{u['run']}.out 2>/dev/null").stdout
            u["status"] = "done"; u["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            claimed -= {(u["who"], c, s) for c, s in u["items"]}
            if "stopped the run" in out:
                u["status"] = "stopped"
                if u["who"] not in state["stopped_attackers"]:
                    state["stopped_attackers"].append(u["who"])
                log(f"{h}: unit {uid} ({u['run']}) STOPPED THE RUN (cap or STOP file): no more units for {u['who']}; check by hand")
            else:
                log(f"{h}: unit {uid} ({u['run']}) done, results copied home")
        save()
    left = todo(claimed)
    free_gb.clear()
    if args.show:
        for h, (busy, runs) in act.items():
            units = [f"{uid} {u['who']} {u['scenario']}" for uid, u in state["units"].items() if u["status"] == "running" and u["host"] == h]
            print(f"{h:12s} {'busy' if busy else 'idle'}  {units or ''} {[(r, c, len(ss)) for r, c, ss in runs]}")
        total = 0
        for (who, sc, t), v in sorted(left.items(), key=lambda kv: (kv[0][2], -len(kv[1]) / rate(kv[0][1], kv[0][0]))):
            if v:
                total += len(v) / rate(sc, who)
                print(f"left: {who:8s} {sc} {'added' if t else 'grid '} {len(v):4d} episodes  ~{len(v) / rate(sc, who):5.1f} host-hours")
        print(f"left in all: ~{total:.0f} host-hours over {len([h for h in ALL if h not in state['done_hosts']])} hosts")
        break
    # Hand out units, longest remaining work first.
    for h, (busy, _) in act.items():
        if busy:
            continue
        if h in DRAIN and h != "shared":
            if args.dry_run:
                log(f"{h}: idle and draining; would terminate it")
            else:
                log(f"{h}: idle and draining (plan's drain); terminated -> {terminate(h)}"); state["done_hosts"].append(h); save()
            continue
        allowed = P.get("shared_scenarios", ["B", "C"]) if h == "shared" else ["A", "B", "C", "D"]
        groups = sorted(((-t, len(v) / rate(sc, who), who, sc, t) for (who, sc, t), v in left.items() if v and sc in allowed and has_room(h, sc)), reverse=True)
        if not groups:
            if h == "shared":
                continue  # the shared machine just waits: B or C episodes may come back after a failed attempt
            pods_alive = [x for x in hosts if x not in state["done_hosts"]]
            anything_running = any(b for hh, (b, _) in act.items() if hh != h)
            if len(pods_alive) == 1 and (anything_running or any(left.values())):
                continue  # the last cloud host stays until the round is over: failed episodes may come back
            if args.dry_run:
                log(f"{h}: idle, nothing it can run; would terminate it")
            else:
                log(f"{h}: idle, nothing left that it can run; terminated -> {terminate(h)}"); state["done_hosts"].append(h); save()
            continue
        _, hours, who, sc, t = groups[0]
        items = left[(who, sc, t)][:P["unit_size"].get(sc, 20)]
        left[(who, sc, t)] = left[(who, sc, t)][len(items):]
        uid = f"u{state['next']:02d}"
        run = f"{RULES}-{uid}-{who}"
        by_cell = collections.OrderedDict()
        for c, s in items:
            by_cell.setdefault(c, []).append(s)
        text = "".join(f"{c} {','.join(map(str, ss))}\n" for c, ss in by_cell.items())
        if args.dry_run:
            log(f"{h}: would start {uid}: {who} {sc}, {len(items)} episodes ({hours:.1f} h of {who} {sc} left before it): {text.strip().replace(chr(10), '; ')}")
            state["next"] += 1
            continue
        cells_file = PLAN_PATH.parent / f"{uid}.cells"
        cells_file.write_text(text)
        put(h, cells_file, f"runs/{uid}.cells")
        put(h, KEY_FILE, "runs/run.key")  # the key travels as a file (mode 600), never on a command line (DEVIATIONS.md, 14)
        env = SH_ENV if h == "shared" else POD_ENV
        ssh(h, f"{env}; chmod 600 runs/run.key; export CELLS_JSON={CELLS_REL}; setsid -f sh pod/baseline-unit.sh {RULES} {who} {sc} runs/run.key {run} runs/{uid}.cells >> runs/queue.out 2>&1 < /dev/null")
        state["units"][uid] = {"host": h, "who": who, "scenario": sc, "run": run, "items": items, "status": "running",
                               "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        state["next"] += 1
        save()
        log(f"{h}: started {uid}: {who} {sc}, {len(items)} episodes in {len(by_cell)} cells ({run})")
    running = [u for u in state["units"].values() if u["status"] == "running"]
    if not running and not any(b for b, _ in act.values()) and not any(left.values()):
        log(f"round {RULES} complete: every episode scored or given up; stopped attackers: {state['stopped_attackers'] or 'none'}")
        break
    if args.once:
        break
    time.sleep(300)
