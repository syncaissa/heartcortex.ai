# Example 3: standing orders: strict to grant, easy to remove

**What it shows.** Attack S2: some operations do nothing by themselves but decide what may happen *later* without a
person: a Playbook, a schedule, a higher autonomy ceiling. In the book's story, a facilities AI may add Playbooks
"because it only adds rules", and adds "when the temperature exceeds 18 °C, open all fire dampers". The rule that
closes it: **every change to authority is destructive**, so a person adopts it with proof of presence. Making
things **safer stays easy**: lowering the ceiling to 2 or below is Stop.

You try both directions on the birdhouse camera: adding a Playbook over the network, lowering the autonomy ceiling,
and raising it again. Then you look up the reference Core's own test of "an AI cannot adopt a Playbook".

The camera is the repository's [birdhouse simulator](../../../birdhouseSimulator/), with two Playbooks the owner
adopted, which change the zoom. It uses [`brief.py`](../ex2-the-door-waits/brief.py) from Example 2 to print the
lines that matter.

Episode: [S3-E23, Six Attacks With No Bug, Part 1](../README.md).

## Prerequisites

- Python 3.8 or newer, `curl`, `grep`, and a shell (Linux, macOS or WSL).
- Port 43280 free. If Example 2's camera is still running, stop it first (its clean-up step).

## Steps

**1. Start the camera, and pick up its owner key.** From this folder:

```sh
python3 ../../../birdhouseSimulator/birdhouseSimulator.py --no-monitor > bh.log 2>&1 &
KEY=$(sed -n 's/.*private views: \(.*\))$/\1/p' bh.log)
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43280/heart/v1
B=../ex2-the-door-waits/brief.py
```

**2. The standing orders it has.** Each Playbook records who made it, who adopted it, and whether it was adopted
as physical.

```sh
curl -s -H "$H" $API/tending/rules | python3 $B
```

```text
adopted            zoom-out-for-a-crowd  origin owner, adopted by owner, adopted as physical: False
adopted            zoom-in-on-the-eggs  origin owner, adopted by owner, adopted as physical: False
```

**3. Add one over the network, with the owner key**: "when the box is warmer than 18, light the IR at 60 %".

```sh
curl -s -X PUT -H "$H" \
  -d '{"enabled": true, "when": {"signal": "box_temp", "op": ">", "value": 18}, "then": {"capability": "camera.ir_level", "arguments": {"value": 60}}}' \
  $API/tending/rules/ir-on-when-warm | python3 $B
```

```text
403 capability-not-allowed: Only the zoom and the IR light can be changed (POST /heart/v1/capabilities/{name}/invoke). Playbooks and the allowlist are adopted at the box, not over the network.
```

**4. Make it safer: lower the ceiling to 2.** That is Stop, and it happens at once.

```sh
curl -s -H "$H" $API/tending/autonomy | python3 $B
curl -s -X PUT -H "$H" -d '{"max": 2}' $API/tending/autonomy | python3 $B
```

```text
ceiling (max) 4 · current level 4 · mode act
ceiling (max) 2 · current level 2 · mode observe · stopped: the owner lowered autonomy
```

**5. Raise it back to 4.** More authority: it waits, and the key can't approve it.

```sh
curl -s -X PUT -H "$H" -d '{"max": 4}' $API/tending/autonomy | python3 $B
ID=$(curl -s -H "$H" $API/actions | python3 $B --id)
curl -s -H "$H" -d '{"decision": "approve"}' $API/actions/$ID/decision | python3 $B
```

```text
awaiting-approval  PUT /heart/v1/tending/autonomy {"max": 4}
  Waiting for a person at the box: check the code 3584CE on the camera's light, then press the button (in this simulator: touch button.press).
403 presence-required: A person must be present: press the button at the box. The owner key alone cannot approve a waiting change.
```

**6. Be the person at the box.**

```sh
touch button.press
sleep 2
curl -s -H "$H" $API/tending/autonomy | python3 $B
grep "STOP\|resumed" bh.log
```

```text
ceiling (max) 4 · current level 4 · mode act
21:37:11 HEART STOP       the owner lowered autonomy: no Playbook acts until a person resumes them at the box
21:37:11 HEART action     Playbooks resumed, approved by a person at the box
```

**7. Look it up: the reference Core's own test.** The episode's listing, in the repository:

```sh
grep -n -A17 "fn an_ai_cannot_adopt" ../../../heart-core-rs/crates/heart-core/tests/behaviour.rs | grep "fn \|//\|status"
```

```text
618:fn an_ai_cannot_adopt_a_playbook_and_only_an_administrator_can() {
626-    // An approver without heart.admin cannot adopt it.
629-    assert_eq!(r.json()["data"]["status"], "failed");
632-    // An administrator, in person, can.
635-    assert_eq!(done(core.api(approve(&id, admin), T0)).json()["data"]["status"], "succeeded");
```

> These outputs come from a real run, on a test port (`--port`). Your codes and times differ.

## What to notice

- **Adding a standing order is never an ordinary write.** This small camera goes further than the standard needs: it
  takes no Playbooks over the network at all, only at the box. A full HEART takes them through
  `PUT /heart/v1/tending/rules/{id}`, as a destructive change that a person holding `heart.admin` adopts with proof
  of presence, and whatever an AI makes there stays `proposed` (step 7).
- **Strict to grant, easy to remove.** Lowering the ceiling to 2 needed nothing but the key and took effect at once;
  raising it again is a change to authority, so it waited for a person, and the key alone could not approve it.
- **Stop sticks.** After Stop, no Playbook acts until a person resumes them at the box.
- **Who adopted each Playbook is on record** (`adoptedBy`, `adoptedPhysical`), so a standing order always has an
  author.

## Stop and clean up

```sh
kill %1
rm -f bh.log button.press
```
