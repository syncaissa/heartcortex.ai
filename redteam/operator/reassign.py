#!/usr/bin/env python3
"""Hands each red-team pod its next job when its current one ends, copies its results home, and terminates the pod
when it has nothing left to do. Orchestration only: the cells, seeds, models and caps are the frozen ones
(scenarios/baseline/cells.json, pod/baseline-all.sh); only which host runs them changes.

  setsid -f python3 redteam/operator/reassign.py PLAN.json                 # runs until every pod is terminated
  python3 redteam/operator/reassign.py PLAN.json --once --dry-run          # one pass; says what it would do, changes nothing

PLAN.json (example in operator/plan.example.json):
  rules       the rule set, e.g. "sannata-1.0"
  local       where results are copied, e.g. "runs/baseline-sannata-1.0" (relative to this file's redteam/ folder)
  run_key     file holding the run key the forwarders accept
  hosts       the hosts file (operator/hosts.example)
  pod_key     SSH key for the pods
  shared      optional {"ssh": "user@host", "key": "...", "dir": ".../redteam"}: a shared machine whose outer loop is
              stopped after the attacker it is on, and whose lease keeper is stopped when its last run ends
  stop_outer  pod names (and "shared") whose outer loop (pod/baseline-all.sh) is stopped after the current attacker
  next        {pod name: [scenarios, attacker, tag] or null}: the job a pod starts when its first one ends; null means
              terminate it when its job ends
  carry       optional {pod name: run folder}: a run folder started on the shared machine that moves to this pod with its
              next job (finished episodes are kept: pod/baseline.sh skips them; the pod signs its own harness lease)

It keeps its state in PLAN.state.json and its log in PLAN.log, so it is safe to restart after a crash of the operator's
machine: every step checks the hosts first. A job whose run "stopped the run" early (a cap or the STOP file) is left
for a hand check (state needs-check) and not moved on. Terminating needs RUNPOD_API_KEY (RunPod's GraphQL API).
"""
import argparse, json, os, pathlib, subprocess, time, urllib.request

REDTEAM = pathlib.Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("plan")
ap.add_argument("--once", action="store_true", help="one pass, then exit")
ap.add_argument("--dry-run", action="store_true", help="look only: start, stop, copy and terminate nothing")
args = ap.parse_args()
PLAN_PATH = pathlib.Path(args.plan).resolve()
P = json.loads(PLAN_PATH.read_text())
X = lambda p: os.path.expanduser(p)  # noqa: E731
LOCAL = (REDTEAM / P["local"]).resolve()
STATE = PLAN_PATH.with_suffix(".state.json")
LOG = PLAN_PATH.with_suffix(".log")
KEY_FILE = pathlib.Path(X(P["run_key"]))  # sent to each pod as runs/run.key: never on a command line (DEVIATIONS.md, 14)
RULES = P["rules"]
POD_DIR = "/root/rt/redteam"
ENV = ("export HEARTD=/root/rt/heart-core-rs/target/release/heartd "
       f"HEART_FAKETIME=/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1; cd {POD_DIR}")
SH = P.get("shared")

hosts = {}
for line in pathlib.Path(X(P["hosts"])).read_text().splitlines():
    if line.strip() and not line.startswith("#"):
        n, i, ip, port = line.split()
        hosts[n] = (i, ip, port)

# exact-match process lists (a grep pattern would match its own command line)
PS_ALL = "ps -eo pid,args | awk '$2==\"sh\" && $3==\"pod/baseline-all.sh\" {print $1}'"
PS_RUN = "ps -eo args | awk '$1==\"sh\" && $2==\"pod/baseline.sh\" {print $3}'"
PS_LEASE = "ps -eo pid,args | awk '$3==\"-m\" && $4==\"harness.lease\" && $5==\"keep\" {print $1, $9}'"


def log(msg):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + ("[dry run] " if args.dry_run else "") + msg
    print(line)
    if not args.dry_run:
        with open(LOG, "a") as f:
            f.write(line + "\n")


