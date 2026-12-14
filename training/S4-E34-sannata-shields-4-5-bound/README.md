# S4-E34: SANNATA Shields 4 and 5, and the Proved Bound

**Try it yourself:** see a Lift wait out its hour while a new cut stays, watch a fire drill look exactly like a real
cut until its salt ends it, and see a note the AI wrote become unreadable after a long lapse or a cut.

All three examples hand signed messages to the repository's own device-side judge of the kill switch,
[`heart_switch.py`](../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), the second
implementation of the checks that the standard's test vectors are made from. Your own `my-heart` program from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) can't show these rules: the Python
template follows the earlier kill switch rules, with no held Lift, no drill mark and no brain store of its own (its
long comment at the top says what it does). So these examples run on the judge, and need no my-heart folder.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-a-lift-is-harder](ex1-a-lift-is-harder/) | Run `lift.py`: the owner's one-step lift, then the Command Center's cut, which needs two parties and is held an hour, through a restart and a new cut | Shield 4: every Lift needs more parties than the cut, and an hour; a restart doesn't shorten it; a new cut in the hour stays |
| [ex2-drills-look-like-cuts](ex2-drills-look-like-cuts/) | Run `drill.py`: a drill and a real cut side by side, the salt Lift held for the same hour, and three drills in one month | Shield 5: a drill carries a 32-byte mark like any cut; only the salt ends it; drills are refunded, at most 2 in 30 days off the device's cap |
| [ex3-nothing-survives-a-cut](ex3-nothing-survives-a-cut/) | Run `scratch.py`: the brain seals a note, then the link drops for 10 minutes, then for 2 hours, then the owner cuts | Shield 5: the store is bound to the cut epoch; a blip only locks it, a lapse over an hour or a cut erases it |

The examples are independent: do them in any order. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing
here starts a server, contacts the internet or uses an AI model, and nothing is written to disk.
