#!/usr/bin/env python3
"""Builds the Word and the Blogger-ready HTML versions of the paper from its LaTeX source.

    python3 paper/main-paper/make_word_html.py                          # the main paper
    python3 paper/main-paper/make_word_html.py PATH/TO/pN-name.tex      # one of the four papers (shared style)

Needs: pdflatex and pdftocairo (TeX Live, poppler), and pandoc (pip install --user pypandoc_binary). Run it after
the PDF is built (it reads HEART-Embedded-Systems-Paper.aux for figure, table and algorithm numbers).

Writes, next to the paper:
  HEART-Embedded-Systems-Paper.docx        Word: A4, the paper's margins, title block, running header, "x of N" footer
  HEART-Embedded-Systems-Paper-blogger.html one self-contained block of HTML for a Blogger post: its own scoped styles,
                                            every figure embedded, equations as MathML (no script needed)
  web-figures/                             the figures as PNG (used by both)
"""
import base64, os, pathlib, re, shutil, subprocess, sys, tempfile

MAINDIR = pathlib.Path(__file__).resolve().parent
TEX = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else MAINDIR / "HEART-Embedded-Systems-Paper.tex"
HERE, STEM = TEX.parent, TEX.stem
AUX = HERE / f"{STEM}.aux"
FIG = HERE / "web-figures"
DOCX = HERE / f"{STEM}.docx"
HTML = HERE / f"{STEM}-blogger.html"
try:
    import pypandoc
    PANDOC = pypandoc.get_pandoc_path()
except Exception:  # noqa: BLE001
    PANDOC = shutil.which("pandoc") or sys.exit("pandoc not found: pip install --user pypandoc_binary")

src = TEX.read_text()
pre, body = src.split("\\begin{document}", 1)
body = body.split("\\end{document}")[0]

# ---------------------------------------------------------------- the four papers: flatten the shared parts
PAPER = None
if "\\input{../shared/heart-paper-style}" in pre:
    SHARED = HERE.parent / "shared"
    style = (SHARED / "heart-paper-style.tex").read_text()
    pre = pre.replace("\\input{../shared/heart-paper-style}", style)
    for name in ("heart-cortex-overview", "repo-bib", "companions"):
        body = body.replace(f"\\input{{../shared/{name}}}", (SHARED / f"{name}.tex").read_text())
    num = int(re.search(r"\\series\{(\d)\}", body).group(1))
    body = re.sub(r"\\ifnum\\thispaper=(\d)\\else\n(.*?)\n\\fi", lambda m: "" if int(m.group(1)) == num else m.group(2), body, flags=re.S)
    body = re.sub(r"\\companion\{(\d)\}", lambda m: "this paper" if int(m.group(1)) == num else f"\\citet{{patilP{m.group(1)}}}", body)
    m = re.search(r"\\papertitle\{(.*?)\}\{(.*?)\}\{(.*?)\}\s*\n", body, re.S)
    PAPER = [re.sub(r"\s+", " ", re.sub(r"\\\\(\[[^\]]*\])?", " ", g)).replace("\\&", "&").strip() for g in m.groups()]
    body = body[:m.start()] + body[m.end():]
    PAPERURL = "https://github.com/syncaissa/heartcortex.ai/blob/main/paper/papers/%s/%s.pdf"
    DIRS = {1: "p1-open-standard", 2: "p2-kill-switch", 3: "p3-ai-red-team", 4: "p4-sannata"}
    rows = [(1, "An open standard architecture for embedded AI: what every device says and how AI is gated"),
            (2, "A machine-checked kill switch for AI in devices: Lease, Cut and Lift"),
            (3, "AI attackers against an AI kill switch: a preregistered red team"),
            (4, "SANNATA: bounding the mass silencing of AI in device fleets")]
    series = ("\\begin{tcolorbox}[series]\n\\textbf{The HEART-CORTEX papers.} This paper is one of four that together describe "
              "HEART-CORTEX, an open standard for AI inside devices, with a kill switch every device obeys. All four share one "
              "public repository: the standard, the reference implementation, the proofs, the red-team harness and every result "
              "(\\citealp{heartrepo}).\n\\begin{itemize}\n" +
              "\n".join("\\item \\textbf{P%d}: \\href{%s}{%s} (%s)" % (i, PAPERURL % (DIRS[i], DIRS[i]), t, "this paper" if i == num else "\\citet{patilP%d}" % i) for i, t in rows) +
              "\n\\end{itemize}\n\\end{tcolorbox}")
    body = body.replace(f"\\series{{{num}}}", series)
    disc = re.search(r"(\\textbf\{Disclaimer\.\}.*?)\n\\end\{tcolorbox\}", style, re.S).group(1)
    body = body.replace("\\disclaimer", "\\begin{tcolorbox}[disclaimer]\n" + disc + "\n\\end{tcolorbox}")

