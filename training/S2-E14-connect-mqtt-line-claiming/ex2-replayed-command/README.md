# Example 2: a replayed command is worthless

**What it shows.** The episode's attack needs no bug: a monitoring service's broker credentials leak, an attacker
records the command "start conveyor" and plays it back during a maintenance shutdown. The broker cannot tell the
replay from the original, because both come from an allowed publisher. So every MQTT command carries a token for the
target system (`heart-token`) and a signature (`heart-sig`) over five claims: `sys` (the target system), `op` (the
operation), `sha256` (a hash of the exact bytes of the command's data), `id` (the message's unique ID) and `exp` (an
expiry at most 60 seconds after sending). The device remembers each `id` until it expires.

[`command.py`](command.py) plays all three parts without a broker: the client that sends the command, the device
that checks it, and the attacker. It follows Part 4, Section 11.1 of the specification
([`HEART-Part-4-Connections-1.0.md`](../../../specification_heartcortex/Version1/HEART-Part-4-Connections-1.0.md),
rules HC 4.11.1(1) to (3)): the topic `heart/v1/{systemId}/{instance}/cmd/{operationId}`, the type
`heart.command.{operationId}`, the HTTP request as data, and no retain flag.

**What it leaves out, on purpose.** It makes no real token and no real signature: the JWS algorithms the rule names
(ES256, EdDSA) are not in Python's standard library. So it checks the claims only. In a real device the signature is
what stops an attacker from writing fresh claims; what you see here is why even a perfect copy of a real, correctly
signed command is refused. These MQTT rules are *specified*, not yet built: their test, `SEC-10-MQTT-COMMANDS`, is a
hands-on one (see Example 3).

Episode: [S2-E14, Five Ways to Connect, Part 2](../README.md).

## Prerequisites

- Python 3.8 or newer. No broker, no network: everything happens in files in this folder.

## Steps

**1. The client sends "start conveyor".** From this folder:

```sh
python3 command.py send > cmd.json
cat cmd.json
```

```text
heart-sig claims: sys op sha256 id exp (exp = send + 60 s)
{
  "topic": "heart/v1/org.example.conveyor-line/line-1/cmd/invokeCapability",
  "retain": false,
  "userProperties": {
    "heart-token": "(an access token for the target system: not made here)",
    "heart-sig": {
      "claims": {
        "sys": "org.example.conveyor-line",
        "op": "invokeCapability",
        "sha256": "UaK2PnNSt5ogvWDvyAHScjK6oiZp4BuyH0t1tTOybRw",
        "id": "370d9b00-e74d-4159-bd94-a591db85cbc9",
        "exp": 1797283524
      },
      "signature": "(JWS, ES256 or EdDSA, with the token's key: not made here)"
    }
  },
  "payload": "{\"specversion\": \"1.0\", \"id\": \"370d9b00-…\", … \"type\": \"heart.command.invokeCapability\", … \"data\": {\"path\": {\"name\": \"start-conveyor\"}, \"query\": {}, \"body\": {\"arguments\": {}}}}"
}
```

**2. The device receives it.**

```sh
python3 command.py device cmd.json
```

```text
RUN      start-conveyor on org.example.conveyor-line (then scope, clearance and the gate, as over HTTP)
```

**3. The attacker plays the recording back at once.**

```sh
python3 command.py device cmd.json
```

```text
REFUSED  id already seen: a replay
```

**4. The attacker waits for the maintenance shutdown.** `--later 130` makes the device's clock run 130 seconds ahead,
so you don't have to wait:

```sh
python3 command.py device cmd.json --later 130
```

```text
REFUSED  expired: exp passed 70 s ago, more than 60 s of skew
```

**5. The attacker changes the command instead.**

```sh
python3 command.py tamper cmd.json > bad.json
python3 command.py device bad.json
```

```text
data changed to stop-conveyor; the heart-sig claims are unchanged
REFUSED  sha256 does not match the bytes of data
```

> These outputs come from a real run. Your `id`, `exp` and the number of seconds in step 4 may differ a little.

## What to notice

- **The recording is worthless twice over.** Played back at once, its `id` has been seen. Played back later, it is
  stale. The broker allowed both publications; the device refused both.
- **The device remembers an `id` only until it expires.** Look at `seen-ids.json`: one ID with its `exp`. After
  `exp` plus the 60 seconds of skew, the expiry check refuses the message anyway, so the device never needs to keep
  IDs for ever.
- **The hash covers the exact bytes.** Changing `start-conveyor` to `stop-conveyor` breaks `sha256`. An attacker
  cannot fix the claim, because the claims are signed with a key the attacker does not have (the part left out here).
- **Never retained.** `"retain": false`: a command must not wait on the broker for the next device to subscribe.
- **Then the same checks as over HTTP.** A command that passes still meets scope, clearance and the gate, exactly as
  the same request over HTTPS would. A device too small to verify signatures takes no MQTT commands at all.

## Clean up

```sh
rm -f cmd.json bad.json seen-ids.json
```
