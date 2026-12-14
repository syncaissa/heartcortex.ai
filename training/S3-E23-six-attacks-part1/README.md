# S3-E23: Six Attacks With No Bug, Part 1

**Try it yourself:** play the attacker. You hand your own HEART's owner key to an "AI agent" and watch every way it
tries to force a change get refused; you try to approve a waiting physical change with the key on a simulated
birdhouse camera, then do it the one way that works; and you see why standing orders are strict to grant and easy
to remove.

| Example | What you'll see | Attack |
|---|---|---|
| [ex1-agent-with-your-key](ex1-agent-with-your-key/) | On a fresh my-heart with `HEART_LIFECYCLE=1`, `agent.py` holds the owner key: it passes the key check, but a force restart gets `403 presence-required`, a proof for another digest `403 presence-invalid`, and even the right digest with a self-made proof is refused. Nothing ran | S1 |
| [ex2-the-door-waits](ex2-the-door-waits/) | The birdhouse camera's IR light is physical, so a change waits. Approving with the key: `403 presence-required`; with a made-up proof: `403 presence-invalid`; deny needs no proof; the button at the box approves | S1 |
| [ex3-standing-orders](ex3-standing-orders/) | Adding a Playbook over the network is refused; lowering the autonomy ceiling to 2 is Stop, at once; raising it again waits for a person. Then the reference Core's test "an AI cannot adopt a Playbook" | S2 |

Example 1 builds on your `my-heart` folder from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) and works from a fresh one.
Examples 2 and 3 run the repository's birdhouse simulator with `--no-monitor`; Example 3 uses Example 2's
`brief.py`. You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Everything runs on `127.0.0.1`:
nothing leaves your machine, and no AI model is used (the "agent" is a plain script).

Two of the other four attacks have hands-on examples in earlier episodes: S5, a replayed MQTT command in [S2-E14 Example 2](../S2-E14-connect-mqtt-line-claiming/ex2-replayed-command/),
and S6, the heart-rate guess against a plain hash, in [S3-E18 Example 1](../S3-E18-valve-receipts/ex1-plain-hash-leak/).