# ---------------------------------------------------------------- numbers from the LaTeX run
labels = {}
for m in re.finditer(r"\\newlabel\{([^}]*)\}\{\{([^}]*)\}\{([^}]*)\}", AUX.read_text()):
    labels[m.group(1)] = m.group(2)


def run(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"failed: {' '.join(map(str, cmd))}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")


# ---------------------------------------------------------------- figures as PNG
FIG.mkdir(exist_ok=True)
DPI = "170"


def pdf_to_png(pdf, name):
    out = FIG / name
    run("pdftocairo", "-png", "-r", DPI, "-singlefile", str(pdf), str(out))
    return f"web-figures/{name}.png"


standalone_pre = re.sub(r"\\documentclass(\[[^\]]*\])?\{article\}", r"\\documentclass[border=6pt,varwidth=16cm]{standalone}", pre)
standalone_pre = re.sub(r"\\usepackage(\[[^\]]*\])?\{(geometry|fancyhdr|lastpage|hyperref)\}.*\n", "", standalone_pre)
standalone_pre = re.sub(r"\\hypersetup\{.*\n", "", standalone_pre)
standalone_pre = re.sub(r"\\pagestyle\{fancy\}.*\n|\\fancy[a-z]*(\[[^\]]*\])?\{.*\n|\\renewcommand\{\\headrulewidth\}.*\n|\\fancypagestyle.*\n", "", standalone_pre)


def tex_to_png(snippet, name):
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "s.tex").write_text(standalone_pre + "\\begin{document}\n" + snippet + "\n\\end{document}\n")
        run("pdflatex", "-interaction=nonstopmode", "s.tex", cwd=d)
        return pdf_to_png(pathlib.Path(d) / "s.pdf", name)


# the figure PDFs and screenshots
def repl_graphics(m):
    name = m.group(2)
    stem = pathlib.Path(name).stem
    src_ = HERE / name if (HERE / name).exists() else MAINDIR / name
    if name.endswith(".pdf"):
        png = pdf_to_png(src_, stem)
    else:
        shutil.copy(src_, FIG / name)
        png = f"web-figures/{name}"
    return f"\\includegraphics{{{png}}}"


body = re.sub(r"\\includegraphics(\[[^\]]*\])?\{([^}]*)\}", repl_graphics, body)

# the two TikZ drawings
n = 0


def repl_tikz(m):
    global n
    n += 1
    return f"\\includegraphics{{{tex_to_png(m.group(0), f'diagram-{n}')}}}"


body = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", repl_tikz, body, flags=re.S)

# the algorithm: drawn as an image, its caption kept as text
def repl_alg(m):
    block = m.group(0)
    cap = re.search(r"\\caption\{(.*?)\}\\label\{([^}]*)\}", block)
    inner = re.search(r"\\begin\{algorithmic\}.*?\\end\{algorithmic\}", block, re.S).group(0)
    png = tex_to_png("\\begin{minipage}{15cm}\n" + inner + "\n\\end{minipage}", "algorithm-1")
    return (f"\\begin{{figure}}\n\\includegraphics{{{png}}}\n\\caption{{Algorithm {labels.get(cap.group(2), '1')}: "
            f"{cap.group(1)}}}\\label{{{cap.group(2)}}}\n\\end{{figure}}")


body = re.sub(r"\\begin\{algorithm\}.*?\\end\{algorithm\}", repl_alg, body, flags=re.S)

# ---------------------------------------------------------------- cross-references: the paper's own numbers
body = re.sub(r"\\ref\{([^}]*)\}", lambda m: f"\\hyperlink{{{m.group(1)}}}{{{labels.get(m.group(1), '?')}}}", body)

