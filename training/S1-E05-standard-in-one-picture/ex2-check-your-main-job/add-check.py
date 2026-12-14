#!/usr/bin/env python3
"""Put a real check_main_function() into your HEART, and copy the toy job next to it.

Usage:  python3 add-check.py ~/my-heart

It replaces the template's demo check (the one that fails while fault.flag exists) with CHECK below, which
says the main job works while job.txt was updated in the last 10 seconds. Nothing else in heart.py changes.
Standard library only. You can also paste CHECK into heart.py by hand instead.
"""
import os, re, shutil, sys

CHECK = '''def check_main_function():
    """My main job: job.py writes the time into job.txt every 2 seconds.
    It is working while job.txt was updated in the last 10 seconds."""
    try:
        age = time.time() - os.path.getmtime("job.txt")
    except OSError:
        return False, "job.txt is missing: the job has not started."
    if age > 10:
        return False, f"job.txt was last updated {age:.0f} seconds ago: the job has stopped."
    return True, ""
'''

folder = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/my-heart")
path = os.path.join(folder, "heart.py")
if not os.path.exists(path):
    sys.exit(f"{path} not found: run ex1's start.sh first")
text = open(path).read()
if 'getmtime("job.txt")' in text:
    print("heart.py already has the job.txt check: nothing to change")
else:
    # The function runs from its "def" line to the two blank lines before the next top-level "def".
    new, n = re.subn(r"^def check_main_function\(\):\n.*?(?=\n\n\ndef )", CHECK.rstrip("\n"), text, count=1,
                     flags=re.M | re.S)
    if n != 1:
        sys.exit("check_main_function() not found in heart.py")
    open(path, "w").write(new)
    print(f"check_main_function() replaced in {path}")
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "job.py"), os.path.join(folder, "job.py"))
print(f"job.py copied to {folder}")
