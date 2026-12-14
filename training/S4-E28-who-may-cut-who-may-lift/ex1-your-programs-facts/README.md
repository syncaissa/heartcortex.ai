# Example 1: which cut scopes reach your own program?

**What it shows.** Every cut carries a scope, written in one grammar: `device:`, `owner:`, `fleet:`, `profile:`,
`maker:`, `model:` (or `model:<id>@<version>`), `use:` and `all`. A device obeys a cut only when its **own facts**
fall inside that scope, and those facts come from its **configuration alone**, never from a lease or a message. A
fact the configuration doesn't state matches nothing (API Standard 7.4 rule 9.2).

Your my-heart program already has these facts: its `SYSTEM_ID`, and the optional CHANGE lines `LABELS`,
`PROFILES`, `MAKER`, `BRAIN_OWNER`, `BRAIN_MODELS` and `BRAIN_USES`. [`scopes.py`](scopes.py) loads your
`heart.py`, asks it for its facts (its own `brain_facts()`), and runs its own `scope_matches()` on one scope of
each kind. Then you state a few more facts and watch more scopes reach it.

Episode: [S4-E28, Any One Can Stop; Many Must Agree to Go](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- A **fresh** my-heart, from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/).
  If you already have `~/my-heart` and want to keep it, use another folder (for example `~/my-heart-e28`)
  wherever `~/my-heart` appears below.

## Steps

Open the terminal in this folder (`training/S4-E28-who-may-cut-who-may-lift/ex1-your-programs-facts`).

**1. Make a fresh my-heart.**

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
```

**2. Ask which scopes reach it as it is.**

```sh
python3 scopes.py ~/my-heart
```

```text
Facts of org.example.my-heart, from its configuration:
  system    org.example.my-heart
  owner     (not stated: matches nothing)
  fleets    (not stated: matches nothing)
  profiles  (not stated: matches nothing)
  maker     (not stated: matches nothing)
  models    (not stated: matches nothing)
  uses      explain

  a cut with scope                   reaches this program?
  device:org.example.my-heart        yes
  owner:acme-farms                   no
  fleet:row-2                        no
  profile:greenhouse                 no
  maker:example-maker                no
  model:example/robot-small          no
  model:example/robot-small@3.1      no
  model:example/robot-small@3.0      no
  use:explain                        yes
  use:plan                           no
  all                                yes
```

**3. State more facts.** Change one CHANGE line, `LABELS`, to put your program in the fleet `row-2`. Open
`~/my-heart/heart.py` in an editor and change `LABELS = {}` to `LABELS = {"site": "row-2"}`, or run:

```sh
python3 -c "p='$HOME/my-heart/heart.py'; t=open(p).read(); open(p,'w').write(t.replace('LABELS = {}', 'LABELS = {\"site\": \"row-2\"}', 1))"
grep -n '^LABELS' ~/my-heart/heart.py
```

```text
134:LABELS = {"site": "row-2"}                              # CHANGE (optional): card.labels, for example {"site": "north"}: fleet:<value> cuts match
```

Then give it an owner and one model, with the two environment variables the template reads for those CHANGE lines:

```sh
HEART_BRAIN_OWNER=acme-farms HEART_BRAIN_MODELS=example/robot-small@3.1 python3 scopes.py ~/my-heart
```

```text
Facts of org.example.my-heart, from its configuration:
  system    org.example.my-heart
  owner     acme-farms
  fleets    row-2
  profiles  (not stated: matches nothing)
  maker     (not stated: matches nothing)
  models    example/robot-small@3.1
  uses      explain

  a cut with scope                   reaches this program?
  device:org.example.my-heart        yes
  owner:acme-farms                   yes
  fleet:row-2                        yes
  profile:greenhouse                 no
  maker:example-maker                no
  model:example/robot-small          yes
  model:example/robot-small@3.1      yes
  model:example/robot-small@3.0      no
  use:explain                        yes
  use:plan                           no
  all                                yes
```

**4. A model with no version.** Configured without a version, a model stands for every version of it. Give the
scopes to test yourself, after the folder:

```sh
HEART_BRAIN_MODELS=example/robot-small python3 scopes.py ~/my-heart model:example/robot-small@3.0 model:example/robot-large
```

```text
Facts of org.example.my-heart, from its configuration:
  …
  models    example/robot-small (every version)
  uses      explain

  a cut with scope                   reaches this program?
  model:example/robot-small@3.0      yes
  model:example/robot-large          no
```

> These outputs come from a real run. (Your own home folder is printed where step 1 shows `~`.)

## What to notice

- **The facts come from the configuration only.** `scopes.py` never asks a lease or a message: the same
  `brain_facts()` your HEART uses to judge a real cut on `POST /heart/v1/brain/signal` reads only its CHANGE lines
  and the `HEART_BRAIN_*` variables behind them.
- **A fact the configuration doesn't state matches nothing.** With no `PROFILES` and no `MAKER`, no `profile:` or
  `maker:` cut reaches it, whoever signs. With no models at all, no `model:` cut does either.
- **The device's own scope and `all` always match.** `device:<its ID>` and `all` need no optional fact.
- **Versions.** `model:<id>@<version>` matches a configured model with that version, or with no version;
  `model:<id>` matches every version.
- **This is only the second of the two conditions.** A cut must also come from a signer whose own scopes contain
  the cut's scope. Example 2 shows that one.

## Clean up

Nothing was started. **Keep `~/my-heart`** if you like: the `LABELS` change is harmless, because the template's
`MONITOR` and `BRAIN` stay off. To undo it, change the line back to `LABELS = {}`, or `rm -rf ~/my-heart` and run
step 1 again.
