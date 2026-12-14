# Example 3: who lifts which cut, and the hour

**What it shows.** The episode's slogan, *any one can stop; many must agree to go*, as the device itself judges it.
One device (a home assistant that only advises, with no physical capability) pinned two owner keys, one for each of
two people in the household, and one cut authority, an inspector. [`lifts.py`](lifts.py) sends every Cut, Lift and
lease to the repository's own device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py). Nothing in the
script decides: the judge does, by API Standard 7.4 rules 13, 13.1 and 13.2.

- **A. Own:** the owner's ordinary cut. The owner lifts it alone, at once. Then rule 3: the brain is still off
  until a fresh lease comes.
- **B. Safety:** the owner's *Stop: I think something is wrong*. Placing it is just as easy. Lifting it needs the
  owner **and** a second party, and then the device holds the complete Lift for **an hour**, during which a new cut
  stands.

Episode: [S4-E28, Any One Can Stop; Many Must Agree to Go](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network.
- The repository cloned (see [the training README](../../README.md)). `lifts.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. Run it.** From this folder (`training/S4-E28-who-may-cut-who-may-lift/ex3-who-lifts-which-cut`):

```sh
python3 lifts.py
```

```text
A. THE OWNER'S ORDINARY CUT
lease 1                          accepted
owner: Stop                      applied, cut epoch 1
owner's Lift of it               lifted at once, 0 cut(s) in force
  brain may run?                 no, 0 cut(s) in force, cut epoch 1
fresh lease 2, new cut epoch     accepted
  brain may run?                 yes, 0 cut(s) in force, cut epoch 1

B. THE OWNER'S SAFETY CUT: "Stop: I think something is wrong"
owner: Stop, safety              applied, cut epoch 2
owner's Lift alone               PENDING (202), the cut stays
owner + second owner credential  HELD (202), coolingSec 3600
(30 minutes pass)
the same Lift again              HELD (202), coolingSec 1800
inspector cuts, in the hour      applied, cut epoch 3
(30 minutes pass)
  brain may run?                 no, 1 cut(s) in force, cut epoch 3
  in force: c3 by the authority
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same. No real hour passes:
> "30 minutes pass" moves the judge's own model of the device's saved monotonic clock (`tick`).

**2. Find the rows in the standard.** The who-may-lift table is API Standard 7.4 rule 13; the safety cut is rule
13.2. From this folder:

```sh
grep -n 'HC 14.7.4(13.2)(a)\*\*\|HC 14.7.4(43)(c)\*\*' \
  ../../../specification_heartcortex/Version1/HEART-API-Standard-1.0.md | cut -c1-150
```

```text
614:           - **HC 14.7.4(43)(c)** *[Advanced]* A cut made during a Lift's cooling-off by anyone entitled to cut shall stay, whatever the held Lift
622:        1. **HC 14.7.4(13.2)(a)** *[Advanced]* A system shall apply a Lift of an owner's safety cut only with two parties: the owner's part and ei
```

## What to notice

- **Cutting is cheap.** Every cut here, the owner's, the safety cut and the inspector's, applies at once, with no
  approval, no second party and no clock (this device's clock was never set).
- **The simple case stays simple.** The owner's own ordinary cut is one of the few one-step lifts: the owner's
  key alone, no wait.
- **A Lift never brings the brain back.** After that Lift no cut is in force, but the brain may not run: the cut
  ended the lease, and the cut epoch never goes down. Only a fresh lease, at cut epoch 1, brings it back.
- **The safety cut needs two people.** The same owner's Lift that removed the ordinary cut at once now waits
  (`202`, the cut stays). Signed also by the second owner credential, a key of a different holder, the Lift is
  complete, and the device **holds** it: `coolingSec 3600`.
- **A copy changes nothing.** Sent again half an hour later, the same Lift only reports the time left.
- **A new cut in the hour stands.** The inspector cuts during the hour. When the hour ends the held Lift removes
  the safety cut it names, and only that one: the inspector's cut is still in force, and the brain stays off.
- **Why the hour?** It leaves the owner an hour to change their mind, and everyone else an hour to notice: on a
  real Command Center page, "AI back at 14:05 unless you cut again".

## Clean up

Nothing to clean: the script starts nothing and writes no files.
