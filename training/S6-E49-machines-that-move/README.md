# S6-E49: Machines That Move

**Try it yourself:** drive the simulated warehouse robot by hand and lose the Wi-Fi, run the book's pallet order as
a mission while a picker walks in, and watch the simulated Mars rover refuse a late drive and work alone between
passes.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-wifi-fails-teleop](ex1-wifi-fails-teleop/) | Run `teleop.py` as the remote operator on a 0.5 s lease; it stops renewing and holds back one drive command; then reclaim the robot on its pendant | Control is a lease that runs out into the Card's link-loss policy; late is refused; the person at the machine always wins |
| [ex2-mission-branch-dock](ex2-mission-branch-dock/) | Upload ORD-0015 (aisle 3, lift, dock), approve it once, simulate it, start it; put a picker 2 m away and approve the lift with two people | A mission is approved once; a hazardous step still waits for its people; preconditions are read live; `branch:dock` |
| [ex3-rover-late-command](ex3-rover-late-command/) | Run the rover's staged day (five minutes) and read its log | `409 expired` across a light delay; a timeline that goes on with no contact; a remote lease that runs out into hold |

All three use the repository's simulators, [`warehouseRobotSimulator/`](../../warehouseRobotSimulator/README.md) and
[`roverSimulator/`](../../roverSimulator/README.md), with `--no-monitor`, in a scratch folder of your own, and stop
them at the end. You need Python 3.8 or newer (3.9 for the rover) and `curl`, on Linux, macOS or WSL. Nothing here
contacts the internet, no AI model is used, and there is no robot or rover: they are demonstrations, not safety
equipment.

These examples don't change your `my-heart` folder: the Python template has no `authority` or `mission` module, and
this episode is about the machine modules that the two simulators implement.

Episode: S6-E49, *Machines That Move* (HEART-CORTEX training series). Source: Chapter 24 of the book, and the case
studies [`guides/Warehouse-Robot.md`](../../guides/Warehouse-Robot.md) and [`guides/Rover.md`](../../guides/Rover.md).
