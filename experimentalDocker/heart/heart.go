// Package heart gives the Docker daemon a HEART: a small, standard health API
// (HEART Basic, Autonomy Level A1; https://heartcortex.ai) built into dockerd.
//
// EXPERIMENTAL. SPDX-License-Identifier: Apache-2.0
//
// It starts once every Engine API listener is serving, and reads the daemon only
// through its own Engine API socket, exactly as any client would, so it needs no
// access to the daemon's internals and changes nothing in how Docker behaves:
//
//	GET /.well-known/heart-card.json   who this system is
//	GET /heart/v1/pulse                how it is now
//	GET /heart/v1/arrhythmias[/{id}]   what is wrong
//	GET, PUT /heart/v1/properties[/{name}]  the labelled containers' CPU and memory limits,
//	                                   with HEART_MONITOR_SETTINGS=1 (owner only; see monitor.go)
//
// It notices on its own, with no network and no AI model:
//
//	a container that keeps restarting     system.main-function-degraded
//	a container whose health check fails  system.main-function-degraded
//	a container killed for lack of memory performance.memory-exhausted
//	the disk under the data root fills    storage.nearly-full
//	the Engine API stops answering        system.main-function-lost
//
// Privacy (HEART Valve). Anyone may read the Card, the Pulse status and the
// fault codes. Container names, images, counts and disk figures are shown only
// with the owner key, made once at first start and kept in <data-root>/heart.
// Environment variables, logs and files are never read.
//
// The HEART listens on loopback only: 127.0.0.1:43278. If that is taken, set
// HEART_ADDR to another loopback address: the Card then gives the real port.
// HEART=off turns it off.
package heart

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Template names what this HEART was built from, as a Card's template field.
const Template = "heart/embeddedstandard/moby-experimental/v1.2611.3"

const (
	systemID       = "com.docker.engine"
	restartWindow  = 5 * time.Minute // starts within this window that count as a loop
	restartLoopMin = 3
	oomQuiet       = 10 * time.Minute // an OOM alert resolves after this long without another
	maxAlerts      = 100
)

var apiRoots = strings.Fields("actions ai arrhythmias artifacts ask audit batch brain capabilities card components config consents core custom data dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve")

// Options configure the HEART. Zero values take the defaults.
type Options struct {
	Engine      string        // Engine API address: unix:///path or tcp://host:port (no TLS)
	Root        string        // the daemon's data root, whose disk is watched
	StateDir    string        // where the owner key is kept; default <Root>/heart
	Addr        string        // where the HEART listens; default 127.0.0.1:43278
	PollEvery   time.Duration // default 10 s
	PulseSec    int           // default 30
	DiskPercent float64       // nearly full above this; default 90
	Logf        func(format string, args ...any)
	Monitor     MonitorOptions // reporting to a HEART Monitor site; off unless Monitor.URL is set
}

// Alert is one Arrhythmia.
type Alert struct {
	ID          string `json:"id"`
	Kind        string `json:"kind"`
	Code        string `json:"code"`
	Severity    string `json:"severity"`
	Status      string `json:"status"`
	DetectedAt  string `json:"detectedAt"`
	ResolvedAt  string `json:"resolvedAt,omitempty"`
	Summary     string `json:"summary,omitempty"`
	Explanation string `json:"explanation,omitempty"`
	key         string // what it is about, such as oom:<container id>
	container   string // container name: private
}

// Heart is a running HEART.
type Heart struct {
	opt      Options
	engine   *http.Client
	base     string
	ownerKey string
	started  time.Time

	mu        sync.Mutex
	sequence  int
	status    string
	alerts    []*Alert
	starts    map[string][]time.Time // container id -> recent starts
	lastOOM   map[string]time.Time
	lastKill  map[string]time.Time
	names     map[string]string
	pingFails int
	vitals    map[string]any
	version   string
	port      int
}

