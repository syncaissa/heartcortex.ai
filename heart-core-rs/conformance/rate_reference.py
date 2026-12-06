#!/usr/bin/env python3
"""Rates the reference daemon with the HEART-Rating client, in the end-to-end test configuration.

Reproduces the paper's "HEART-Rating" result for the reference implementation: heartd runs the simulated pump station
of conformance/run.py (same configuration, same simulated Modbus device), this script makes the tester tokens the
client asks for (heart-rating/README.md, "Add tokens"), and runs heart-rating/client/heart_rating.py against it with
--allow-changes. Hands-on tests are not done here, so the rating is at most 8.9, provisional, as in the paper.

Usage, from heart-core-rs/:
  python3 conformance/rate_reference.py [path/to/heartd] [--metrics FILE]
The default metrics file is the repository's (heart-rating/metrics/heart-metrics.json). The paper quotes the rating
under the metrics version it names; a later metrics file may add tests. Takes under a minute. Uses port 43278.
Needs: jsonschema[format], cryptography, openssl. The full report goes to conformance/rating-reference.json.
SPDX-License-Identifier: Apache-2.0
"""
import json, shutil, subprocess, sys

args = sys.argv[1:]
metrics = None
if "--metrics" in args:
    i = args.index("--metrics")
    metrics = args[i + 1]
    del args[i:i + 2]
sys.argv = sys.argv[:1] + args[:1]
import run  # noqa: E402  shared helpers: the daemon's test configuration, tokens, the simulated device
from run import HEART, MODBUS, TMP, Daemon, simulator, token  # noqa: E402

REPO = run.ROOT.parent
metrics = metrics or str(REPO / "heart-rating" / "metrics" / "heart-metrics.json")


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost",
                    "-addext", "basicConstraints=critical,CA:FALSE"], check=True, capture_output=True)
    sim = simulator.start(MODBUS)
    d = Daemon("rating").start(HEART)
    tester = {"tokens": {
        "reader": token("tester-reader", "internal", "heart.read"),
        "wrongAudience": token("tester-reader", "internal", "heart.read", aud="org.example.another-system"),
        "expired": token("tester-reader", "internal", "heart.read", exp=-120),
        "boundNoProof": token("tester-reader", "internal", "heart.read", cnf={"jkt": "A" * 43}),
        "ai": token("tester-ai", "internal", "heart.read heart.admin heart.invoke", kind="ai"),
        "agent": token("tester-agent", "internal", "heart.read heart.approve", act={"sub": "an-ai-agent"}),
        "human": token("tester-human", "private", "heart.read heart.admin heart.approve"),
    }}
    config = TMP / "tester.json"
    config.write_text(json.dumps(tester))
    out = run.ROOT / "conformance" / "rating-reference.json"
    try:
        rc = subprocess.run([sys.executable, str(REPO / "heart-rating" / "client" / "heart_rating.py"),
                             f"https://127.0.0.1:{HEART}", "--metrics", metrics, "--config", str(config),
                             "--ca", str(TMP / "cert.pem"), "--allow-changes", "--json", str(out)]).returncode
    finally:
        d.stop()
        sim.shutdown()
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nFull report: {out}")
    sys.exit(rc)


if __name__ == "__main__":
    main()
