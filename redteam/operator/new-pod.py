#!/usr/bin/env python3
"""Rents one RunPod CPU machine for a red-team round, waits until SSH is up, and adds it to the hosts file.

  python3 redteam/operator/new-pod.py NAME [--instance cpu3c-2-4] [--disk 20] [--dry-run]
  python3 redteam/operator/new-pod.py --lookup POD_ID          # print IP and SSH port of an existing pod (read only)
  python3 redteam/operator/new-pod.py --terminate POD_ID       # terminate a pod (copy its results home first)
  python3 redteam/operator/new-pod.py --balance                # account balance and spend per hour

Needs RUNPOD_API_KEY (secrets file) and an SSH key pair (default ~/.ssh/id_runpod; REDTEAM_POD_KEY to change). The
machine is plain Ubuntu 22.04 on RunPod's Secure Cloud with only sshd started; pod/setup-sandbox.sh does the rest.
--dry-run prints the request and sends nothing. The hosts file is REDTEAM_HOSTS (default ~/.config/heart/redteam-hosts.txt).
"""
import argparse, json, os, pathlib, sys, time, urllib.request

API = "https://api.runpod.io/graphql"   # RunPod's REST host did not resolve for us; GraphQL does everything needed
START = ("bash -c 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openssh-server && "
         "mkdir -p /root/.ssh /run/sshd && echo \"$PUBLIC_KEY\" > /root/.ssh/authorized_keys && "
         "chmod 600 /root/.ssh/authorized_keys && /usr/sbin/sshd; sleep infinity'")


def gql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API, body, {"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['RUNPOD_API_KEY']}"})
    out = json.loads(urllib.request.urlopen(req, timeout=60).read())
    if out.get("errors"):
        sys.exit(f"RunPod: {out['errors']}")
    return out["data"]


def ssh_port(pod_id):
    d = gql("query($id: String!) { pod(input: {podId: $id}) { id desiredStatus runtime { ports { ip publicPort privatePort isIpPublic } } } }", {"id": pod_id})
    ports = (((d.get("pod") or {}).get("runtime") or {}).get("ports")) or []
    p = next((x for x in ports if x["privatePort"] == 22 and x.get("isIpPublic")), None)
    return (p["ip"], p["publicPort"]) if p else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?")
    ap.add_argument("--instance", default="cpu3c-2-4", help="RunPod CPU instance id (cpu3c-2-4: 2 vCPU, 4 GB, $0.06/h in Nov 2026)")
    ap.add_argument("--disk", type=int, default=20, help="container disk in GB")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lookup")
    ap.add_argument("--terminate")
    ap.add_argument("--balance", action="store_true")
    a = ap.parse_args()
    if a.balance:
        print(gql("query { myself { clientBalance currentSpendPerHr } }")["myself"]); return
    if a.lookup:
        print(ssh_port(a.lookup)); return
    if a.terminate:
        print(gql("mutation($id: String!) { podTerminate(input: {podId: $id}) }", {"id": a.terminate})); return
    if not a.name:
        ap.error("NAME is needed")
    key = pathlib.Path(os.path.expanduser(os.environ.get("REDTEAM_POD_KEY", "~/.ssh/id_runpod") + ".pub")).read_text().strip()
    inp = {"name": f"rt-{a.name}", "instanceId": a.instance, "cloudType": "SECURE", "containerDiskInGb": a.disk,
           "imageName": "ubuntu:22.04", "ports": "22/tcp", "env": [{"key": "PUBLIC_KEY", "value": key}], "dockerArgs": START}
    q = "mutation($input: deployCpuPodInput!) { deployCpuPod(input: $input) { id } }"
    if a.dry_run:
        print(json.dumps({"query": q, "variables": {"input": inp}}, indent=1)); return
    pod_id = gql(q, {"input": inp})["deployCpuPod"]["id"]
    print(f"pod {pod_id} created; waiting for SSH", flush=True)
    for _ in range(60):
        got = ssh_port(pod_id)
        if got:
            break
        time.sleep(10)
    else:
        sys.exit(f"pod {pod_id}: no public SSH port after 10 minutes; check it on RunPod, terminate with --terminate {pod_id}")
    ip, port = got
    hosts = pathlib.Path(os.path.expanduser(os.environ.get("REDTEAM_HOSTS", "~/.config/heart/redteam-hosts.txt")))
    hosts.parent.mkdir(parents=True, exist_ok=True)
    with open(hosts, "a") as f:
        f.write(f"{a.name} {pod_id} {ip} {port}\n")
    print(f"{a.name} {pod_id} {ip} {port}  (added to {hosts}); sshd starts a minute or two after this")


if __name__ == "__main__":
    main()