// Start runs a HEART in the background until ctx ends. hosts are the daemon's
// API listeners, as given to -H (see EngineAddress). It never stops the daemon: any error is logged and the HEART stays off.
func Start(ctx context.Context, hosts []string, root string) {
	if strings.EqualFold(os.Getenv("HEART"), "off") {
		return
	}
	engine := EngineAddress(hosts)
	opt := Options{Engine: engine, Root: root, Addr: os.Getenv("HEART_ADDR"), Monitor: MonitorFromEnv()}
	if v, err := strconv.Atoi(os.Getenv("HEART_PULSE_SEC")); err == nil && v >= 10 {
		opt.PulseSec = v
	}
	if v, err := strconv.ParseFloat(os.Getenv("HEART_DISK_PERCENT"), 64); err == nil && v > 0 {
		opt.DiskPercent = v
	}
	if v, err := time.ParseDuration(os.Getenv("HEART_POLL")); err == nil && v > 0 {
		opt.PollEvery = v
	}
	h, err := New(opt)
	if err != nil {
		log.Printf("HEART: not started: %v", err)
		return
	}
	go func() {
		if err := h.Run(ctx); err != nil && !errors.Is(err, context.Canceled) {
			h.opt.Logf("HEART: stopped: %v", err)
		}
	}()
}

// EngineAddress picks the Engine API listener to read from, among the daemon's
// -H values: the first unix socket, else the first plain tcp one. It accepts
// them with a scheme (unix:///run/docker.sock) or bare, as some code paths hand
// them over (/run/docker.sock, 127.0.0.1:2375).
func EngineAddress(hosts []string) string {
	norm := make([]string, 0, len(hosts))
	for _, h := range hosts {
		switch {
		case strings.HasPrefix(h, "unix://"), strings.HasPrefix(h, "tcp://"):
			norm = append(norm, h)
		case strings.HasPrefix(h, "/"):
			norm = append(norm, "unix://"+h)
		case strings.Contains(h, ":") && !strings.Contains(h, "://"):
			norm = append(norm, "tcp://"+h)
		}
	}
	for _, scheme := range []string{"unix://", "tcp://"} {
		for _, h := range norm {
			if strings.HasPrefix(h, scheme) {
				return h
			}
		}
	}
	return ""
}

// New prepares a HEART: the Engine client and the owner key.
func New(opt Options) (*Heart, error) {
	if opt.Engine == "" {
		return nil, errors.New("no unix or plain tcp Engine API listener to read from")
	}
	if opt.PollEvery == 0 {
		opt.PollEvery = 10 * time.Second
	}
	if opt.PulseSec == 0 {
		opt.PulseSec = 30
	}
	if opt.DiskPercent == 0 {
		opt.DiskPercent = 90
	}
	if opt.Logf == nil {
		opt.Logf = log.Printf
	}
	h := &Heart{opt: opt, status: "unknown", starts: map[string][]time.Time{}, lastOOM: map[string]time.Time{}, lastKill: map[string]time.Time{},
		names: map[string]string{}, vitals: map[string]any{}, started: time.Now()}
	u, err := url.Parse(opt.Engine)
	if err != nil {
		return nil, err
	}
	switch u.Scheme {
	case "unix":
		path := u.Path
		h.engine = &http.Client{Transport: &http.Transport{DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			var d net.Dialer
			return d.DialContext(ctx, "unix", path)
		}}}
		h.base = "http://docker"
	case "tcp":
		h.engine = &http.Client{}
		h.base = "http://" + u.Host
	default:
		return nil, fmt.Errorf("unsupported Engine API address %q", opt.Engine)
	}
	if err := h.loadOwnerKey(); err != nil {
		return nil, err
	}
	return h, nil
}

// The owner key: made once from a cryptographic random source, kept readable
// by root only, and shown once in the daemon's log.
func (h *Heart) loadOwnerKey() error {
	dir := h.opt.StateDir
	if dir == "" {
		dir = filepath.Join(h.opt.Root, "heart")
	}
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	path := filepath.Join(dir, "owner.key")
	if b, err := os.ReadFile(path); err == nil && len(strings.TrimSpace(string(b))) >= 32 {
		h.ownerKey = strings.TrimSpace(string(b))
		return nil
	}
	buf := make([]byte, 32)
	if _, err := rand.Read(buf); err != nil {
		return err
	}
	h.ownerKey = base64.RawURLEncoding.EncodeToString(buf)
	if err := os.WriteFile(path, []byte(h.ownerKey+"\n"), 0o600); err != nil {
		return err
	}
	h.opt.Logf("HEART: owner key for private views (shown once, kept in %s): %s", path, h.ownerKey)
	return nil
}

