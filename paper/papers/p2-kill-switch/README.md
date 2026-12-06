# P2: A machine-checked kill switch for AI in devices: Lease, Cut and Lift

| File | What |
|---|---|
| `p2-kill-switch.tex`, `p2-kill-switch.pdf` | the paper |
| `p2-kill-switch.docx` | Word version |
| `p2-kill-switch-blogger.html` | one self-contained HTML block for a blog post |
| `web-figures/` | the figures as PNG (used by the Word and HTML versions) |

Evidence: `paper/kill-switch/` and the paths the paper names. Shared look, the series box, the overview section and the
bibliography entries of the companion papers and the repository: `../shared/`. Figures come from `paper/main-paper/`.

Build: `cd paper/papers/p2-kill-switch && latexmk -pdf p2-kill-switch.tex`; Word and HTML:
`python3 paper/main-paper/make_word_html.py paper/papers/p2-kill-switch/p2-kill-switch.tex` (from the repository root).
