# S4-E30: The HEART Warden: The Switch in Hardware

When the AI model runs on the machine itself, a software switch is a switch that the thing being switched can reach.
So the switch moves to a small, separate chip: the Warden. You'll run a model of its heartbeat and break it six ways,
hand leases to a judge set up as a Warden, and find which kill-switch class your own program takes.

| Example | What you'll see |
|---|---|
| [ex1-the-heartbeat](ex1-the-heartbeat/) | De-energize to trip: the AI computer's power holds only while the Warden toggles every 100 ms. Frozen high, frozen low, no power, a slow clock, a runaway loop or a Warden that decides to cut: two missed beats, and the power is off |
| [ex2-the-warden-checks-the-lease](ex2-the-warden-checks-the-lease/) | A KS-2 lease must name this Warden and answer its own fresh nonce, is counted for at most 300 s on the Warden's own counter while the host's clock stands still, and a forged lease only adds to a count |
| [ex3-which-class-is-yours](ex3-which-class-is-yours/) | Your `my-heart` program states KS-0: no Warden, because its brain is in the cloud. Put the model on board and see the class, the parts and the first cost estimate change; be unsure and take the higher class |

You need only Python 3.8 or newer, and for Example 3 your `my-heart` folder from
[S1-E05](../S1-E05-standard-in-one-picture/). Example 1 is a model of the circuit in HEART Warden 1.0, Section 4.
Example 2 runs the repository's own device-side kill switch judge,
[`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`](../../specification_heartcortex/Version1/tools/killswitch/).
Nothing opens a port, and nothing is sent anywhere.

The honesty line for this whole chapter: the hardware Warden is **specified, not built**. A software Warden is built
into the reference Core, and every test and simulator uses it. These examples show the rules, not a chip.
