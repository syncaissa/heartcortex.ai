# Example 3: what a stolen key can do

**What it shows.** In [S4-E29](../README.md), the clearest way to judge the root of authority is to ask, key by
key, what a thief gains. Two halves:

1. **Your own program, with no root.** Until a root's shares are held in three organizations, devices pin no root
   and nothing is wide (HEART Command Center 1.0, HC 11.4.2(11)). Your my-heart is such a device: its Python template
   pins no root, so every cut but the owner's and its own lapses a day after it was heard (API Standard 7.4 rule
   10.5), and it takes no root certificates or restores at all. [`no_root.py`](no_root.py) hands your HEART's own
   judges a cut that carries a root certificate and a Lift that carries a root restore.
2. **A device under a root.** [`stolen_key.py`](stolen_key.py) goes through the book's table of stolen keys
   (Chapter 15) with the repository's own device-side judge
   ([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)) and its
   test vectors ([`vectors.json`](../../../specification_heartcortex/Version1/tools/killswitch/vectors.json)): the
   Command Center's cut and lease keys, a cut authority's key, and a forged, backdated or rushed restore.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- A **fresh my-heart**. From
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)'s folder:

  ```sh
  sh start.sh ~/my-heart
  ```

  If you already have `~/my-heart` and want to keep it, use another folder (for example `~/my-heart-e29`) here and
  below. Nothing is started and no port is used: the scripts only import code and call it.

## Steps

**1. Your program pins no root.** From this folder:

```sh
python3 no_root.py ~/my-heart
```

```text
org.example.my-heart: every cut but the owner's and its own lapses after DAY_CUT_MS = 86,400,000 ms = 24 h
HEART brain: refused (error): This system pins no root: it takes no certificates
a cut with a root certificate -> (403, 'signature-invalid', 'This system pins no root: it takes no certificates')
HEART brain: refused (error): This system pins no root: it takes no restores or certificates
a Lift with a root restore    -> (403, 'signature-invalid', 'This system pins no root: it takes no restores or certificates')
```

The `HEART brain:` lines are your HEART's own log (on stderr), as it would print them when running.

**2. A device under a root, key by key.**

```sh
python3 stolen_key.py
```

```text
The Command Center's cut key, no root
  no root: the CC's device cut lapses a day after it was heard
     -> applied (200), but only for 24 h: it lapses
  no root: a second cut from the CC within 30 days is refused
     -> refused 409: conflict: second cut that lapses from this signer within 30 days
The Command Center's cut key, under a root
  under a root, the CC's device cut with its certificate is applied, not wide, and lapses a day after it was heard
     -> applied (200), but only for 24 h: it lapses
  under a root, the CC's device cut without its certificate is refused, not a forgery
     -> refused 403: signature-invalid: under a root the Command Center's cut key needs its certificate for cut
  under a root, the CC's broad cut is refused even with its certificate for all
     -> refused 403: signature-invalid: the Command Center's cut key has no broad scope under a root
The Command Center's lease key, under a root (the daily certificates)
  lease refused under a root: no certificate
     -> refused: lease without certificate under a root
  lease refused under a root: certificate ended on the synchronised clock, issuedAt inside it
     -> refused: certificate: ended on the system's trusted time
A cut authority's key, under a root
  wide cut without log is provisional
     -> applied (200), but only for 24 h: it lapses
  second unlogged wide cut from one signer within 30 days
     -> refused 409: conflict: second unlogged wide cut from this signer within 30 days
A restore that is forged, backdated or rushed (the root path)
  wide lift refused: restore not signed by the root
     -> refused 403: signature-invalid: root signature
  wide lift refused: restore dated more than 10 minutes before its log entry
     -> refused 403: signature-invalid: restore dated more than 10 minutes before, or 5 after, its log entry
  wide lift refused: lift entry less than the wait after the restore's witnessed head
     -> refused 403: signature-invalid: lift logged before the wait passed since the restore was witnessed
  wide lift refused: one confirmation adds the wait
     -> refused 403: signature-invalid: wait shorter than the device's table
  wide cut lifted by a logged root restore and lift entry
     -> lifted (200)
14 of 14 as the vectors expect
```

The vectors' keys come from fixed seeds, so your output is the same. Each indented line is a vector's name, as it
is in `vectors.json`; the arrow is the judge's answer.

**3. Find the book's table yourself.** The vectors for any row are one search away, for example every vector about
a restore:

```sh
grep -o '"name":"[^"]*restore[^"]*"' ../../../specification_heartcortex/Version1/tools/killswitch/vectors.json | wc -l
```

```text
51
```

## What to notice

- **With no root, the worst is a day.** Your program takes no certificate and no restore, and every cut but the
  owner's and its own lapses 24 hours after it was heard. A stolen Command Center cut key gets one such cut per
  device in 30 days.
- **Under a root, the Command Center's cut key shrinks.** It cuts only one device or one owner, and only with the
  root's day-long certificate; a broad cut is refused even with a certificate for `all`.
- **No certificate, no lease.** A lease key without its daily certificate, or with one that has ended, signs
  nothing a device accepts: the device goes brainless, the safe side. A breached server is useless within a day.
- **Public, or it fades.** A cut authority's wide cut that isn't in the witnessed log is obeyed at once, but lapses
  after 24 hours, and the same key gets no second unlogged one for 30 days.
- **A restore is checked by the device itself.** Not signed by the root, dated more than 10 minutes from its log
  entry, lifted before the wait after it was witnessed, or too short a wait for a confirmed cut: each is refused.
  Only the root's logged restore, after its wait, lifts the cut.
- **No stolen key keeps a device brainless for good.** The worst is a pause.

## Clean up

Nothing to clean up: neither script writes a file or starts a server. Keep `~/my-heart` for later episodes.
