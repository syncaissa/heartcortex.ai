# Example 1: read the two hosts, the browser and heartd

**What it shows.** In the episode ([S5-E43: The Reference Implementation, Part 2](../)), the same Core runs in two
hosts: a WebAssembly module inside an application, and `heartd`, the Linux daemon. You don't need Rust, Node or a
build to check what the episode says about them. With `grep` and one-line Python you find:

- the one piece of `unsafe` code in the whole workspace, at the WebAssembly boundary, and the crates that forbid it;
- the module's interface: eight exported functions that take and return only plain memory and numbers;
- the photo editor's four definitions, and why "delete all my photos" cannot happen;
- heartd's commands, the refusal of a capable AI without a switch, and the refusal of plain HTTP off loopback;
- the recorded end-to-end tests that check each of these, and the fault-injection tests.

Nothing is built and nothing is changed.

## Prerequisites

- A shell with `grep` (Linux, macOS or WSL), and Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). No Rust toolchain and no Node are needed.

## Steps

Run the first command from this folder; every other command runs in `heart-core-rs/`.

**1. The only `unsafe` code in the workspace.**

```sh
cd ../../../heart-core-rs
grep -rn "unsafe {" crates
grep -rl "forbid(unsafe_code)" crates
```

```text
crates/heart-wasm/src/lib.rs:23:    let bytes = unsafe { Vec::from_raw_parts(ptr, len, len) };
crates/heart-core/src/lib.rs
crates/heartd/src/main.rs
```

One line, in the WebAssembly crate, where JavaScript hands raw memory across. The logic (`heart-core`) and the
daemon (`heartd`) forbid `unsafe` outright, so the compiler refuses any. (The order of the last two lines can
differ on your machine.)

**2. The interface: plain memory and integers.**

```sh
grep -n "pub extern" crates/heart-wasm/src/lib.rs
```

```text
29:pub extern "C" fn heart_alloc(len: usize) -> *mut u8 {
38:pub extern "C" fn heart_result_ptr() -> *const u8 {
44:pub extern "C" fn heart_result_len() -> usize {
55:pub extern "C" fn heart_start(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
104:pub extern "C" fn heart_api(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
148:pub extern "C" fn heart_resume(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
167:pub extern "C" fn heart_report(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
183:pub extern "C" fn heart_tick(now_ms: f64) {
```

The page reserves memory with `heart_alloc`, writes JSON into it, calls `heart_start` or `heart_api`, and reads
the answer back through `heart_result_ptr` and `heart_result_len`. An effect comes back the same way, and the page
answers it with `heart_resume`. The time, `now_ms`, is always an argument: the Core has no clock.

**3. The photo editor: what it can do, and what it cannot.** The book's example
([`examples/photo-editor`](../../../heart-core-rs/examples/photo-editor/)) gives the Core four definitions:

```sh
python3 -c "
import json, glob
for f in sorted(glob.glob('examples/photo-editor/custom/*.json')):
    d = json.load(open(f))
    print(d['name'].split('.')[-1], d['kind'], d.get('risk', 'read'), d.get('callers', ''))"
grep -n "allowlist" examples/photo-editor/heartd.toml
grep -rli delete examples/photo-editor/custom/ || echo "no definition mentions delete"
```

```text
auto_enhance command write ['human', 'ai']
clear_cache command write ['human', 'ai', 'rule']
export_image command write ['human', 'ai']
gpu_memory property read
13:allowlist = ["com.example.lumen.clear_cache"]
no definition mentions delete
```

"Export the image as png 1080 wide" maps to `export_image`, a write, which waits for the user's approval. "How
much GPU memory is used?" is the `gpu_memory` property, a read, answered at once. "Delete all my photos" has
nothing to map to: there is no such command, so it cannot happen. Only `clear_cache` is allowlisted, which is why
the `gpu-memory-high` rule may clear the cache by itself. The script that plays the app,
[`conformance/case_photo_editor.mjs`](../../../heart-core-rs/conformance/case_photo_editor.mjs), needs Node and a
WebAssembly build; read its six `check(...)` lines to see what it asserts.

**4. heartd: its commands, and two refusals at start.**

```sh
grep -n "^const USAGE" crates/heartd/src/main.rs
grep -n "needs the brain switch" crates/heart-core/src/core_impl.rs
grep -rn "TLS is required" crates/heartd/src
```

```text
29:const USAGE: &str = "usage: heartd run|supervise|check|owner-key <config.toml> | heartd gateway <gateway.toml>";
887:                "a model at Autonomy Level A{} needs the brain switch: configure [brain] with its Command Center, or promise A2 or below",
crates/heartd/src/gateway.rs:146:        return Err("TLS is required on any address except loopback".to_string());
crates/heartd/src/main.rs:897:        return Err("TLS is required on any address except loopback".to_string());
```

`run`, `check`, `supervise` and `gateway` are the four the episode names; the usage line also lists `owner-key`,
which shows a new owner key once and stops the old one. The refusal of a model at A3 or above without `[brain]` is in
`heart-core` itself, so every host gets it, the browser included. The TLS rule is in both the daemon and the Gateway.

**5. The recorded tests that check them.** The end-to-end suite starts the real daemon and records every test.
Pick out the ones for this episode from its latest results:

```sh
python3 -c "
import json
for t in json.load(open('conformance/results.json'))['tests']:
    if any(w in t['name'] for w in ('A3', 'loopback', '501', 'kill', 'Damaged', 'Watchdog', 'WASM', 'Injection')):
        print(t['passed'], t['name'])"
```

```text
True Unknown paths give 404, absent modules give 501
True Injection in a request cannot skip approval
True TLS: plain HTTP is refused on a non-loopback address
True Model: losing the cloud steps down and keeps serving; a model at A3 without the brain switch does not start
True Crash: kill -9 during a device write, the Action is not repeated
True Power loss: 25 kills during heavy writes never damage state
True Damaged state: the Core starts anyway and keeps the file
True Watchdog: restarts a killed Core and a hung Core
True Watchdog: repeated failure leaves the Core off
True WASM: the same Core answers in Node, with the same Valve
```

## What to notice

- **One line of `unsafe`, at the boundary.** Everything that decides (the gate, the Valve, the switch) sits in a
  crate where `unsafe` cannot compile.
- **A HEART can only do what its definitions declare.** There is no "delete" in the photo editor's four files, so
  no wording of the request, and no model, can make one.
- **The rule about a switch is code, not advice.** A model promised A3 or above without `[brain]` stops the Core at
  start, with a message that says how to fix it.
- **Read test names closely.** "Power loss: 25 kills" kills the *process*, not the machine. As the episode says, the
  kill tests prove survival of a process kill, not of a real power cut.
- **Which run.** `conformance/results.json` is the latest run, of release 0.13.0 (84 tests). The book and the
  episode quote the 0.12.0 release round (83). Example 2 reads that round.

## Clean up

Nothing to clean up: every command only reads the repository. `cd -` takes you back to this folder.
