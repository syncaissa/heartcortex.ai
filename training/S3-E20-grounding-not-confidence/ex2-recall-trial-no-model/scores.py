#!/usr/bin/env python3
"""Show the Recall scores for one request: the top targets, the margin, and what the score means.

It uses the scoring of the spec's own smoke test (specification_heartcortex/Version1/tools/recall_check.py):
the same 219 targets, the same stems, the same overlap score, with no model. Standard library only.

Usage:  python3 scores.py "Write a poem about rain"
"""
import importlib.util, os, pathlib, sys

sys.dont_write_bytecode = True  # leave no __pycache__ in the repository

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent)
TOOL = REPO / "specification_heartcortex" / "Version1" / "tools" / "recall_check.py"
THRESHOLD = 0.25  # below this, Recall treats it as no match (recall_check.py and recall.rs)
MARGIN = 0.02     # the reference Core acts on Recall alone only with this lead over the runner-up (serve.rs)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if not TOOL.exists():
        sys.exit(f"Not found: {TOOL} (set REPO to the repository root)")
    spec = importlib.util.spec_from_file_location("recall_check", TOOL)
    recall = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recall)

    text = sys.argv[1]
    entries = recall.load_entries()
    ranked = recall.rank(text, entries)
    print(f"request: {text!r}   ({len(entries)} targets)")
    print(f"stems:   {' '.join(sorted(recall.tokens(text)))}")
    for score, name in ranked[:3]:
        print(f"  {score:.3f}  {name}")
    best, runner = ranked[0][0], ranked[1][0]
    if best < THRESHOLD:
        print(f"best {best:.3f} < {THRESHOLD}: no match, rejected")
    else:
        lead = best - runner
        if lead > MARGIN:
            print(f"best {best:.3f} >= {THRESHOLD}, margin {lead:.3f}: a clear match")
        else:
            # A tie: Recall alone can't choose. It goes to a model (shortlist only) or to the person.
            print(f"best {best:.3f} >= {THRESHOLD}, margin {lead:.3f}: a tie, not a choice")
    print("a lookup score, not a probability")


if __name__ == "__main__":
    main()
