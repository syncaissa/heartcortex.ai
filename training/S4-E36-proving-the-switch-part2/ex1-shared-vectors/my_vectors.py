#!/usr/bin/env python3
"""Run the 1,296 shared kill-switch vectors against YOUR OWN heart.py (the first bridge of S4-E36).

The repository's runner, heart-templates/tools/run_vectors_python.py, judges the vectors with the Python
template. This helper loads that runner unchanged and hands it your copy instead, so you see how far your
program agrees with the second implementation, and on which cases.

Usage:  python3 my_vectors.py ~/my-heart          (the folder that holds your heart.py)
Standard library only. Nothing is started, nothing is written into your folder.
"""
import importlib.util
import os
import pathlib
import sys

# The repository root is three folders up from this example (training/<episode>/<example>/), or $REPO.
HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent).resolve()
RUNNER = REPO / "heart-templates" / "tools" / "run_vectors_python.py"

if len(sys.argv) < 2:
    sys.exit("usage: python3 my_vectors.py <folder with your heart.py>")
heart_py = pathlib.Path(sys.argv[1]).expanduser().resolve() / "heart.py"
if not heart_py.is_file():
    sys.exit(f"no heart.py in {heart_py.parent}: make one with S1-E05 Example 1 (start.sh)")
if not RUNNER.is_file():
    sys.exit(f"runner not found: {RUNNER} (set REPO to the repository root)")

sys.dont_write_bytecode = True          # keep your folder and the repository free of __pycache__
spec = importlib.util.spec_from_file_location("run_vectors_python", RUNNER)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def load_your_heart():
    """Same as the runner's load_heart(), but for your heart.py."""
    s = importlib.util.spec_from_file_location("heart_py_vectors", heart_py)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


runner.load_heart = load_your_heart     # the only change: which heart.py is judged
print(f"Judging the shared vectors with {heart_py.parent.name}/heart.py")
sys.argv = [str(RUNNER)] + sys.argv[2:]  # pass on --verbose if given
runner.main()                            # prints the counts; exit 1 if any vector fails
