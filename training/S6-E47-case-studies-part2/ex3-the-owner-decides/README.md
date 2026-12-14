# Example 3: the model recommends, the owner decides, the HEART checks

**What it shows.** In the episode's Ask AI run ([S6-E47: Case Studies, Part 2](../)), a real model read the Docker
host's figures and recommended raising the container `web` from 0.5 to 1 CPU, and could not make the change. The
owner made it on HEART Hub and confirmed it with a code sent by email. The site signed the request, and the HEART
checked the signature, the device ID, the age and the allowed range before Docker applied it.

Here your own program's HEART gets the same kind of setting, and you play the owner and a site that misbehaves:

- [`add-cpu-setting.py`](add-cpu-setting.py) adds a CPU limit for a stand-in container `web` to your `heart.py`:
  from 0.5 to 4 CPUs in steps of 0.5, as the Docker HEART's labels give it. A request outside that is refused
  before anyone is asked. A request inside it goes to the owner through the template's own `ask_owner()`.
- [`mini_hub.py`](mini_hub.py) is a tiny local HEART Hub. The device pins its key at the first hello. You approve
  with one `curl` call, which stands in for the emailed code, and you can make it send a forged decision, an old one,
  or the same one twice.

The checks are the Python template's own (`decision_ok` and `monitor_decisions` in
[`heart.py`](../../../heart-templates/templates/python/heart.py)): the site key pinned at hello, the digest of the
change the owner saw, and at most 300 seconds old. The Docker HEART makes the same checks in Go
([`experimentalDocker/heart/monitor.go`](../../../experimentalDocker/heart/monitor.go), `check` and
`writeProperty`). `add-cpu-setting.py` changes none of them. It only adds a log line, so you can see what they
refuse. No model is used: the recommendation is yours to make.

## Prerequisites

- Python 3.8 or newer and `curl`.
- A fresh HEART from [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this
  folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

  If you already have `~/my-heart` from earlier episodes, give `start.sh` and the steps below a new folder, such as
  `~/my-heart-e47`, instead.

## Steps

**1. Add the setting.** From this folder:

```sh
python3 add-cpu-setting.py ~/my-heart
```

```text
CPU setting for web added to …/my-heart/heart.py (the old file is heart.py.before-s6e47)
```

**2. Start the mini Hub, then your HEART, reporting to it with approvals on.** Both run in the background of this
terminal, and their output goes to `hub.log` and `heart.log`.

```sh
EX=$PWD HUB=http://127.0.0.1:8787
cd ~/my-heart
python3 "$EX/mini_hub.py" > hub.log 2>&1 &
HEART_MONITOR_URL=$HUB HEART_MONITOR_APPROVALS=1 python3 heart.py > heart.log 2>&1 &
sleep 3
cat heart.log hub.log
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
HEART Monitor: register this device at http://127.0.0.1:8787/register?id=23e28974e40854e5 with claim code HDQ3T-…
22:29:40 Hub: mini HEART Hub on http://127.0.0.1:8787 (approvals on; Ctrl-C to stop)
22:29:40 Hub: hello from device 23e28974e40854e5: it pins this site's key 6L_KbiA_5g…
```

**3. Ask for 8 CPUs: outside the range.**

```sh
echo 8 > cpus.request; sleep 2; tail -n 1 heart.log
```

```text
HEART: refused web CPUs '8': from 0.5 to 4 in steps of 0.5. The site is not asked.
```

**4. Ask for 1 CPU, the model's recommendation.** The HEART asks the owner, and the site shows the change.

```sh
echo 1 > cpus.request; sleep 4; tail -n 1 heart.log; tail -n 1 hub.log
```

```text
HEART: asked the owner on the site: web CPUs 0.5 -> 1 (action 508c15be…)
22:29:46 Hub: the device asks: "CPUs for web: 0.5 to 1 CPU" (action 508c15be…)
```

**5. A forged approval, then an old one.** The first is signed with a key the device never pinned, the second with
the right key but dated 400 seconds ago.

```sh
curl -s -X POST "$HUB/owner/approve?mode=forged"; sleep 4; tail -n 1 heart.log
curl -s -X POST "$HUB/owner/approve?mode=old"; sleep 4; tail -n 1 heart.log
```

```text
{"queued": "forged", "actionId": "508c15be-3a86-4a4e-b328-6505f6205dcc"}
HEART: a decision failed the checks (signature with the pinned site key, or at most 300 s old): ignored
{"queued": "old", "actionId": "508c15be-3a86-4a4e-b328-6505f6205dcc"}
HEART: a decision failed the checks (signature with the pinned site key, or at most 300 s old): ignored
```

**6. The owner approves.** A decision signed now, with the site key:

```sh
curl -s -X POST "$HUB/owner/approve?mode=ok"; sleep 4; tail -n 1 heart.log; cat cpus.txt; echo
```

```text
{"queued": "ok", "actionId": "508c15be-3a86-4a4e-b328-6505f6205dcc"}
HEART: decision checked, applied: web CPUs 0.5 -> 1
1
```

**7. The same decision again.**

```sh
curl -s -X POST "$HUB/owner/approve?mode=replay"; sleep 4; tail -n 1 heart.log
```

```text
{"queued": "replay"}
HEART: a decision for an Action already approved: ignored
```

The whole story, as the site saw it: `cat hub.log`.

```text
…
22:29:49 Hub: owner approves "CPUs for web: 0.5 to 1 CPU"; decision signed with ANOTHER key, sent with the next report reply
22:29:53 Hub: owner approves "CPUs for web: 0.5 to 1 CPU"; decision signed with the site key, dated 400 s ago, sent with the next report reply
22:29:57 Hub: owner approves "CPUs for web: 0.5 to 1 CPU"; decision signed with the site key, sent with the next report reply
22:30:01 Hub: the last decision (approve, 508c15be…) queued again, unchanged
```

> Recorded on test ports, 44470 for the HEART and 44570 for the mini Hub (`--port`). With the defaults you see 43278
> and 8787, as above. Your device ID, claim code, keys, action IDs and times differ, and the first two lines of
> `heart.log` may come in either order.

## What to notice

- **The change can be stopped in many places.** No model here can write `cpus.request`: in the Ask AI run, the
  model had six read-only tools. The owner decides whether to ask at all. The range is checked before the site is
  asked, and again before the change is applied. The site sees the change only because approvals are turned on at the device (`HEART_MONITOR_APPROVALS=1`). A
  decision counts only if it is signed with the key the device pinned at its first hello, is at most 300 seconds old,
  and approves the very change the owner saw (its digest). And it is applied once. The episode's homework asks for
  every such place in the Docker run, including the ones this example can't show: the emailed code, and Docker
  itself.
- **The HEART trusts the signature, not the site's word.** A decision that looks right but is signed with another
  key does nothing. An old one does nothing either, even with the right key.
- **Outbound only.** The site never calls your device. Each decision rides in the reply to the device's own report,
  so the HEART needs no open port to the internet.
- **The device ID.** The Docker HEART refuses a request "for another device". Here the decision comes only in the
  reply to this device's own report, and its digest covers this system's ID.

## Stop and clean up

```sh
kill %1 %2
rm hub.log heart.log hub-key.json heart-monitor.json cpus.txt
mv heart.py.before-s6e47 heart.py
cd -
```

That stops the mini Hub and your HEART (jobs 1 and 2 in this terminal; check with `jobs`), deletes the logs, the
Hub's key and the device's monitor identity, and puts back `heart.py` as it was before step 1.
