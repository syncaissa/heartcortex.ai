# The four HEART-CORTEX papers

Four papers, each standing on its own and citing the other three, all resting on this one repository.

| Folder | Paper | Evidence |
|---|---|---|
| `p1-open-standard/` | P1: HEART-CORTEX: an open standard architecture for embedded AI | `paper/architecture/` |
| `p2-kill-switch/` | P2: A machine-checked kill switch for AI in devices: Lease, Cut and Lift | `paper/kill-switch/` |
| `p3-ai-red-team/` | P3: AI attackers against an AI kill switch: a preregistered red team | `paper/red-team/` |
| `p4-sannata/` | P4: SANNATA: bounding the mass silencing of AI in device fleets | `paper/sannata/` |

Each folder holds the paper's LaTeX source and PDF, a Word version and a blog-ready HTML version.

`shared/` holds what all four use: `heart-paper-style.tex` (the look, the title block, the series box, the disclaimer),
`heart-cortex-overview.tex` (the section "HEART-CORTEX: What It Is and Why It Is Needed"), `repo-bib.tex` and
`companions.tex` (the bibliography entries of this repository and of the four papers). Figures come from
`paper/main-paper/`, which also holds the full-length paper.