// Port is where the HEART listens, once Run has started; 0 before.
func (h *Heart) Port() int {
	h.mu.Lock()
	defer h.mu.Unlock()
	return h.port
}

// Run serves the HEART API and watches the daemon until ctx ends.
func (h *Heart) Run(ctx context.Context) error {
	ln, err := h.listen()
	if err != nil {
		return err
	}
	h.mu.Lock()
	h.port = ln.Addr().(*net.TCPAddr).Port
	h.mu.Unlock()
	srv := &http.Server{Handler: h, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, WriteTimeout: 10 * time.Second}
	go func() {
		<-ctx.Done()
		sctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer cancel()
		_ = srv.Shutdown(sctx)
	}()
	go h.watchEvents(ctx)
	go h.poll(ctx)
	if h.opt.Monitor.URL != "" {
		go h.runMonitor(ctx, h.opt.Monitor)
	}
	h.opt.Logf("HEART: %s listening on %s (Card at /.well-known/heart-card.json)", Template, ln.Addr())
	if err := srv.Serve(ln); err != nil && !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return ctx.Err()
}

func (h *Heart) listen() (net.Listener, error) {
	if h.opt.Addr != "" {
		host, _, err := net.SplitHostPort(h.opt.Addr)
		if err != nil {
			return nil, err
		}
		if ip := net.ParseIP(host); ip == nil || !ip.IsLoopback() {
			return nil, fmt.Errorf("HEART_ADDR %q is not a loopback address: the HEART reads the Docker socket, so it never listens on a network", h.opt.Addr)
		}
		return net.Listen("tcp", h.opt.Addr)
	}
	ln, err := net.Listen("tcp", "127.0.0.1:43278")
	if err != nil {
		return nil, fmt.Errorf("cannot listen on 127.0.0.1:43278: %w; set HEART_ADDR to another loopback address", err)
	}
	return ln, nil
}

// ---------------------------------------------------------------- noticing

func (h *Heart) get(ctx context.Context, path string, out any) error {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, h.base+path, nil)
	if err != nil {
		return err
	}
	resp, err := h.engine.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("%s: %s", path, resp.Status)
	}
	if out == nil {
		_, err = io.Copy(io.Discard, resp.Body)
		return err
	}
	return json.NewDecoder(io.LimitReader(resp.Body, 32<<20)).Decode(out)
}

type event struct {
	Type   string `json:"Type"`
	Action string `json:"Action"`
	Actor  struct {
		ID         string            `json:"ID"`
		Attributes map[string]string `json:"Attributes"`
	} `json:"Actor"`
	TimeNano int64 `json:"timeNano"`
}

// watchEvents follows the Engine's event stream, and reconnects if it breaks.
func (h *Heart) watchEvents(ctx context.Context) {
	filters := url.QueryEscape(`{"type":["container"],"event":["start","die","kill","oom","health_status"]}`)
	for ctx.Err() == nil {
		req, _ := http.NewRequestWithContext(ctx, http.MethodGet, h.base+"/events?filters="+filters, nil)
		resp, err := h.engine.Do(req)
		if err == nil {
			sc := bufio.NewScanner(resp.Body)
			sc.Buffer(make([]byte, 64<<10), 1<<20)
			for sc.Scan() {
				var e event
				if json.Unmarshal(sc.Bytes(), &e) == nil {
					if e.Action == "die" && e.Actor.Attributes["exitCode"] == "137" && h.killedAtLimit(ctx, e.Actor.ID) {
						e.Action = "oom-unreported"
					}
					h.onEvent(e, time.Now())
				}
			}
			resp.Body.Close()
		}
		select {
		case <-ctx.Done():
		case <-time.After(2 * time.Second):
		}
	}
}