# theorem-like numbers (within sections, as in the paper): propositions from their labels, definitions from position
prop_nums = [labels.get(k, "?") for k in re.findall(r"\\begin\{proposition\}(?:\[[^\]]*\])?\\label\{([^}]*)\}", body)]
def_nums, sec = [], 0
for m in re.finditer(r"\\section\{|\\section\[|\\begin\{definition\}", body):
    if m.group(0).startswith("\\section"):
        sec += 1; within = 0
    elif "definition" in m.group(0):
        within += 1; def_nums.append(f"{sec}.{within}")
# ---------------------------------------------------------------- captions with their numbers
def number_captions(env, word):
    global body

    def f(m):
        block = m.group(0)
        lab = re.search(r"\\label\{([^}]*)\}", block)
        if not lab or lab.group(1) not in labels:
            return block
        num = labels[lab.group(1)]
        if re.search(r"\\caption\{Algorithm ", block):
            return block
        return re.sub(r"\\caption\{", lambda _: f"\\caption{{{word} {num}: ", block, count=1)

    body = re.sub(r"\\begin\{" + env + r"\}.*?\\end\{" + env + r"\}", f, body, flags=re.S)


number_captions("figure", "Figure")
number_captions("table", "Table")

# ---------------------------------------------------------------- citations (natbib, author-year) and references
bib = {}
for m in re.finditer(r"\\bibitem\[([^\]]*)\]\{([^}]*)\}", body):
    lab = m.group(1)
    mm = re.match(r"(.*)\((\d{4}[a-z]?)\)\s*$", lab)
    bib[m.group(2)] = (mm.group(1).strip(), mm.group(2)) if mm else (lab, "")


def cite(m):
    kind, keys = m.group(1), [k.strip() for k in m.group(2).split(",")]
    if kind == "alp":
        return "; ".join(f"\\href{{#ref-{k}}}{{{bib[k][0]}, {bib[k][1]}}}" for k in keys)
    if kind == "t":
        return "; ".join(f"\\href{{#ref-{k}}}{{{bib[k][0]} ({bib[k][1]})}}" for k in keys)
    return "(" + "; ".join(f"\\href{{#ref-{k}}}{{{bib[k][0]}, {bib[k][1]}}}" for k in keys) + ")"


body = re.sub(r"\\cite(alp|p|t)?\{([^}]*)\}", cite, body)

bibblock = re.search(r"\\begin\{thebibliography\}\{[^}]*\}(.*?)\\end\{thebibliography\}", body, re.S)
items = re.findall(r"\\bibitem\[[^\]]*\]\{([^}]*)\}\s*(.*?)(?=\\bibitem|\Z)", bibblock.group(1), re.S)
refs = "\\section*{References}\n\n" + "\n\n".join(f"\\hypertarget{{ref-{k}}}{{}}{t.strip()}" for k, t in items)
body = body[:bibblock.start()] + refs + body[bibblock.end():]

# ---------------------------------------------------------------- small clean-ups pandoc needs
body = re.sub(r"\\begin\{center\}.*?\\end\{center\}", "", body, count=1, flags=re.S)  # the title block: added below
body = body.replace("\\begin{abstract}", "\\begin{abstractbox}\n\\textbf{Abstract}\n\n").replace("\\end{abstract}", "\\end{abstractbox}")
body = re.sub(r"\\begin\{tcolorbox\}\[[^\]]*\]", r"\\begin{greybox}", body, flags=re.S).replace("\\end{tcolorbox}", "\\end{greybox}")
body = re.sub(r"\\fbox\{(\\includegraphics\{[^}]*\})\}", r"\1", body)
for k in ("\\allowbreak", "\\vfill", "\\newpage", "\\phantomsection", "\\sloppy", "\\centering"):
    body = body.replace(k, "")
body = re.sub(r"\\pdfbookmark\[[^\]]*\]\{[^}]*\}\{[^}]*\}", "", body)
body = body.replace("\\begin{sloppypar}", "").replace("\\end{sloppypar}", "")
body = body.replace("\\textdegree", "°")
body = re.sub(r"\\textsc\{([^}]*)\}", lambda m: "\\textsc{" + m.group(1) + "}", body)
# math cannot hold \textsc for pandoc
body = re.sub(r"(\$[^$]*\$|\\begin\{equation\}.*?\\end\{equation\})",
              lambda m: m.group(0).replace("\\textsc{", "\\mathrm{"), body, flags=re.S)
