#!/usr/bin/env python3
"""Pick a HEART template for your language, copy it into a folder, and change its four lines.

  python3 pick.py                          list the templates of this release, and which run on this machine
  python3 pick.py <template> <folder>      copy one template (plus the bridge, for a device template)
      [--id org.example.x] [--name "X"] [--version 1.0.0] [--instance unit-1] [--port 43278]

Reads only the repository's heart-templates/ folder (catalog.json and templates/<name>/), and never
overwrites a folder that is already there. Standard library only.
"""
import argparse, json, os, re, shutil, sys

sys.dont_write_bytecode = True  # leave no __pycache__ behind in the repository

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TEMPLATES = os.path.join(REPO, "heart-templates")
MONTHS = "January February March April May June July August September October November December".split()

# The four identity lines, in any of the template languages: `SYSTEM_ID = "..."`, `const NAME: &str = "..."`,
# `#define HEART_VERSION "..."`, `static final String INSTANCE = "..."`, Go's `systemID = "..."`.
KEYS = {"id": r"(?:HEART_)?(?:SYSTEM_ID|systemID)", "name": r"(?:HEART_)?(?:NAME|name)",
        "version": r"(?:HEART_)?(?:VERSION|version)", "instance": r"(?:HEART_)?(?:INSTANCE|instance)"}
PREFIX = r"^\s*(?:(?:static final String|const|#define)\s+)?"


def load_catalog():
    path = os.path.join(TEMPLATES, "catalog.json")
    if not os.path.isfile(path):
        sys.exit(f"Not found: {path} (set REPO to the repository root)")
    with open(path) as f:
        return json.load(f)


def template_json(name):
    with open(os.path.join(TEMPLATES, "templates", name, "template.json")) as f:
        return json.load(f)


def decode(tid):
    """heart/embeddedstandard/<template>/v<major>.<YYMM>[.<n>] in plain words."""
    m = re.fullmatch(r"heart/embeddedstandard/([a-z0-9-]+)/v(\d+)\.(\d\d)(\d\d)(?:\.(\d+))?", tid)
    if not m:
        return "not a template ID"
    name, major, yy, mm, n = m.groups()
    words = f"template {name} · HEART {major} · released {MONTHS[int(mm) - 1]} 20{yy}"
    return words + (f" (.{n}: a later release in the same month)" if n else "")


def status(t):
    s = t["test"]
    if s["status"] != "tested":
        return "NOT YET TESTED"
    if t["name"] == "bridge":
        return "tested"
    return "tested, chip port not built" if s.get("untestedParts") else f"tested · {s['heartRating']}"


def runs_here(name):
    needs = template_json(name).get("needs") or ["python3"]
    return "yes" if all(shutil.which(n) for n in needs) else "no (needs " + ", ".join(needs) + ")"


def list_all(cat):
    print(f"Release {cat['release']} · licence {cat['license']}\n")
    groups = [("Server templates: they serve HEART over HTTP themselves", lambda t: t["binding"] == "http-server"),
              ("Device templates: HEART Line on a serial port, plus the bridge", lambda t: t["binding"] == "serial-line")]
    for title, keep in groups:
        print(title)
        print(f"  {'template':17} {'language':27} {'status':28} runs here?")
        for t in cat["templates"]:
            if keep(t):
                lang = t["language"].split(" (")[0]
                print(f"  {t['name']:17} {lang:27} {status(t):28} {runs_here(t['name'])}")
        print()
    print("Every device template comes with the bridge (heart_bridge.py), which serves HEART for it.")
    print("Copy one:  python3 pick.py <template> <folder>")


