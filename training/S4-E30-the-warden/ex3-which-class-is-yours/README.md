# Example 3: which kill-switch class is your program?

**What it shows.** The episode ([S4-E30: The HEART Warden](../)) sorts products into four kill-switch classes, KS-0
to KS-3, by one rule of thumb: if the AI runs in the cloud, the software switch is enough; if it runs on the device,
the Warden takes the decision away from that machine's software. Here you look up the class your own `my-heart`
program states, then use [`which_class.py`](which_class.py) to see which class it would take, and what that costs,
if its model ran on board. The helper applies the class table of HEART Warden 1.0, Section 2
([`HEART-Warden-1.0.md`](../../../specification_heartcortex/Version1/HEART-Warden-1.0.md)), and its rule that a
product that's unsure takes the higher class.

**Prerequisites.** Python 3.8 or newer, and a shell (Linux, macOS or WSL). Your `my-heart` folder from
[S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). Nothing is run on a port.

## Steps

**1. Start from a fresh my-heart.** If you don't have `~/my-heart` yet, make it from this folder
(`training/S4-E30-the-warden/ex3-which-class-is-yours`):

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
```

**2. Read the class your program states:**

```sh
grep -n '^KS_CLASS' ~/my-heart/heart.py | tr -s ' '
grep -n '"class": KS_CLASS' ~/my-heart/heart.py | cut -c1-60
```

```text
988:KS_CLASS = "KS-0" # the kill switch class (card.brain.class): no Warden, the Core judges every cut
913:                    "class": KS_CLASS})
2170:    return {"type": "renewal", "system": SYSTEM_ID, "cl
```

Your program is KS-0. When its brain is on (`HEART_BRAIN=1`), the brain is a cloud model reached through the Command Center,
and it states its class in its hello (line 913) and in every renewal (line 2170).

**3. Check that with the helper.** The model runs only in the cloud:

```sh
python3 which_class.py --model cloud
```

```text
class KS-0: the model runs only in the cloud
  needs: no Warden: the Command Center's software switch in full
  drills: a fire drill at least every 90 days
  extra cost per unit (first estimate): $0
```

**4. Now put the model on board.** The farm robot from the episode runs its model on the device at A3:

```sh
python3 which_class.py --model device --level 3
```

```text
class KS-2: a model on board, A3
  needs: a separate Warden chip, heartbeat power switch, AI-off control
  drills: a fire drill at least every 90 days
  extra cost per unit (first estimate): about $15 to $50 ($50 to $250 with the sealed case)
```

**5. Be unsure.** A model on board at A1 (the default level), and you can't say whether the product counts as physical:

```sh
python3 which_class.py --model device --physical unsure
```

```text
class KS-2: a model on board, A1, physical
  unsure about physical: the higher class is taken
  needs: a separate Warden chip, heartbeat power switch, AI-off control
  …
```

Try `--physical no` (KS-1) and `--far yes` (KS-3) too.

**6. Look up the table the helper applies, and one limit of the software Warden:**

```sh
awk '/^### Which products/,/^### What it costs/' ../../../specification_heartcortex/Version1/HEART-Warden-1.0.md | grep KS
grep -o "A product that has only the software Warden[^(]*" ../../../specification_heartcortex/Version1/HEART-Warden-1.0.md
```

```text
| **KS-0** | A thermostat, a greenhouse controller, an online shop, any device whose AI is a cloud model |
| **KS-1** | A photo editor or office app on a laptop or phone, with a small local model |
| **KS-2** | A farm robot, a pump station or a lab instrument with an on-board model |
| **KS-3** | An excavator, a delivery drone, a warehouse fleet, a planetary rover |
A product that has only the software Warden shall not claim class KS-1 or above outside tests 
```

## What to notice

- **Your program is honest about itself.** `KS-0` means no Warden: the Core judges every cut, and that is enough
  because its brain lives in the cloud. Cutting it means the Command Center stops answering.
- **Where the model runs decides almost everything.** The same product moves from KS-0 to KS-2 when its model moves
  on board at A3, or when it is physical.
- **Unsure means the higher class.** HEART Warden 1.0, HC 12.2(4): a product whose class is unclear takes the higher
  of the two classes it could be in. A Part 8 product profile may require a higher class too, never a lower one, so
  check your profile's `brain.minWardenClass` as well.
- **The software Warden is not a hardware Warden.** It protects against a Command Center that signs anything, not
  against a compromised host it runs on, so on its own it never earns KS-1 or above outside tests.
- **The costs are first estimates** per unit at volume, to be replaced by measured figures.

## Clean up

Nothing to clean up: the helper writes no files. **Keep `~/my-heart`**: later episodes build on it.
