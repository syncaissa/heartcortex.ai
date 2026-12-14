#!/usr/bin/env python3
"""Print the book's pallet order (Chapter 24, from guides/Warehouse-Robot.md, Step 7) as a mission body.

Go to aisle 3, lift the pallet to 1.6 m, go to the dock. If the lift fails, branch to the dock step.
The only change from the book's listing is endsBy: the book's is a fixed date, here it is 10 minutes from now,
so that the simulator accepts it. Standard library only.

  python3 mission.py > m.json
"""
import datetime
import json

ends_by = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)

mission = {
    "title": "ORD-0015: a pallet from aisle 3 to the dock",
    "endsBy": ends_by.strftime("%Y-%m-%dT%H:%M:%SZ"),  # the whole mission must end by then
    "simulateFirst": True,                              # the twin must predict it before it may start
    "resumeWithinSec": 300,                             # after a longer pause, resuming needs a new approval
    "steps": [
        {"id": "aisle", "capability": "robot.goto", "arguments": {"to": "aisle-3"}},
        # Hazardous: the plan's one approval does not cover it. It waits for two people, who arm and fire it.
        {"id": "lift", "capability": "robot.lift", "arguments": {"heightM": 1.6}, "onFailure": "branch:dock"},
        {"id": "dock", "capability": "robot.goto", "arguments": {"to": "dock"}},
    ],
}
print(json.dumps(mission, indent=1))
