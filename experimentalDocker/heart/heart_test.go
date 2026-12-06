// SPDX-License-Identifier: Apache-2.0

package heart

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

// fakeEngine answers the four Engine API calls the HEART makes, from a Unix socket.
type fakeEngine struct {
	mu         sync.Mutex
	containers []summary
	events     chan string
	down       bool
}

func (f *fakeEngine) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	down := f.down
	f.mu.Unlock()
	if down {
		w.WriteHeader(http.StatusServiceUnavailable)
		return
	}
	switch r.URL.Path {
	case "/_ping":
		_, _ = io.WriteString(w, "OK")
	case "/info":
		_ = json.NewEncoder(w).Encode(info{Containers: 2, ContainersRunning: 1, ServerVersion: "29.9.3", DockerRootDir: "/"})
	case "/containers/c2/json":
		_, _ = io.WriteString(w, `{"State":{"OOMKilled":false},"HostConfig":{"Memory":16777216}}`)
	case "/containers/c3/json":
		_, _ = io.WriteString(w, `{"State":{"OOMKilled":false},"HostConfig":{"Memory":0}}`)
	case "/containers/json":
		f.mu.Lock()
		_ = json.NewEncoder(w).Encode(f.containers)
		f.mu.Unlock()
	case "/events":
		w.WriteHeader(200)
		w.(http.Flusher).Flush()
		for {
			select {
			case e := <-f.events:
				_, _ = io.WriteString(w, e+"\n")
				w.(http.Flusher).Flush()
			case <-r.Context().Done():
				return
			}
		}
	default:
		http.NotFound(w, r)
	}
}

func start(t *testing.T) (*Heart, *fakeEngine, func(path, key string) (int, map[string]any)) {
	t.Helper()
	dir := t.TempDir()
	sock := filepath.Join(dir, "docker.sock")
	ln, err := net.Listen("unix", sock)
	if err != nil {
		t.Fatal(err)
	}
	f := &fakeEngine{events: make(chan string, 16), containers: []summary{{ID: "c1", Names: []string{"/shop-web"}, State: "running", Status: "Up 1 minute"}}}
	srv := httptest.NewUnstartedServer(f)
	srv.Listener = ln
	srv.Start()
	t.Cleanup(srv.Close)
	h, err := New(Options{Engine: "unix://" + sock, Root: dir, Addr: "127.0.0.1:0", PollEvery: 50 * time.Millisecond, DiskPercent: 101, Logf: t.Logf})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	ready := make(chan struct{})
	go func() {
		for h.Port() == 0 {
			time.Sleep(5 * time.Millisecond)
		}
		close(ready)
	}()
	go func() { _ = h.Run(ctx) }()
	<-ready
	get := func(path, key string) (int, map[string]any) {
		req, _ := http.NewRequest("GET", fmt.Sprintf("http://127.0.0.1:%d%s", h.Port(), path), nil)
		if key != "" {
			req.Header.Set("Authorization", "Bearer "+key)
		}
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer resp.Body.Close()
		var out map[string]any
		_ = json.NewDecoder(resp.Body).Decode(&out)
		return resp.StatusCode, out
	}
	return h, f, get
}

func eventually(t *testing.T, what string, ok func() bool) {
	t.Helper()
	for end := time.Now().Add(3 * time.Second); time.Now().Before(end); time.Sleep(20 * time.Millisecond) {
		if ok() {
			return
		}
	}
	t.Fatalf("timed out: %s", what)
}

func codes(get func(string, string) (int, map[string]any), key string) map[string]string {
	_, page := get("/heart/v1/arrhythmias", key)
	out := map[string]string{}
	for _, it := range page["items"].([]any) {
		d := it.(map[string]any)["data"].(map[string]any)
		out[d["kind"].(string)] = d["status"].(string)
	}
	return out
}

