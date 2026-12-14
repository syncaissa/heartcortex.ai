# Example 1: your program gets a HEART in five minutes

**What it shows.** The episode's one picture puts the HEART in layers around a product. The first layer is what every
device *says*: a Card at a well-known address ("who are you?") and a Pulse ("how are you now?"), on port 43278,
H-E-A-R-T on a phone keypad. Here you give a program of your own that layer, from the Python template
([`../../../heart-templates/templates/python/heart.py`](../../../heart-templates/templates/python/heart.py)).

The template asks you to change four lines marked `CHANGE`: `SYSTEM_ID`, `NAME`, `VERSION` and `INSTANCE`.
[`start.sh`](start.sh) copies the template into a folder you choose and makes those four changes for you. Later
episodes build on that folder, so it is your working program from now on.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `PORT=43279` (or any free port) in front of `sh start.sh` and use that port below.

## Steps

**1. Make your HEART.** From this folder:

```sh
sh start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.my-heart"     # CHANGE: reverse-DNS name under a domain you own
101:NAME = "My HEART"                      # CHANGE
102:VERSION = "0.1.0"                        # CHANGE
103:INSTANCE = "laptop-1"                      # CHANGE: must not identify a person
Run it:  cd ~/my-heart && python3 heart.py
```

(Your own home folder is printed where this shows `~`.) To use your own values, set them in front:

```sh
SYSTEM_ID=org.example.plant-watcher NAME="Plant Watcher" VERSION=1.0.0 INSTANCE=shelf-2 sh start.sh ~/my-heart
```

`SYSTEM_ID` is a reverse-DNS name under a domain you own, and `INSTANCE` must not identify a person. `start.sh`
never overwrites an existing `heart.py`: to start again, delete the folder first.

**2. Run it.**

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running.

**3. Ask it who it is.** In a second terminal:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool
```

```text
{
    "specversion": "1.0",
    "id": "9a9bbedf-00d6-45e7-81a9-f41dd8d577c5",
    "source": "/heart/org.example.my-heart/laptop-1",
    "type": "heart.card",
    …
    "heartprivacy": "public",
    "data": {
        "system": {
            "id": "org.example.my-heart",
            "name": "My HEART",
            "version": "0.1.0"
        },
        "featureSet": "basic",
        "bindings": [
            "http-server"
        ],
        "endpoints": {
            "api": "http://127.0.0.1:43278/heart/v1"
        },
        "pulse": {
            "intervalSec": 30
        },
        "modules": [],
        "shares": {
            "pulse": "public"
        },
        "autonomy": {
            "level": 1
        },
        "template": "heart/embeddedstandard/python/v1.2611.6"
    }
}
```

**4. Ask it how it is.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool
```

```text
{
    …
    "type": "heart.pulse",
    …
    "heartprivacy": "public",
    "data": {
        "system": {
            "id": "org.example.my-heart",
            "name": "My HEART",
            "version": "0.1.0",
            "instance": "laptop-1"
        },
        "status": "healthy",
        "sequence": 1,
        "intervalSec": 30
    }
}
```

**5. Ask it what is wrong.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias
```

```text
{"items": [], "nextCursor": null}
```

> These outputs come from a real run. That run used a test port, so its `listening` line and the Card's
> `endpoints.api` showed that port; on the default you see 43278, as above. Your `id` and `time` values differ.

## What to notice

- **Four lines changed, and the whole API answers in your program's name.** The Card and the Pulse carry your
  `SYSTEM_ID`, `NAME`, `VERSION` and `INSTANCE`; the `source` of every message is `/heart/<system>/<instance>`.
- **The Card places you on the two scales** from the episode: `featureSet` is `basic` and `autonomy.level` is `1`,
  so this program claims "HEART Basic & A1", like the dog collar.
- **Every reply is a CloudEvents envelope** (`specversion`, `type`, `source`) with a `heartprivacy` label: the
  "profile, don't reinvent" rule, and the Valve's label on every message.
- **The Pulse says `healthy`** because the template's demo check passes until you write your own (Example 2).
- **No internet, no AI.** `MONITOR` is off, so nothing is sent anywhere; the HEART listens only on 127.0.0.1.

## Stop and clean up

Press Ctrl+C in the first terminal. Python prints a `KeyboardInterrupt` traceback: that is normal.

**Keep `~/my-heart`**: Example 2 and later seasons build on it. To start over, `rm -rf ~/my-heart` and run step 1 again.
