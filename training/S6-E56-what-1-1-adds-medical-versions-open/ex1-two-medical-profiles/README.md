# Example 1: the two medical profiles, straight from their files

**What it shows.** In the episode ([S6-E56: What 1.1 Adds, Part 4](../)), HEART Medical Robots 1.1 adds two
product profiles: `medical`, for devices HEART only watches (ceiling A2), and `medical-robot`, for robots that act
on a patient (ceiling A3, the strongest kill switch class, a 60-second brain lease, no offline AI). A robot quotes
its level of autonomy (LoA, Yang et al., 2017) beside its HEART level, never converted. [`medical.py`](medical.py)
reads the two profile files, the Card schema's `medical` block and the rule register, and prints them side by side.
Its look-up mode lists the clauses under a number with their status, so you can see for yourself what is
*specified* and what is *built*.

It only reads files. Nothing runs in the background and no port is used.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. The two profiles side by side.** From this folder:

```sh
python3 medical.py
```

```text
               medical                           medical-robot
for            Medical devices: monitoring only  Medical robots
HEART ceiling  A2                                A3
hazardous ops  0                                 5
Warden class   KS-1                              KS-3
brain lease    300 s                             60 s
offline AI     3600 s                            none
stop category  2                                 2
tests          21 (14 P8-MED)                    35 (17 P8-MED)

IEC TR 60601-4-1; Yang et al. 2017: degree and level of autonomy
  -> card.medical.loa, quoted beside the HEART level, never converted; levels 0 to 3 only
card.medical.loa: integer 0 to 5. Level of autonomy of a medical robot (Yang et al., 2017). Required with medical-robot; 4 and 5 refused.

medical, ISO 14971 risk control measures: the device's own; no credit for HEART
medical-robot, ISO 14971 risk control measures: the device's own; no credit for HEART; the analysis supplies phases, conditions and two-person tasks
```

**2. Who approves: arm and fire.** The clauses of Section 5, with their status and tests:

```sh
python3 medical.py HC 21.5
```

```text
HC 21.5(1)      specified  P8-MED-CLINICIAN
   Only the clinician at the device. The system shall arm and fire a clinical request only while control is held by `local` (a person at the device, Part…
…
HC 21.5(2)      specified  P8-MED-CLINICIAN
   Presence at the device. The proof of presence that arms a clinical request shall be `webauthn`, or `device-button` (the console's or the robot's own c…
HC 21.5(2)(a)   specified  P8-MED-CLINICIAN
   The system shall fire an armed clinical request only on `execute` with `webauthn` presence over its Action digest from the operator who armed it, and …
…
HC 21.5(4)      specified  P8-MED-TWO-PERSON
   Turning AI proposals on needs two people. On a system claiming `medical-robot`, the system shall raise the autonomy ceiling `max` above 2 (Part 2, Sec…
…
14 clause(s): 0 built, 14 not built
```

To read a clause in full, open the document, or search the register:
`grep -n 'HC 21.5(2)' ../../../specification_heartcortex/Version1/HC-RULES.md`.

**3. The whole medical document, then what the Core already does.**

```sh
python3 medical.py HC 21 | tail -n 1
python3 medical.py 'HC 6.3.6(12)'
```

```text
65 clause(s): 0 built, 65 not built
HC 6.3.6(12)    built      P6-HAZ-ARM
   Fire. The system shall send an armed Action only on `POST /heart/v1/actions/{id}/execute` with `presence` over the same digest, from the person who ar…
HC 6.3.6(12)(a) built      P6-HAZ-ARM
   The system shall answer an `execute` after `armedUntil` with `409 arm-expired`, end the Action `expired`, and send nothing (test `P6-HAZ-ARM`).
…
4 clause(s): 4 built, 0 not built
```

(Quote `'HC 6.3.6(12)'`: the shell treats brackets specially.)

## What to notice

- **Two profiles, two ceilings.** `medical` stops at A2 (notice and explain) and lists no hazardous operation,
  because it offers no clinical capability at all. `medical-robot` allows A3 (the AI proposes, the clinician
  approves each request) and makes every motion and instrument action hazardous.
- **The robot profile is the strict one**: KS-3, a 60 s brain lease, and `offlineMaxSec` 0, so no auto mode: a
  procedure never depends on an AI the switch cannot reach.
- **Two scales, never converted.** The Card's `loa` field holds the whole scale, 0 to 5, so a robot can say
  where it is; the profile covers 0 to 3, and a Core refuses to start with 4 or 5 (HC 21.4.1(2)).
- **Beside, not inside.** Both files map ISO 14971's risk controls to *the device's own; no credit for HEART*.
- **Specified, not built.** All 65 clauses of the medical document are `specified`. What is already `built` is the
  mechanism the firing rule rests on: an armed Action fires only with presence over its own digest, from the
  person who armed it (HC 6.3.6(12)).

## Clean up

Nothing to clean up: the script writes no files.