# tabularx and >{...} column types: plain columns pandoc reads
def plain_cols(spec):
    spec = re.sub(r">\{[^{}]*(\{[^{}]*\}[^{}]*)*\}", "", spec)
    spec = re.sub(r"@\{[^}]*\}", "", spec)
    spec = re.sub(r"p\{[^}]*\}|m\{[^}]*\}|X", "l", spec)
    return spec


body = re.sub(r"\\begin\{tabularx\}\{[^}]*\}\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}",
              lambda m: "\\begin{tabular}{" + plain_cols(m.group(1)) + "}", body)
body = body.replace("\\end{tabularx}", "\\end{tabular}")
body = re.sub(r"\\begin\{tabular\}\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}",
              lambda m: "\\begin{tabular}{" + plain_cols(m.group(1)) + "}", body)

macros = "\n".join(l for l in pre.splitlines() if l.startswith(("\\newcommand{\\code}", "\\newcommand{\\HEART}", "\\newtheorem", "\\theoremstyle")))
pandoc_tex = "\\documentclass{article}\n" + macros + "\n\\begin{document}\n" + body + "\n\\end{document}\n"
work = HERE / ".pandoc-input.tex"
work.write_text(pandoc_tex)

TITLE = "HEART-CORTEX Embedded Systems: An Open Standard for Embedded AI, with a Kill Switch Every Device Obeys"
SUB1 = "HEART: Holistic Evolving AI for Reconnaissance & Tending"
SUB2 = "CORTEX: Control and Oversight of Reasoning, Trust and EXecution"
HEADER = "HEART-CORTEX Embedded Systems: An Open Standard for Embedded AI"
SUBLINES = [SUB1, SUB2]
if PAPER:
    TITLE, SUBLINES, HEADER = PAPER[0], [PAPER[1]], PAPER[2]
REPO = "https://github.com/syncaissa/heartcortex.ai"
AUTHOR, ORG, MAIL, WEB, DATE = "Milind K. Patil", "Syncaissa Systems Inc.", "syncaissa@outlook.com", "https://heartcortex.ai", "December 2026"

# ---------------------------------------------------------------- Word
import docx  # noqa: E402  (python-docx comes with pdf2docx)
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402

ref = HERE / ".reference.docx"
run(PANDOC, "-o", str(ref), "--print-default-data-file", "reference.docx")
r = docx.Document(str(ref))
FONT = "Latin Modern Roman"
for st in r.styles:
    try:
        if st.font is not None:
            st.font.name = FONT
            rpr = st.element.get_or_add_rPr()
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is None:
                fonts = OxmlElement("w:rFonts"); rpr.append(fonts)
            for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                fonts.set(qn(a), FONT)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
                if fonts.get(qn(a)) is not None:
                    del fonts.attrib[qn(a)]
            if st.font.color is not None and st.name.startswith(("Heading", "Title", "Subtitle")):
                st.font.color.rgb = RGBColor(0, 0, 0)
    except (AttributeError, ValueError):
        pass
sizes = {"Normal": 11, "Body Text": 11, "First Paragraph": 11, "Compact": 11, "Title": 17, "Subtitle": 12, "Author": 12,
         "Date": 12, "Heading 1": 14.4, "Heading 2": 12, "Heading 3": 11, "Caption": 10, "Table Caption": 10,
         "Image Caption": 10, "Block Text": 10, "Source Code": 9, "Abstract": 10, "Bibliography": 10}
for name, pt in sizes.items():
    try:
        r.styles[name].font.size = Pt(pt)
    except KeyError:
        pass
for name in ("Heading 1", "Heading 2", "Heading 3", "Title"):
    try:
        r.styles[name].font.bold = True
    except KeyError:
        pass
try:
    r.styles["Body Text"].paragraph_format.alignment = 3  # justified, as in the paper
    r.styles["First Paragraph"].paragraph_format.alignment = 3
except KeyError:
    pass
