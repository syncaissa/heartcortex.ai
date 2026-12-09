# The book and its evidence

One repository holds the book and every piece of evidence it rests on. The evidence is gathered by topic:

| Folder | Topic |
|---|---|
| `main-paper/` | The main paper (technical report): `HEART-Embedded-Systems-Paper.tex` and `.pdf`, and its figures (system diagram, three flow charts with `flow-common.tex`, Docker screenshots) |
| `papers/` | The four papers P1-P4 (each with PDF, Word and blog HTML), and `shared/` (their common style, overview section and bibliography entries) |
| `architecture/` | One standard for AI in any device |
| `kill-switch/` | Lease, Cut, Lift: stopping an AI, proved |
| `sannata/` | SANNATA: Silencing of All Neural Networks And Thinking Agents, and its bound |
| `red-team/` | AI attackers against the kill switch, measured |
| `shared/` | `numbers.tex` (generated), `references.bib`, `figures/` |

**Corrections** to the published papers are in [`CORRECTIONS.md`](CORRECTIONS.md); the papers' own files are not changed.

Each topic's `README.md` lists its questions, how each is checked (the script) and where the result is.

**Rules.**
- Results are never copied here. They stay in `test-results/`, `TEST-RESULTS.md`, `heart-core-rs/formal/results/` and
  `redteam/results/<configuration>/`; documents point at them.
- Every number a document prints comes from `shared/numbers.tex`, which `make-numbers.py` writes from those files.
  Never type a result by hand: `python3 paper/make-numbers.py`.
- The red-team episode archives are too big for git (over 100 MB): they are release downloads, with their SHA-256 in
  `redteam/results/`.
