# S2-E10: Fault Codes and Signal Tables: One Meaning on Every Product

You'll look fault codes up in the standard's own list, watch the episode's water pump station report its faults in
standard codes only, and draft, decide and seal a signal table with the standard's generator.

| Example | What you'll see |
|---|---|
| [ex1-look-up-a-code](ex1-look-up-a-code/) | Look a code up by name (`sensors.drift`), by H-number (`H-04002`) or by area, see how the H-number is built, and see that an event type such as `system.started` is not a fault code |
| [ex2-pump-station-faults](ex2-pump-station-faults/) | The pump station simulator with a stuck sump sensor and a hot motor: standard codes only, `"quality": "bad"` on the frozen reading, HEART warning at 100 °C before the PLC's own trip at 120 °C, codes public and explanations for the owner, every change refused |
| [ex3-draft-a-signal-table](ex3-draft-a-signal-table/) | `heart_signals.py` drafts a signal table from a register map: nothing writable, the trip marked safety. It refuses to seal until a person decides every draft, then exports it |

All three use only Python 3 (and `curl` for Example 2), with files and a simulator from this repository. Do
Example 1 first: Example 2 uses its `faultcode.py`. Everything runs on `127.0.0.1`: nothing leaves your machine.
