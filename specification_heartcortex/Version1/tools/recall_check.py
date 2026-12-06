#!/usr/bin/env python3
"""Smoke test of the Recall tier: finding the right operation with no model.

Reports two numbers for core/understanding-cases.json:
  top-1  the Recall tier alone picks the right target
  top-8  the right target is in the shortlist a small model would be given
"""
import glob, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
STOP = set("a an the to of for in on at is are was were be it its i me my we you your "
           "do does did can what which who how much many any all this that with by from "
           "please show give get set now right and or as have has".split())


def tokens(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[: -len(suffix)]
                break
        out.add(w)
    return out


# Operations that plain language may never reach (Core Standard, Section 6.2):
# a Proposal comes from a brain with its own token, never through /serve.
NOT_SERVED = {"postTendingProposals"}


def load_entries():
    index = json.loads((ROOT / "core" / "api-index-1.0.json").read_text())
    entries = [(o["id"], [o["summary"]] + o["phrases"]) for o in index["operations"]
               if o["id"] not in NOT_SERVED]
    for f in glob.glob(str(ROOT / "examples" / "custom" / "*.json")):
        d = json.load(open(f))
        entries.append((d["name"], [d.get("title", ""), d["description"]]))
    return entries


def rank(text, entries):
    want = tokens(text)
    scored = []
    for name, texts in entries:
        best = 0.0
        for t in texts:
            have = tokens(t)
            if have:
                best = max(best, len(want & have) / (len(have) ** 0.5 * max(len(want), 1) ** 0.5))
        scored.append((best, name))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return scored


def main():
    entries = load_entries()
    cases = json.loads((ROOT / "core" / "understanding-cases.json").read_text())["cases"]
    threshold = 0.25
    known = {n for n, _ in entries}
    top1 = top8 = reject_ok = positives = negatives = 0
    misses = []
    for case in cases:
        ranked = rank(case["text"], entries)
        best_score, best = ranked[0]
        if case["target"] is None:
            negatives += 1
            reject_ok += best_score < threshold
            if best_score >= threshold:
                misses.append(f"false match: {case['text']!r} -> {best}")
            continue
        assert case["target"] in known, case["target"]
        positives += 1
        names = [n for s, n in ranked[:8] if s > 0]
        top1 += best == case["target"]
        top8 += case["target"] in names
        if best != case["target"]:
            where = "in shortlist" if case["target"] in names else "NOT in shortlist"
            misses.append(f"{case['text']!r}: got {best}, {where}")
    print(f"entries {len(entries)}, cases {positives} + {negatives} unanswerable")
    print(f"top-1 {top1}/{positives} = {top1/positives:.0%}")
    print(f"top-8 {top8}/{positives} = {top8/positives:.0%}")
    print(f"rejected unanswerable {reject_ok}/{negatives}")
    if "-v" in sys.argv:
        print("\n".join(misses))


if __name__ == "__main__":
    main()
