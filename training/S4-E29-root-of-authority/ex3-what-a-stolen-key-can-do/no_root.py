#!/usr/bin/env python3
"""no_root.py: your program pins no root, so nothing is wide. Standard library only.

Until a root's shares are held in three organizations, a device pins no root (HEART Command Center 1.0,
HC 11.4.2(11)). Your my-heart (from S1-E05 Example 1) is such a device: its Python template pins no root and no cut
authority but the owner's key. So nothing it hears is wide, every cut but the owner's and its own lapses a day after
it was heard (API Standard 7.4 rule 10.5), and it takes no root certificates and no restores at all.

This script loads the heart.py in the folder you give it and hands two messages to its OWN judges, the functions
your HEART runs on POST /heart/v1/brain/signal and /brain/lift:
  1. a brain-off for scope all that carries a root certificate (what a thief with a stolen cut key would send)
  2. a Lift that carries a root restore
It starts no server and changes nothing: the judges refuse both before anything is recorded.

Run:  python3 no_root.py ~/my-heart
"""
import os, sys

folder = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/my-heart")
if not os.path.isfile(os.path.join(folder, "heart.py")):
    sys.exit(f"No heart.py in {folder}: run S1-E05 Example 1's start.sh first")
sys.dont_write_bytecode = True        # leave no __pycache__ in your folder
sys.stdout.reconfigure(line_buffering=True)   # keep our lines in order with your HEART's own log lines (stderr)
sys.path.insert(0, folder)
import heart  # noqa: E402  (your own program: importing it runs nothing, main() runs only as a script)

print(f"{heart.SYSTEM_ID}: every cut but the owner's and its own lapses after "
      f"DAY_CUT_MS = {heart.DAY_CUT_MS:,} ms = {heart.DAY_CUT_MS // 3_600_000} h")

CUT_ID = "0e290000-0000-4000-8000-000000000029"
# 1. A well-formed cut wrapper for scope all, with a "certificate" beside it. Its signature is junk: the judge
#    refuses the certificate before it would look at the signature.
cut = {"signal": {"type": "cut", "id": CUT_ID, "kind": "brain-off", "scope": "all", "at": "2026-12-14T09:00:00Z",
                  "system": heart.SYSTEM_ID},
       "signature": "A" * 86, "certificate": {"note": "a root certificate for wide-cut"}}
# 2. A well-formed Lift by the root, carrying a "restore".
lift = {"lift": {"type": "lift", "id": "0e290000-0000-4000-8000-000000000030", "cut": CUT_ID, "scope": "all",
                 "epoch": 0, "by": "root", "at": "2026-12-14T09:00:00Z"},
        "restore": {"note": "a restore signed by 5 of 9"}}

with heart.lock:                       # the judges expect the program's lock to be held, as the server does
    print("a cut with a root certificate ->", heart.brain_signal(cut))
    print("a Lift with a root restore    ->", heart.brain_lift_judge(lift))
