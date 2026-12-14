#!/usr/bin/env python3
"""Why a receipt must never hold a plain hash of a short payload (Part 5, Section 4.5; attack S6).

A system sends a heart rate to a recipient and writes a receipt. We play the attacker, who can read the
receipt but not the payload, and try every heart rate from 30 to 220 beats a minute (191 values):
  1. With a plain hash, SHA-256(payload), the match turns up at once: the receipt leaks the value.
  2. With a salted commitment, SHA-256(salt + payload) and a fresh 32-byte salt that goes only to the
     recipient, no guess matches.
  3. The recipient, who holds the salt and the payload, re-checks the commitment: it matches.

Standard library only. Nothing is sent anywhere.
Usage:  python3 guess.py [heart rate, 30 to 220; default 72]
"""
import hashlib
import secrets
import sys
import time

LOW, HIGH = 30, 220                      # the plausible heart rates: 191 values


def payload_for(bpm):
    """The exact bytes the system sends. The attacker is assumed to know this format."""
    return ('{"heartRate":%d}' % bpm).encode()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def attack(commitment, salt=b""):
    """Hash every plausible payload, as an attacker would. The attacker never has the real salt, so it hashes
    with what it has (no salt at all). Returns (the value found or None, guesses made, seconds taken)."""
    start = time.perf_counter()
    for tries, bpm in enumerate(range(LOW, HIGH + 1), 1):
        if sha256_hex(salt + payload_for(bpm)) == commitment:
            return bpm, tries, time.perf_counter() - start
    return None, HIGH - LOW + 1, time.perf_counter() - start


def main():
    bpm = int(sys.argv[1]) if len(sys.argv) > 1 else 72
    if not LOW <= bpm <= HIGH:
        sys.exit(f"Give a heart rate from {LOW} to {HIGH}.")
    payload = payload_for(bpm)
    print(f"The system sends the payload {payload.decode()} ({len(payload)} bytes)")

    # 1. A receipt with a plain hash: anyone who can read the receipt can test guesses against it.
    plain = sha256_hex(payload)
    print("\n1. Receipt with a plain hash: contentSha256 = SHA-256(payload)")
    print(f"   contentSha256: {plain}")
    found, tries, secs = attack(plain)
    print(f"   attacker: FOUND heartRate {found} after {tries} of {HIGH - LOW + 1} guesses, "
          f"in {secs * 1000:.2f} ms")

    # 2. A salted commitment (HC 5.4.5(1)): a fresh random salt of at least 32 bytes, per transfer.
    salt = secrets.token_bytes(32)
    salted = sha256_hex(salt + payload)
    print("\n2. Receipt with a salted commitment: contentSha256 = SHA-256(salt + payload)")
    print(f"   contentSha256: {salted}")
    print(f"   the salt ({len(salt)} bytes) went to the recipient with the payload, not into the receipt")
    found, tries, secs = attack(salted)
    print(f"   attacker: no match in {tries} guesses" if found is None else f"   attacker: FOUND {found}")

    # 3. The recipient holds both halves of the evidence, so an audit can check the commitment.
    ok = sha256_hex(salt + payload) == salted
    print(f"\n3. Recipient re-checks SHA-256(its salt + its payload): {'MATCH' if ok else 'MISMATCH'}")


if __name__ == "__main__":
    main()
