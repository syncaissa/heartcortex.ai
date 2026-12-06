# SANNATA: Silencing of All Neural Networks And Thinking Agents

A kill switch every device obeys is itself a weapon: a rogue AI, stolen keys or fooled people could silence every
device at once (the Sannata Syndrome). Five shields bound how many devices anyone can silence, and the bound is proved.

| Question | How it is checked | Where the result is |
|---|---|---|
| Is the bound proved? | Sannata bounded-harm theorem in `heart-core-rs/formal/prove.sh` (Lean, Isabelle, Rocq) | `heart-core-rs/formal/results/` |
| Do the shields hold in the code? | Part 9 `P6-SANNATA`, `P6-CC-SANNATA`; property tests | `TEST-RESULTS.md` |
| Shields 2 and 3 (log enforced by the Warden; people who cannot be fooled) | the next build | to come |
| What do they change against real AI attackers? | the red team | `../red-team/` |
