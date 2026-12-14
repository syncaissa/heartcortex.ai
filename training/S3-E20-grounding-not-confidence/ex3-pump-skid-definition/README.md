# Example 3: the pump skid, from register to capability

**What it shows.** Episode 20 ([S3-E20: Grounding, Not Confidence](../)) says most product work lives at step three
of the ladder: **custom definitions**, small JSON documents that describe a command in standard terms and map it to
what the device really understands. The pump skid speaks Modbus TCP, and two of the standard's published definitions
describe it: [`modbus-tcp-tank-level.json`](../../../specification_heartcortex/Version1/examples/custom/modbus-tcp-tank-level.json)
(a property: register 0, scaled by 0.1, in cm) and
[`modbus-tcp-pump-set_flow.json`](../../../specification_heartcortex/Version1/examples/custom/modbus-tcp-pump-set_flow.json)
(a command: an integer from 0 to 120, written to register 20, physical, humans only, guarded by the tank level).

[`preview.py`](preview.py) does what the reference Core does with a definition, in Python with the standard library
only: it checks the injection rules when the definition loads, validates the arguments against its `inputSchema`,
and shows the exact native request **without sending it**, in the shape of the Core's
`POST /heart/v1/custom/{name}/preview` reply. It can also decode a raw value and test a guard. It never talks to a
device. The code it copies is in
[`custom.rs`](../../../heart-core-rs/crates/heart-core/src/custom.rs) and
[`schema.rs`](../../../heart-core-rs/crates/heart-core/src/schema.rs).

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, and nothing
  is sent anywhere.

## Steps

From this folder. A definition can be named by its file name in the spec's `examples/custom/` folder. The
episode's slide shortens the file names and uses two shell variables; to type it that way:

```sh
RAW='{"registers": [1234]}'
INJECTED='{"tempCel": "210\nM140 S300"}'
```

**1. The tank level: a raw register becomes centimetres.**

```sh
python3 preview.py modbus-tcp-tank-level.json --raw '{"registers": [1234]}'
```

```text
definition: com.acme.tank.level (property, modbus-tcp)
raw {"registers": [1234]} -> {"value": 123.4} cm
```

**2. Set the flow to 45: the exact Modbus request, not sent.**

```sh
python3 preview.py modbus-tcp-pump-set_flow.json '{"litresPerMin": 45}'
```

```text
definition: com.acme.pump.set_flow (command, modbus-tcp)
{"native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 20, "value": 45}, "timeoutMs": 2000}, "sent": false}
```

**3. 150, and a low tank.**

```sh
python3 preview.py modbus-tcp-pump-set_flow.json '{"litresPerMin": 150}'
python3 preview.py modbus-tcp-pump-set_flow.json '{"litresPerMin": 45}' --reading com.acme.tank.level=8
```

```text
definition: com.acme.pump.set_flow (command, modbus-tcp)
refused: arguments/litresPerMin: above maximum. Nothing reaches the device.
definition: com.acme.pump.set_flow (command, modbus-tcp)
{"native": {… "request": {"function": 6, "register": 20, "value": 45}, …}, "sent": false}
guard com.acme.tank.level > 10: read 8.0, fails, so the command is refused
```

**4. Injection: a second G-code line smuggled into the nozzle temperature.**

```sh
python3 preview.py gcode-printer-set_nozzle.json '{"tempCel": 210}'
python3 preview.py gcode-printer-set_nozzle.json '{"tempCel": "210\nM140 S300"}'
```

```text
definition: com.acme.printer.set_nozzle (command, gcode)
{"native": {"protocol": "gcode", "target": "serial:/dev/ttyACM0", "request": "M104 S210", "timeoutMs": 2000}, "sent": false}
definition: com.acme.printer.set_nozzle (command, gcode)
refused: arguments/tempCel: expected integer. Nothing reaches the device.
```

**5. A definition that is refused before it can ever run.** [`unsafe-show-file.json`](unsafe-show-file.json) is
deliberately unsafe: a free-text `filename` pasted into a shell command line.

```sh
python3 preview.py unsafe-show-file.json '{"filename": "notes.txt"}'
```

```text
definition: org.example.edge.show_file (command, process)
refused when loaded: org.example.edge.show_file: string input filename needs enum or pattern
```

> These outputs come from a real run.

## What to notice

- **One reviewable document.** The description, the limits, the guards and the native mapping of "set flow" are all
  in one JSON file. Register 20 is the one that one-based Modbus numbering calls 40021.
- **The caller never sees Modbus.** It sends `{"litresPerMin": 45}`; the definition turns that into function 6,
  register 20, value 45. A placeholder that is the whole string keeps its type, so 45 stays a number.
- **Arguments are validated before substitution.** 150 is refused by the schema (0 to 120), and so is the G-code
  injection, because `tempCel` must be an integer: `M140 S300` never reaches the printer.
- **A guard that can't be checked counts as failed.** The tank level is read from the device right before sending;
  at 8 cm the interlock "above 10" fails. (Here you type the reading; the Core reads it itself.)
- **Unsafe definitions are refused when they load.** A string input in a placeholder needs an `enum` or a `pattern`.
  Fix that, and the next rule bites: the `process` adapter needs an `argv` list, because it never invokes a shell.
- **Preview sends nothing.** In the Core, preview needs private clearance, because it shows the native mapping; and
  creating or changing a definition is destructive, so a person must approve it and an AI never can on its own.

## Clean up

Nothing to clean up: the script only reads files.
