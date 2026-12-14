#!/usr/bin/env python3
"""Make your heart.py drift from the standard in one line, or put it back (S4-E36, Example 1).

  python3 drift.py ~/my-heart          break it: a signed cut no longer moves the cut epoch
  python3 drift.py ~/my-heart --undo   put the line back

API Standard 7.4: every cut moves the device's cut epoch, so a lease signed before the cut names an older
epoch and is refused. The TLA+ mutation KillSwitch-NoEpoch switches that rule off in the model. Here it is
switched off in your code instead, by commenting out the one line that moves the epoch when a signed cut is
applied. Standard library only.
"""
import pathlib
import sys

# The line in the Python template's brain_signal() (the handler of every signed cut).
ON = '    brain["epoch"] += 1                      # a lease signed before this cut names an older epoch: refused'
OFF = '    # DRIFT brain["epoch"] += 1'      # the marker lets --undo find it again

if len(sys.argv) < 2:
    sys.exit("usage: python3 drift.py <folder with your heart.py> [--undo]")
path = pathlib.Path(sys.argv[1]).expanduser() / "heart.py"
text = path.read_text()
undo = "--undo" in sys.argv
old, new = (OFF, ON) if undo else (ON, OFF)
if text.count(old) != 1:
    sys.exit("nothing to undo: the line is as it was" if undo else "the epoch line was not found (already broken? use --undo)")
line_no = text[:text.index(old)].count("\n") + 1
path.write_text(text.replace(old, new, 1))
print(("Put back" if undo else "Broken") + f": line {line_no} of heart.py now reads")
print(new.strip())
