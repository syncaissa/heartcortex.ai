# S6-E55: What 1.1 Adds, Part 3: When the AI Does Not Know; the Model's Life

**Try it yourself:** play the model and watch the Core lower an AI Action one reason at a time, check whether a
maker's "high" is earned and when the Core demotes it, and compute a model's fingerprint with your own HEART.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-confidence-only-lowers](ex1-confidence-only-lowers/) | Run `band.py` on one allowlisted AI write at A5 with the standard's example calibration statement: medium, out of domain, another version, a refused claim, a demoted band, not allowlisted | *Confidence only lowers*: the effective band is the lowest of several things, the Core's own out-of-domain check, `lowered` with one reason |
| [ex2-is-high-earned](ex2-is-high-earned/) | Run `cal.py` on a calibration statement, then promise more than the data supports; count a band's last 100 Trials in service | Floors no higher than the 95 % Wilson lower bound, at least 30 high cases, demotion in service |
| [ex3-a-model-is-its-hash](ex3-a-model-is-its-hash/) | Run `fingerprint.py` with your `my-heart`'s `canonical()`: change the quantization, a weights file, the owner's instructions; a model at a provider | *A model is its hash* (`modelDigest`); every route to a new fingerprint is a pin change |

All three need only Python 3.8 or newer. They start nothing in the background, use no network and no AI model, and
only read files. Example 3 imports your `heart.py` from a `my-heart` folder: a fresh one from
[S1-E05](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) is enough, and it doesn't have to run.

**Specified, not built.** These rules of HEART AI Judgement and People 1.1 and HEART Model Lifecycle 1.1 are not in the
reference Core yet, so the scripts are teaching copies of the rules' text, in Python with the standard library. Built
today: the Core's gate never reads a confidence, and the Core records the oversight figures of HC 19.12.

Episode: S6-E55, *What 1.1 Adds, Part 3: When the AI Does Not Know; the Model's Life* (HEART-CORTEX training series).
Source: Chapter 27 of the book, and the standard's
[`HEART-AI-Judgement-and-People-1.1.md`](../../specification_heartcortex/Version1/HEART-AI-Judgement-and-People-1.1.md)
and [`HEART-Model-Lifecycle-1.1.md`](../../specification_heartcortex/Version1/HEART-Model-Lifecycle-1.1.md).
