# S4-E27: The Switch in Practice

You'll check, byte by byte, what a lease's signature covers, hand seven leases to a device and watch which it refuses,
and look up a warehouse robot's lease numbers in the standard's own profile.

| Example | What you'll see |
|---|---|
| [ex1-read-the-bytes](ex1-read-the-bytes/) | The standard's example lease, signed as a Command Center signs it: `"HEART-v1/lease"`, a zero byte and canonical JSON. It verifies. Tagged as a cut, or with one letter of the nonce changed, it fails |
| [ex2-seven-checks](ex2-seven-checks/) | A greenhouse with cut epoch 2 judges seven leases with the repository's second implementation of the switch. Forged, wrong system, old cut epoch, dated ahead, unconfigured use: all refused, and none changes its state. The honest lease is accepted and clamped to 60 s; sent again, it is refused |
| [ex3-robot-numbers](ex3-robot-numbers/) | The `mobile-robot` profile's control lease (1 s), brain lease (60 s) and auto mode (300 s), the other profiles beside it, and the renewals a day each lease length costs |

All three need only Python 3. They use files in this repository and its standard-library kill switch code
(`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`); nothing is started, no port is opened, and
nothing leaves your machine.

Episode: S4-E27, *The Switch in Practice* (HEART-CORTEX training series). Source: Chapter 14 of the book.
