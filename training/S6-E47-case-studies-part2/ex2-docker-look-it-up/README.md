# Example 2: Docker with a HEART, looked up in the published record

**What it shows.** The Docker case in the episode ([S6-E47: Case Studies, Part 2](../)) is not simulated: the HEART
was compiled into Docker's own daemon and tested with real containers and real faults. Running it again needs Go,
Docker's source and root on a Linux machine (all in
[`experimentalDocker/REPLICATE.md`](../../../experimentalDocker/REPLICATE.md)). But everything the episode claims is
in the repository as code and as recorded results, in [`experimentalDocker/`](../../../experimentalDocker/), and you
can check it with `grep` and one line of Python: the results table, the exit code 137 rule, the one door to Docker,
loopback only, and the patch script that refuses a tree it does not recognise.

## Prerequisites

- Python 3.8 or newer, and `grep`.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, nothing
  changes, and nothing is sent anywhere. Docker is not needed.

## Steps

**1. Go to the Docker HEART's package.** From this folder:

```sh
cd ../../../experimentalDocker/heart
```

**2. The results: every check, in every run.** Three runs on each of two machines, a cloud virtual machine (`vm`) and
a busy 16-core `server`, built in and as a sidecar:

```sh
python3 -c "
import json
g = json.load(open('../results/SUMMARY.json'))['groups']
for name, v in g.items():
    m = v['measures']
    print(name, ', '.join(f'{p}/{t}' for p, t in zip(v['passed'], v['total'])),
          '| rating', m[0]['heart_rating']['rating'], m[0]['heart_rating']['label'],
          'missing', m[0]['heart_rating']['failed'], '| real disk alert', [x['real_disk_alert_open'] for x in m])
"
```

```text
server-builtin 21/21, 21/21, 21/21 | rating 8.9 Good missing ['P4-CACHE'] | real disk alert [False, False, False]
server-sidecar 23/23, 23/23, 23/23 | rating 8.9 Good missing ['P4-CACHE'] | real disk alert [False, False, False]
vm-builtin 21/21, 21/21, 21/21 | rating 8.9 Good missing ['P4-CACHE'] | real disk alert [True, True, True]
vm-sidecar 23/23, 23/23, 23/23 | rating 8.9 Good missing ['P4-CACHE'] | real disk alert [True, True, True]
```

The times (restart loop, out-of-memory kill, health check, Docker stopped) and the memory are in the table in
[`results/SUMMARY.md`](../../../experimentalDocker/results/SUMMARY.md).

**3. The out-of-memory kill Docker doesn't report.** A death with exit code 137, and the three conditions:

```sh
grep -n '"137"' heart.go
grep -n 'asked :=\|reported :=\|OOMKilled &&' heart.go
```

```text
344:					if e.Action == "die" && e.Actor.Attributes["exitCode"] == "137" && h.killedAtLimit(ctx, e.Actor.ID) {
409:	asked := time.Since(h.lastKill[id]) < 30*time.Second
410:	reported := time.Since(h.lastOOM[id]) < 30*time.Second
426:	return !c.State.OOMKilled && c.HostConfig.Memory > 0
```

**4. One door: what the HEART asks Docker.** Every path it calls on Docker's Engine API socket:

```sh
grep -no '"/[^"]*"[^,]*' heart.go monitor.go | grep -v '"/heart\|"/v1\|well-known\|"/"'
grep -n 'never read' heart.go
```

```text
heart.go:336:"/events?filters="+filters
heart.go:423:"/containers/"+url.PathEscape(id)+"/json"
heart.go:459:"/_ping"
heart.go:462:"/info"
heart.go:463:"/containers/json?all=1"
monitor.go:386:"/containers/json?all=1&filters="+filters
monitor.go:394:"/containers/"+url.PathEscape(c.ID)+"/json"
monitor.go:448:"/containers/"+url.PathEscape(id)+"/stats?stream=false"
monitor.go:536:"/containers/"+url.PathEscape(p.id)+"/update"
27:// Environment variables, logs and files are never read.
```

The left-out paths are the HEART's own API (`/heart/v1/…`, the Card) and its reports to HEART Hub (`/v1/devices/…`).
The disk is measured on the host itself, as `df` does, for the disk under Docker's data root
(`statfs_linux.go`), not through the Engine API: the book's table of what a Docker HEART reads also lists
`GET /system/df`, which this code does not call.

**5. Loopback only, because it holds the socket.**

```sh
grep -n 'IsLoopback' -A1 heart.go
```

```text
286:		if ip := net.ParseIP(host); ip == nil || !ip.IsLoopback() {
287-			return nil, fmt.Errorf("HEART_ADDR %q is not a loopback address: the HEART reads the Docker socket, so it never listens on a network", h.opt.Addr)
```

**6. The patch script refuses a source tree it doesn't recognise.** Give it this folder, which is not Docker's source:

```sh
python3 ../apply_patch.py .
cd -
```

```text
…/experimentalDocker/heart is not a Moby v2 source tree
```

It checks before it writes anything. The two edits it makes to a real tree, and nothing else, are listed at the top of
[`apply_patch.py`](../../../experimentalDocker/apply_patch.py).

## What to notice

- **A record, not a claim.** 21 of 21 checks built in, 23 of 23 as a sidecar, in all three runs on both machines; the
  rating is 8.9, Good, and the one test missing is the HTTP caching test (`P4-CACHE`). The disk alert on the virtual
  machine was real: its disk really was nearly full.
- **Exit code 137 counts as out of memory only when all three hold**: nobody asked Docker to kill the container in
  the last 30 seconds (`asked`), Docker didn't report it (`reported`, `OOMKilled`), and the container has a memory
  limit (`Memory > 0`).
- **Only the public Engine API.** Containers, events, stats, `_ping` and `info` to read, and one write,
  `/containers/{id}/update`, the same call `docker update` makes, used only for a CPU or memory limit the owner
  asked for (with the owner key, or signed by the site: Example 3 plays that part). No logs, no files, no `exec`.
- **Whoever holds the socket holds the host**, so the HEART refuses to listen on anything but loopback.

## Clean up

Nothing to clean up: these commands only read the repository.
