# S3-E16: Promised Level, Current Level

**Try it yourself:** see the two numbers the episode keeps apart. A level on a box is a promise; what matters at
two in the morning is what the system can do now. You read both from a running system, press Stop and watch the
current level fall while the promise stays, find that only a person can raise it again, and then look up the rules
in the standard and the reference Core.

These examples use the **online shop simulator**, the same shop server as the episode's night story: it promises
A4 and has three adopted Playbooks. Your `my-heart` program from
[S1-E05](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) promises A1 and never acts on its own, so
its current level has nothing to fall from; the shop shows the idea more clearly.

| Example | What you'll see | Episode idea |
|---|---|---|
| [ex1-promised-and-current](ex1-promised-and-current/) | The Card promises A4; the owner's Pulse says `current` 4; `levels.py` prints promise, ceiling, current, `limitedBy` and mode side by side. At A4 the mode is `act`, and a stuck worker is restarted by its Playbook | Promised vs current; the funnel; the mode follows |
| [ex2-stop-and-start-again](ex2-stop-and-start-again/) | Stop with the owner key: current A2, `limitedBy: stopped`, mode `observe`, the Playbook refused and the problem escalated. Raising `max` back to 4 with the key alone: `403 presence-required`; with a person at the server: back to `act` | Lowering needs no approval; raising needs a person |
| [ex3-look-it-up](ex3-look-it-up/) | The six `limitedBy` reasons in the Pulse schema, the medical ceilings in the profiles, the funnel and the mode in the reference Core, and the gate's one line: allowlisted **and** level 5 | Checkable, not just a label |

You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. The simulator runs with `--no-monitor` and on
`127.0.0.1`: nothing leaves your machine, and no AI model is used.
