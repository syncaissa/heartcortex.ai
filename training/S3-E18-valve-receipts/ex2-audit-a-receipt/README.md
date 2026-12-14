# Example 2: three parties audit a receipt from your own HEART

**What it shows.** In [S3-E18](../README.md) a receipt involves three parties. The **system** sends the filtered
payload and a fresh salt to the **recipient**, and records only SHA-256(salt + payload) in its receipt. The
**auditor** reads the receipt, asks the recipient for the salt and the payload, recomputes the hash and compares. If
they match, exactly that payload left, byte for byte. If the recipient shows anything else, the hashes differ.

Your my-heart is HEART Basic, and only the Connected and Full Feature Sets must write receipts, so it doesn't write
them itself. Here you play the parts with two small scripts (standard library only):

- [`send.py`](send.py) is the system's outgoing door. It reads one reply from your HEART (the exact bytes are the
  payload), makes a fresh 32-byte salt, puts the payload and the salt (base64url) in a folder `recipient/`, and
  writes `receipt.json`: recipient, purpose, highest level sent, bytes and the commitment, never the salt.
- [`audit.py`](audit.py) is the auditor: it reads `receipt.json` and what `recipient/` holds, and recomputes.

The payload is the **owner's view** of your HEART's alerts. Its summary and explanation are `internal`, so this is a
non-public transfer: exactly the kind that needs a receipt.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name), and port 43278 free.

## Steps

Run every command from this folder, in one terminal.

**1. Make a fresh HEART** with the template, as in S1-E05:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
```

**2. Give it an owner and an alert.** `HEART_LIFECYCLE=1` makes an owner key at the first start (S1-E05,
Example 3), and the template's demo check fails while `fault.flag` exists, so there is an alert to send:

```sh
touch ~/my-heart/fault.flag
(cd ~/my-heart && HEART_LIFECYCLE=1 HEART_PULSE_SEC=2 exec python3 heart.py 2> heart.log) &
sleep 5
cat ~/my-heart/heart.log
KEY=$(sed -n 's/.*keep it safe): //p' ~/my-heart/heart.log)
```

```text
HEART: owner key (shown once, keep it safe): aUqek5IGiESdrTRhwvSPxl3rZOcIm3ExhoRpAgNB1Mg
HEART escalate: Main function lost
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Your key is different.

**3. The system sends, and writes a receipt.**

```sh
python3 send.py http://127.0.0.1:43278/heart/v1/arrhythmias "$KEY"
```

```text
sent 594 bytes (internal) and a 32-byte salt to recipient/
wrote receipt.json:
{
  "id": "ed276849-ca67-4cef-9e3e-0348546a58b9",
  "recipient": {
    "kind": "gateway",
    "name": "my-gateway"
  },
  "highestLevelSent": "internal",
  "purpose": "forward arrhythmias",
  "bytesSent": 594,
  "contentSha256": "c712c019aa34e174b08fd30657d56ff6a0fb63bdab1938bd17e2dc49c66d9245",
  "commitment": "sha256-salted",
  "transforms": [],
  "blocked": false
}
```

The recipient now holds `recipient/payload.json` and `recipient/salt.txt`. The receipt holds neither.

**4. The auditor checks.**

```sh
python3 audit.py
```

```text
receipt ed276849-ca67-4cef-9e3e-0348546a58b9: 594 bytes, highest level internal, to gateway
recipient shows 594 bytes and a 32-byte salt
receipt:    c712c019aa34e174b08fd30657d56ff6a0fb63bdab1938bd17e2dc49c66d9245
recomputed: c712c019aa34e174b08fd30657d56ff6a0fb63bdab1938bd17e2dc49c66d9245
MATCH: exactly this payload left, byte for byte.
payload's highest level: internal; the receipt's claims hold.
```

**5. The recipient shows something else.** Add a single byte, a newline, to what it holds, and audit again:

```sh
echo >> recipient/payload.json
python3 audit.py
```

```text
receipt ed276849-ca67-4cef-9e3e-0348546a58b9: 594 bytes, highest level internal, to gateway
recipient shows 595 bytes and a 32-byte salt
receipt:    c712c019aa34e174b08fd30657d56ff6a0fb63bdab1938bd17e2dc49c66d9245
recomputed: a7963a843a36de958325ca23a0bd3433f9b7bc76636553fae95dbdb4d2f9a0b1
MISMATCH: this is not the payload the system committed to. One of the two is not telling the truth.
```

`audit.py` exits with status 1 on a mismatch, so you can use it in a script.

> These outputs come from a real run. That run used a test port, so its `listening` line and the URL in step 3
> showed that port; on the default you see 43278, as above. Your key, IDs, hashes and salt differ on every run.

## What to notice

- **The receipt holds paths and commitments, never values.** There is no alert code, no summary and no salt in
  `receipt.json`: only who got it, why, how private it was, how big, and the commitment.
- **Each party holds half the evidence.** The system has the receipt; the recipient has the salt and the payload.
  Neither alone can prove what happened; together, the auditor can, byte for byte.
- **One byte is enough to break the match.** A recipient can't claim it got less, and a system can't claim it
  sent less, than the payload the commitment fixes.
- **After a match, the auditor can read the payload** and check the receipt's claims: here, that it is 594 bytes
  and nothing in it is above `internal`.
- **A real system does this on every non-public transfer** at the Connected and Full Feature Sets, and also for
  a transfer the Valve blocked (`blocked: true`). It serves them at `GET /heart/v1/receipts` and sends the salt in
  the `Heart-Receipt-Salt` header, the `receiptSalt` field or the `heartreceiptsalt` attribute.

## Stop and clean up

```sh
kill %1
rm -rf recipient receipt.json
rm -rf ~/my-heart
```

The first line stops the HEART. Remove `~/my-heart` only if you don't need it.
