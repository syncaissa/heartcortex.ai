# Example 1: first it knows, then it cares

**What it shows.** In [S2-E06](../README.md) a HEART has two jobs, in this order: it *knows* (monitoring: a live
picture of the product) and then it *cares* (remediation: it spots the problem, explains it, and asks a person), and
afterwards it checks whether that helped. Everything it says goes out as one of four standard messages: the **Card**
(who I am), the **Pulse** (how I am now), the **Rhythm** (what has happened) and the **Arrhythmia** (something is
wrong). Here you ask your own program's HEART for all four, break its main job, and fix it again.

[`four.py`](four.py) asks for the four messages and prints one line for each: the HTTP status, the message type on
the wire, and the field that matters most.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, see [the episode README](../README.md)), and port 43278 free.

## Steps

Run every command from this folder.

**1. Make a fresh HEART** with the template, as in S1-E05:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart && python3 heart.py
```

(Your own home folder is printed where this shows `~`.)

**2. Start it,** checking every 2 seconds instead of every 30 (`HEART_PULSE_SEC=2`), so you don't wait:

```sh
(cd ~/my-heart && HEART_PULSE_SEC=2 exec python3 heart.py) &
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**3. It knows: ask for the four messages.**

```sh
python3 four.py
```

```text
Card        /.well-known/heart-card.json  200  heart.card       featureSet basic
Pulse       /heart/v1/pulse               200  heart.pulse      status healthy, sequence 1
Rhythm      /heart/v1/rhythm              501                   not-implemented: Not offered by this system
Arrhythmia  /heart/v1/arrhythmias         200                   0 alert(s)
```

**4. Break the main job.** The template's demo check says the main job has stopped while a file named `fault.flag`
exists in the HEART's folder. Create it, and wait about 5 seconds:

```sh
touch ~/my-heart/fault.flag
```

Within one check, the HEART prints, in the same terminal:

```text
HEART escalate: Main function lost
```

```sh
python3 four.py
```

```text
Card        /.well-known/heart-card.json  200  heart.card       featureSet basic
Pulse       /heart/v1/pulse               200  heart.pulse      status failing, sequence 4
Rhythm      /heart/v1/rhythm              501                   not-implemented: Not offered by this system
Arrhythmia  /heart/v1/arrhythmias         200  heart.arrhythmia 1 alert(s): system.main-function-lost escalated
```

**5. Fix it, and let the HEART check whether that helped.** Remove the flag and wait a few seconds:

```sh
rm ~/my-heart/fault.flag
python3 four.py
```

```text
Card        /.well-known/heart-card.json  200  heart.card       featureSet basic
Pulse       /heart/v1/pulse               200  heart.pulse      status healthy, sequence 6
Rhythm      /heart/v1/rhythm              501                   not-implemented: Not offered by this system
Arrhythmia  /heart/v1/arrhythmias         200  heart.arrhythmia 1 alert(s): system.main-function-lost resolved
```

> These outputs come from a real run. That run used a test port (`python3 four.py <port>` asks another port), so its
> `listening` line showed that port; on the default you see 43278, as above. Your `sequence` numbers may differ.

## What to notice

- **First it knows, then it cares.** The Pulse is the knowing: `healthy`, then `failing`. The caring follows from
  it: one Arrhythmia with the standard code `system.main-function-lost`, and `escalate()` telling a person.
- **The dashed arrow back, "did it help?"**: once the job works again, the HEART sees it on its next check and marks
  the same alert `resolved`. It does not open a new one.
- **The body words are on the wire.** `heart.card`, `heart.pulse` and `heart.arrhythmia` are the message types
  every tool reads. Renaming them would break every implementation, which is why the standard keeps them.
- **Rhythm is a standard name this HEART knows but doesn't offer.** The template is HEART Basic (`featureSet basic`):
  it answers `501 not-implemented`, not `404`, because `/heart/v1/rhythm` is part of the standard API.
- **All of it happened locally**: no network, no cloud and no AI model.

## Stop and clean up

```sh
kill %1
rm -rf ~/my-heart
```

The first line stops the HEART. Remove `~/my-heart` only if you don't need it: the next example starts fresh too.