for s in r.sections:
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.54)
try:
    bt = r.styles["Block Text"]
    ppr = bt.element.get_or_add_pPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "EEF2FB")
    bdr = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "6"), ("w:color", "1F3A8A")):
            e.set(qn(k), v)
        bdr.append(e)
    ppr.append(bdr); ppr.append(shd)
    bt.font.italic = False
    bt.paragraph_format.left_indent = Cm(0.3); bt.paragraph_format.right_indent = Cm(0.3)
except KeyError:
    pass
r.save(str(ref))

docx_md = HERE / ".pandoc-docx.tex"
docx_tex = pandoc_tex
for env in ("keyinsight", "greybox"):
    docx_tex = docx_tex.replace("\\begin{" + env + "}", "\\begin{quote}").replace("\\end{" + env + "}", "\\end{quote}")
docx_tex = docx_tex.replace("\\begin{quote}\n\\textbf{Executive Summary.}", "\\begin{quote}\n\\textbf{Key Insight}\n\n\\textbf{Executive Summary.}")
docx_md.write_text(docx_tex)
run(PANDOC, str(docx_md), "-f", "latex", "-t", "docx", "--number-sections", "--reference-doc", str(ref),
    "--resource-path", str(HERE), "-o", str(DOCX))

d = docx.Document(str(DOCX))
# images no wider than the text
for shp in d.inline_shapes:
    maxw = Cm(15.9)
    if shp.width > maxw:
        h = int(shp.height * maxw / shp.width); shp.width, shp.height = maxw, h
# title block, as on the paper's first page
first = d.paragraphs[0]


def add_before(p, text, size, bold=False, mono=False, space=4):
    q = p.insert_paragraph_before()
    q.alignment = WD_ALIGN_PARAGRAPH.CENTER
    q.paragraph_format.space_after = Pt(space)
    run_ = q.add_run(text); run_.font.size = Pt(size); run_.bold = bold
    run_.font.name = "Latin Modern Mono" if mono else FONT
    return q


add_before(first, TITLE.upper(), 17, bold=True, space=10)
for i, line in enumerate(SUBLINES):
    add_before(first, line, 12, space=12 if i == len(SUBLINES) - 1 else 4)
add_before(first, AUTHOR, 12, space=0); add_before(first, ORG, 12, space=0)
add_before(first, MAIL, 12, mono=True, space=0); add_before(first, WEB, 12, mono=True, space=0)
add_before(first, "Code, proofs and data: " + REPO, 10, space=8)
add_before(first, DATE, 12, space=14)


def field(paragraph, instr):
    for kind, text in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
        rr = paragraph.add_run()
        if kind:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); rr._r.append(fc)
        elif text == instr:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = instr; rr._r.append(it)
        else:
            rr.text = text


for s in d.sections:
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.54)
    hp = s.header.paragraphs[0]; hp.text = HEADER
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for rr in hp.runs:
        rr.font.size = Pt(9); rr.font.name = FONT
    pPr = hp._p.get_or_add_pPr(); bdr = OxmlElement("w:pBdr"); b = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "000000")):
        b.set(qn(k), v)
    bdr.append(b); pPr.append(bdr)
    fp = s.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field(fp, "PAGE"); fp.add_run(" of "); field(fp, "NUMPAGES")
    for rr in fp.runs:
        rr.font.size = Pt(9); rr.font.name = FONT
# boxes: the Key Insight, the disclaimer and the abstract are custom-styled divs in pandoc's output
for p in d.paragraphs:
    if p.style.name in ("Key Insight", "keyinsight"):
        pass
pit, dit = iter(prop_nums), iter(def_nums)
for p in d.paragraphs:
    if p.runs and re.fullmatch(r"Proposition \d+", p.runs[0].text):
        p.runs[0].text = f"Proposition {next(pit)}"
    elif p.runs and re.fullmatch(r"Definition \d+", p.runs[0].text):
        p.runs[0].text = f"Definition {next(dit)}"
d.core_properties.title = TITLE; d.core_properties.author = AUTHOR
d.save(str(DOCX))

# ---------------------------------------------------------------- HTML for Blogger
frag = subprocess.run([PANDOC, str(work), "-f", "latex", "-t", "html5", "--mathml", "--number-sections",
                       "--resource-path", str(HERE)], capture_output=True, text=True).stdout


