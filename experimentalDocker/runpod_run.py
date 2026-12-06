#!/usr/bin/env python3
"""Runs pod_main.sh on a RunPod CPU pod: build Docker with the HEART, test it, upload to B2. EXPERIMENTAL.
SPDX-License-Identifier: Apache-2.0

Usage: python3 runpod_run.py [--minutes 90] [--vcpu 8]
Reads RUNPOD_API_KEY and the B2 settings from the environment (never printed). The pod gets only the B2 settings.
It always terminates the pod at the end: when B2 has results/<run>/DONE or FAILED, or when time runs out.
"""
import argparse, json, os, pathlib, subprocess, sys, tarfile, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from b2 import B2  # noqa: E402

API = "https://rest.runpod.io/v1"
IMAGE = "golang:1.26.10-bookworm"


def rp(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {os.environ['RUNPOD_API_KEY']}", "Content-Type": "application/json", "User-Agent": "heart-docker-runner/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:800]


def bundle(path):
    with tarfile.open(path, "w:gz") as t:
        for f in ("apply_patch.py", "b2.py", "pod_main.sh", "test_heart_docker.py", "runpod_run.py", "README.md"):
            if (HERE / f).exists():
                t.add(HERE / f, f"experimentalDocker/{f}")
        for f in sorted((HERE / "heart").rglob("*")):
            if f.is_file() and (f.suffix == ".go" or f.name == "go.mod"):
                t.add(f, f"experimentalDocker/heart/{f.relative_to(HERE / 'heart').as_posix()}")
        t.add(ROOT / "specification_heartcortex" / "Version1" / "schemas" / "1.0", "specification_heartcortex/Version1/schemas/1.0")
        t.add(ROOT / "heart-rating" / "client", "heart-rating/client")
        t.add(ROOT / "heart-rating" / "metrics" / "heart-metrics.json", "heart-rating/metrics/heart-metrics.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=90)
    ap.add_argument("--vcpu", type=int, default=8)
    a = ap.parse_args()
    run_id = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    b2 = B2()
    tgz = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / f"heart-docker-bundle-{run_id}.tgz"
    bundle(tgz)
    key = f"experimentalDocker/scripts/bundle-{run_id}.tgz"
    b2.upload(tgz, key)
    tgz.unlink()
    url = b2.download_url_for(key, 6 * 3600)
    start = ("set -x; apt-get update -qq && apt-get install -y -qq python3 curl >/dev/null; mkdir -p /work && "
             f"curl -fsSL '{url}' -o /tmp/b.tgz && tar xzf /tmp/b.tgz -C /work && bash /work/experimentalDocker/pod_main.sh; sleep infinity")
    env = {k: os.environ[k] for k in ("B2_KEY_ID", "B2_APP_KEY", "B2_BUCKET_NAME", "B2_BUCKET_ID")}
    env["RUN_ID"] = run_id
    body = {"name": f"heart-docker-{run_id}", "imageName": IMAGE, "computeType": "CPU", "vcpuCount": a.vcpu,
            "cpuFlavorIds": ["cpu5c", "cpu3c", "cpu5g", "cpu3g"], "containerDiskInGb": 40, "env": env,
            "dockerStartCmd": ["bash", "-c", start], "cloudType": "SECURE"}
    s, pod = rp("POST", "/pods", body)
    if s >= 300:
        sys.exit(f"RunPod refused the pod: {s} {pod}")
    pod_id = pod["id"]
    print(f"run {run_id}: pod {pod_id} ({pod.get('machine', {}).get('cpuFlavorId', '?')}, ${pod.get('costPerHr', '?')}/h) started", flush=True)
    done, t0 = None, time.time()
    try:
        while time.time() - t0 < a.minutes * 60:
            time.sleep(60)
            names = {n.rsplit("/", 1)[1] for n, _ in b2.ls(f"experimentalDocker/results/{run_id}/")}
            st, info = rp("GET", f"/pods/{pod_id}")
            status = info.get("desiredStatus") if isinstance(info, dict) else st
            print(f"{int((time.time() - t0) / 60):3d} min: pod {status}; results so far: {sorted(names)[:8]}", flush=True)
            if "DONE" in names or "FAILED" in names:
                done = "DONE" if "DONE" in names else "FAILED"
                break
    finally:
        s, _ = rp("DELETE", f"/pods/{pod_id}")
        print(f"pod {pod_id} terminated ({s}) after {int((time.time() - t0) / 60)} min; outcome: {done or 'timed out'}", flush=True)
    sys.exit(0 if done == "DONE" else 1)


if __name__ == "__main__":
    main()
