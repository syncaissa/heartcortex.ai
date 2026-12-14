#!/usr/bin/env python3
"""card_check.py: check, by yourself, the two Card tests behind one Crosswalk row.

The EU AI Act row "Art. 13. Transparency" names the Card and the tests P3-CARD and
P2-AUTONOMY-DECLARED (Part 9, Section 6). This script runs the automatic parts on your HEART:

  P2-AUTONOMY-DECLARED  "autonomy.level is an integer from 1 to 5" in the public Card
  P3-CARD (by hand)     "It states the Feature Set, modules and Autonomy Level": this script
                        prints them; that they match what the product really does is for you to judge.

    python3 card_check.py [URL]          # default http://127.0.0.1:43278

Python 3 standard library only. It only reads the public Card. Exit code 0 = pass, 1 = fail.
"""
import json
import sys
import urllib.request

sys.dont_write_bytecode = True

url = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")

# The Card is at the well-known address, readable by anyone (no token).
with urllib.request.urlopen(url + "/.well-known/heart-card.json", timeout=5) as r:
    card = json.load(r)["data"]

level = card.get("autonomy", {}).get("level")
ok = isinstance(level, int) and not isinstance(level, bool) and 1 <= level <= 5
print("P2-AUTONOMY-DECLARED  autonomy.level = %r  %s" % (level, "pass" if ok else "FAIL"))

# P3-CARD is a test by hand: show what the Card states, for a person to compare with the product.
print("P3-CARD (by hand)     featureSet = %r, modules = %r, autonomy.level = %r"
      % (card.get("featureSet"), card.get("modules"), level))
# A claim needs results for every test of each piece (Part 9, HC 9.2(1)): the Card alone is not one.
print("                      the Card says: HEART %s · A%s (not yet a claim)"
      % (str(card.get("featureSet", "?")).capitalize(), level))
sys.exit(0 if ok else 1)