def embed(m):
    path = HERE / m.group(1)
    data = base64.b64encode(path.read_bytes()).decode()
    return f'src="data:image/png;base64,{data}"'


frag = re.sub(r'src="(web-figures/[^"]+)"', embed, frag)
it = iter(prop_nums); frag = re.sub(r"<strong>Proposition \d+</strong>", lambda m: f"<strong>Proposition {next(it)}</strong>", frag)
it = iter(def_nums); frag = re.sub(r"<strong>Definition \d+</strong>", lambda m: f"<strong>Definition {next(it)}</strong>", frag)
frag = re.sub(r'<span class="citation"[^>]*>(.*?)</span>', r"\1", frag, flags=re.S)
frag = frag.replace('class="keyinsight"', 'class="hc-keyinsight"').replace('class="greybox"', 'class="hc-greybox"')
frag = frag.replace('class="abstractbox"', 'class="hc-abstract"')
frag = re.sub(r'<div class="hc-keyinsight">', '<div class="hc-keyinsight"><div class="hc-ki-title">Key Insight</div>', frag)
frag = re.sub(r"<(div|section|h[1-6]|span|figure|table|a) ([^>]*?)id=\"([^\"]+)\"",
              lambda m: f'<{m.group(1)} {m.group(2)}id="hc-{m.group(3)}"', frag)
frag = re.sub(r'href="#([^"]+)"', r'href="#hc-\1"', frag)

CSS = """
@import url("https://cdn.jsdelivr.net/npm/computer-modern@0.1.2/cmu-serif.css");
@import url("https://cdn.jsdelivr.net/npm/computer-modern@0.1.2/cmu-typewriter-text.css");
.hc-paper{font-family:"Latin Modern Roman","CMU Serif","Computer Modern Serif",Cambria,Georgia,"Times New Roman",serif;
 font-size:17px;line-height:1.55;color:#111;max-width:46rem;margin:0 auto;text-align:justify;hyphens:auto;
 -webkit-hyphens:auto;overflow-wrap:break-word}
.hc-paper *{box-sizing:border-box}
.hc-paper .hc-title{text-align:center;margin:1.5rem 0 1.8rem}
.hc-paper .hc-title h1{font-size:1.55rem;line-height:1.3;font-weight:700;text-transform:uppercase;margin:0 0 .8rem;
 border:0;text-align:center;letter-spacing:.02em}
.hc-paper .hc-title p{margin:.15rem 0;font-size:1.05rem;text-align:center}
.hc-paper .hc-title .hc-mono{font-family:"Latin Modern Mono","CMU Typewriter Text",Consolas,monospace;font-size:.98rem}
.hc-paper h1{font-size:1.38rem;font-weight:700;margin:2.1rem 0 .8rem;text-align:left;line-height:1.3}
.hc-paper h2{font-size:1.15rem;font-weight:700;margin:1.6rem 0 .6rem;text-align:left}
.hc-paper h3{font-size:1.02rem;font-weight:700;margin:1.3rem 0 .5rem;text-align:left}
.hc-paper .header-section-number{margin-right:.85em}
.hc-paper p{margin:0 0 .75rem}
.hc-paper a{color:#1f4e9a;text-decoration:none}
.hc-paper a:hover{text-decoration:underline}
.hc-paper code{font-family:"Latin Modern Mono","CMU Typewriter Text",Consolas,monospace;font-size:.92em;background:none;padding:0}
.hc-paper pre{background:#f7f7f7;border:1px solid #ccc;padding:.6rem .75rem;overflow-x:auto;font-size:.82rem;line-height:1.35;text-align:left}
.hc-paper pre code{font-size:inherit}
.hc-paper .hc-abstract{margin:1rem 2.2rem 1.2rem;font-size:.93rem}
.hc-paper .hc-abstract>p:first-child{text-align:center;margin-bottom:.4rem}
.hc-paper .hc-keyinsight{border:1px solid #1f3a8a;border-radius:6px;background:#eef2fb;margin:1.2rem 0;padding:0 .9rem .5rem;overflow:hidden}
.hc-paper .hc-ki-title{background:#1f3a8a;color:#fff;font-weight:700;margin:0 -.9rem .6rem;padding:.25rem .9rem}
.hc-paper .hc-greybox{border:1px solid #888;border-radius:4px;background:#f6f6f6;padding:.6rem .8rem;margin:1rem 0;font-size:.9rem}
.hc-paper figure{margin:1.4rem 0;text-align:center}
.hc-paper figure img,.hc-paper img{max-width:100%;height:auto;display:inline-block}
.hc-paper figcaption,.hc-paper caption{font-size:.92rem;text-align:left;margin:.5rem 0 .4rem;caption-side:top;color:#111}
.hc-paper figcaption{caption-side:bottom}
.hc-paper table{border-collapse:collapse;margin:1rem auto 1.3rem;font-size:.88rem;border-top:2px solid #111;
 border-bottom:2px solid #111;width:100%;text-align:left;display:table}
.hc-paper thead th{border-bottom:1px solid #111;font-weight:700}
.hc-paper th,.hc-paper td{padding:.3rem .5rem;vertical-align:top;border:0;background:none}
.hc-paper .hc-tablewrap{overflow-x:auto}
.hc-paper .proposition,.hc-paper .definition{margin:1rem 0;font-style:italic}
.hc-paper .proposition strong,.hc-paper .definition strong{font-style:normal}
.hc-paper .proof{margin:.4rem 0 1rem}
.hc-paper math{font-size:1.05em}
.hc-paper math[display="block"]{display:block;max-width:100%;overflow-x:auto;overflow-y:hidden;padding:.2rem 0}
.hc-paper ul,.hc-paper ol{margin:.3rem 0 .8rem 1.4rem;padding:0}
.hc-paper li{margin:.2rem 0}
.hc-paper blockquote{margin:1rem 2.5rem;font-style:italic}
.hc-paper .hc-refs p{font-size:.88rem;text-align:left;padding-left:1.4rem;text-indent:-1.4rem;margin:0 0 .45rem}
@media (max-width:640px){.hc-paper{font-size:16px;text-align:left}.hc-paper .hc-abstract{margin:1rem .3rem}}
"""
subs_html = ("<p><strong>HEART</strong>: Holistic Evolving AI for Reconnaissance &amp; Tending</p><p><strong>CORTEX</strong>: "
             "Control and Oversight of Reasoning, Trust and EXecution</p>") if not PAPER else f"<p>{PAPER[1]}</p>"
