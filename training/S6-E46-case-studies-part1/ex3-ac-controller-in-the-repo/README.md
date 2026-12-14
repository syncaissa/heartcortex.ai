# Example 3: look it up yourself, the AC controller in the repository

**What it shows.** The episode ([S6-E46: Case Studies, Part 1](../)) follows the AC controller guide,
[`guides/AC-Temperature-Controller.md`](../../../guides/AC-Temperature-Controller.md), and its finished example,
[`heart-core-rs/examples/ac-controller/`](../../../heart-core-rs/examples/ac-controller/). Running that example needs
a built `heartd`, but every claim of the episode about it is a line in a file you can read. Here you find, with
`grep` alone: the split, the Modbus registers, the three Tending rules, the host feed and its reserved prefixes, and
the caps that keep HEART from starving the controller.

## Prerequisites

- A shell with `grep` and `sed` (Linux, macOS or WSL). No server is started and no Rust toolchain is needed.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. Go to the example,** from this folder:

```sh
cd ../../../heart-core-rs/examples/ac-controller
ls
```

```text
card.json
custom
heartd.toml
rules.json
```

**2. The split, on the guide's first page.**

```sh
grep -n 'does \*\*not\*\* control\|keep cooling safely' ../../../guides/AC-Temperature-Controller.md
```

```text
11:HEART **watches, explains, advises and acts with permission**. It does **not** control the compressor.
21:This split is required by the standard (API Standard, Section 15). If HEART crashes, hangs or is removed, the unit must keep cooling safely.
```

**3. The first pipe: the control board's Modbus registers.** One per property and command definition.

```sh
grep -o '"register": [0-9]*' custom/*.json
```

```text
custom/compressor-running.json:"register": 40011
custom/room-temperature.json:"register": 40001
custom/set-mode.json:"register": 40022
custom/set-setpoint.json:"register": 40021
custom/turn-off.json:"register": 40022
```

**4. The three reflexes,** with no network and no AI.

```sh
grep -E '"(id|event|signal|summary)"' rules.json
```

```text
    "id": "controller-silent",
      "event": "component.failed",
        "summary": "Control board is not answering"
    "id": "short-cycling",
      "event": "compressor.started",
        "summary": "Compressor started 6 times in an hour"
    "id": "weak-cooling",
      "signal": "deltaTCelsius",
        "summary": "Cooling is weak: check the filter, then call a technician"
```

Each rule's `when` holds its numbers: 3 failures in 60 s, 6 starts in 3600 s, and `deltaTCelsius` below 6. See them
with `grep -A5 '"when"' rules.json`.

**5. The second pipe: the host feed,** in the guide, and its reserved prefixes in the Core's own code.

```sh
grep -n 'host.sock\|Names starting' ../../../guides/AC-Temperature-Controller.md
grep -rho 'reserved = \[.*\]' ../../crates/heart-core/src
grep -n 'Unlike messages from peers' -A1 ../../crates/heart-core/src/core_impl.rs
```

```text
177:In C, this is a `connect()` to `/run/heart/host.sock` and a `write()`. The socket is readable and writable by the product's own user only.
179:Event names are dotted lower case. Names starting `circulation.`, `security.` or `valve.` are refused, because they are reserved for HEART.
reserved = ["circulation.", "security.", "valve."]
1271:    /// Only the product may use this. Unlike messages from peers, these
1272-    /// events can trigger Tending rules.
```

**6. Run it: TLS, and the caps.**

```sh
sed -n 1,2p heartd.toml
grep -n 'refuses plain HTTP' ../../../guides/AC-Temperature-Controller.md
grep -n 'MemoryMax\|CPUQuota' ../../packaging/heartd.service
```

```text
# CoolAir AC controller, development settings (loopback only, no TLS).
# For a real unit: bind to the network address, and set tls_cert and tls_key.
201:2. Set `bind` to the unit's address, and add `tls_cert` and `tls_key`. `heartd` refuses plain HTTP anywhere but loopback.
17:MemoryMax=32M
18:CPUQuota=10%
```

## What to notice

- **The firmware keeps the loop.** The guide says it on line 11: HEART does not control the compressor. Its reach into
  the unit is four registers (set mode and turn off share 40022), and every write goes through a command definition with limits (Example 2).
- **The short-cycling rule waits for `compressor.started`,** an event only the firmware can send, through the host
  feed. That is the episode's first lesson: a product must report its own events. And the code says why peers can't
  do it for the firmware: only the product's own events can trigger Tending rules.
- **Reserved names are refused in one line of the Core:** an event starting `circulation.`, `security.` or `valve.`
  would pretend to be HEART's own.
- **HEART can never starve the controller:** the supplied service file caps it at 32 MB of memory and 10% of one CPU.

## Clean up

Nothing was written. Go back with `cd -`. This example does not touch your `my-heart` folder.