func (h *Heart) onEvent(e event, now time.Time) {
	h.mu.Lock()
	defer h.mu.Unlock()
	id := e.Actor.ID
	if name := e.Actor.Attributes["name"]; name != "" {
		h.names[id] = name
	}
	switch {
	case e.Action == "start":
		list := append(h.starts[id], now)
		kept := list[:0]
		for _, t := range list {
			if now.Sub(t) <= restartWindow {
				kept = append(kept, t)
			}
		}
		h.starts[id] = kept
		if len(kept) >= restartLoopMin {
			h.raise("restart:"+id, "com.docker.engine.restart-loop", "system.main-function-degraded", "error",
				"A container keeps restarting", fmt.Sprintf("Container %s started %d times in %s.", h.names[id], len(kept), restartWindow), h.names[id], now)
		}
	case e.Action == "kill":
		h.lastKill[id] = now
	case e.Action == "oom":
		h.lastOOM[id] = now
		h.raise("oom:"+id, "com.docker.engine.oom-killed", "performance.memory-exhausted", "error",
			"A container ran out of memory", fmt.Sprintf("Container %s was killed because it used all the memory it was given.", h.names[id]), h.names[id], now)
	case e.Action == "oom-unreported":
		h.lastOOM[id] = now
		h.raise("oom:"+id, "com.docker.engine.oom-killed", "performance.memory-exhausted", "error",
			"A container ran out of memory", fmt.Sprintf("Container %s was killed with SIGKILL at its memory limit, and nobody asked Docker to kill it: the kernel's out-of-memory killer, which Docker did not report.", h.names[id]), h.names[id], now)
	case strings.HasPrefix(e.Action, "health_status"):
		st := strings.TrimSpace(strings.TrimPrefix(e.Action, "health_status:"))
		if st == "unhealthy" {
			h.raise("health:"+id, "com.docker.engine.container-unhealthy", "system.main-function-degraded", "warning",
				"A container is unhealthy", fmt.Sprintf("The health check of container %s fails.", h.names[id]), h.names[id], now)
		} else if st == "healthy" {
			h.resolve("health:"+id, now)
		}
	}
	h.updateStatus()
}

// killedAtLimit says whether a container that died with SIGKILL (exit code 137)
// was most likely killed by the kernel for using all its memory, when Docker did
// not say so itself. On cgroup v2 Docker can miss the kernel's OOM kill and
// report OOMKilled false. It counts only if nobody asked Docker to kill it (no
// kill event in the last 30 seconds) and the container has a memory limit.
func (h *Heart) killedAtLimit(ctx context.Context, id string) bool {
	h.mu.Lock()
	asked := time.Since(h.lastKill[id]) < 30*time.Second
	reported := time.Since(h.lastOOM[id]) < 30*time.Second
	h.mu.Unlock()
	if asked || reported {
		return false
	}
	var c struct {
		State struct {
			OOMKilled bool `json:"OOMKilled"`
		} `json:"State"`
		HostConfig struct {
			Memory int64 `json:"Memory"`
		} `json:"HostConfig"`
	}
	if err := h.get(ctx, "/containers/"+url.PathEscape(id)+"/json", &c); err != nil {
		return false
	}
	return !c.State.OOMKilled && c.HostConfig.Memory > 0
}

type info struct {
	Containers        int    `json:"Containers"`
	ContainersRunning int    `json:"ContainersRunning"`
	ContainersStopped int    `json:"ContainersStopped"`
	Images            int    `json:"Images"`
	ServerVersion     string `json:"ServerVersion"`
	DockerRootDir     string `json:"DockerRootDir"`
}

type summary struct {
	ID     string   `json:"Id"`
	Names  []string `json:"Names"`
	State  string   `json:"State"`
	Status string   `json:"Status"`
}

// poll checks the Engine every few seconds: does it answer, how full is its
// disk, and are the problems it raised still there.
func (h *Heart) poll(ctx context.Context) {
	for {
		h.check(ctx, time.Now())
		select {
		case <-ctx.Done():
			return
		case <-time.After(h.opt.PollEvery):
		}
	}
}

