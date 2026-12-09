# HEART Core (Rust)

Reference implementation of the [HEART Core Standard](spec/README.md): a small embedded AI runtime that understands the whole HEART API and uses it to serve people, other systems and the product it lives in.

> **Status: early reference implementation (0.13.0, HEART-CORTEX 1.1).** It passes its own conformance suite against simulated devices and a mock model. It has not been tested on physical hardware, with a real language model, or by an independent party. Do not use it in a safety function or a real-time control loop.

## What it does

- Serves the HEART API with the **HEART Full** Feature Set, on port **43278** (or the port set in `[server]`, published in the Card), over TLS or a Unix socket.
- Filters every outgoing field through the **Valve**, and records a receipt for what it sends to a model.
- Understands plain requests through `POST /heart/v1/serve`, with no model needed for direct requests.
- Sends every state change through the **approval gate**. A model can propose, but it cannot act.
- Maps product commands to real protocols with **custom definitions**. Modbus TCP and argument-list processes are included.
- Looks after itself: detects faults, raises alerts, explains and escalates, with no network.
- Runs as a **HEART Gateway** with `heartd gateway`: one port for many systems, routed live over Unix sockets or TLS, or served from what they push. A device behind NAT takes commands through the channel it holds open to the Gateway, and a fleet command needs one person's approval, not one per device.
- Takes the product's own events through a local **host feed**: one line of JSON per event.
- Holds the **kill switch** for its AI: a brain only under a lease from its Command Center, cuts from any entitled authority or broadcast, a root of authority and witnessed log proofs for wide restores, and, with `[warden]`, a **software Warden** that holds the AI's power, accepts only fresh leases on its own clock, and cuts on its AI-off control, tamper, its watchdog and fire drills (HEART Warden 1.0). Against a rogue AI or stolen keys it counts cuts across every signer: at most 4 cuts from others a day, 10 in 30 days and 40 in a year, and one unlogged wide cut in 30 days; it obeys a broad cut only at its step; outside the exempt rows of the lift table, it holds a Lift an hour and needs more parties to lift a cut than made it; it ends a drill only by its salt, takes no lease past its policy's end, and gives each key one job; nothing the brain wrote survives a cut (API Standard 7.4 rules 3.5, 9.7, 9.8, 11, 11.1, 13.1, 14, 16, 23 and 24).
- Says **who is in control** of a machine that moves, with `[authority]`: one holder; remote control as a lease that runs out by itself into the link-loss policy the Card declares (written to a file for the machine's controller); a person at the machine, on the local interface or with a reclaim button, always takes control back (API Standard 13.2 rule 24).
- Keeps **hazardous commands** to people, with `[safety]`: never automatic, armed by approval and fired by the same person within a window, preconditions read live at both steps, two people and qualifications where needed; stop requests go to the controller with no approval, and HEART never releases the safety system's own stops (API Standard 6.3 rule 6, 13.2 rule 25).
- Carries out **missions**, with `[mission]`: a plan approved once, tried first on the machine's twin, run step by step with every step still checked and hazardous steps still waiting for a person, and kept across restarts. Under a profile that selects it (`space`), a hazardous step is pre-approved: two people approve that step on the ground after the twin's simulation, and the mission fires it at its time, once, only inside its window and only if its preconditions still hold (13.2 rule 26.9); and refuses **commands that arrive too late** (`Heart-Valid-Until`) (API Standard 6.3 rules 7 and 8, 13.2 rule 26).
- Enforces **product profiles** (Part 8): a Card that claims `mobile-robot` or `space` and breaks it is refused at start with the requirement and the value (`heartd check` lists every problem); the profile's limits and link-loss policy fill what the Card leaves out; its hazardous operations are armed, then fired; under `space` every physical request must expire.
- Offers its capabilities as **MCP tools** (Model Context Protocol, revision 2026-07-28) at `/heart/v1/mcp`, published as `endpoints.mcp`. Every `tools/call` is the same `invoke` request, so it passes the same gate, approval and audit. A call that needs approval answers with the Action `id`. Nothing of the kill switch is reachable through MCP. `heart-mcp-stdio` serves local stdio clients with the token in `HEART_TOKEN`. See [`docs/MCP.md`](docs/MCP.md) (HEART Agents 1.1, Section 15).
- Gives machines **standard modules**, with `[machine]`: motion, zones, maps, tools, power, redundancy, a black box, the operator, lockouts and the environment, with one rule above all: while a lockout is in place, nothing physical runs (API Standard 13.2 rule 27).

## Layout

| Path | What it is |
|---|---|
| `crates/heart-core` | All the logic. `no_std` with `alloc`, and no I/O, so one codebase runs anywhere. |
| `crates/heartd` | Linux daemon: HTTP, TLS, Unix sockets, webhooks, adapters, storage and watchdog. |
| `crates/heart-wasm` | The same Core for browsers, with no bindings tool required. |
| `examples/pump-station` | A complete configuration, with a Modbus simulator. |
| `examples/ac-controller` | An air-conditioner controller, used by the first guide. |
| `examples/photo-editor` | A photo editor embedding the Core, used by the second guide. |
| `examples/gateway` | A HEART Gateway configuration. |
| `conformance` | End-to-end suite and its latest results. |
| `formal` | TLA+ models of the kill switch, checked with TLC; machine-checked proofs in `formal/proofs/` (TLAPS, Lean, Isabelle, Rocq, Kani); the trace checker in `formal/trace/`. |
| `spec/1.0` | Copy of the published schemas, index and test vectors. |

`heart-core` never touches the outside world. It asks its host to do things through `Effect`s, which is why the same code runs in a daemon, in a browser and on bare metal.

## Quick start

```sh
cargo build --release -p heartd

# Terminal 1: a simulated pump
python3 examples/pump-station/simulator.py

# Terminal 2: the Core
./target/release/heartd run examples/pump-station/heartd.toml

# Terminal 3: ask it how it is
curl -s http://127.0.0.1:43278/.well-known/heart-card.json
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

**Keep port 43278 free on Linux.** 43278 falls inside Linux's default range for outgoing connections (32768–60999), so an outgoing socket can briefly hold it and heartd then cannot bind. Reserve the port once on each machine:

```sh
echo "net.ipv4.ip_local_reserved_ports = 43278" | sudo tee /etc/sysctl.d/60-heart.conf
sudo sysctl --system
```

Anything beyond public reads needs an access token: see [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md).

Other commands:

| Command | Purpose |
|---|---|
| `heartd check <config>` | Validate a configuration |
| `heartd supervise <config>` | Run under the built-in watchdog |
| `heartd gateway <config>` | Run a HEART Gateway (see `examples/gateway`) |
| `heart-mcp-stdio [url]` | MCP stdio server for local clients: relays to `endpoints.mcp` with `HEART_TOKEN` ([`docs/MCP.md`](docs/MCP.md)) |

## Results

From the suites in `conformance/` on a 2-core Linux x86-64 virtual machine. Full output is in each suite's `*results.json`. To measure again, run `python3 conformance/measure.py` (or `--run` for release builds), and see `REPRODUCE.md` at the top of the repository.

| Measure | Result |
|---|---|
| Unit, behaviour and property tests (`cargo test --workspace`) | 709 passed |
| End-to-end tests, daemon | 84 of 84 passed |
| End-to-end: MCP server (`conformance/mcp.py`) | 8 of 8 |
| End-to-end tests, Gateway | 28 of 28 passed |
| End-to-end: brain switch, governance | 8 of 8 each |
| End-to-end: kill switch against a hostile Command Center | 9 of 9 |
| End-to-end: the Sannata Syndrome | 18 of 18 |
| Kill-switch vectors (`tests/vectors.rs`) | 1,281 of 1,296 run, 0 fail; the 15 `capacity` vectors are not run by design |
| TLA+ models (`formal/check.sh`) | 123 of 123 configurations as expected, 22 models |
| End-to-end: Warden | 14 of 14 |
| End-to-end: hazardous commands, missions, machine modules | 6 of 6 each |
| End-to-end: control authority and expiring commands | 7 of 7 |
| End-to-end: product profiles (Part 8) and pre-approved hazardous steps | 7 of 7 |
| WASM module, release build | 1.8 MB |

The figures below were measured on version 0.1.0 with release builds and have not yet been repeated:

| Measure | Result |
|---|---|
| `heartd` binary, including the Gateway | 2.9 MB |
| Memory at rest | 5.6 MB |
| Memory after a 20,000-request flood | 16 to 19 MB across runs |
| Gateway with 2,000 systems | about 112 MB, about 46 KB per system; joining at 185 messages/s (latest run, `conformance/gateway-results.json`) |
| Gateway, pushed Pulse read over TLS, median | 3.0 to 5.0 ms across runs |
| `GET /pulse` over TLS, median | 3.1 to 5.2 ms across runs |
| Sustained inbox rate | 1,600 to 2,000 requests/s across runs |

These come from one machine and simulated devices. Treat them as a baseline, not as a benchmark.

## Standards compliance

[`CONFORMANCE.md`](CONFORMANCE.md) lists exactly what is implemented, and what is not.

## Testing

```sh
cargo test --workspace
cargo clippy --workspace --all-targets -- -D warnings

# End to end (needs Python packages jsonschema[format] and cryptography, plus openssl and node)
cargo build --release -p heartd
cargo build --release -p heart-wasm --target wasm32-unknown-unknown
python3 conformance/run.py
python3 conformance/gateway.py
python3 conformance/brain.py && python3 conformance/warden.py && python3 conformance/governance.py
python3 conformance/killswitch.py && python3 conformance/sannata.py   # sannata.py needs libfaketime
python3 conformance/mcp.py
sh formal/trace/run.sh
TLA2TOOLS=/path/to/tla2tools.jar formal/check.sh
node conformance/wasm.mjs
```

The Valve, gate and Recall tier are tested against vectors produced by the independent Python tools in the specification.

Property and fuzz tests (thousands of random cases per rule; `HEART_PROP_CASES` sets how many) are described in [TESTING.md](TESTING.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). To report a vulnerability, see [`SECURITY.md`](SECURITY.md).

## License

Licensed under either of [Apache License 2.0](LICENSE-APACHE) or [MIT](LICENSE-MIT), at your option. Unless you state otherwise, any contribution you submit is licensed the same way, without further terms.
