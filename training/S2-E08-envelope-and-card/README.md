# S2-E08: One Envelope and the Card

**Try it yourself:** read the outside of your own HEART's messages, see why a missing value never means zero, and
look up an error in the one file that holds the whole contract.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-read-the-envelope](ex1-read-the-envelope/) | Start your my-heart, read its Card and Pulse like the outside of a parcel, and check the nine required attributes against the standard's own envelope schema | One envelope; the first request needs no login |
| [ex2-missing-is-not-zero](ex2-missing-is-not-zero/) | Read the same Pulse as the owner and as anyone, with a naive reader and a HEART reader: one says 0 open issues, the other says "not available to you" | Missing means "not available to you" |
| [ex3-errors-and-the-contract](ex3-errors-and-the-contract/) | Ask your Basic HEART for the Rhythm, get a Problem Details `501 not-implemented`, and find out why in the OpenAPI file | Errors in one shape; the contract in one file |

Do them in order, in one terminal: Example 1 starts your HEART and Example 3 stops it. You need Python 3.8 or newer
and `curl`, on Linux, macOS or WSL. The three small helpers use only the standard library. Nothing contacts the
internet: the template's `MONITOR` is off, and no AI model is used.
