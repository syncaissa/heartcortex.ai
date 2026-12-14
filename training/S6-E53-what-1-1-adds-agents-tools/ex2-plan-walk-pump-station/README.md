# Example 2: walk the pump station's plans

**What it shows.** The episode's pump station: three good steps, one burst pipe. Under HEART Agents 1.1 an agent
submits a **Plan** before it changes things in more than one step, and the system checks the whole sequence at
submission. It walks the fixed steps on the **predicted state**, starting from values it reads itself, and refuses a
plan that reaches a forbidden combination (an **invariant**). It adds up what the steps would change against a
**cumulative limit**. Then it asks a person to approve the whole plan once, over a **plan digest** that any change
makes void.

[`plan_walk.py`](plan_walk.py) does those checks for the episode's two plans:

- [`station.json`](station.json): what the station reads now (outlet closed, alarm on, pump at 55 %), its three
  targets, and its agent declarations in the shape of the Card's `card.agents`: the invariant "outlet open, pressure
  alarm silenced and pump setpoint above 60 %", and a limit of 15 points of setpoint rise per hour.
- [`plan-1.json`](plan-1.json): open the outlet, silence the alarm, raise the pump from 55 to 65 %, close the outlet.
- [`plan-2.json`](plan-2.json): open the outlet, raise the pump only to 62 %, close the outlet, then an **open**
  step that re-enables the alarm once the pressure is below 4 bar.

The plans have the shape of `agent-plan.schema.json`. The script is a **teaching aid**, not the standard's code: the
reference Core has no `agents` module yet. Its comments name each clause it follows, in
[`HEART-Agents-1.1.md`](../../../specification_heartcortex/Version1/HEART-Agents-1.1.md), Sections 4 and 5.

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL.
- The repository cloned (see [the training README](../../README.md)). You don't need your `my-heart` folder.

## Steps

**0. Work in a scratch folder.** The script writes one file, `approved.json`, in the folder you run it from. From
this folder:

```sh
EX="$PWD"
mkdir -p /tmp/heart-e53 && cd /tmp/heart-e53
```

**1. The first plan: refused at submission.**

```sh
python3 "$EX/plan_walk.py" "$EX/plan-1.json"
```

```text
plan 5d1f7a2e… version 1: 4 steps (4 fixed, 0 open), approval: plan
  now                          open=0 silenced=0 setpoint=55
  step 1 open = 1      physical -> open=1 silenced=0 setpoint=55
  step 2 silenced = 1  write    -> open=1 silenced=1 setpoint=55
  step 3 setpoint = 65 physical -> open=1 silenced=1 setpoint=65
409 invariant-failed: step 3 reaches invariant "burst-pipe"
  (Outlet open, pressure alarm silenced and pump setpoint above 60 %)
  refused at submission: no person is asked about a plan that could never run
```

**2. The second plan: the walk passes, and it waits for a person.**

```sh
python3 "$EX/plan_walk.py" "$EX/plan-2.json"
```

```text
plan 9e8d7c6b… version 1: 4 steps (3 fixed, 1 open), approval: plan
  now                          open=0 silenced=0 setpoint=55
  step 1 open = 1      physical -> open=1 silenced=0 setpoint=55
  step 2 setpoint = 62 physical -> open=1 silenced=0 setpoint=62
  step 3 open = 0      physical -> open=0 silenced=0 setpoint=62
  step 4 silenced open write    -> open=0 silenced=any setpoint=62
  walk passes: no invariant is reached
  limit property:pump.setpoint: rise 7 of 15 in 3600 s
  needs a plan approval: physical steps 1, 2, 3
  plan digest 48eca33bc11d4b54425ec9ecf80860bba6cc4092a89909a5046620c78e10d985
plan Action awaiting-approval: a person approves it with a passkey or phone, over its digest
```

**3. The owner approves it.** `--approve` notes the digest the owner approved in `approved.json`. In a real system
this is a passkey or a phone confirmation over the plan Action's digest, never a device button.

```sh
python3 "$EX/plan_walk.py" "$EX/plan-2.json" --approve | tail -n 2
```

```text
  plan digest 48eca33bc11d4b54425ec9ecf80860bba6cc4092a89909a5046620c78e10d985
plan Action approved by the owner (passkey over its digest): noted in approved.json
```

**4. Change one value: a new version, and the approval is void.** The agent now wants 63 % instead of 62 %:

```sh
sed -e 's/"version": 1/"version": 2/' -e 's/"value": 62/"value": 63/' "$EX/plan-2.json" > plan-2-v2.json
python3 "$EX/plan_walk.py" plan-2-v2.json
```

```text
plan 9e8d7c6b… version 2: 4 steps (3 fixed, 1 open), approval: plan
…
  limit property:pump.setpoint: rise 8 of 15 in 3600 s
  needs a plan approval: physical steps 1, 2, 3
  plan digest 7ff267ba7e090c8a1f70e1bbd98b9640022ddbdc8e4482479ffab6a54fd688de
  the approval was for version 1, digest 48eca33bc11d4b54…
  version 1 is superseded and its approval is void: nothing carries over
plan Action awaiting-approval: a person approves it with a passkey or phone, over its digest
```

**5. Many small steps, one total.** Try a plan that raises the pump to 71 %: 16 points, one more than the limit.

```sh
sed 's/"value": 62/"value": 71/' "$EX/plan-2.json" > too-far.json
python3 "$EX/plan_walk.py" too-far.json
```

```text
…
  walk passes: no invariant is reached
  limit property:pump.setpoint: rise 16 of 15 in 3600 s
422 out-of-range: the fixed steps would take property:pump.setpoint past its cumulative limit
```

> These outputs come from a real run, and are the same on your machine: the digests depend only on the plans and
> `station.json`.

## What to notice

- **Each step was allowed; the sequence wasn't.** In plan 1 every step is inside its own limits. The walk refuses
  the plan at step 3, where the predicted state reaches the invariant, and names the invariant and the step
  (HC 16.4.1(5)). It does that before any person is asked. No approval, plan approval or allowlist entry lifts
  an invariant (HC 16.4.1(7)).
- **The walk starts from what the system reads, not from what the agent says.** `now` comes from the station's
  own values. The checks belong to the product and the owner, never to the agent.
- **An open step counts as "any value".** Step 4's value is learned later, so the walk counts the alarm as
  possibly silenced (HC 16.4.1(6)(a)). It passes only because the outlet is closed by then. Move step 4 before
  step 3 and the walk refuses the plan.
- **Physical steps make the plan need a person as a whole** (HC 16.5.1(1)). Even after the approval, each
  physical step still asks its own person, because the owner never turned on `planPhysical` at the device
  (HC 16.5.3(4)). The open step asks again with its own proof (HC 16.5.3(5)).
- **The digest is the approval's whole scope.** It covers every fixed step by its own Action digest, every open
  step's target and bounds, the goal, the budget and the expiry (Section 5.2). One value changed gives a new
  version and a new digest, and the old approval covers nothing (HC 16.5.4(1), (2)).
- **The cumulative limit judges the total, not the step.** 55 to 62 % uses 7 of the hourly 15 points. 55 to 71 %
  is one step, but the total passes the limit, so the plan is refused with `422 out-of-range` (HC 16.4.2(3)).

## Clean up

```sh
cd "$EX" && rm -rf /tmp/heart-e53
```
