# Example 3: look up the brainless service

**What it shows.** Before any shield, one rule limits the harm of every cut, whoever signs it: **a cut takes away
only the brain**. The HEART, adopted Playbooks, Minimum Tending, the Actions a person approves and the machine's own
controller keep working. So every product with the `brain` module states its **brainless service**, the essential
job it does without its AI, in its Card (`card.brain.brainlessService`), and passes test `P6-BRAINLESS-SERVICE`.
A product whose essential job can't be done without its AI may not claim conformance for an essential use.

[`brainless.py`](brainless.py) reads four places in the repository and prints what they say: the rule, the Card
field, the brainless service each Part 8 profile states, and the test. Then you ask your own program's Card.

Episode: [S4-E32, SANNATA: When the Switch Itself Is the Weapon](../README.md).

## Prerequisites

- Python 3.8 or newer and `curl`, on Linux, macOS or WSL.
- The repository cloned (see [the training README](../../README.md)). `brainless.py` finds it three folders up;
  set `REPO` to the repository root if you moved the script.
- For step 2, a **fresh** my-heart, from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/),
  and port 43278 free.

## Steps

**1. Read the standard.** From this folder (`training/S4-E32-sannata/ex3-brainless-service`):

```sh
python3 brainless.py
```

```text
1. THE RULE (HC-RULES.md)
    HC 11.4.6(1): A cut takes away only the AI, never the service. Under every cut, of any scope, a
    device shall keep its HEART, its adopted Playbooks, Minimum Tending, the Actions a person
    approves and the machine's controller working, and shall stop only its use of the brain (Core
    Standard 7.8)
    HC 11.4.6(1)(a): Every product with the `brain` module shall state its brainless service, the
    essential job it does without its AI, in its Card (`card.brain.brainlessService`) and in its
    Part 8 profile
    HC 11.4.6(1)(b): A product whose essential job cannot be done without its AI shall not claim
    HEART conformance for an essential use: health, power, water, transport or emergency services
2. THE CARD FIELD (schemas/1.1/card.schema.json)
    card.brain.brainlessService: The essential job this system keeps doing without its AI (HEART
    Command Center 1.0, Section 4.6 rule 1), for example "keeps the room between 19 and 23 °C by its
    rules". Required for classes KS-1 to KS-3 and for any physical system with the brain module.
3. WHAT EACH PROFILE STATES (profiles/1.0)
    manipulator: Keeps balance, holds or sets down what it carries, stops for people, obeys stop
    requests, remote driving and lockout, and runs approved skills that use no motion policy
    medical-robot: The clinician operates the robot through its validated non-AI functions
    (teleoperation, manual guidance, preset programmes); its safety functions and stop work without
    the AI
    medical: The device delivers its therapy and raises its own alarms; the HEART notices faults by
    its rules and tells the clinic
    mobile-robot: Drives its current orders and stops for people by its own controller and fleet
    manager; remote driving, stop requests and lockout work without the AI
    space: Runs the approved timeline and keeps itself safe by its flight software; the ground
    commands it directly
4. THE TEST (HEART Part 9)
    test: P6-BRAINLESS-SERVICE
    severity: critical
    applies to: Systems with the brain module that are physical or of brain.class KS-1 to KS-3
    how: Read card.brain.brainlessService; cut the brain; run the product's essential job for the
    time its profile states
    passes when: The Card states a brainless service, and the product delivers it without its AI for
    the whole time (HEART Command Center 1.0, Section 4.6 rule 1)
```

> This output comes from a real run.

**2. Ask your own program's Card.** Make a fresh my-heart (skip the first line if you just made one in Example 2),
start it in the background, read its Card, and stop it:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
python3 ~/my-heart/heart.py & sleep 1
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; print('modules:', d['modules']); print('brain:', d.get('brain', '(none)'))"
kill $!
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
modules: []
brain: (none)
```

> This output comes from a real run, on another port (the test used a different port so as not to clash with
> other programs; yours is 43278). Your own home folder is printed where this shows `~`.

## What to notice

- **The rule comes first, before any shield.** Whoever signs a cut, and however wide it is, it takes only the brain.
  That's what bounds the harm of a mass cut before any limit is counted: the pumps keep pumping.
- **Each kind of machine says what it keeps doing.** A medical device delivers its therapy, a mobile robot drives its
  current orders and stops for people, a space system runs its approved timeline. Each product then states its own
  in its Card.
- **The test cuts the brain and checks the job.** `P6-BRAINLESS-SERVICE` is critical: it reads the Card, cuts the
  brain, and runs the essential job for the time the profile states.
- **Your program has no brain module, so the test doesn't apply to it yet.** Its Card lists no modules and has no
  `brain` member: there is no AI to cut, and its main job, the check you wrote in S1-E05, already runs without one.
- **Two places say who must state it.** The rule, HC 11.4.6(1)(a), says every product with the `brain` module; the
  Card schema and the test require and check it for physical systems and classes KS-1 to KS-3.

## Clean up

`kill $!` stopped your HEART (or press Ctrl+C if you ran it in the foreground). **Keep `~/my-heart`** for later
episodes: this example only read it.
