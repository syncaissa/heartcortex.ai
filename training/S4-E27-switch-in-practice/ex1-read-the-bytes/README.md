# Example 1: the lease, byte by byte

**What it shows.** In the episode, the signature on a lease is Ed25519 over the bytes `"HEART-v1/lease"`, a zero byte,
and the canonical JSON (RFC 8785) of the lease. The type tag is what makes "one key, one job" hold at the level of
bytes: the same key over the same content, tagged as a cut, gives a different signature. Here you see it.

[`check_bytes.py`](check_bytes.py) takes the lease from the standard's own example,
`specification_heartcortex/Version1/examples/brain-lease.json`, signs it the way a Command Center does, and checks:

1. what exactly is signed;
2. that the signature verifies;
3. that the same lease, tagged as a cut, does not;
4. that changing one letter of the nonce breaks it (so a lease can't be moved to another renewal);
5. that key order doesn't matter, because canonical JSON sorts the keys before signing.

The signatures inside `examples/` are placeholders (the header of `tools/validate.py` says so), so the script signs
with its own **demo key**, made from a fixed seed: you get the same output every time. Never use that key for anything.
The Ed25519 code is the repository's own, in standard-library Python
(`../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py`).

Episode: [S4-E27, The Switch in Practice](../README.md).

## Prerequisites

- Python 3.8 or newer.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder:**

```sh
cd training/S4-E27-switch-in-practice/ex1-read-the-bytes
```

**2. Run the check:**

```sh
python3 check_bytes.py
```

```text
1. The lease: 730 bytes are signed. They begin:
   HEART-v1/lease\x00{"countersign":{"explain":"…
   Signed with the lease key YY3wB3…
2. It verifies:                         True
3. The same lease, tagged as a cut:     False
4. One nonce letter changed (Eaz6af…):  False
5. The same lease, keys in reverse:     True
```

**3. See the lease it signed** (the episode's listing, in full):

```sh
python3 -m json.tool ../../../specification_heartcortex/Version1/examples/brain-lease.json | head -n 51
```

```text
{
    "lease": {
        "type": "lease",
        "system": "com.acme.greenhouse",
        "lease": "0000d360-0000-4000-8000-000000000001",
        "models": [
…
        "warden": "ezOmY7XnXS5KsldMiVyxNu4L9qAEgqD28kLPRcS-PxE",
        "nonce": "Daz6aftuYUhfEP8MwTr4Eg",
        "scope": "owner:acme-farms",
        "cutEpoch": 2
    },
    "signature": "S11Y3apA_kCTXO-LDeMcgd63B15OXBYSIl7IiHvWIWUUm1O40HzYGzYNOp7t7SDvaGPL4MxPAbL-OtzTc_GJCQ",
```

That `signature` is a placeholder; `check_bytes.py` makes its own over the same `lease` object.

## What to notice

- The signed bytes **begin with the type**: `HEART-v1/lease`, then a zero byte (`\x00`), then the lease. A cut is
  signed over `HEART-v1/cut` and a zero byte instead, so a signature made for one can never pass as the other (line 3).
- The JSON is **canonical**: keys sorted (`countersign` comes first), no spaces. So the same lease written in another
  order has the same bytes and the same signature (line 5), and nothing about formatting can change what was signed.
- The nonce is **inside** the signature. A lease answers one renewal's nonce; edit the nonce to reuse the lease
  elsewhere, and the signature no longer verifies (line 4). The cut epoch is inside it too.

## Clean up

Nothing to clean up: the script only reads files and prints.