func TestCardPulseAndUnknownPaths(t *testing.T) {
	h, _, get := start(t)
	s, card := get("/.well-known/heart-card.json", "")
	if s != 200 || card["type"] != "heart.card" || card["data"].(map[string]any)["template"] != Template {
		t.Fatalf("card: %d %v", s, card)
	}
	if d := card["data"].(map[string]any); d["featureSet"] != "basic" || d["level"] != nil || len(d["modules"].([]any)) != 0 {
		t.Fatalf("the Card gives its Feature Set as featureSet, and no module without settings: %v", d)
	}
	if s, _ := get("/heart/v1/properties", h.ownerKey); s != 501 {
		t.Fatalf("without settings, properties is not offered: %d", s)
	}
	eventually(t, "healthy", func() bool {
		_, p := get("/heart/v1/pulse", "")
		return p["data"].(map[string]any)["status"] == "healthy"
	})
	_, p := get("/heart/v1/pulse", "")
	if _, ok := p["data"].(map[string]any)["ext"]; ok || p["heartprivacy"] != "public" {
		t.Fatalf("the public Pulse must show only the status: %v", p)
	}
	_, p = get("/heart/v1/pulse", h.ownerKey)
	ext := p["data"].(map[string]any)["ext"].(map[string]any)[systemID].(map[string]any)
	if ext["containersRunning"] != float64(1) || p["heartprivacy"] != "private" {
		t.Fatalf("owner pulse: %v", p)
	}
	if s, _ := get("/heart/v1/components", ""); s != 501 {
		t.Fatalf("a known module answers 501, got %d", s)
	}
	if s, _ := get("/heart/v1/nothing", ""); s != 404 {
		t.Fatalf("unknown answers 404, got %d", s)
	}
	if s, _ := get("/heart/v1/pulse", "wrong"); s != 401 {
		t.Fatalf("a wrong key answers 401, got %d", s)
	}
}

func TestRestartLoopOOMAndHealth(t *testing.T) {
	h, f, get := start(t)
	for i := 0; i < 3; i++ {
		f.events <- `{"Type":"container","Action":"start","Actor":{"ID":"c1","Attributes":{"name":"shop-web"}}}`
	}
	f.events <- `{"Type":"container","Action":"oom","Actor":{"ID":"c1","Attributes":{"name":"shop-web"}}}`
	f.events <- `{"Type":"container","Action":"health_status: unhealthy","Actor":{"ID":"c1","Attributes":{"name":"shop-web"}}}`
	eventually(t, "three alerts", func() bool { return len(codes(get, "")) == 3 })
	got := codes(get, "")
	for _, k := range []string{"com.docker.engine.restart-loop", "com.docker.engine.oom-killed", "com.docker.engine.container-unhealthy"} {
		if got[k] == "" || got[k] == "resolved" {
			t.Fatalf("%s: %v", k, got)
		}
	}
	_, pub := get("/heart/v1/arrhythmias", "")
	raw, _ := json.Marshal(pub)
	if strings.Contains(string(raw), "shop-web") || strings.Contains(string(raw), "explanation") {
		t.Fatalf("the public view named a container: %s", raw)
	}
	_, priv := get("/heart/v1/arrhythmias", h.ownerKey)
	raw, _ = json.Marshal(priv)
	if !strings.Contains(string(raw), "shop-web") {
		t.Fatalf("the owner's view should say which container: %s", raw)
	}
	_, p := get("/heart/v1/pulse", "")
	if p["data"].(map[string]any)["status"] != "degraded" {
		t.Fatalf("status: %v", p["data"])
	}
	// Healthy again, then removed: the alerts resolve.
	f.events <- `{"Type":"container","Action":"health_status: healthy","Actor":{"ID":"c1","Attributes":{"name":"shop-web"}}}`
	eventually(t, "health resolved", func() bool { return codes(get, "")["com.docker.engine.container-unhealthy"] == "resolved" })
	f.mu.Lock()
	f.containers = nil
	f.mu.Unlock()
	eventually(t, "all resolved", func() bool {
		for _, s := range codes(get, "") {
			if s != "resolved" {
				return false
			}
		}
		return true
	})
}

