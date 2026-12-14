# Example 3: a System Map for your own HEART

**What it shows.** The API Index says what *any* HEART can do: 204 operations. Most products offer far fewer. So, in
[S3-E19](../README.md), the Core builds a **System Map** at startup: what *this* system can do. The Core Standard
(Section 4.2) builds it from the system's own Card, its modules, its custom definitions, properties and
components. The map filters the index down to what really exists here, and adds the product's own commands and
values. A request is resolved against the map, so an operation the product doesn't offer is not understood.

[`system-map.py`](system-map.py) does the first part of that for your own program, from its Card alone: it keeps
the operations of the Card's Feature Set (and the ones below it) and of each module the Card lists, adds any custom
definition you give it, and then resolves one request against the map with the standard's no-model ranking and the
reference Core's threshold (0.25) and margin (0.02). It is a look at the idea, not a HEART Core: it never calls
anything. You call the operation yourself.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, such as `~/my-heart-e19`, wherever `~/my-heart` appears), and
  port 43278 free.

## Steps

Run every command from this folder.

**1. Make a fresh HEART and start it:**

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
(cd ~/my-heart && exec python3 heart.py) &
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

(Your own home folder is printed where this shows `~`.)

**2. Build the map and ask "Is it working?"**

```sh
python3 system-map.py "Is it working?"
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
Card: featureSet basic, modules []
System Map: 7 of 204 standard operations
"Is it working?" -> getPulse 1.00: GET /heart/v1/pulse, risk read
{"specversion": "1.0", … "type": "heart.pulse", … "data": {…, "status": "healthy", "sequence": 1, "intervalSec": 30}}
```

**3. Ask for something this system doesn't offer:**

```sh
python3 system-map.py "Reboot the controller"
```

```text
Card: featureSet basic, modules []
System Map: 7 of 204 standard operations
"Reboot the controller": nothing on this map matches -> not understood
  (the API Index knows postLifecycleOperation, of module-lifecycle: not on this map)
```

**4. Give your HEART the lifecycle module, and the map follows.** Stop it, and start it again with
`HEART_LIFECYCLE=1`, the template's switch for offering restart and shutdown:

```sh
kill %1
(cd ~/my-heart && HEART_LIFECYCLE=1 exec python3 heart.py) &
python3 system-map.py "Reboot the controller"
curl -s http://127.0.0.1:43278/heart/v1/lifecycle
```

```text
HEART: owner key (shown once, keep it safe): sWJAiw…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
Card: featureSet basic, modules ["lifecycle"]
System Map: 9 of 204 standard operations
"Reboot the controller" -> postLifecycleOperation 0.71: POST /heart/v1/lifecycle/{operation}, risk per-item
{"specversion": "1.0", … "type": "heart.lifecycle", … "heartprivacy": "public", "data": {"phase": "running"}}
```

Nothing is restarted: the script only resolves the request. (A restart needs the owner key, which the template
shows once and keeps in `~/my-heart/heart-lifecycle.json`.)

**5. Add a product's own definition.** Your HEART has no tank. The standard's example custom property, a tank level
read over Modbus, stands in for a product's own definition:

```sh
TANK=../../../specification_heartcortex/Version1/examples/custom/modbus-tcp-tank-level.json
python3 system-map.py "How full is the tank?"
python3 system-map.py --custom $TANK "How full is the tank?"
```

```text
Card: featureSet basic, modules ["lifecycle"]
System Map: 9 of 204 standard operations
"How full is the tank?": nothing on this map matches -> not understood
Card: featureSet basic, modules ["lifecycle"]
System Map: 9 of 204 standard operations + 1 custom
"How full is the tank?" -> com.acme.tank.level 0.50: the product's own definition
```

> These outputs come from a real run. That run used a test port (with `PORT=… sh start.sh` and
> `HEART_URL=http://127.0.0.1:…`), so its `listening` line showed that port; on the default you see 43278, as
> above. Your owner key, `id` and `time` values differ. If your HEART uses another port, put
> `HEART_URL=http://127.0.0.1:<port>` in front of `python3 system-map.py`.

## What to notice

- **The index knows the whole standard; the map knows this system.** Your Basic HEART's map has 7 of the 204
  operations, so "Reboot the controller" is not understood, even though the index has a perfect phrase for it.
- **The map follows the Card.** One module more in the Card, and the lifecycle operations are on the map. A Core
  rebuilds its map whenever a definition changes, and shows which version is live in `mapRevision`
  (`GET /heart/v1/core`); this script simply builds it fresh every time.
- **A product's own words are understood with no extra work.** The tank-level definition's title, "Tank level",
  is enough to match "How full is the tank?" at exactly one half, as in the episode.
- **Each operation carries its risk.** The Pulse is `read`; the lifecycle operation is `per-item`: its risk comes
  from the request (a restart or a factory reset), and the gate passes it at the highest risk its options give
  (API Standard, Section 13). Grounding, policy and the gate use that before anything is done.

## Stop and clean up

```sh
kill %1
rm -rf ~/my-heart
```

The first line stops the HEART. Remove `~/my-heart` only if you don't need it: later episodes build on it.
