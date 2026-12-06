# Kill switch: Lease, Cut, Lift

A lease that runs out by itself, plus cut and lift, keeps harm bounded under stated faults (lost network, clock
jumps, stolen keys, a rogue Command Center). It is proved in four proof systems and tied to the running code.

| Question | How it is checked | Where the result is |
|---|---|---|
| Is the design proved? | `heart-core-rs/formal/prove.sh` (TLAPS, Lean, Isabelle, Rocq) | `heart-core-rs/formal/results/` |
| Does the code do what the proofs say? | `cargo test -p heart-core --test vectors`; the second implementation | `TEST-RESULTS.md` |
| How fast is a cut, and a lapse, on real hardware? | hardware timing runs | to come |
