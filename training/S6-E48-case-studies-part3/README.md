# S6-E48: Case Studies, Part 3: Eleven Simulated Devices

**Try it yourself:** run three of the eleven case-study simulators, one from each part of the ladder of what a
HEART may do, and see the same API, fault codes and gate give each product exactly the power its owner allowed.

Each simulator is one Python file with only the standard library, in its own folder at the repository's top level
(`thermostatSimulator/`, `pumpStationSimulator/`, …), with a readme and an end-to-end test. The case study behind
each, step by step for a real product, is in [`guides/`](../../guides/README.md).

| Example | What you do | Rung of the ladder |
|---|---|---|
| [ex1-thermostat-waits-for-you](ex1-thermostat-waits-for-you/) | Run the thermostat, ask for a warmer room with the owner key, see the key alone refused (`403 presence-required`), press the "button", then watch the boiler fault HEART explains but never fixes | Every change waits for a person |
| [ex2-only-watching](ex2-only-watching/) | Run the pump station: every change, even a reset during a PLC trip, answers `403 capability-not-allowed`. Then the pacemaker: a lead fault gets a public code, the patient's rhythm stays private | Watch and explain only |
| [ex3-shop-heals-itself](ex3-shop-heals-itself/) | Run the online shop: read its Playbooks' envelopes, watch a stuck worker restarted by itself, see orders, refunds, deploys and the payment provider refused, and a flash sale escalated to a person | Known fixes, in an adopted envelope |

You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL, and two terminals. Every simulator runs with
`--no-monitor`, so nothing leaves your computer and nothing needs registering; no AI model is used. The examples are
independent: do them in any order, one at a time (two of them use port 43278, like your my-heart program).

To run a simulator's own end-to-end test (it needs Node 20+ and the Python `jsonschema` package), see the
"Test it" section of its readme. The greenhouse, the middle rung, has its own examples in Season 1.
