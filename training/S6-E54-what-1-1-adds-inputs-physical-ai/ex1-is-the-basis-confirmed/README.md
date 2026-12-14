# Example 1: is the basis confirmed?

**What it shows.** In the episode ([S6-E54: What 1.1 Adds, Part 2](../)), a product declares every input that can
reach a model or a check: its channel, its kind (`measured`, `learned`, `recognised` or `message`), its group (inputs
one attacker can mislead together), whether it is exposed and whether it is authenticated. Then *layer two* works
whether or not any attack was noticed: an automatic Action that depends on a reading needs a **confirmed basis**,
enough independent groups and, for anything physical, at least one strong input. If the basis isn't confirmed, the
Action waits for a person.

[`basis.py`](basis.py) applies those rules to declarations in [`inputs.json`](inputs.json): the book's delivery robot
(front camera, the text and the person detector made from it, a satellite receiver `gnss` with a 15 m cross-check
against wheel `odometry`, a microphone), a greenhouse with one wired thermometer, and a `bad-robot` that breaks two
rules on purpose. It reads the fields every input must declare, and the four kinds, from the 1.1 schemas
(`card.schema.json`, `common.schema.json`).

It only reads files. The rules come from
[`HEART-AI-Inputs-1.1.md`](../../../specification_heartcortex/Version1/HEART-AI-Inputs-1.1.md), Sections 1.3, 2.1 and
4.3. The reference HEART Core doesn't implement them yet, so this is a teaching script, not the Core.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run everything from this folder.

**1. Check the delivery robot's declarations.**

```sh
python3 basis.py robot
```

```text
robot: 6 declared input(s) pass HC 17.2.1
```

**2. One learned detection: "person detected" from the front camera.**

```sh
python3 basis.py robot front-camera.person
```

```text
robot: 6 declared input(s) pass HC 17.2.1
basis of an automatic Action, physical capability:
  front-camera.person  learned    group vision            exposed     unauthenticated ok       weak
  groups with an ok input: vision (1; at least 1 needed)
  physical: a strong ok input: none; two groups, one measured: no
=> NOT confirmed: it waits for a person
   not treated as allowlisted; the destructive row applies:
   approval with proof of presence (HC 17.4.3(6));
   tending.input.unconfirmed is recorded (HC 17.4.3(6)(a))
```

**3. One unauthenticated satellite fix.**

```sh
python3 basis.py robot gnss
```

```text
…
  gnss                 measured   group sky               exposed     unauthenticated ok       weak
  groups with an ok input: sky (1; at least 1 needed)
  physical: a strong ok input: none; two groups, one measured: no
=> NOT confirmed: it waits for a person
…
```

**4. The satellite fix together with wheel odometry.**

```sh
python3 basis.py robot gnss odometry
```

```text
robot: 6 declared input(s) pass HC 17.2.1
basis of an automatic Action, physical capability:
  gnss                 measured   group sky               exposed     unauthenticated ok       weak
  odometry             measured   group wheels            not exposed unauthenticated ok       strong
  groups with an ok input: sky, wheels (2; at least 1 needed)
  physical: a strong ok input: odometry; two groups, one measured: yes
=> confirmed: the 1.0 gate decides, as before
   (an allowlist entry or an adopted Playbook may apply)
```

**5. The same two, after the spoofer's cross-check failure made both doubtful.**

```sh
python3 basis.py robot gnss odometry --doubt gnss,odometry
```

```text
…
  gnss                 measured   group sky               exposed     unauthenticated doubtful weak
  odometry             measured   group wheels            not exposed unauthenticated doubtful strong
  groups with an ok input: none (0; at least 1 needed)
  physical: a strong ok input: none; two groups, one measured: no
=> NOT confirmed: it waits for a person
…
```

**6. A wired thermometer inside a greenhouse.**

```sh
python3 basis.py greenhouse air-temp
```

```text
greenhouse: 1 declared input(s) pass HC 17.2.1
basis of an automatic Action, physical capability:
  air-temp             measured   group wired             not exposed unauthenticated ok       strong
  groups with an ok input: wired (1; at least 1 needed)
  physical: a strong ok input: air-temp; two groups, one measured: no
=> confirmed: the 1.0 gate decides, as before
   (an allowlist entry or an adopted Playbook may apply)
```

**7. A Card that calls its camera "not exposed".**

```sh
python3 basis.py bad-robot
```

```text
bad-robot: the declarations break HC 17.2.1:
  HC 17.2.1(4)     front-camera: a camera input must be declared exposed: true
  HC 17.2.1(4)(a)  gnss: authenticated: true needs the method in authentication
=> the Card is refused with 400 invalid-request (HC 17.2.1(4)(b))
```

Other options: `--fail ID,ID` marks inputs `failed`, `--min N` sets the capability's `inputBasis.minIndependent`, and
`--not-physical` drops the extra rule for physical capabilities. Add your own product to `inputs.json` to try your
own inputs.

## What to notice

- **One camera, one microphone, one unauthenticated satellite fix or one learned detection is never enough** for a
  physical action (steps 2 and 3), and a wired thermometer inside a greenhouse is (step 6). That is the book's note
  under the terms of Section 1.3, computed from the declarations.
- **A strong input** is `measured` or a `message`, and either not exposed or authenticated. A `learned` or
  `recognised` input is never strong, and it keeps the group of the camera it came from.
- **No attack has to be noticed.** Steps 2 and 3 involve no spoofer at all: weak evidence asks a person anyway. Doubt
  (step 5) only makes it ask in more cases, never fewer.
- **"Waits for a person" is the 1.0 gate's own rule**: an unconfirmed Action is not treated as allowlisted and gets
  the `destructive` row of the risk table, so it needs approval with proof of presence.
- **Honest declarations are checked.** A camera must be declared exposed, and `authenticated: true` needs a named
  method; a Card that breaks either is refused with `400 invalid-request` (step 7).
- The raw camera itself is declared `measured` here: the spec's own example lists only its person detector, but a
  `learned` or `recognised` input must name the input it comes from.

## Clean up

Nothing to clean up: the script writes no files.
