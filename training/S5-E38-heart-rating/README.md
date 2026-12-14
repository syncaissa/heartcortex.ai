# S5-E38: The HEART-Rating

**Try it yourself:** rate your own program with the HEART-Rating client, see how the number is made and how to quote
it, watch the caps work on your own program, and then do the rating's arithmetic yourself with the client's own formula.

The rules of the rating are in [Part 9, Section 8.1](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md).
The tool is in [`heart-rating/`](../../heart-rating/): the client,
[`heart_rating.py`](../../heart-rating/client/heart_rating.py), runs the tests from outside, and the metrics file,
[`heart-metrics.json`](../../heart-rating/metrics/heart-metrics.json), holds the tests, their weights, the caps and
the bands.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-rate-your-heart](ex1-rate-your-heart/) | Rate a fresh `my-heart`, then run `quote.py` to see the weight passed, the weight run, the score, the cap, and the rating quoted with its metrics version and its measured and attested counts | score = 10 × weight passed ÷ weight run; required tests not run cap it at 8.9, provisional; a rating is never quoted alone |
| [ex2-the-caps](ex2-the-caps/) | Make your program promise no autonomy level and rate it again; then add a made-up failed critical result | One failed must test caps the rating at 6.9; one failed critical test gives no number at all, whatever the score |
| [ex3-score-by-hand](ex3-score-by-hand/) | Run `score.py` on Part 9's twenty-test example, with and without a failed critical test, and check your homework | The same formula as the client, step by step: 9.83 rounds down to 9.8, Excellent |

Examples 1 and 2 need Python 3.9 or newer (for the client) and use the `my-heart` folder of
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). Example 3 needs only Python 3.9 or
newer and starts no server. Nothing here contacts the internet: the template's `MONITOR` is off, the client reads the
metrics file from your clone, and no AI model is used.

> **Only test systems you own, or have the owner's written permission to test.** Here that is your own program on
> 127.0.0.1.

Episode: S5-E38, *The HEART-Rating* (HEART-CORTEX training series). Source: Chapter 19 of the book, and
[Part 9](../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md).
