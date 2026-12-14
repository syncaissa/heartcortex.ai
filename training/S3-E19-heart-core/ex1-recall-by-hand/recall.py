#!/usr/bin/env python3
"""Show the Recall tier's arithmetic for one request, step by step: no model, just words.

Usage:  python3 recall.py "Reboot the controller"

It ranks the standard's API Index (and the standard's example custom definitions) with the standard's own
no-model ranking, specification_heartcortex/Version1/tools/recall_check.py, which uses the same stop list,
suffixes and score as the reference Core (heart-core-rs, recall.rs). Then it applies the reference Core's
three numbers (serve.rs and recall.rs):
  threshold 0.25   a best score below it is no match
  margin    0.02   the best must beat the runner-up by more than this, or it is a tie
  shortlist 8      at most this many candidates would go to a model
It is a look at the arithmetic, not a HEART Core. Standard library only.
"""
import importlib.util, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TOOLS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools")
THRESHOLD, MARGIN, SHORTLIST = 0.25, 0.02, 8

if len(sys.argv) < 2:
    sys.exit('Usage: python3 recall.py "Reboot the controller"')
text = " ".join(sys.argv[1:])

# Load the standard's ranking tool from the repository, without copying it (and without leaving a .pyc there).
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recall_check", os.path.join(TOOLS, "recall_check.py"))
recall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recall)


def show(stems):
    return "{" + ", ".join(sorted(stems)) + "}"


# 1. The request becomes a set of stems: lowercase, drop stop words, strip one ending.
words = re.findall(r"[a-z0-9]+", text.lower())
want = recall.tokens(text)
dropped = [w for w in words if w in recall.STOP]
print(f'request  "{text}" -> {show(want)}')
if dropped:
    print(f"  stop words dropped: {', '.join(dropped)}")
stripped = [f"{w}->{next(iter(recall.tokens(w)))}" for w in words if w not in recall.STOP and recall.tokens(w) != {w}]
if stripped:
    print(f"  endings stripped: {', '.join(stripped)}")

# 2. Every entry is scored by its best text: shared / (sqrt|W| x sqrt|H|).
entries = recall.load_entries()
ranked = recall.rank(text, entries)
best_score, best = ranked[0]
runner_score, runner = ranked[1]
if best_score == 0:
    print("every score is 0: no entry shares a single stem")
    print("-> not understood (with no model, the HEART does not guess)")
    sys.exit(0)

texts = dict(entries)[best]
have = max((recall.tokens(t) for t in texts if recall.tokens(t)),
           key=lambda h: len(want & h) / (math.sqrt(len(h)) * math.sqrt(len(want))))
best_text = next(t for t in texts if recall.tokens(t) == have)
shared = want & have
print(f'best     {best}, text "{best_text}" -> {show(have)}')
print(f"  shared {show(shared)}: {len(shared)} / (√{len(want)} × √{len(have)}) = {best_score:.2f}")
print(f"runner-up {runner}: {runner_score:.2f}")

# 3. The reference Core's rules: threshold, then margin.
if best_score < THRESHOLD:
    print(f"{best_score:.2f} < threshold {THRESHOLD}: -> not understood")
elif best_score - runner_score <= MARGIN:
    tied = [n for s, n in ranked[:SHORTLIST] if s > 0 and best_score - s <= MARGIN]
    print(f"margin {best_score - runner_score:.2f}: a tie between {', '.join(tied)}")
    print("-> no answer by Recall: a model chooses from the shortlist, or the person is asked")
else:
    print(f"threshold {THRESHOLD} passed, margin {best_score - runner_score:.2f} > {MARGIN}: -> {best}")
