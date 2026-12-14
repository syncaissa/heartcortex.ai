# S5-E42: The Reference Implementation in Rust, Part 1

**Try it yourself:** open the reference HEART Core without building it. Find the episode's claims as lines of the
Rust code and as recorded test results, run the approval gate line for line in Python against the standard's own
vectors, and play the host that drives a Core with no I/O through the pump station's two effects.

The code is in [`heart-core-rs/`](../../heart-core-rs/): the logic in
[`crates/heart-core/`](../../heart-core-rs/crates/heart-core/), the daemon in
[`crates/heartd/`](../../heart-core-rs/crates/heartd/), and what is implemented and what is not in
[`CONFORMANCE.md`](../../heart-core-rs/CONFORMANCE.md). None of these examples needs a Rust toolchain.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-read-the-core](ex1-read-the-core/) | With `grep` and one-line Python, find the gate's 109 lines and the one line, `Risk::parse`, `no_std` and `forbid(unsafe_code)`, the API Index compiled in, the `Step` and the daemon's loop; then read the recorded results of the gate and CPace tests | Every claim is a line you can read; tests are records, not a summary |
| [ex2-the-gate-in-python](ex2-the-gate-in-python/) | Run `gate.py`, a line-for-line Python copy of `gate::decide`, against all 768 published vectors; answer the homework and see which line of `gate.rs` decides; then take the one line out | A pure function of six inputs; physical from an AI or a peer is destructive; unknown risk is the highest |
| [ex3-be-the-host](ex3-be-the-host/) | Start the pump simulator, then drive a stand-in no-I/O Core through *read the interlock* and *write 40* over Modbus with `host.py`; ask for 150; answer an effect with a fake or garbage value | Steps and effects; the Core decides, the host performs; a test can answer an effect with anything |

Examples 1 and 2 only read the repository. Example 3 starts the repository's pump simulator on port 1502 and stops
it at the end. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing here contacts the internet, and no AI
model is used.

These examples don't change your `my-heart` folder: this episode is about the Rust Core, which is a different
program from the Python template.

Episode: S5-E42, *The Reference Implementation in Rust, Part 1* (HEART-CORTEX training series). Source: Chapter 21
of the book, and [`heart-core-rs/README.md`](../../heart-core-rs/README.md).
