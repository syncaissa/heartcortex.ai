#!/usr/bin/env python3
"""which_class.py: which kill-switch class does your product take? Standard library only.

It applies the class table of HEART Warden 1.0, Section 2 (HC 12.2(3)) and its tie rule:
  KS-0  the brain only in the cloud, reached through a Command Center          no Warden
  KS-1  a model on the device, at Autonomy Level A2 or below, nothing physical  a Warden function in a
                                                                                 secure element or TEE
  KS-2  a model on the device at A3 or above, or any physical system with one   a separate Warden chip
  KS-3  hazardous, mobile, or long out of reach                                 all of KS-2, and more
  HC 12.2(4): a product whose class is unclear takes the higher of the two classes it could be in.
So every answer may be "unsure", and "unsure" is read as the answer that gives the higher class.
A Part 8 product profile may also require a higher class (brain.minWardenClass), never a lower one;
this helper does not know your profile, so check it too.

Run:  python3 which_class.py --model cloud
      python3 which_class.py --model device --level 3
      python3 which_class.py --model device --level 1 --physical unsure
"""
import argparse

# What each class needs, in brief, from the table of HC 12.2(3) and the costs table "What it costs"
# (first estimates of extra parts per unit at volume, to be replaced by measured figures).
NEEDS = {
    "KS-0": ("no Warden: the Command Center's software switch in full",
             "a fire drill at least every 90 days", "$0"),
    "KS-1": ("a Warden function in a secure element or TEE",
             "a fire drill at least every 90 days", "$0 to about $2"),
    "KS-2": ("a separate Warden chip, heartbeat power switch, AI-off control",
             "a fire drill at least every 90 days", "about $15 to $50 ($50 to $250 with the sealed case)"),
    "KS-3": ("all of KS-2, plus a cut-only receiver, two power switches in series, the sealed region, "
             "an independent safety assessment", "a fire drill at least every 30 days",
             "about $100 to $500, plus a one-off safety assessment"),
}


def yes(answer):
    """'unsure' counts as yes: it is the answer that gives the higher class (HC 12.2(4))."""
    return answer in ("yes", "unsure")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", choices=("cloud", "device", "unsure"), required=True,
                    help="where the AI model runs: only in the cloud, or on the device itself")
    ap.add_argument("--level", type=int, default=1, choices=range(0, 6), metavar="0-5",
                    help="the highest Autonomy Level the model is given (A0 to A5), default 1")
    ap.add_argument("--physical", choices=("yes", "no", "unsure"), default="no",
                    help="does the product have a physical capability (moves, heats, pumps, switches)?")
    ap.add_argument("--far", choices=("yes", "no", "unsure"), default="no",
                    help="is it hazardous, mobile, or long out of reach?")
    a = ap.parse_args()

    if a.model == "cloud":                   # "unsure" falls through: the model may be on board
        cls, why = "KS-0", "the model runs only in the cloud"
    elif yes(a.far):
        cls, why = "KS-3", "a model on board, and hazardous, mobile or far away"
    elif yes(a.physical) or a.level >= 3:
        cls, why = "KS-2", ("a model on board, A%d" % a.level) + (", physical" if yes(a.physical) else "")
    else:
        cls, why = "KS-1", "a model on board, A%d, nothing physical" % a.level
    unsure = [k for k in ("model", "physical", "far") if getattr(a, k) == "unsure"]
    needs, drill, cost = NEEDS[cls]
    print(f"class {cls}: {why}")
    if unsure:
        print(f"  unsure about {', '.join(unsure)}: the higher class is taken")
    print(f"  needs: {needs}")
    print(f"  drills: {drill}")
    print(f"  extra cost per unit (first estimate): {cost}")


if __name__ == "__main__":
    main()
