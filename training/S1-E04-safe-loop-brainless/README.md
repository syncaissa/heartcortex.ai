# S1-E04: One Door, the Safe Loop and Brainless

Run a simulated greenhouse and watch its HEART walk the safe loop: it asks a (mock) brain for help, waits for you,
tries the change in small steps, and keeps it or puts the old value back by itself.

| Example | What you do | What it shows |
|---|---|---|
| [ex1-safe-loop-greenhouse](ex1-safe-loop-greenhouse/) | Watch a too-wet zone go through all eight steps, approve the change, and see it kept | Detect, consult through the Valve, a Proposal with no value to restore, a Trial in two steps, a learned Playbook that stays proposed |
| [ex2-core-checks-and-undoes](ex2-core-checks-and-undoes/) | Play the brain, send the greenhouse good and bad Proposals, then press Stop during a Trial | Models propose, the Core checks (in a fixed order); Stop undoes a running Trial with the value the Core read; the greenhouse keeps working with no brain asked |

Both examples need only Python 3 and `curl`, and run the greenhouse simulator with `--no-monitor`: nothing leaves
your computer. Each takes about two minutes.

**About the plan for this episode.** The episode also shows plain-language requests (`POST /heart/v1/ask`) and
their five outcomes on a pump station. No Python simulator in this repository serves `/heart/v1/ask` (only the Rust
Core `heartd` in `heart-core-rs/` does, and building it needs Rust), so these examples stay with the greenhouse. Full
Brainless (a lease that runs out, or a signed cut) needs the greenhouse's `--command-center` mode and a Command
Center: [Episode 2's examples](../S1-E02-stopping-an-ai-today/) run a small one and cut the brain. Example 2 here
shows the same three things the Core does in that moment, through Stop.
