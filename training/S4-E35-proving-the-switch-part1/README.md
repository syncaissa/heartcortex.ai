# S4-E35: Proving the Switch, Part 1: TLA+, TLAPS, Lean, Isabelle and Rocq

**Try it yourself:** check every state of the device cap's small world and watch each mutation fail with a
counterexample, see how every check in the repository is kept honest by a twin that must fail, and count the proof
record yourself.

The episode is about formal models, not about a running program, so these examples do not use your `my-heart`
folder. They read the repository's own models, configurations and results in
[`heart-core-rs/formal/`](../../heart-core-rs/formal/). The real tools (TLC, TLAPS, Lean, Isabelle, Rocq) are a
large install; nothing here needs them. Example 1 brings a small model checker in plain Python that reads the same
configuration files TLC reads.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-every-state-small-world](ex1-every-state-small-world/) | Run `devicecap.py` on the repository's `DeviceCap-*.cfg`: the design passes with 34,776 distinct states, and each mutation fails with its counterexample; check your homework; make the world one tick longer | Model checking visits every state of a small world; a mutation must fail |
| [ex2-a-checker-that-can-fail](ex2-a-checker-that-can-fail/) | Read the toy switch and its broken twin, the kept Zenon bug, and run the trace checker on two traces you break yourself | A checker that cannot fail proves nothing |
| [ex3-read-the-record](ex3-read-the-record/) | Run `tally.py` over the run of record, measure the Isabelle and Rocq proofs, and search for skipped proofs | 123 configurations, 5,246 obligations, 482 theorems: what "proved" covers |

The examples are independent: do them in any order. You need Python 3.8 or newer, on Linux, macOS or WSL. Nothing
here contacts the internet, starts a server or uses an AI model.
