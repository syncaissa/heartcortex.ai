// heart-docker-sidecar gives a Docker host a HEART without changing Docker: it runs
// beside the daemon and reads it only through its Engine API socket. It is the same
// code as the HEART built into dockerd (package heartdocker, daemon/heart in Moby).
//
// EXPERIMENTAL. SPDX-License-Identifier: Apache-2.0
//
//	heart-docker-sidecar [-engine unix:///var/run/docker.sock] [-root /var/lib/docker] [-state /var/lib/heart-docker] [-addr 127.0.0.1:43278]
//
// Unlike the built-in HEART, a sidecar outlives the daemon: if dockerd stops or
// hangs, it says so (system.main-function-lost), and picks up again when it is back.
package main

import (
	"context"
	"flag"
	"log"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	heart "heartdocker"
)

func main() {
	engine := flag.String("engine", "unix:///var/run/docker.sock", "the Docker Engine API to read")
	root := flag.String("root", "/var/lib/docker", "Docker's data root, whose disk is watched")
	state := flag.String("state", "/var/lib/heart-docker", "where the owner key is kept (mode 700)")
	addr := flag.String("addr", os.Getenv("HEART_ADDR"), "loopback address to serve on; default 127.0.0.1:43278 (the Card gives the real port)")
	poll := flag.Duration("poll", 10*time.Second, "how often to check the Engine")
	disk := flag.Float64("disk-percent", 90, "the disk under the data root is nearly full above this")
	flag.Parse()
	if v, err := time.ParseDuration(os.Getenv("HEART_POLL")); err == nil && v > 0 {
		*poll = v
	}
	if v := os.Getenv("HEART_DISK_PERCENT"); v != "" {
		if f, err := parseFloat(v); err == nil && f > 0 {
			*disk = f
		}
	}
	pulse := 30
	if v, err := strconv.Atoi(os.Getenv("HEART_PULSE_SEC")); err == nil && v >= 10 {
		pulse = v
	}
	h, err := heart.New(heart.Options{Engine: *engine, Root: *root, StateDir: *state, Addr: *addr, PollEvery: *poll, DiskPercent: *disk,
		PulseSec: pulse, Monitor: heart.MonitorFromEnv()})
	if err != nil {
		log.Fatalf("HEART sidecar: %v", err)
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	if err := h.Run(ctx); err != nil && err != context.Canceled {
		log.Fatalf("HEART sidecar: %v", err)
	}
}

func parseFloat(s string) (float64, error) { return strconv.ParseFloat(s, 64) }
