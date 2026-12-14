# S2-E14: Five Ways to Connect, Part 2: MQTT, the HEART Line, Logging In and Claiming

**Try it yourself:** see how a caller logs in to a small device, why a recorded command is worthless, and what is
built and what is only specified. You watch your own HEART make an owner key and keep only its hash, play a replay
attack on a signed MQTT command without a broker, and read the honesty line straight from the rule register.

| Example | What you'll see | Episode idea |
|---|---|---|
| [ex1-owner-key](ex1-owner-key/) | A fresh my-heart with `HEART_LIFECYCLE=1` shows its owner key once, keeps only its SHA-256, answers the owner and refuses anyone else with 401, never shows the key again after a restart, and stops the old key at once when you replace it | The owner key: seven rules |
| [ex2-replayed-command](ex2-replayed-command/) | `command.py` builds "start conveyor" with its five `heart-sig` claims, a device runs it once, then refuses the replay (ID seen), the late replay (expired) and a changed copy (hash mismatch) | Every MQTT command is signed |
| [ex3-built-or-specified](ex3-built-or-specified/) | `rules.py` reads the HC rule register: the MQTT command rules are `specified`, the owner key and the CPace claim's lockout are `built`, each with its test and evidence | Built vs specified |

Example 1 builds on your `my-heart` folder from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) and works from a fresh one. Examples
2 and 3 need nothing but this repository. You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing
here contacts the internet, needs a broker or hardware, or uses an AI model.

The HEART Line bridge, the episode's fifth connection, has its own hands-on examples in
[S2-E12](../S2-E12-heart-basic-smallest-device/). Tokens, DPoP and the CPace claim live in the reference daemon in
Rust; these examples stay with Python and `curl`.
