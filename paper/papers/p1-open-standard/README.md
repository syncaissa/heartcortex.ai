# P1: HEART-CORTEX: an open standard architecture for embedded AI

| File | What |
|---|---|
| `p1-open-standard.tex`, `p1-open-standard.pdf` | the paper |
| `p1-open-standard.docx` | Word version |
| `p1-open-standard-blogger.html` | one self-contained HTML block for a blog post |
| `web-figures/` | the figures as PNG (used by the Word and HTML versions) |

Evidence: `paper/architecture/` and the paths the paper names. Shared look, the series box, the overview section and the
bibliography entries of the companion papers and the repository: `../shared/`. Figures come from `paper/main-paper/`.

Build: `cd paper/papers/p1-open-standard && latexmk -pdf p1-open-standard.tex`; Word and HTML:
`python3 paper/main-paper/make_word_html.py paper/papers/p1-open-standard/p1-open-standard.tex` (from the repository root).
