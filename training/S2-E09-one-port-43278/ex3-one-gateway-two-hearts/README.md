# Example 3: one port, two HEARTs, a toy Gateway

**What it shows.** In [S2-E09](../README.md), only one process on a machine can listen on 43278, so where several
systems share an address, **one HEART Gateway holds the port for all of them** and routes each request by system
ID. Here you run two HEARTs of your own on one machine, a pump station and a business sync service, and put
[`mini_gateway.py`](mini_gateway.py) in front of them on 43278. You see the four mechanisms of the episode:
**joining** (a system sends its own Card to the Gateway's inbox), **addressing** (`/heart/v1/systems/{system ID}/…`),
**discovery** (`GET /heart/v1/systems`) and **forwarding**, where the Gateway **strips the four caller headers** and
**never passes on the caller's token**. Then you stop the Gateway and see the systems carry on.

> **A teaching toy, not the reference Gateway.** `mini_gateway.py` is about 140 lines of standard-library Python
> and leaves out most of what makes a Gateway safe: TLS, logging callers in, rate limits, signed caller headers,
> token exchange, signed Cards and pinned keys, tying each system ID to its sender, Unix sockets, aliases and
> pushed systems. The reference Gateway in `heart-core-rs` (`heartd gateway`) does all of that. Never use the toy
> for real.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Ports 43278, 43279 and 43280 free. If your `~/my-heart` from Example 1 is running on 43278, stop it first.

## Steps

All commands run in one terminal, from this folder. Programs started with `&` keep running in the background.

**1. Make two fresh HEARTs.** The same template as `~/my-heart`, each with its own name and its own local port:

```sh
START="$PWD/../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh"
PORT=43279 SYSTEM_ID=org.example.pump-station NAME="Pump Station" INSTANCE=station-1 sh "$START" ~/pump-station
PORT=43280 SYSTEM_ID=org.example.erp-sync NAME="ERP Sync" INSTANCE=sync-1 sh "$START" ~/erp-sync
```

```text
Your HEART is in ~/pump-station/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.pump-station"     # CHANGE: reverse-DNS name under a domain you own
…
Your HEART is in ~/erp-sync/heart.py. Its CHANGE lines now read:
100:SYSTEM_ID = "org.example.erp-sync"     # CHANGE: reverse-DNS name under a domain you own
…
```

**2. Start both HEARTs, and the Gateway on the one port.**

```sh
python3 ~/pump-station/heart.py 2> ~/pump-station/heart.log & P1=$!
python3 ~/erp-sync/heart.py 2> ~/erp-sync/heart.log & P2=$!
python3 mini_gateway.py 2> gateway.log & GW=$!; sleep 1
cat gateway.log
```

```text
gateway: one port for every system: http://127.0.0.1:43278  (a teaching toy, not the reference Gateway)
```

**3. Join: each system sends its own Card to the Gateway's inbox.**

```sh
for p in 43279 43280; do
  curl -s http://127.0.0.1:$p/.well-known/heart-card.json |
    curl -s -w '%{http_code}\n' -X POST --data-binary @- http://127.0.0.1:43278/heart/v1/inbox
done
tail -n 2 gateway.log
```

```text
202
202
gateway: joined org.example.pump-station, routed to http://127.0.0.1:43279/heart/v1
gateway: joined org.example.erp-sync, routed to http://127.0.0.1:43280/heart/v1
```

**4. Discovery: list every system behind the one port.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/systems | python3 -c '
import json, sys
for card in json.load(sys.stdin)["items"]:
    print(card["data"]["system"]["id"], card["data"]["system"]["name"])'
```

```text
org.example.pump-station Pump Station
org.example.erp-sync ERP Sync
```

**5. Addressing: one system's Pulse, through the Gateway.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/systems/org.example.pump-station/pulse | python3 -m json.tool
```

```text
{
    …
    "source": "/heart/org.example.pump-station/station-1",
    "type": "heart.pulse",
    …
    "heartprivacy": "public",
    "data": {
        "system": {
            "id": "org.example.pump-station",
            "name": "Pump Station",
            …
        "status": "healthy",
        …
}
```

**6. Try to claim a clearance, and send a token.**

```sh
curl -s -H 'Heart-Clearance: private' -H 'Authorization: Bearer my-secret-token' \
  http://127.0.0.1:43278/heart/v1/systems/org.example.erp-sync/pulse | python3 -m json.tool | grep heartprivacy
tail -n 3 gateway.log
```

```text
    "heartprivacy": "public",
gateway: stripped Heart-Clearance: private (a caller can't set it)
gateway: did not forward the caller's token
gateway: GET org.example.erp-sync /pulse -> 200
```

**7. A name that has not joined.** `pump-station` has no dot, so it could only be an alias. This toy routes by full
system ID only, so it has no such system:

```sh
curl -s http://127.0.0.1:43278/heart/v1/systems/pump-station/pulse; echo
```

```text
{"type": "https://heartcortex.ai/problems/not-found", "title": "not found", "status": 404, "detail": "No such system at this Gateway", "code": "not-found"}
```

**8. The Gateway goes down.**

```sh
kill $GW
curl -sS --connect-timeout 3 http://127.0.0.1:43278/heart/v1/systems; echo "exit=$?"
curl -s http://127.0.0.1:43279/heart/v1/pulse | python3 -m json.tool | grep '"status"'
```

```text
curl: (7) Failed to connect to 127.0.0.1 port 43278 after 0 ms: Connection refused
exit=7
        "status": "healthy",
```

> These outputs come from a real run. That run used test ports, so its log lines showed those; with the defaults
> you see 43278, 43279 and 43280, as above. Your `id` and `time` values differ. Your shell may also print
> `Terminated` lines.

## What to notice

- **One port, any number of systems.** The two HEARTs listen only on loopback; every caller uses 43278 and names
  the system in the path. Adding a third system adds no port to a firewall, only a join.
- **Joining is just sending your Card.** There is no other registration step. The Gateway read `endpoints.api`
  from each Card, which makes the system *routed*: the Gateway forwards each request to it live. A real Gateway
  also checks who sent the Card, its signature, and the key it pinned at the first join; that is this episode's
  homework.
- **The full system ID has dots; an alias has none.** So a ref like `pump-station` can never be mistaken for a full
  ID like `org.example.pump-station`.
- **A caller can't set its own clearance.** The Gateway stripped `Heart-Clearance: private`, and the reply is still
  `public`. A real Gateway then sets the four headers itself, from the caller it verified, and signs them over a
  network link.
- **The token stops at the Gateway.** Each hosted system chooses its own address, so a forwarded token could be
  captured and replayed. A real Gateway gets a fresh token by token exchange where a system needs one.
- **The Valve stayed in each system.** The Gateway never filtered anything: each HEART decided what an anonymous
  caller may see.
- **Without the Gateway, the systems carry on.** They still answer on their own ports and keep tending themselves.
  The toy forgets its joins when stopped; the reference Gateway keeps its registrations and the systems rejoin on
  their own.

## Stop and clean up

```sh
kill $P1 $P2
rm -rf ~/pump-station ~/erp-sync gateway.log
```
