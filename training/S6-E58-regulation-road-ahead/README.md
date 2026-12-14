# S6-E58: Regulation and the Road Ahead

**Try it yourself:** read the Regulatory Crosswalk yourself and count its covers, supports and gaps. Then follow one
row from a law to a test and run that test on your own program. Last, find a rule the standard has no test for, and
write that test yourself.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-count-the-crosswalk](ex1-count-the-crosswalk/) | Run `crosswalk.py` on the Crosswalk: count each section's rows by coverage, compare them with its "In one minute" table, and list the EU AI Act's covers and gaps | Covers, supports, gap; mostly *supports*, and that is the honest result |
| [ex2-evidence-you-already-have](ex2-evidence-you-already-have/) | Follow the row for AI Act Article 13 to its tests, run `P2-AUTONOMY-DECLARED` on your `my-heart` Card, then read the Article 10 row: a gap | Reuse the evidence; fill the gaps elsewhere |
| [ex3-write-your-own-test](ex3-write-your-own-test/) | Use `must_trace.py` to find a "shall" with no test yet (HC 3.9(1)), run a black-box test for it on your `my-heart`, and watch it catch a broken copy | Every "shall" cites a test; a test you write yourself checks more than a test you rerun |

Example 1 only reads files. Examples 2 and 3 start your own `my-heart` program on port 43278 (Example 3 also starts a
second copy on 43279) and stop it at the end. You need Python 3.8 or newer and `curl`, on Linux, macOS or WSL. Nothing
here contacts the internet, and no AI model is used: the template's `MONITOR` is off.

A count from the Crosswalk is *evidence toward* a clause, never conformity: following HEART does not by itself give a
presumption of conformity with any law. The legal text governs; read it.

Episode: S6-E58, *Regulation and the Road Ahead*, the last lesson of the HEART-CORTEX training series. Source:
Chapter 26 of the book, the
[`HEART-Regulatory-Crosswalk-1.0.md`](../../specification_heartcortex/Version1/HEART-Regulatory-Crosswalk-1.0.md),
and Part 9, Sections 13 and 15
([`HEART-Part-9-Testing-and-Certification-1.0.md`](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md)).
