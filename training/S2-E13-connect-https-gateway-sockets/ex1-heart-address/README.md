# Example 1: a heart:// address, and the first request

From episode S2-E13, *Five Ways to Connect, Part 1*.

**What it shows.** Almost every HEART is reached over HTTPS, on port 43278 (H-E-A-R-T on a phone keypad). The
short form `heart://` is not a new protocol: it always means HTTPS, and the rule is simple. Add `/heart/v1` before
the path, and use port 43278 if none is given. Every consumer then starts with the same request, the public Card at
`/.well-known/heart-card.json`, with no login. And every reply says which version answered (`Heart-Version`), with
every error in one standard format (RFC 9457 problem details).

[`heart_url.py`](heart_url.py) does the translation (HEART Part 4, Section 3.3), and with `--get` fetches the
address. TLS is required everywhere except on a link that never leaves the machine, so to loopback it uses plain
HTTP, as your template serves it, and to any other host HTTPS.

## Prerequisites

- Python 3.8 or newer and `curl`.
- Your `my-heart` folder from S1-E05. To start fresh, from this folder:

  ```sh
  rm -rf ~/my-heart
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

## Steps

**1. Run your HEART.** In a first terminal:

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Translate some addresses.** In a second terminal, from this folder (nothing is fetched yet):

```sh
python3 heart_url.py heart://plant-server/systems/pump-station/pulse
python3 heart_url.py heart://plant-server
python3 heart_url.py heart://plant-server/systems/pump-station
python3 heart_url.py heart://plant-server:443/systems
```

```text
https://plant-server:43278/heart/v1/systems/pump-station/pulse
https://plant-server:43278/.well-known/heart-card.json
https://plant-server:43278/heart/v1/systems/pump-station/card
https://plant-server:443/heart/v1/systems
```

**3. Make the first request,** as every consumer does: no login, no token.

```sh
curl -si http://127.0.0.1:43278/.well-known/heart-card.json | head -n 6
```

```text
HTTP/1.0 200 OK
Server: BaseHTTP/0.6 Python/3.10.12
Date: …
Content-Type: application/cloudevents+json
Content-Length: 618
Heart-Version: 1.0
```

**4. Fetch by heart:// address.**

```sh
python3 heart_url.py heart://127.0.0.1 --get
python3 heart_url.py heart://127.0.0.1/pulse --get
```

```text
https://127.0.0.1:43278/.well-known/heart-card.json
loopback: plain HTTP allowed, fetching with http://
HTTP 200 · Heart-Version 1.0 · application/cloudevents+json
heart.card (public): bindings http-server
https://127.0.0.1:43278/heart/v1/pulse
loopback: plain HTTP allowed, fetching with http://
HTTP 200 · Heart-Version 1.0 · application/cloudevents+json
heart.pulse (public): status healthy, sequence 1
```

**5. Ask for something your HEART does not offer.** Your program is one system, not a Gateway with systems behind
it:

```sh
python3 heart_url.py heart://127.0.0.1/systems/pump-station/pulse --get
```

```text
https://127.0.0.1:43278/heart/v1/systems/pump-station/pulse
loopback: plain HTTP allowed, fetching with http://
HTTP 501 · Heart-Version 1.0 · application/problem+json
problem not-implemented: Not offered by this system
```

> These outputs come from a real run. That run used a test port, written into each address as
> `heart://127.0.0.1:<port>/…`, so its URLs showed that port; on the default you see 43278, as above. Your `Server`
> and `Date` lines and your `sequence` may differ.

## What to notice

- **The translation is three changes:** `https`, `:43278` when no port is given, and `/heart/v1` in front of the
  path. An empty path means the public Card; a path ending at a system name means that system's Card.
- **The first request needs no login.** The public Card tells a consumer everything else, and lists the
  connections the system offers: here `bindings` is `http-server`.
- **`Heart-Version: 1.0` is on every reply,** the 501 included, and the error is `application/problem+json`, the one
  format every HEART uses.
- **Plain HTTP only because it is loopback.** To `heart://plant-server` the tool uses HTTPS, as the rule says; a
  system must refuse plain HTTP on any other address.
- **The tool gives up after 3 seconds,** the connect timeout Part 4 recommends.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal). Nothing was
written: keep `~/my-heart` for the next example.
