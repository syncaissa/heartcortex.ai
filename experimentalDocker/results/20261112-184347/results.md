# Docker Engine with the HEART built in: results

12 of 13 checks passed (2026-11-12T18:46:53Z).

| Check | Result | Detail |
|---|---|---|
| The patched dockerd starts and answers its Engine API | pass | storage driver vfs |
| The HEART answers on loopback once the daemon is serving: Card | pass | {'id': 'com.docker.engine', 'name': 'Docker Engine', 'version': '29.9.3-heart+heart'} |
| Pulse: public view shows only the status | pass | {'intervalSec': 30, 'sequence': 1, 'status': 'healthy', 'system': {'id': 'com.docker.engine', 'instance': 'engine-1', 'name': 'Docker Engine', 'version': '29.9. |
| Pulse: the owner key adds Docker's own figures | pass | {'com.docker.engine': {'containersRunning': 0, 'containersStopped': 0, 'containersUnhealthy': 0, 'diskUsedPercent': 5.2, 'images': 0}} |
| Every reply matches the published HEART schemas | pass |  |
| Unknown paths: 501 for a known module, 404 otherwise | pass |  |
| A wrong key is refused | pass |  |
| The Engine API itself is unchanged: it does not serve HEART paths | pass | 404 |
| HEART-Rating client | pass | 8.9 Good, failed: ['P4-PORT', 'P4-CACHE'] |
| Containers run under the patched daemon | FAIL | failed to register layer: unshare: operation not permitted
Unable to find image 'busybox:1.37' locally
1.37: Pulling from library/busybox
68fe9bff2ad4: Pulling  |
| Disk: storage.nearly-full when the disk under the data root passes the threshold (lowered to 1% to trip it) | pass |  |
| HEART=off: no HEART port, and the Engine works as usual | pass |  |
| Docker's stock dockerd of the same version runs the same way, for comparison | pass |  |

| Measure | Value |
|---|---|
| heart_binary_bytes | 91783330 |
| stock_binary_bytes | 102985168 |
| storage_driver | vfs |
| heart_ready_sec | 0.5 |
| heart_rating | {'rating': 8.9, 'label': 'Good', 'provisional': True, 'failed': ['P4-PORT', 'P4-CACHE']} |
| containers_can_run | False |
| pulse_ms_p50 | 0.21 |
| pulse_ms_p95 | 0.26 |
| heart_rss_kb_idle | 88424 |
| heart_off_rss_kb_idle | 76904 |
| heart_off_ready_sec | 0.5 |
| stock_ready_sec | 0.5 |
| stock_rss_kb_idle | 78016 |
