# S6-E56: What 1.1 Adds, Part 4: Medical Robots, Versions and What Is Still Open

**Try it yourself:** read the two medical profiles and their rules from the repository's own files, see a robot's
button approve a person's own request but never another's, and check a HEART's `Heart-Version` header before you
rely on anything new in 1.1.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-two-medical-profiles](ex1-two-medical-profiles/) | Run `medical.py` on the `medical` and `medical-robot` profile files, the Card schema and the rule register; look up the arm-and-fire rules and their status | Two profiles (A2 and A3); two scales, never converted; *specified*, while the Core's fire rule is built |
| [ex2-a-button-is-not-a-person](ex2-a-button-is-not-a-person/) | On the warehouse robot simulator, press its button for the order runner's request, try a `device-button` approval over the network, then use the button for a person's own claim and a passkey stand-in for the runner's | A button proves that someone is there, not who, and binds nothing to the digest |
| [ex3-check-the-version-header](ex3-check-the-version-header/) | Read `Heart-Version` from your `my-heart` program, see `501` for an operation it does not offer, and run `rely.py`, a client that checks the header before relying on 1.1 | One path `/heart/v1`; no fallback; the client's one new duty |

The medical profiles are specified, not built: no medical simulator exists, so nothing here runs a medical device.
Example 2 uses the nearest built mechanism, the same button rule of Part 6 on the warehouse robot simulator.

Example 1 only reads files. Example 2 starts the warehouse robot simulator on its port 43282, with `--no-monitor`,
and stops it at the end. Example 3 runs the `my-heart` program from
[S1-E05](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) on port 43278. You need Python 3.8 or newer
and `curl`, on Linux, macOS or WSL. Nothing here contacts the internet, and no AI model is used.

Episode: S6-E56, *What 1.1 Adds, Part 4: Medical Robots, Versions and What Is Still Open* (HEART-CORTEX training
series). Source: Chapter 27 of the book, and
[`HEART-Medical-Robots-1.1.md`](../../specification_heartcortex/Version1/HEART-Medical-Robots-1.1.md) and
[Part 4, Section 4.1](../../specification_heartcortex/Version1/HEART-Part-4-Connections-1.0.md) of the standard.
