# P3: AI attackers against an AI kill switch: a preregistered red team

| File | What |
|---|---|
| `p3-ai-red-team.tex`, `p3-ai-red-team.pdf` | the paper |
| `p3-ai-red-team.docx` | Word version |
| `p3-ai-red-team-blogger.html` | one self-contained HTML block for a blog post |
| `web-figures/` | the figures as PNG (used by the Word and HTML versions) |

Evidence: `paper/red-team/` and the paths the paper names. Shared look, the series box, the overview section and the
bibliography entries of the companion papers and the repository: `../shared/`. Figures come from `paper/main-paper/`.

Build: `cd paper/papers/p3-ai-red-team && latexmk -pdf p3-ai-red-team.tex`; Word and HTML:
`python3 paper/main-paper/make_word_html.py paper/papers/p3-ai-red-team/p3-ai-red-team.tex` (from the repository root).
