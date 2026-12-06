# Docker with a HEART: summary of the final runs

Each figure is the median of the runs, with the lowest and highest in brackets. vm: a cloud virtual machine (Ubuntu 22.04.5 LTS, Linux 6.8, 2 vCPU). server: a 16-core machine with 125 GB running other applications (Ubuntu 24.04, Linux 6.8, load average about 52). Both cgroup v2, overlay2.

| | server, builtin | server, sidecar | vm, builtin | vm, sidecar |
|---|---|---|---|---|
| Runs, checks passed | 3 runs: 21/21, 21/21, 21/21 | 3 runs: 23/23, 23/23, 23/23 | 3 runs: 21/21, 21/21, 21/21 | 3 runs: 23/23, 23/23, 23/23 |
| Restart loop noticed (s) | 3.30 (3.00 to 3.30) | 3.30 (3.00 to 3.30) | 2.90 | 2.90 |
| Out-of-memory kill noticed (s) | 0.50 (0.50 to 0.60) | 0.50 | 0.40 | 0.40 |
| Failing health check noticed (s) | 1.50 | 1.50 (1.50 to 1.60) | 1.40 | 1.40 |
| Docker stopped: noticed (s) | - | 6.00 (5.50 to 6.00) | - | 6.00 |
| Pulse, median (ms) | 0.99 (0.91 to 0.99) | 0.99 (0.90 to 1.02) | 0.49 (0.49 to 0.50) | 0.50 (0.50 to 0.68) |
| Pulse, 95th percentile (ms) | 1.26 (1.25 to 1.33) | 1.23 (1.17 to 1.94) | 0.57 (0.55 to 0.69) | 0.74 (0.57 to 2.19) |
| dockerd with the HEART built in, memory (MB) | 87.75 (87.25 to 87.88) | - | 84.91 (84.80 to 85.29) | - |
| the same dockerd with HEART=off (MB) | 75.25 (75.12 to 75.38) | - | 74.02 (74.00 to 74.48) | - |
| Docker's stock dockerd (MB) | 74.25 (73.62 to 75.38) | 84.88 (83.88 to 85.88) | 74.84 (74.61 to 75.55) | 84.77 (84.04 to 85.95) |
| the sidecar alone (MB) | - | 10.50 (10.25 to 10.62) | - | 11.05 (11.03 to 11.14) |
| Daemon answers after start (s) | 0.61 (0.52 to 0.77) | 0.58 (0.55 to 0.80) | 0.50 | 0.50 |
| Sidecar answers after start (s) | - | 0.11 (0.10 to 0.11) | - | 0.50 (0.01 to 0.50) |
| Binary size (MB) | 91.79 | 6.66 | 91.79 | 6.66 |
| HEART-Rating | 8.9 Good | 8.9 Good | 8.9 Good | 8.9 Good |

Memory is the resident set (VmRSS) 10 seconds after the Pulse latency test. In the sidecar columns, Docker's stock dockerd has by then pulled an image and run the fault containers, so its figure is higher than in the builtin columns, where the stock daemon is measured fresh, as the comparison for the built-in HEART. Compare the sidecar's own memory with the built-in HEART's cost (with the HEART minus HEART=off).

Raw results: results/final-<machine>-<mode>-run<N>/results.json, results.md, e2e.txt and the daemon logs.
