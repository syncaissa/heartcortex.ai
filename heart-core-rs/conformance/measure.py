#!/usr/bin/env python3
"""Prints the footprint and speed figures of the HEART paper, from the end-to-end suites' own measurements.

  python3 conformance/measure.py                 # print the figures from the last runs (conformance/*results.json)
  python3 conformance/measure.py --run           # build release binaries, run the suites that measure, then print
  python3 conformance/measure.py --run --runs 3  # the same three times, and print each figure as a range

The paper's figures (Tables "Measured footprint and speed of Core-M" and "HEART Gateway tests and measurements")
come from a release build (`cargo build --release`), whose profile in Cargo.toml strips and optimises for size.
`run-all-tests.sh` uses the debug build, which is about ten times larger and much slower: its figures are not the
paper's. Everything here is machine-dependent. Expect the same order of magnitude, not the same digits.

Which suite measures what:
  conformance/run.py        binary and WebAssembly size, memory at rest, Pulse latency over TLS (300 requests),
                            a 20,000-request inbox flood from 4 threads (rate, errors, memory after)
  conformance/gateway.py    2,000 pushed systems behind one Gateway: memory, Pulse latency, joining rate
  conformance/authority.py  the link-loss time of a 0.5-second control lease
This script also measures the standard's API Index (bytes, and gzip -9) and counts the lines of Rust.
SPDX-License-Identifier: Apache-2.0
"""
import argparse, gzip, json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONF = ROOT / "conformance"
RELEASE = ROOT / "target" / "release" / "heartd"


def measures(name):
    f = CONF / name
    return json.loads(f.read_text()).get("measures") or {} if f.exists() else {}


def collect():
    m = {**measures("results.json"), **measures("gateway-results.json"), **measures("authority-results.json")}
    out = {}
    if "binary_bytes" in m:
        out["Daemon binary (MB)"] = m["binary_bytes"] / 1e6
    if m.get("wasm_bytes"):
        out["WebAssembly module (KB)"] = m["wasm_bytes"] / 1e3
    if "rss_rest_kb" in m:
        out["Memory at rest (MB)"] = m["rss_rest_kb"] / 1024
    if "rss_flood_after_kb" in m:
        out["Memory after a 20,000-request flood (MB)"] = m["rss_flood_after_kb"] / 1024
    if "pulse_tls_ms_p50" in m:
        out["GET /pulse over TLS, median (ms)"] = m["pulse_tls_ms_p50"]
    if "flood_req_per_sec" in m:
        out["Sustained inbox rate (requests/s)"] = m["flood_req_per_sec"]
        out["Flood errors"] = m.get("flood_errors")
    if "gateway_rss_2000_kb" in m:
        out["Gateway, 2,000 systems: memory (MB)"] = m["gateway_rss_2000_kb"] / 1024
        out["Gateway: memory per system (KB)"] = (m["gateway_rss_2000_kb"] - m["gateway_rss_before_kb"]) / 2000
        out["Gateway: pushed Pulse over TLS, median (ms)"] = m["pushed_pulse_tls_ms_p50"]
        out["Gateway: joining (messages/s)"] = m["join_messages_per_sec"]
    if "authority_link_loss_s" in m:
        out["Control lease 0.5 s: policy reached the controller after (s)"] = m["authority_link_loss_s"]
    return out


def static():
    out = {}
    # The standard's API Index, and the Core's copy of it when the two differ (between releases the copy can lag).
    standard = ROOT.parent / "specification_heartcortex" / "Version1" / "core" / "api-index-1.0.json"
    copy = ROOT / "spec" / "1.0" / "api-index-1.0.json"
    indexes = [("API Index", standard if standard.exists() else copy)]
    if standard.exists() and standard.read_bytes() != copy.read_bytes():
        indexes.append(("API Index, the Core's copy", copy))
    for name, f in indexes:
        raw = f.read_bytes()
        out[f"{name}: operations"] = len(json.loads(raw)["operations"])
        out[f"{name} (KB)"] = len(raw) / 1e3
        out[f"{name}, gzip -9 (KB)"] = len(gzip.compress(raw, 9)) / 1e3
    lines = sum(len(f.read_bytes().splitlines()) for f in (ROOT / "crates").rglob("*.rs"))
    out["Lines of Rust in crates/, tests included"] = lines
    return out


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--run", action="store_true", help="build release binaries and run the measuring suites first")
    p.add_argument("--runs", type=int, default=1, help="with --run: how many times (figures are then printed as ranges)")
    a = p.parse_args()
    rows = []
    if a.run:
        if run(["cargo", "build", "--release", "-q", "-p", "heartd"]):
            sys.exit("cargo build --release failed")
        if run(["cargo", "build", "--release", "-q", "--target", "wasm32-unknown-unknown", "-p", "heart-wasm"]):
            print("WebAssembly build failed (rustup target add wasm32-unknown-unknown); going on without it")
        for i in range(a.runs):
            print(f"\n=== run {i + 1} of {a.runs}")
            for suite in ("run.py", "gateway.py", "authority.py"):
                if run([sys.executable, str(CONF / suite), str(RELEASE)]):
                    print(f"note: {suite} did not pass every test; its measurements are still printed")
            rows.append(collect())
    else:
        rows.append(collect())
    if not rows[0]:
        sys.exit("No measurements yet: run the end-to-end suites first, or use --run.")
    binary = rows[0].get("Daemon binary (MB)", 0)
    print()
    if binary > 10:
        print(f"NOTE: the last run used a {binary:.0f} MB binary, a debug build. The paper's figures are from a release"
              " build: use --run.\n")
    print(f"{'Measure':62} Result")
    for k in rows[0]:
        vals = [r[k] for r in rows if r.get(k) is not None]
        if not vals:
            continue
        lo, hi = min(vals), max(vals)
        fmt = (lambda v: f"{v:,.0f}") if isinstance(lo, int) or lo >= 100 else (lambda v: f"{v:.2f}" if v < 10 else f"{v:.1f}")
        print(f"{k:62} {fmt(lo) if lo == hi else fmt(lo) + ' to ' + fmt(hi)}")
    for k, v in static().items():
        print(f"{k:62} {v:,.0f}" if isinstance(v, int) else f"{k:62} {v:.1f}")


if __name__ == "__main__":
    main()
