# Docker Engine with the HEART built in: results

21 of 21 checks passed (2026-11-12T19:48:08Z).

| Check | Result | Detail |
|---|---|---|
| The patched dockerd starts and answers its Engine API | pass | storage driver overlay2 |
| The HEART answers on loopback once the daemon is serving: Card | pass | {'id': 'com.docker.engine', 'name': 'Docker Engine', 'version': '29.9.3-heart'} |
| Pulse: public view shows only the status | pass | {'intervalSec': 30, 'sequence': 1, 'status': 'healthy', 'system': {'id': 'com.docker.engine', 'instance': 'engine-1', 'name': 'Docker Engine', 'version': '29.9. |
| Pulse: the owner key adds Docker's own figures | pass | {'com.docker.engine': {'containersRunning': 0, 'containersStopped': 0, 'containersUnhealthy': 0, 'diskUsedPercent': 22.5, 'images': 0}} |
| Every reply matches the published HEART schemas | pass |  |
| Unknown paths: 501 for a known module, 404 otherwise | pass |  |
| A wrong key is refused | pass |  |
| The Engine API itself is unchanged: it does not serve HEART paths | pass | 404 |
| HEART-Rating client | pass | 8.9 Good, failed: ['P4-CACHE'] |
| Containers run under the patched daemon | pass |  |
| Fault noticed: restart-loop -> system.main-function-degraded | pass | after 3.3 s |
| Privacy: the public view of the restart-loop names no container; the owner's does | pass |  |
| Fault noticed: out of memory -> performance.memory-exhausted | pass | after 0.5 s |
| Privacy: the public view of the out of memory names no container; the owner's does | pass |  |
| Fault noticed: failing health check -> system.main-function-degraded | pass | after 1.5 s |
| Privacy: the public view of the failing health check names no container; the owner's does | pass |  |
| While faults are open the Pulse says degraded | pass | degraded |
| When the containers are gone, every container alert resolves, and the Pulse follows | pass | after 1.2 s |
| Disk: storage.nearly-full when the disk under the data root passes the threshold (lowered to 1% to trip it) | pass |  |
| HEART=off: no HEART port, and the Engine works as usual | pass |  |
| Docker's stock dockerd of the same version runs the same way, for comparison | pass |  |

| Measure | Value |
|---|---|
| mode | builtin |
| heart_binary_bytes | 91791522 |
| stock_binary_bytes | 102985168 |
| storage_driver | overlay2 |
| heart_ready_sec | 0.77 |
| heart_rating | {'rating': 8.9, 'label': 'Good', 'provisional': True, 'failed': ['P4-CACHE']} |
| containers_can_run | True |
| notice_sec_restart-loop | 3.3 |
| notice_sec_oom-killed | 0.5 |
| notice_sec_container-unhealthy | 1.5 |
| real_disk_alert_open | False |
| pulse_ms_p50 | 0.91 |
| pulse_ms_p95 | 1.25 |
| heart_rss_kb_idle | 89344 |
| heart_off_rss_kb_idle | 77056 |
| heart_off_ready_sec | 0.83 |
| stock_ready_sec | 0.63 |
| stock_rss_kb_idle | 77184 |
