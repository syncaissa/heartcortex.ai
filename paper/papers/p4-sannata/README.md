# P4: SANNATA: bounding the mass silencing of AI in device fleets

| File | What |
|---|---|
| `p4-sannata.tex`, `p4-sannata.pdf` | the paper |
| `p4-sannata.docx` | Word version |
| `p4-sannata-blogger.html` | one self-contained HTML block for a blog post |
| `web-figures/` | the figures as PNG (used by the Word and HTML versions) |

Evidence: `paper/sannata/` and the paths the paper names. Shared look, the series box, the overview section and the
bibliography entries of the companion papers and the repository: `../shared/`. Figures come from `paper/main-paper/`.

Build: `cd paper/papers/p4-sannata && latexmk -pdf p4-sannata.tex`; Word and HTML:
`python3 paper/main-paper/make_word_html.py paper/papers/p4-sannata/p4-sannata.tex` (from the repository root).
