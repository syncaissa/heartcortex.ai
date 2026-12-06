# Pump station example

A complete HEART system: a Modbus pump simulator, one custom command, one custom property and one Tending rule.

```sh
python3 simulator.py &
../../target/release/heartd run heartd.toml
```

| File | What it shows |
|---|---|
| `card.json` | The HEART Card |
| `custom/set-flow.json` | A physical command mapped to Modbus function 6, with an interlock |
| `custom/tank-level.json` | A property mapped to a register, with scaling |
| `rules.json` | A reflex that raises an alert when the device stops answering |
| `recall-custom.json` | Used by a test that compares Rust and Python ranking |

Stop the simulator to watch the Core detect the loss, raise an alert and escalate. Start it again to watch it recover.
