# Example 3: a fresh proof, and an approval over what you see

**What it shows.** Two shields from the episode, judged by the repository's device-side code
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)):

- **Shield 2: the Warden enforces the public log.** On a device that trusts a root, a wide cut lasts only with a
  proof that it is in the witnessed public log, under a head at most one hour old by the device's trusted time
  (API Standard 7.4 rule 10.6). Without such a proof the cut still acts at once, but only provisionally: it lapses
  24 hours after the device heard it, on the device's own monotonic clock. A Lift beyond the owner's own acts needs
  a fresh proof too; without one, it waits.
- **Shield 3: approvals that are hard to fake or rush.** Every approval of a lift, a restore or a lease policy is a
  passkey signature whose challenge is the SHA-256 of `"HEART-v1/approval"`, a zero byte and the canonical JSON of
  exactly that action (HEART Command Center 1.0, Section 6.4 rule 5). The approver's screen shows the action from a
  fixed, published template with the first 8 characters of that digest, and every field has a fixed pattern, so no
  requester text reaches the screen. The signature travels with the Lift, and the device checks it itself.

[`proof.py`](proof.py) takes one signed wide cut, with its Merkle proof under a witnessed head, from the repository's
test vectors, and hands it to a fresh device whose trusted clock reads 30 minutes, then 61 minutes after the head;
then the same cut without its proof. It then runs the provisional cut's device for 24 hours, and three Lift vectors.
Only the device's clock changes: the signatures stay valid.

[`approve.py`](approve.py) renders an approval screen for a Lift, changes one field at a time, tries to put free
text on the screen, and runs five test vectors in which a safety Lift arrives with its signed approvals.

Episode: [S4-E33, SANNATA Shields 1 to 3](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the scripts find it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run the proof checks:**

```sh
cd training/S4-E33-sannata-shields-1-3/ex3-proof-and-sign-what-you-see
python3 proof.py
```

```text
A wide cut 0000b001... by a cut authority, logged under a head signed 2026-11-19T10:00:00Z.
The device checks the proof itself (its Warden, on a real machine):
   head 30 min old -> 200 applied, lasting
   head 61 min old -> 200 applied, provisional, lapses in 24 h
   no proof at all -> 200 applied, provisional, lapses in 24 h

The provisional cut on the device's own monotonic clock:
   24 h - 1 ms later: cuts in force 1
   24 h later:        cuts in force 0, lapsed 0000b001...

A Lift needs a fresh proof too (the same rule, for a Lift beyond the owner's own acts):
   proof, head fresh -> 202 held 3600 s (cooling-off)
   no proof          -> 202 waits: the Lift waits for its log proof
   head 60:01 old    -> 202 waits: the Lift's log proof is stale
```

**2. Run the approval checks:**

```sh
python3 approve.py
```

```text
1. The approver's screen for a Lift of one device's cut:
   | HEART-CORTEX approval
   | Approve: lift
   | Subject: 00009000-0000-4000-8000-000000009000
   | Scope: device:com.acme.greenhouse
   | Devices: 1 listed
   | Kind: brain-off
   | Wait before it acts: 3600 s
   | Request: 091006f6-0000-4000-8000-0000091006f6
   | Proposed by: 359e1c2b7303c40be0622395ab2d28521c7f766d4c463357fa9cced68...
   | Code: b29e594d

2. The passkey signs the digest b29e594dd8bb8bfe...; change one field and it is another action:
   as shown                     code b29e594d
   wait 3600 s -> 60 s          code e4e0024d
   scope one device -> all      code e131e57d

3. A requester tries to write on the screen:
   a line break in the subject  -> refused: action.subject: bad format
   free text as the kind        -> refused: action.kind: bad format

4. A safety Lift arrives at the device with its approvals (the repository's test vectors):
   an operator's approval, owner present  -> 202 held 3600 s
   challenge is a random value            -> 403 approval: the challenge is not the digest of this action
   approval of another cut's action       -> 403 approvals: the action is not this Lift
   signed by the request's proposer       -> 403 approvals: an approval from the request's proposer
   no user verification                   -> 403 approval: the person was not present and verified
```

Everything comes from fixed test vectors, so your output is the same.

## What to notice

- **A stale proof is not refused; it is weakened.** The cut under a head 61 minutes old still acts at once, so a
  stop is never delayed by a slow log. But it is provisional, exactly like a cut with no proof at all.
- **The lapse runs on the device's own clock.** One millisecond short of 24 hours the cut is still in force; at
  24 hours it lapses. A cut kept out of the public log, or proved
  only under a stale head, lasts one day, never as a lasting cut.
- **A Lift is the opposite.** Without a fresh proof it simply waits (`202`), and with one it is still held for the
  cooling-off hour.
- **The code is the digest.** Change the wait or the scope and the 8-character code changes: a passkey signature over
  one action is useless for another. The person compares the code on their screen with the Command Center's page.
- **No text reaches the screen.** A subject with a line break, or a sentence in place of the kind, is refused: a
  requester (or an AI) can't add "urgent, approve now" to what the person reads.
- **The device checks for itself.** A random challenge, an approval of another cut's action, one signed by the person
  who opened the request, and one without user verification are all refused `403` by the device, whatever the
  Command Center said. And no call, voice message, video or chat appears anywhere here: none of them can approve.

## Clean up

Nothing was started and nothing was written.