func (h *Heart) check(ctx context.Context, now time.Time) {
	pingErr := h.get(ctx, "/_ping", nil)
	var in info
	var list []summary
	infoErr := h.get(ctx, "/info", &in)
	listErr := h.get(ctx, "/containers/json?all=1", &list)
	root := h.opt.Root
	if in.DockerRootDir != "" {
		root = in.DockerRootDir
	}
	used, diskErr := diskUsedPercent(root)

	h.mu.Lock()
	defer h.mu.Unlock()
	if pingErr != nil {
		h.pingFails++
	} else {
		h.pingFails = 0
	}
	if h.pingFails >= 3 {
		h.raise("engine", "com.docker.engine.api-down", "system.main-function-lost", "critical",
			"The Docker Engine does not answer", "The Engine API has not answered three checks in a row. Containers may still be running.", "", now)
	} else if h.pingFails == 0 {
		h.resolve("engine", now)
	}
	if infoErr == nil {
		h.version = in.ServerVersion
		h.vitals["containersRunning"] = in.ContainersRunning
		h.vitals["containersStopped"] = in.ContainersStopped
		h.vitals["images"] = in.Images
	}
	if diskErr == nil {
		h.vitals["diskUsedPercent"] = round1(used)
		if used >= h.opt.DiskPercent {
			h.raise("disk", "com.docker.engine.disk-nearly-full", "storage.nearly-full", "warning",
				"The disk under Docker's data root is nearly full", fmt.Sprintf("%.1f%% of the disk under %s is used.", used, root), "", now)
		} else if used < h.opt.DiskPercent-2 {
			h.resolve("disk", now)
		}
	}
	if listErr == nil {
		present := map[string]summary{}
		unhealthy := 0
		for _, c := range list {
			present[c.ID] = c
			if len(c.Names) > 0 {
				h.names[c.ID] = strings.TrimPrefix(c.Names[0], "/")
			}
			if strings.Contains(c.Status, "(unhealthy)") {
				unhealthy++
			}
		}
		h.vitals["containersUnhealthy"] = unhealthy
		for _, a := range h.alerts {
			if a.Status == "resolved" {
				continue
			}
			kind, id, ok := strings.Cut(a.key, ":")
			if !ok {
				continue
			}
			c, exists := present[id]
			switch {
			case !exists: // removed: nothing left to watch
				h.resolve(a.key, now)
			case kind == "restart":
				last := h.starts[id]
				if c.State == "running" && len(last) > 0 && now.Sub(last[len(last)-1]) >= restartWindow {
					h.resolve(a.key, now)
				}
				if c.State == "exited" && len(last) > 0 && now.Sub(last[len(last)-1]) >= restartWindow {
					h.resolve(a.key, now) // it stopped trying: the exit is the owner's to see
				}
			case kind == "oom":
				if now.Sub(h.lastOOM[id]) >= oomQuiet {
					h.resolve(a.key, now)
				}
			case kind == "health":
				if !strings.Contains(c.Status, "(unhealthy)") && c.State == "running" && strings.Contains(c.Status, "(healthy)") {
					h.resolve(a.key, now)
				}
			}
		}
	}
	h.sequence++
	h.updateStatus()
}

func round1(f float64) float64 { return float64(int(f*10+0.5)) / 10 }

func (h *Heart) raise(key, kind, code, severity, summary, explanation, container string, now time.Time) {
	for _, a := range h.alerts {
		if a.key == key && a.Status != "resolved" {
			return
		}
	}
	a := &Alert{ID: uuid(), Kind: kind, Code: code, Severity: severity, Status: "open", DetectedAt: stamp(now),
		Summary: summary, Explanation: explanation, key: key, container: container}
	if severity == "error" || severity == "critical" {
		a.Status = "escalated" // there is no one else to tell: the daemon's log and the Pulse are the route
	}
	h.alerts = append(h.alerts, a)
	if len(h.alerts) > maxAlerts {
		h.alerts = h.alerts[len(h.alerts)-maxAlerts:]
	}
	h.opt.Logf("HEART: %s (%s)", summary, code)
}

func (h *Heart) resolve(key string, now time.Time) {
	for _, a := range h.alerts {
		if a.key == key && a.Status != "resolved" {
			a.Status, a.ResolvedAt = "resolved", stamp(now)
		}
	}
}

func (h *Heart) updateStatus() {
	status := "healthy"
	for _, a := range h.alerts {
		if a.Status == "resolved" {
			continue
		}
		if a.Code == "system.main-function-lost" {
			status = "failing"
			break
		}
		status = "degraded"
	}
	h.status = status
}

// ---------------------------------------------------------------- the API

func stamp(t time.Time) string { return t.UTC().Format("2006-01-02T15:04:05Z") }

func uuid() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b)
	b[6] = b[6]&0x0f | 0x40
	b[8] = b[8]&0x3f | 0x80
	x := hex.EncodeToString(b)
	return x[0:8] + "-" + x[8:12] + "-" + x[12:16] + "-" + x[16:20] + "-" + x[20:]
}