func TestEngineDownIsMainFunctionLost(t *testing.T) {
	_, f, get := start(t)
	f.mu.Lock()
	f.down = true
	f.mu.Unlock()
	eventually(t, "failing", func() bool {
		_, p := get("/heart/v1/pulse", "")
		return p["data"].(map[string]any)["status"] == "failing"
	})
	if codes(get, "")["com.docker.engine.api-down"] == "" {
		t.Fatal("no alert for the Engine API")
	}
	f.mu.Lock()
	f.down = false
	f.mu.Unlock()
	eventually(t, "healthy again", func() bool {
		_, p := get("/heart/v1/pulse", "")
		return p["data"].(map[string]any)["status"] == "healthy"
	})
}

func TestNeverOnANetwork(t *testing.T) {
	h := &Heart{opt: Options{Addr: "0.0.0.0:43278"}}
	if _, err := h.listen(); err == nil || !strings.Contains(err.Error(), "loopback") {
		t.Fatalf("a non-loopback address must be refused: %v", err)
	}
}

func TestEngineAddress(t *testing.T) {
	for _, c := range []struct {
		in   []string
		want string
	}{
		{[]string{"unix:///var/run/docker.sock"}, "unix:///var/run/docker.sock"},
		{[]string{"/var/tmp/x/docker.sock"}, "unix:///var/tmp/x/docker.sock"},
		{[]string{"127.0.0.1:2375", "/run/docker.sock"}, "unix:///run/docker.sock"},
		{[]string{"tcp://127.0.0.1:2375"}, "tcp://127.0.0.1:2375"},
		{[]string{"fd://"}, ""},
	} {
		if got := EngineAddress(c.in); got != c.want {
			t.Errorf("EngineAddress(%v) = %q, want %q", c.in, got, c.want)
		}
	}
}

func TestAnOOMKillDockerDidNotReport(t *testing.T) {
	_, f, get := start(t)
	f.mu.Lock()
	f.containers = append(f.containers, summary{ID: "c2", Names: []string{"/hog"}, State: "exited"}, summary{ID: "c3", Names: []string{"/stopped"}, State: "exited"})
	f.mu.Unlock()
	// Killed by someone through Docker: a kill event first. Not an OOM.
	f.events <- `{"Type":"container","Action":"kill","Actor":{"ID":"c2","Attributes":{"name":"hog","signal":"9"}}}`
	f.events <- `{"Type":"container","Action":"die","Actor":{"ID":"c2","Attributes":{"name":"hog","exitCode":"137"}}}`
	// No memory limit: not an OOM either.
	f.events <- `{"Type":"container","Action":"die","Actor":{"ID":"c3","Attributes":{"name":"stopped","exitCode":"137"}}}`
	time.Sleep(300 * time.Millisecond)
	if _, ok := codes(get, "")["com.docker.engine.oom-killed"]; ok {
		t.Fatal("a kill someone asked for, or one without a memory limit, is not an out-of-memory kill")
	}
	// SIGKILL at a memory limit with nobody asking, and Docker said nothing: the kernel's OOM killer.
	time.Sleep(10 * time.Millisecond)
	h2, f2, get2 := start(t)
	_ = h2
	f2.mu.Lock()
	f2.containers = append(f2.containers, summary{ID: "c2", Names: []string{"/hog"}, State: "exited"})
	f2.mu.Unlock()
	f2.events <- `{"Type":"container","Action":"die","Actor":{"ID":"c2","Attributes":{"name":"hog","exitCode":"137"}}}`
	eventually(t, "unreported OOM noticed", func() bool { return codes(get2, "")["com.docker.engine.oom-killed"] == "escalated" })
}
