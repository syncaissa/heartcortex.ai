# S3-E18: Receipts: Proving What Left

"Only a summary left the device" is a claim. In this episode it becomes something an auditor can check: a Valve
receipt with a **salted commitment** to the exact payload. You'll see why a plain hash would leak a heart rate, play
the system, the recipient and the auditor on your own program's HEART, and read the real receipt and rules in the
standard and the reference code.

| Example | What you'll see |
|---|---|
| [ex1-plain-hash-leak](ex1-plain-hash-leak/) | `guess.py`: a plain SHA-256 of a heart rate is found in at most 191 guesses, in well under a millisecond; with a fresh 32-byte salt that goes only to the recipient, no guess matches, yet the recipient can still check it |
| [ex2-audit-a-receipt](ex2-audit-a-receipt/) | On a fresh my-heart: `send.py` sends the owner's view of an alert (`internal`) with a fresh salt and writes a receipt; `audit.py` recomputes the commitment: `MATCH`. One extra byte in what the recipient shows: `MISMATCH` |
| [ex3-look-it-up](ex3-look-it-up/) | The standard's published Pitch Lab receipt, field by field with each field's privacy level; the "lower of two limits" line in the reference Core; and the salt rules in Part 5 |

All three need only Python 3 (standard library) and files from this repository; Example 2 also runs your own
HEART, on `127.0.0.1`. Nothing leaves your machine and no AI model is used. The examples are independent:
do them in any order.
