# S3-E22: Stop Always Works: Trials, Interlocks and Approval Fatigue

**Try it yourself:** the episode's warehouse robot, for real. You run the book's warehouse robot simulator and lift
a pallet the hazardous way (arm, then fire), see its preconditions checked at the moment it is armed and again when
it is fired, let an arm window run out, and press Stop while the robot works on its own.

| Example | What you do | Episode idea |
|---|---|---|
| [ex1-arm-then-fire](ex1-arm-then-fire/) | Take remote control with `hold-control.py`, ask for `robot.lift`, have two different people approve it (armed for 30 s, nothing moves), see the first approver's fire refused, and fire it as the second | A hazardous request is never one step: approval arms it, fresh proof fires it |
| [ex2-checked-at-the-moment](ex2-checked-at-the-moment/) | Put a picker near the robot before arming, lose the scanner reading before firing, watch a drive turn hazardous, and let an armed lift lapse | Preconditions read at arming and again at firing; `riskWhen`; miss the window and it expires |
| [ex3-stop-always-works](ex3-stop-always-works/) | Press `POST /heart/v1/tending/stop` while the order runner drives: no approval, the robot goes home, automatic action is refused until a person starts it again | Stop always works; it stops automatic action, not the machine; resuming is destructive |

All three use only Python 3 and `curl`, with the simulator in `../../warehouseRobotSimulator/`. Do Example 1 before
Example 2 (Example 2 uses its `hold-control.py`). Each one starts a fresh robot in a scratch folder,
`/tmp/heart-e22`, and the simulator runs with `--no-monitor`: everything stays on `127.0.0.1`, and no AI model is
used. The simulator is a demonstration only: it is not safety equipment and must never be connected to a real
machine.
