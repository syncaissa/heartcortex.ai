# Example 1: a plain hash leaks a heart rate

**What it shows.** In [S3-E18](../README.md), a Valve receipt commits to the exact payload that left, so an auditor
can check it later. The obvious commitment is a plain SHA-256 hash. But a heart rate between 30 and 220 beats a
minute has only 191 possible values: anyone who can read the receipt hashes all of them and finds the match. The
receipt, meant as evidence, has become a leak (attack S6 of the standard's threat list). The defense is a **salted
commitment**: SHA-256 over a fresh random salt of at least 32 bytes followed by the payload, with the salt sent to
the recipient and never put in the receipt (Part 5, Section 4.5, HC 5.4.5(1) and (2)).

[`guess.py`](guess.py) plays both sides: the system that writes the receipt, and an attacker who can read the
receipt but not the payload. Standard library only.

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, and nothing
  is sent anywhere.

## Steps

From this folder.

**1. Send a heart rate of 72 and attack both receipts.**

```sh
python3 guess.py 72
```

```text
The system sends the payload {"heartRate":72} (16 bytes)

1. Receipt with a plain hash: contentSha256 = SHA-256(payload)
   contentSha256: fc57de77f04a8ae31ae3380b038e414a8be6fe0fe4e5263ccd0fbd20fe05a8ed
   attacker: FOUND heartRate 72 after 43 of 191 guesses, in 0.05 ms

2. Receipt with a salted commitment: contentSha256 = SHA-256(salt + payload)
   contentSha256: 84804119f098f1ec22ac9af817b6b9ad56ad07d1a552e7583973a6a7facaf3a2
   the salt (32 bytes) went to the recipient with the payload, not into the receipt
   attacker: no match in 191 guesses

3. Recipient re-checks SHA-256(its salt + its payload): MATCH
```

The plain hash is the same on every run. The salted one is different every time, because the salt is fresh, and
your time in milliseconds will differ.

**2. Try the worst case.** The attacker starts at 30, so a high heart rate takes the most guesses:

```sh
python3 guess.py 220 | grep attacker
```

```text
   attacker: FOUND heartRate 220 after 191 of 191 guesses, in 0.28 ms
   attacker: no match in 191 guesses
```

## What to notice

- **191 guesses is nothing.** Even the worst case is found in well under a millisecond. The same goes for a
  temperature, a door state, a postcode or a yes or no answer: short, predictable payloads.
- **The salt is the whole difference.** It is 32 random bytes, fresh for each transfer, so the attacker would have
  to guess the salt too: 2^256 possibilities for every guess of the value.
- **The salt goes with the payload, to the recipient.** Whoever holds the salt could already see the data, so the
  commitment reveals nothing new, and the recipient can still prove what it received (step 3, and Example 2).
- **A `hash` transform on a field has the same problem.** Hashing a user ID publishes a guessable value, so the
  standard asks for HMAC-SHA-256 with a key only the system holds (HC 5.4.5(3)).

## Clean up

Nothing to clean up: `guess.py` writes no files.
