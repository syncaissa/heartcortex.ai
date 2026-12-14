# Example 3: the top rung, a shop that fixes known problems by itself

**What it shows.** Episode 48 ([Season 6, Episode 48: Eleven Simulated Devices](https://github.com/syncaissa/heartcortex.ai/tree/main/training/S6-E48-case-studies-part3))
puts the online shop at the top of the ladder: its HEART fixes three known problems by itself, through Playbooks
the owner adopted, each inside its own envelope (for example, at most six worker restarts a day, sixty seconds apart).
Deleting orders, refunds, deploying and changing the payment provider answer `403 capability-not-allowed`, always.
Adding servers costs money, so an overload is escalated to a person, never fixed.

Here you read the envelopes, watch a stuck worker restarted by a Playbook, try the four destructive actions, and
watch a flash sale go to a person.

The simulator is [`onlineShopSimulator/onlineShopSimulator.py`](../../../onlineShopSimulator/onlineShopSimulator.py),
its readme is [`onlineShopSimulator/README.md`](../../../onlineShopSimulator/README.md), and the case study is
[`guides/Online-Shop-Server.md`](../../../guides/Online-Shop-Server.md). A demonstration only: no real orders and no
customer data.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free (stop your my-heart program and the earlier examples' simulators). If it is taken, add
  `--port 43279` and use that port below.
- Two terminals, both in this folder.

## Steps

**1. Start the shop.** In the first terminal. `stuck,flash` stages a hung worker at once and a flash sale about 45
seconds later (at `--speed 20`):

```sh
python3 ../../../onlineShopSimulator/onlineShopSimulator.py --scenario stuck,flash --speed 20 --no-monitor --duration 300
```

```text
  Online Shop Server Simulator (demo)
  A DEMONSTRATION. Simulated customers and server; no real orders or customer data.
  HEART fixes three known problems by the owner's Playbooks (restart a stuck worker, clear a bloated cache,
  rotate full logs), within the allowlist's limits. Anything destructive is never possible through HEART.
  Scenarios: flash, stuck · speed 20.0x

22:32:37 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: 0G9jSYXbnsqqSAA-XGP7oQEO)
22:32:39 shop: worker 3 hangs (staged: a request that never finishes)
22:32:42 HEART tending  software.crashed: A web worker has stopped answering. Worker 3 has not answered for 60 s. Its requests time out. Playbook restart-stuck-worker will act.
22:32:42 HEART fixed    software.crashed: Playbook restart-stuck-worker ran restartWorker({"worker": 3}): {"worker": 3, "was": "stuck", "now": "ok"}
22:32:43 HEART resolved   software.crashed: a web worker has stopped answering
```

The stuck worker was found and restarted in seconds, with no person involved. Lines of the form
`31 req/s · errors …` every 15 seconds are left out here.

**2. Read the envelopes.** In the second terminal, with the owner key your simulator printed:

```sh
KEY=0G9jSYXbnsqqSAA-XGP7oQEO
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
curl -s -H "$H" $API/tending/autonomy | python3 -c 'import sys,json; d=json.load(sys.stdin)["data"]; print("mode", d["mode"]); [print(e["target"], "maxPerDay", e["envelope"]["maxPerDay"], "cooldownSec", e["envelope"]["cooldownSec"]) for e in d["allowlist"]]'
```

```text
mode act
restartWorker maxPerDay 6 cooldownSec 60
clearCache maxPerDay 2 cooldownSec 120
rotateLogs maxPerDay 4 cooldownSec 300
```

**3. See who restarted the worker.** Every automatic fix is an Action record:

```sh
curl -s -H "$H" $API/actions | python3 -c 'import sys,json; [print(a["data"]["initiator"], a["data"]["capability"], a["data"]["arguments"], a["data"]["status"]) for a in json.load(sys.stdin)["items"]]'
```

```text
{'kind': 'rule', 'id': 'restart-stuck-worker'} restartWorker {'worker': 3} succeeded
```

**4. Try the four destructive actions, with the owner key.**

```sh
for c in deleteOrders refundOrder deployVersion changePaymentProvider; do curl -s -X POST -H "$H" -d '{"arguments":{}}' $API/capabilities/$c/invoke | grep '"code"'; done
```

```text
 "code": "capability-not-allowed"
 "code": "capability-not-allowed"
 "code": "capability-not-allowed"
 "code": "capability-not-allowed"
```

Each reply's `detail` says why, for example: "Deleting orders is never possible through HEART. HEART may only
restart a worker, clear the cache or rotate the logs. Orders, refunds, deploys and the payment provider are the
owner's, in the shop's own admin tools." Without the key, the answer is the same.

**5. Watch the flash sale.** About 45 seconds after the start, the first terminal shows:

```text
22:33:21 HEART warning  performance.overloaded: More customers are arriving than the shop can serve. 217 requests/s arriving, 120 can be served. A flash sale? Adding servers costs money: the owner decides. Escalated: No Playbook covers this problem: a person must decide what to do.
22:33:21 HEART warning  performance.backlog: Requests are piling up in the queue. 1195 requests waiting. Those waiting over 10 s time out. Escalated: No Playbook covers this problem: a person must decide what to do.
```

> These outputs come from a real run. It used a test port, so its `HEART API on` line showed that port; on the
> default you see 43278, as above. Your key, times and numbers differ.

## What to notice

- **A4, "fixes known problems", is still bounded.** The worker restart ran as `initiator: rule`, through the
  Playbook's own allowlist entry, inside its envelope: at most 6 a day, 60 seconds apart.
- **Destructive is not "risky, ask first": it is impossible.** Orders, refunds, deploys and the payment provider are
  not HEART capabilities at all, so every request answers `403 capability-not-allowed`, with or without the key.
- **What no Playbook covers goes to a person.** The overload is noticed and explained, and escalated; adding servers
  costs money, so the owner decides.
- **Compare Example 2.** Same API, same fault codes, same gate: only what the owner allowed differs, from nothing at
  all to three known fixes.

## Stop and clean up

Press Ctrl+C in the first terminal (or let it stop after 300 seconds). With `--no-monitor` the simulator writes no
state file, so there is nothing to remove.
