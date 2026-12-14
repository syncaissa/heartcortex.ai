# Example 1: the two Card fields that say what a product can do

**What it shows.** HEART-CORTEX has three Feature Sets, each including the one below: **Basic** (Card, Pulse,
Arrhythmias, Minimum Tending, Valve), **Connected** and **Full**. Everything else is an optional, named module. A
caller learns exactly what a product offers from two public fields of its Card, `featureSet` and `modules`, without
trying anything. The Python template is a Basic HEART with no modules. Episode:
[S2-E11, Three Feature Sets and Modules](../).

[`card-fields.py`](card-fields.py) reads the public Card (no login) and prints those two fields, plus the Autonomy
Level, so you can see that "level" is a different scale from the Feature Set.

## Prerequisites

- Python 3.8 or newer and `curl`.
- Port 43278 free (no other HEART running).

## Steps

**1. Make a fresh HEART.** From this folder. It copies the Python template into a new folder; if you kept
`~/my-heart` from Season 1, this leaves it alone.

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart-e11
```

```text
Your HEART is in ~/my-heart-e11/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
…
Run it:  cd ~/my-heart-e11 && python3 heart.py
```

**2. Run it** in the background, as job 1 of this terminal. Its messages go to `heart.log`.

```sh
(cd ~/my-heart-e11 && exec python3 heart.py 2> heart.log) &
sleep 1
cat ~/my-heart-e11/heart.log
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**3. Read the two fields.** First straight from the Card, then with the helper:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | grep -o '"featureSet": "[a-z]*"\|"modules": \[[^]]*\]'
python3 card-fields.py
```

```text
"featureSet": "basic"
"modules": []
system:       org.example.my-heart
featureSet:   basic  -> Card, Pulse, Arrhythmias, Minimum Tending, Valve
modules:      (none)
autonomy:     level A1 (not the Feature Set)
```

> Recorded on a test port (the helper was given `http://127.0.0.1:<port>`); with the default you see 43278.

## What to notice

- **Two fields, no guessing.** `featureSet` says how much of the standard a caller can ask for; `modules` names the
  extras. A dashboard reads them once and knows what to ask, and what not to.
- **Basic is already a HEART.** It has the Card, the Pulse, the alarms, Minimum Tending and the Valve, with no login.
- **"Level" is the Autonomy Level.** This HEART is Basic *and* at level A1: two different scales, never mixed up.

## Stop and clean up

Leave the HEART running, and this terminal open, for Example 2. To stop here instead:

```sh
kill %1
rm -rf ~/my-heart-e11
```