def change_lines(folder, values, port):
    """Sets the four CHANGE lines (and the port, if asked) in the copied files. Returns the lines as they now read."""
    shown = []
    for root, _, files in os.walk(folder):
        for fn in sorted(files):
            path = os.path.join(root, fn)
            if fn in ("template.json", "heart_bridge.py") or fn.endswith((".json", ".md", ".csv", ".txt")):
                continue
            try:
                with open(path) as f:
                    lines = f.read().split("\n")
            except UnicodeDecodeError:
                continue
            changed = False
            for i, line in enumerate(lines):
                if "CHANGE" not in line:
                    continue
                for key, pat in KEYS.items():
                    if re.match(PREFIX + pat + r"\b(?:\s*:\s*&str)?\s*=?\s*[\"']", line):
                        if values[key] is not None:
                            # Replace only the first quoted value on the line; keep the comment.
                            line = re.sub(r"([\"'])[^\"']*\1", lambda m: m.group(1) + values[key] + m.group(1), line, count=1)
                        shown.append((os.path.relpath(path, folder), i + 1, line, True))
                if port is not None and "43278" in line and re.search(r"port", line, re.I):
                    line = line.replace("43278", str(port), 1)
                    shown.append((os.path.relpath(path, folder), i + 1, line, False))
                if line != lines[i]:
                    lines[i], changed = line, True
            if changed:
                with open(path, "w") as f:
                    f.write("\n".join(lines))
    return shown


def copy(cat, name, folder, values, port):
    by_name = {t["name"]: t for t in cat["templates"]}
    if name not in by_name or name == "bridge":
        sys.exit(f"No template named {name}. Run python3 pick.py to see the list.")
    t, tj = by_name[name], template_json(name)
    if os.path.exists(folder):
        sys.exit(f"{folder} already exists: leaving it as it is. Pick a new folder, or delete it first.")
    shutil.copytree(os.path.join(TEMPLATES, "templates", name), folder)
    device = t["binding"] == "serial-line" and name != "bridge"
    if device:  # a device template needs the bridge on the computer next to it
        shutil.copy(os.path.join(TEMPLATES, "templates", "bridge", "heart_bridge.py"), folder)
    for legal in ("LICENSE", "NOTICE"):  # keep the licence and notice with every copy
        shutil.copy(os.path.join(TEMPLATES, legal), folder)

    print(f"Copied {t['id']} into {folder}")
    print(f"  {decode(t['id'])}")
    print(f"  status: {status(t)}" + ("" if t["test"]["status"] == "tested" else f": {t['test']['reason']}"))
    # The Full starter keeps its identity in two port files and signals.json: see its README.
    shown = [] if name == "esp32-full" else change_lines(folder, values, None if device else port)
    if shown:
        print("Your CHANGE lines now read:")
        for path, n, line, _ in shown:
            print(f"  {path}:{n}: {line.strip()}")
    if sum(1 for s in shown if s[3]) < 4:
        print("Edit its identity by hand: the lines marked CHANGE" + (" (see README.md)." if name == "esp32-full" else
              ", here one card line."))
    print("Then write the check of your main job: the function marked CHANGE.")
    if not tj.get("run"):  # Arduino and the ARM and RISC-V assembly ports run only on a board
        print("It runs on the board, not on this computer. Flash it, then:  python3 heart_bridge.py --serial <port>")
        return
    steps = [" ".join(c) for c in tj.get("build", []) if "port_cortex_m.o" not in c]  # that one only checks syntax
    run = " ".join(tj["run"])
    if name == "php" and port is not None:
        run = run.replace("43278", str(port))
    if device:
        run += " | python3 heart_bridge.py --stdin" + (f" --port {port}" if port else "")
    steps.append(run)
    print("Run it:  cd " + folder + " && " + " && ".join(steps))


def main():
    p = argparse.ArgumentParser(description="Pick a HEART template and make it yours.")
    p.add_argument("template", nargs="?")
    p.add_argument("folder", nargs="?")
    p.add_argument("--id", help="SYSTEM_ID: a reverse-DNS name under a domain you own")
    p.add_argument("--name")
    p.add_argument("--version")
    p.add_argument("--instance", help="must not identify a person: it is public")
    p.add_argument("--port", type=int, help="only if 43278 is taken: the Card then gives the real port")
    a = p.parse_args()
    cat = load_catalog()
    if not a.template:
        return list_all(cat)
    if not a.folder:
        p.error("give a folder to copy the template into")
    copy(cat, a.template, os.path.abspath(os.path.expanduser(a.folder)),
         {"id": a.id, "name": a.name, "version": a.version, "instance": a.instance}, a.port)


if __name__ == "__main__":
    main()