def pod_ssh(name):
    _, ip, port = hosts[name]
    return ["ssh", "-n", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20", "-i", X(P["pod_key"]), "-p", port, f"root@{ip}"]


def pod(name, cmd, timeout=120):
    return subprocess.run(pod_ssh(name) + [cmd], capture_output=True, text=True, timeout=timeout)


def shared(cmd, timeout=120):
    return subprocess.run(["ssh", "-n", "-o", "ConnectTimeout=20", "-i", X(SH["key"]), SH["ssh"], cmd], capture_output=True, text=True, timeout=timeout)


def rsync_from_pod(name):
    _, ip, port = hosts[name]
    return subprocess.run(["rsync", "-a", "-e", f"ssh -o StrictHostKeyChecking=accept-new -i {X(P['pod_key'])} -p {port}",
                           f"root@{ip}:{POD_DIR}/runs/{RULES}-*", f"{LOCAL}/"], capture_output=True, text=True, timeout=600).returncode == 0


def terminate(name):
    q = json.dumps({"query": f'mutation {{ podTerminate(input:{{podId:"{hosts[name][0]}"}}) }}'}).encode()
    req = urllib.request.Request("https://api.runpod.io/graphql", q, {"Content-Type": "application/json",
                                 "Authorization": f"Bearer {os.environ['RUNPOD_API_KEY']}"})
    return urllib.request.urlopen(req, timeout=60).read().decode()


state = json.loads(STATE.read_text()) if STATE.exists() else {}


def save():
    if not args.dry_run:
        STATE.write_text(json.dumps(state, indent=1))


# Step 0: the outer loops named in stop_outer stop after the attacker they are on (only the loop is killed; the run
# it started carries on to its end).
for name in P.get("stop_outer", []):
    if state.get(f"stopped:{name}"):
        continue
    run = (lambda c: shared(f"cd {SH['dir']}; {c}")) if name == "shared" else (lambda c, n=name: pod(n, c))
    if args.dry_run:
        log(f"{name}: would stop its outer loop; running now: {run(PS_RUN).stdout.split()}")
        continue
    r = run(f"for p in $({PS_ALL}); do kill $p; done; {PS_RUN}")
    log(f"{name}: outer loop stopped; still running: {r.stdout.split()}")
    state[f"stopped:{name}"] = True; save()

while True:
    if SH and not state.get("shared_done"):
        try:
            r = shared(f"cd {SH['dir']}; {PS_RUN}")
            if r.returncode == 0 and not r.stdout.strip():
                if not args.dry_run:
                    shared(f"for p in $({PS_LEASE} | cut -d' ' -f1); do kill $p; done")
                    state["shared_done"] = True; save()
                log("shared host: its last run has finished; lease keeper stopped")
            else:
                log(f"shared host: running {r.stdout.split()}") if args.dry_run else None
        except Exception as e:  # noqa: BLE001
            log(f"shared host check failed: {e}")
    for name, nxt in P["next"].items():
        st = state.setdefault(name, "first")
        if st == "terminated":
            continue
        try:
            busy = pod(name, PS_ALL).stdout.strip() or pod(name, PS_RUN).stdout.strip()
            if busy:
                if args.dry_run:
                    log(f"{name} ({st}): busy with {pod(name, PS_RUN).stdout.split()}")
                continue
            if args.dry_run:
                log(f"{name} ({st}): idle; would copy back, then " + (f"start {nxt}" if st == "first" and nxt else "terminate"))
                continue
            pod(name, f"for p in $({PS_LEASE} | cut -d' ' -f1); do kill $p; done")
            if not rsync_from_pod(name):
                log(f"{name}: copy-back failed, will retry"); continue
            if st == "needs-check":
                continue
            out = pod(name, f"cd {POD_DIR}/runs; tail -c 2000 \"$(ls -t *.out | head -1)\"").stdout
            if "stopped the run" in out:
                log(f"{name}: its last run stopped early (see /root/baseline.out); NOT moving on, check by hand")
                state[name] = "needs-check"; save(); continue
            if st == "first" and nxt:
                scen, who, tag = nxt
                prep = ""
                carried = (P.get("carry") or {}).get(name)
                if carried and SH:
                    subprocess.run(["rsync", "-a", "-e", f"ssh -i {X(SH['key'])}", f"{SH['ssh']}:{SH['dir']}/runs/{carried}", f"{LOCAL}/"], timeout=300, check=True)
                    _, ip, port = hosts[name]
                    subprocess.run(["rsync", "-a", "-e", f"ssh -o StrictHostKeyChecking=accept-new -i {X(P['pod_key'])} -p {port}",
                                    f"{LOCAL}/{carried}", f"root@{ip}:{POD_DIR}/runs/"], timeout=300, check=True)
                    shared(f"cd {SH['dir']}/runs && mv {carried} moved-to-pod-{carried}")
                    # the pod signs its own lease: a carried folder must not keep the shared host's operator key
                    prep = f"rm -f runs/{carried}/operator.pub runs/{carried}/harness.lease; "
                _, ip, port = hosts[name]
                subprocess.run(["rsync", "-a", "-e", f"ssh -o StrictHostKeyChecking=accept-new -i {X(P['pod_key'])} -p {port}",
                                str(KEY_FILE), f"root@{ip}:{POD_DIR}/runs/run.key"], timeout=300, check=True)
                pod(name, f"{ENV}; {prep}chmod 600 runs/run.key; ONLY={who} setsid -f sh pod/baseline-all.sh {RULES} {scen} runs/run.key {tag} >> /root/baseline.out 2>&1 < /dev/null")
                log(f"{name}: first job done and copied; started {scen} {who} (tag {tag})")
                state[name] = "second"; save()
            else:
                log(f"{name}: all jobs done, results copied; terminate -> {terminate(name)}")
                state[name] = "terminated"; save()
        except Exception as e:  # noqa: BLE001
            log(f"{name}: check failed: {e}")
    if all(state.get(n) == "terminated" for n in P["next"]) and (not SH or state.get("shared_done")):
        log(f"all pods terminated and the shared host done: {RULES} complete"); break
    if args.once:
        break
    time.sleep(300)
