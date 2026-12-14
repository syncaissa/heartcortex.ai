# S2-E07: Antaryami and Tending: Knowing, Then Caring

**Try it yourself:** see that your HEART's Pulse answers HTTP 200 even while the product is failing, and probe it
the right way; be the watcher that declares a Flatline when the Pulse stops; and follow the book's thermostat from
its Card to an escalated alarm, with its plain-words explanation and its evidence.

Examples 1 and 2 start from a **fresh my-heart**: the Python template copied by
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s `start.sh`. If you already have
`~/my-heart` and want to keep it, use another folder name (for example `~/my-heart-e07`) wherever `~/my-heart` appears.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-pulse-always-200](ex1-pulse-always-200/) | Break your HEART's main job, see the Pulse still answer 200 with `failing` in the body, and run a probe that reads the body | "The Pulse always answers 200", and the Kubernetes probe trap |
| [ex2-flatline-watcher](ex2-flatline-watcher/) | Run a small watcher beside your HEART, stop the HEART, and see the watcher raise `system.flatline` under its own name | The Flatline: three intervals of silence, on the consumer's clock, from arrival |
| [ex3-thermostat-escalates](ex3-thermostat-escalates/) | Run the thermostat simulator with a boiler lockout, and read its Card, its Pulse, its alarm and the Rhythm event behind it | The thermostat, from Card to escalation; evidence you can audit |

You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing here contacts the internet: the template's
`MONITOR` is off, the simulator runs with `--no-monitor`, and no AI model is used.