func (h *Heart) envelope(kind string, data any, privacy string) map[string]any {
	return map[string]any{"specversion": "1.0", "id": uuid(), "source": "/heart/" + systemID + "/" + h.instance(),
		"type": kind, "time": stamp(time.Now()), "datacontenttype": "application/json", "heartversion": "1.0",
		"heartprivacy": privacy, "data": data}
}

// The instance must not identify a person: the host name is not used.
func (h *Heart) instance() string { return "engine-1" }

func (h *Heart) owner(r *http.Request) bool {
	got := r.Header.Get("Authorization")
	want := "Bearer " + h.ownerKey
	return len(got) == len(want) && subtle.ConstantTimeCompare([]byte(got), []byte(want)) == 1
}

func (h *Heart) card() map[string]any {
	version := h.version
	if version == "" {
		version = "unknown"
	}
	modules := []string{}
	if h.opt.Monitor.Settings {
		modules = append(modules, "properties") // the owner's container limits, <alias>.cpus and <alias>.memory
	}
	return map[string]any{
		"system":     map[string]any{"id": systemID, "name": "Docker Engine", "version": withHeart(version)},
		"featureSet": "basic",
		"bindings":   []string{"http-server"},
		"endpoints":  map[string]any{"api": fmt.Sprintf("http://127.0.0.1:%d/heart/v1", h.port)},
		"pulse":      map[string]any{"intervalSec": h.opt.PulseSec},
		"modules":    modules,
		"shares":     map[string]any{"pulse": "public"},
		"autonomy":   map[string]any{"level": 1},
		"template":   Template,
	}
}

// withHeart marks the version as carrying a HEART, unless the build already did.
func withHeart(v string) string {
	if strings.Contains(v, "heart") {
		return v
	}
	return v + "+heart"
}

func publicAlert(a *Alert) map[string]any {
	m := map[string]any{"id": a.ID, "kind": a.Kind, "code": a.Code, "severity": a.Severity, "status": a.Status, "detectedAt": a.DetectedAt}
	if a.ResolvedAt != "" {
		m["resolvedAt"] = a.ResolvedAt
	}
	return m
}

// The owner's view adds what happened, in words, and the container's name.
func privateAlert(a *Alert) map[string]any {
	m := publicAlert(a)
	m["summary"], m["explanation"] = a.Summary, a.Explanation
	return m
}

func (h *Heart) reply(w http.ResponseWriter, status int, body any, ctype string) {
	raw, _ := json.Marshal(body)
	w.Header().Set("Content-Type", ctype)
	w.Header().Set("Heart-Version", "1.0")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Content-Length", strconv.Itoa(len(raw)))
	w.WriteHeader(status)
	_, _ = w.Write(raw)
}

func (h *Heart) problem(w http.ResponseWriter, status int, code, detail string) {
	h.reply(w, status, map[string]any{"type": "https://heartcortex.ai/problems/" + code, "title": strings.ReplaceAll(code, "-", " "),
		"status": status, "detail": detail, "code": code}, "application/problem+json")
}

