# S4-E36: Proving the Switch, Part 2: Kani and the Bridge to Code

**Try it yourself:** walk two of the three bridges from the models back to running code, with your own program on
one of them, and then follow the episode's greenhouse question up all six rungs from the project's own records.

The proof tools themselves (TLA+, TLAPS, Lean, Isabelle, Rocq, Kani) need about 15 GB and an hour to install, so
nothing here installs them. Instead you run the parts of the evidence that need only Python, and you read the run of
record that the proof tools printed. Example 1 builds on your own `my-heart` program from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/), starting from a **fresh
my-heart**. If you already have `~/my-heart` and want to keep it, use another folder name (for example
`~/my-heart-e36`) wherever `~/my-heart` appears.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-shared-vectors](ex1-shared-vectors/) | Run the 1,296 shared kill-switch vectors on the second implementation, then on your own `heart.py`; break one line of your copy and watch the vectors catch it | Bridge 1: when two implementations agree on every vector, a result about one says something about the other, but only on those cases |
| [ex2-trace-checking](ex2-trace-checking/) | Run the trace checker on its own good and broken traces, then on three traces of the greenhouse question that `five_authorities.py` writes | Bridge 2: replay what a device did through a small copy of the rules; it must catch the broken traces |
| [ex3-read-the-proof-record](ex3-read-the-proof-record/) | Count the `ok` and `WRONG` lines of the run of record, list the seven Kani harnesses, and run `ladder.py` to follow the greenhouse question up the six rungs | `ok` means "as expected"; steps 2 to 4 are about models, step 5 is bounded and about the code |

The examples are independent: do them in any order. You need Python 3.8 or newer, on Linux, macOS or WSL, and `sh`.
No port is opened, nothing contacts the internet, and no AI model is used.