title_html = (f'<div class="hc-title"><h1>{TITLE}</h1>{subs_html}<p style="margin-top:1rem">{AUTHOR}</p><p>{ORG}</p><p class="hc-mono">{MAIL}</p>'
              f'<p class="hc-mono"><a href="{WEB}">{WEB}</a></p><p style="font-size:.9rem">Code, proofs and data: <a href="{REPO}">{REPO}</a></p><p style="margin-top:.8rem">{DATE}</p></div>')
frag = re.sub(r"(<table)", r'<div class="hc-tablewrap">\1', frag)
frag = frag.replace("</table>", "</table></div>")
ids = set(re.findall(r'id="([^"]+)"', frag))
frag = re.sub(r'<a\s+href="#([^"]+)"[^>]*>(.*?)</a>', lambda m: m.group(0) if m.group(1) in ids else m.group(2), frag, flags=re.S)
refs_at = frag.find('id="hc-references"')
if refs_at > 0:
    head = frag.rfind("<h1", 0, refs_at)
    frag = frag[:head] + '<div class="hc-refs">' + frag[head:] + "</div>"
out = (f"<!-- {HEADER}: the paper for a Blogger post. In the Blogger editor choose 'HTML view', "
       "paste everything, then 'Compose view' to check. Styles are scoped to .hc-paper so the blog's theme is not "
       "touched. Generated by paper/main-paper/make_word_html.py. -->\n"
       f'<div class="hc-paper">\n<style>{CSS}</style>\n{title_html}\n{frag}\n</div>\n')
HTML.write_text(out)
for f in (work, docx_md, ref):
    f.unlink(missing_ok=True)
print(f"{DOCX.name}: {DOCX.stat().st_size // 1024} KB; {HTML.name}: {HTML.stat().st_size // 1024} KB; figures in {FIG.name}/")