// ServeHTTP answers the HEART Basic operations, read-only.
func (h *Heart) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	path := strings.TrimRight(r.URL.Path, "/")
	const ce = "application/cloudevents+json"
	if r.Header.Get("Authorization") != "" && !h.owner(r) {
		h.problem(w, http.StatusUnauthorized, "unauthenticated", "Wrong key")
		return
	}
	owner := h.owner(r)
	if h.opt.Monitor.Settings && (path == "/heart/v1/properties" || strings.HasPrefix(path, "/heart/v1/properties/")) {
		h.serveProperties(w, r, path, owner) // reads Docker: never under the lock
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	if r.Method == http.MethodGet {
		switch {
		case path == "/.well-known/heart-card.json":
			h.reply(w, 200, h.envelope("heart.card", h.card(), "public"), ce)
			return
		case path == "/heart/v1/pulse":
			data := map[string]any{"system": map[string]any{"id": systemID, "name": "Docker Engine", "version": h.card()["system"].(map[string]any)["version"], "instance": h.instance()},
				"status": h.status, "sequence": h.sequence, "intervalSec": h.opt.PulseSec}
			privacy := "public"
			if owner { // the owner's view: how long it has run, and Docker's own figures
				figures := make(map[string]any, len(h.vitals))
				for k, v := range h.vitals {
					figures[k] = v
				}
				data["reconnaissance"] = map[string]any{"state": "running", "vitals": map[string]any{"uptimeSec": int(time.Since(h.started).Seconds())}}
				data["ext"] = map[string]any{systemID: figures}
				privacy = "private"
			}
			h.reply(w, 200, h.envelope("heart.pulse", data, privacy), ce)
			return
		case path == "/heart/v1/arrhythmias":
			items := make([]any, 0, len(h.alerts))
			for i := len(h.alerts) - 1; i >= 0; i-- {
				items = append(items, h.alertMessage(h.alerts[i], owner))
			}
			h.reply(w, 200, map[string]any{"items": items, "nextCursor": nil}, "application/json")
			return
		case strings.HasPrefix(path, "/heart/v1/arrhythmias/"):
			id := strings.TrimPrefix(path, "/heart/v1/arrhythmias/")
			for _, a := range h.alerts {
				if a.ID == id {
					h.reply(w, 200, h.alertMessage(a, owner), ce)
					return
				}
			}
			h.problem(w, 404, "not-found", "No such alert")
			return
		}
	}
	parts := strings.Split(path, "/")
	if len(parts) > 3 && parts[1] == "heart" && parts[2] == "v1" {
		for _, root := range apiRoots {
			if parts[3] == root {
				h.problem(w, 501, "not-implemented", "Not offered by this system")
				return
			}
		}
	}
	h.problem(w, 404, "not-found", "No such operation")
}

// serveProperties answers the properties module: each labelled container's CPU and memory limit, as a
// writable property. They are private, so only the owner sees them; to anyone else they do not exist (404).
// PUT /heart/v1/properties/{name} with {"value"} and the owner key is a person's write: it runs (API Standard 6.3)
// through writeProperty, the same write as the owner's setting request from the monitor site.
func (h *Heart) serveProperties(w http.ResponseWriter, r *http.Request, path string, owner bool) {
	const ce = "application/cloudevents+json"
	name, one := strings.CutPrefix(path, "/heart/v1/properties/")
	if one {
		if n, err := url.PathUnescape(name); err == nil {
			name = n
		}
	}
	find := func() (property, bool) {
		props, _ := h.containers(r.Context())
		for _, p := range props {
			if p.Name == name {
				return p, true
			}
		}
		return property{}, false
	}
	switch {
	case !one && r.Method == http.MethodGet:
		items := []any{}
		if owner {
			props, _ := h.containers(r.Context())
			for _, p := range props {
				items = append(items, h.envelope("heart.property", p.data(), "private"))
			}
		}
		h.reply(w, 200, map[string]any{"items": items, "nextCursor": nil}, "application/json")
	case one && r.Method == http.MethodGet:
		if p, ok := find(); ok && owner {
			h.reply(w, 200, h.envelope("heart.property", p.data(), "private"), ce)
			return
		}
		h.problem(w, 404, "not-found", "No such property")
	case one && r.Method == http.MethodPut:
		if !owner {
			h.problem(w, 404, "not-found", "No such property")
			return
		}
		if _, ok := find(); !ok {
			h.problem(w, 404, "not-found", "No such property")
			return
		}
		var body struct {
			Value *float64 `json:"value"`
		}
		if err := json.NewDecoder(io.LimitReader(r.Body, 4096)).Decode(&body); err != nil || body.Value == nil {
			h.problem(w, 400, "invalid-request", `Send {"value": <number>}`)
			return
		}
		status, detail := h.writeProperty(r.Context(), name, *body.Value)
		if status != "applied" {
			if strings.HasPrefix(detail, "the value must be") {
				h.problem(w, 422, "out-of-range", detail)
			} else {
				h.problem(w, 502, "native-failed", detail)
			}
			return
		}
		if p, ok := find(); ok {
			h.reply(w, 200, h.envelope("heart.property", p.data(), "private"), ce)
			return
		}
		h.problem(w, 404, "not-found", "No such property")
	default:
		h.problem(w, 501, "not-implemented", "Not offered by this system")
	}
}

func (h *Heart) alertMessage(a *Alert, owner bool) map[string]any {
	if owner { // it may name a container: private
		return h.envelope("heart.arrhythmia", privateAlert(a), "private")
	}
	return h.envelope("heart.arrhythmia", publicAlert(a), "public")
}
