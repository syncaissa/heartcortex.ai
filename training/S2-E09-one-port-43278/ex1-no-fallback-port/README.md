# Example 1: a taken port is a clear failure, never a fallback

**What it shows.** In [S2-E09, "One Port: 43278 and the Gateway"](../README.md), the rules for the one port are:
listen on 43278; if the port is taken, **stop with an error that names it**, never move silently; if the owner
chooses another port, **the Card gives the real port**; and a client uses the port in the address, otherwise 43278,
with **no fallback port**. Here you see all four with your own program: start your HEART, try to start a second
copy on the same port, give the second copy another port on purpose, and see that a client asking 43278 gets a
clear failure instead of being sent somewhere else.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Ports 43278 and 43279 free.

## Steps

All commands run in one terminal. Programs started with `&` keep running in the background.

**1. Make a fresh HEART and start it.** From this folder (skip `start.sh` if you still have `~/my-heart` from
[S1-E05](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/)):

```sh
START="$PWD/../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh"
sh "$START" ~/my-heart
cd ~/my-heart
python3 heart.py > heart.log 2>&1 & H1=$!; sleep 1
cat heart.log
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Start a second copy on the same port.**

```sh
python3 heart.py; echo "exit=$?"
```

```text
HEART: cannot bind 43278: [Errno 98] Address already in use. Free it, or set PORT to another port: the Card then gives the real port
exit=1
```

**3. Choose another port on purpose.** `start.sh` sets the template's port line when you give it `PORT`:

```sh
PORT=43279 sh "$START" ~/my-heart-2
cd ~/my-heart-2
python3 heart.py > heart.log 2>&1 & H2=$!; sleep 1
curl -s http://127.0.0.1:43279/.well-known/heart-card.json | python3 -m json.tool | grep -A2 '"endpoints"'
```

```text
Your HEART is in ~/my-heart-2/heart.py. Its CHANGE lines now read:
…
        "endpoints": {
            "api": "http://127.0.0.1:43279/heart/v1"
        },
```

**4. Take the first HEART away, and ask 43278 again.**

```sh
kill $H1
curl -sS --connect-timeout 3 http://127.0.0.1:43278/heart/v1/pulse; echo "exit=$?"
```

```text
curl: (7) Failed to connect to 127.0.0.1 port 43278 after 0 ms: Connection refused
exit=7
```

Your shell may also print a `Terminated` line for the first HEART.

> These outputs come from a real run. That run used test ports, so its messages showed those; with the defaults
> you see 43278 and 43279, as above. On macOS the error number is 48, not 98, and older `curl` versions word the
> failure differently.

## What to notice

- **The second copy stopped, and said why.** It named the port and exited with an error. It did not quietly
  pick 43279 for itself, where no client would know to look.
- **Another port is the owner's choice, and the Card says so.** The second HEART runs on 43279 only because you
  set it, and its Card's `endpoints.api` gives the real port, so a client that reads the Card never has to guess.
  The standard also asks for a `system.port.other` event in the system's Rhythm (its event log); this template
  keeps no Rhythm (`/heart/v1/rhythm` answers `501`), so in your program only the Card says it.
- **No fallback.** A HEART is answering on 43279, but a client asking 43278 gets a clear failure (`curl` exit 7)
  and goes nowhere else. That is the design: a client that tried "the next port up" would carry its token to
  whoever happened to be listening there.
- **`--connect-timeout 3`** is the standard's recommended connect timeout for clients.

## Stop and clean up

```sh
kill $H2
rm -rf ~/my-heart-2
```

**Keep `~/my-heart`**: later episodes build on it.
