#!/usr/bin/env python3
"""Give your HEART a setting the owner changes from the monitor site: the CPU limit of a container called web.

Usage:  python3 add-cpu-setting.py ~/my-heart

In the episode's Ask AI run, the HEART built into Docker offered the CPU limit of a container called web as a
setting, from 0.5 to 4 CPUs in steps of 0.5. A model recommended 0.5 to 1; the owner asked for it on the site and
confirmed it with an emailed code; the HEART checked the site's signature, the age and the range before Docker
applied it. This adds the same shape to the Python template, with its own ask_owner():

  * echo 1 > cpus.request   asks for a new limit. Outside 0.5 to 4, or not a step of 0.5, it is refused at once
                             and the site never hears of it. Otherwise the owner is asked on the monitor site.
  * apply()                 runs only after the template has checked the site's signed decision (the key pinned at
                             the first hello, the digest, at most 300 seconds old). It checks the range again, then
                             writes the new limit into cpus.txt, where a real product would call Docker.
  * a log line              for each decision that fails the template's checks, and for one that comes again.

Nothing is real Docker here: cpus.txt stands in for the container. The template's own checks are unchanged; the
block is added just before the line `if __name__ == "__main__":`. A copy of the file before the change is kept as
heart.py.before-s6e47. Standard library only.
"""
import os, shutil, sys

BLOCK = '''
# ---------------------------------------------------------------- S6-E47: the CPU limit of "web", set by the owner
CPU_MIN, CPU_MAX, CPU_STEP = 0.5, 4.0, 0.5     # CHANGE: the range the owner may choose (Docker's labels give it)
CPU_FILE, CPU_REQUEST = "cpus.txt", "cpus.request"


def cpus_now():
    try:
        return float(open(CPU_FILE).read())
    except (OSError, ValueError):
        return 0.5                              # the container's limit when it was started


def cpus_ok(v):
    """The range check, made before asking and again before applying."""
    return CPU_MIN <= v <= CPU_MAX and abs((v - CPU_MIN) / CPU_STEP - round((v - CPU_MIN) / CPU_STEP)) < 1e-9


def set_cpus(v):
    """Runs only once the owner approved and the site's signed decision checked out."""
    if not cpus_ok(v):
        print(f"HEART: refused web CPUs {v:g}: outside {CPU_MIN:g} to {CPU_MAX:g}", file=sys.stderr, flush=True)
        return
    was = cpus_now()
    open(CPU_FILE, "w").write(f"{v:g}")         # a real product: Docker's POST /containers/web/update
    print(f"HEART: decision checked, applied: web CPUs {was:g} -> {v:g}", file=sys.stderr, flush=True)


def watch_cpu_requests():
    """The owner's own request (on Docker: the page's settings). The model never writes this file."""
    while True:
        if os.path.exists(CPU_REQUEST):
            text = open(CPU_REQUEST).read().strip()
            os.remove(CPU_REQUEST)
            try:
                v = float(text)
            except ValueError:
                v = float("nan")
            if v != v or not cpus_ok(v):
                print(f"HEART: refused web CPUs {text!r}: from {CPU_MIN:g} to {CPU_MAX:g} in steps of {CPU_STEP:g}. "
                      "The site is not asked.", file=sys.stderr, flush=True)
            else:
                ask_id = ask_owner("CPUs for web", f"{cpus_now():g} to {v:g} CPU", lambda v=v: set_cpus(v),
                                   physical=False, operation="set web.cpus")
                print(f"HEART: asked the owner on the site: web CPUs {cpus_now():g} -> {v:g} (action {ask_id[:8]}…)",
                      file=sys.stderr, flush=True)
        time.sleep(1)


_template_decision_ok = decision_ok


def decision_ok(d, site_key, now_sec=None):
    """The template's own check, unchanged, with a log line, so you can see what it refuses."""
    ok = _template_decision_ok(d, site_key, now_sec)
    ask = state["asks"].get(d.get("actionId")) if isinstance(d, dict) else None
    if not ok:
        print("HEART: a decision failed the checks (signature with the pinned site key, or at most 300 s old): "
              "ignored", file=sys.stderr, flush=True)
    elif ask is not None and ask["status"] != "waiting":
        print(f"HEART: a decision for an Action already {ask['status']}: ignored", file=sys.stderr, flush=True)
    return ok


threading.Thread(target=watch_cpu_requests, daemon=True).start()

'''

folder = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/my-heart")
path = os.path.join(folder, "heart.py")
if not os.path.exists(path):
    sys.exit(f"{path} not found: run S1-E05 ex1's start.sh first")
text = open(path).read()
if "S6-E47: the CPU limit" in text:
    sys.exit("heart.py already has the CPU setting: nothing to change")
anchor = '\nif __name__ == "__main__":\n'
if text.count(anchor) != 1 or "def decision_ok(" not in text or "def ask_owner(" not in text:
    sys.exit("heart.py is not the Python template this example expects (no ask_owner, decision_ok or main guard)")
shutil.copy(path, path + ".before-s6e47")
open(path, "w").write(text.replace(anchor, BLOCK + anchor))
print(f"CPU setting for web added to {path} (the old file is heart.py.before-s6e47)")
