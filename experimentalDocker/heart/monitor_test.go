// SPDX-License-Identifier: Apache-2.0

package heart

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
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

// A fake Engine with one labelled container, which records updates.
type labelledEngine struct {
	mu      sync.Mutex
	cpus    int64
	memory  int64
	updates []map[string]any
}

func (e *labelledEngine) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path == "/events" { // a stream that stays open: never under the lock
		<-r.Context().Done()
		return
	}
	e.mu.Lock()
	defer e.mu.Unlock()
	switch {
	case r.URL.Path == "/_ping":
		_, _ = io.WriteString(w, "OK")
	case r.URL.Path == "/info":
		_, _ = io.WriteString(w, `{"ContainersRunning":1,"Images":1,"ServerVersion":"29.9.3","DockerRootDir":"/"}`)
	case r.URL.Path == "/containers/json":
		_, _ = io.WriteString(w, `[{"Id":"c9","Names":["/shop-web-1"],"State":"running","Status":"Up"}]`)
	case r.URL.Path == "/containers/c9/json":
		_ = json.NewEncoder(w).Encode(map[string]any{"Id": "c9", "Config": map[string]any{"Labels": map[string]string{labelAlias: "web", labelCPUMax: "2"}},
			"State": map[string]any{"Running": true}, "HostConfig": map[string]any{"NanoCpus": e.cpus, "Memory": e.memory}})
	case r.URL.Path == "/containers/c9/stats":
		_, _ = io.WriteString(w, `{"cpu_stats":{"cpu_usage":{"total_usage":2000000000},"system_cpu_usage":20000000000,"online_cpus":4},
			"precpu_stats":{"cpu_usage":{"total_usage":1000000000},"system_cpu_usage":18000000000},"memory_stats":{"usage":104857600,"stats":{"inactive_file":0}}}`)
	case r.URL.Path == "/containers/c9/update" && r.Method == http.MethodPost:
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		e.updates = append(e.updates, body)
		if v, ok := body["NanoCpus"].(float64); ok {
			e.cpus = int64(v)
		}
		if v, ok := body["Memory"].(float64); ok {
			e.memory = int64(v)
		}
		_, _ = io.WriteString(w, `{"Warnings":[]}`)
	default:
		http.NotFound(w, r)
	}
}

// A fake monitor site that signs owner requests as heart-monitor does (Section 7.2).
type fakeSite struct {
	mu       sync.Mutex
	priv     ed25519.PrivateKey
	pub      string
	reports  []map[string]any
	pending  []map[string]string
	deviceID string
}

func (s *fakeSite) sign(m map[string]string) map[string]string {
	sig := ed25519.Sign(s.priv, canonicalFlat(m))
	out := map[string]string{"signature": base64.RawURLEncoding.EncodeToString(sig)}
	for k, v := range m {
		out[k] = v
	}
	return out
}

func (s *fakeSite) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	s.mu.Lock()
	defer s.mu.Unlock()
	parts := strings.Split(r.URL.Path, "/")
	if len(parts) == 5 && parts[4] == "hello" {
		s.deviceID = parts[3]
		_ = json.NewEncoder(w).Encode(map[string]any{"known": true, "siteKey": s.pub})
		return
	}
	var body map[string]any
	_ = json.NewDecoder(r.Body).Decode(&body)
	s.reports = append(s.reports, body)
	reply := map[string]any{"claimed": true, "nextSec": 10}
	if len(s.pending) > 0 {
		list := []any{}
		for _, p := range s.pending {
			list = append(list, p)
		}
		reply["requests"] = list
		s.pending = nil
	}
	_ = json.NewEncoder(w).Encode(reply)
}

func (s *fakeSite) last() map[string]any {
	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.reports) == 0 {
		return nil
	}
	return s.reports[len(s.reports)-1]
}

func TestMonitorFiguresSettingsAndOwnerRequests(t *testing.T) {
	dir := t.TempDir()
	sock := filepath.Join(dir, "d.sock")
	ln, err := net.Listen("unix", sock)
	if err != nil {
		t.Fatal(err)
	}
	eng := &labelledEngine{cpus: 1e9, memory: 256 << 20}
	es := httptest.NewUnstartedServer(eng)
	es.Listener = ln
	es.Start()
	defer es.Close()
	pub, priv, _ := ed25519.GenerateKey(rand.Reader)
	site := &fakeSite{priv: priv, pub: base64.RawURLEncoding.EncodeToString(pub)}
	ss := httptest.NewServer(site)
	defer ss.Close()

	h, err := New(Options{Engine: "unix://" + sock, Root: dir, Addr: "127.0.0.1:0", PollEvery: 50 * time.Millisecond, DiskPercent: 101, Logf: t.Logf,
		Monitor: MonitorOptions{URL: ss.URL, Figures: true, Settings: true, MaxWait: 100 * time.Millisecond}})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go func() { _ = h.Run(ctx) }()
	eventually(t, "a report with figures and settings", func() bool {
		r := site.last()
		return r != nil && r["settings"] != nil && r["figures"] != nil
	})
	r := site.last()
	raw, _ := json.Marshal(r)
	if strings.Contains(string(raw), "shop-web-1") || strings.Contains(string(raw), `"c9"`) {
		t.Fatalf("the report must name containers only by their alias: %s", raw)
	}
	if !strings.Contains(string(raw), `"name":"web.cpus"`) || !strings.Contains(string(raw), `"name":"web.cpu-use"`) {
		t.Fatalf("settings and figures for the alias: %s", raw)
	}
	at := time.Now().UTC().Format(time.RFC3339)
	site.mu.Lock()
	id := site.deviceID
	other, _ := func() (ed25519.PrivateKey, error) { _, k, err := ed25519.GenerateKey(rand.Reader); return k, err }()
	forged := (&fakeSite{priv: other}).sign(map[string]string{"requestId": "r-forged", "device": id, "setting": "web.cpus", "value": "2", "at": at})
	site.pending = []map[string]string{
		forged,
		site.sign(map[string]string{"requestId": "r-range", "device": id, "setting": "web.cpus", "value": "3", "at": at}),
		site.sign(map[string]string{"requestId": "r-old", "device": id, "setting": "web.cpus", "value": "2", "at": time.Now().Add(-10 * time.Minute).UTC().Format(time.RFC3339)}),
		site.sign(map[string]string{"requestId": "r-other", "device": "0000000000000000", "setting": "web.cpus", "value": "2", "at": at}),
		site.sign(map[string]string{"requestId": "r-cpus", "device": id, "setting": "web.cpus", "value": "2", "at": at}),
		site.sign(map[string]string{"requestId": "r-mem", "device": id, "setting": "web.memory", "value": "512", "at": at}),
	}
	site.mu.Unlock()
	eventually(t, "the results in a report", func() bool {
		r := site.last()
		res, _ := r["results"].([]any)
		return len(res) == 6
	})
	results := map[string]string{}
	for _, x := range site.last()["results"].([]any) {
		m := x.(map[string]any)
		results[m["requestId"].(string)] = m["status"].(string) + ": " + m["detail"].(string)
	}
	want := map[string]string{"r-forged": "refused: the signature", "r-range": "refused: the value must be", "r-old": "refused: the request is too old",
		"r-other": "refused: the request is for another device", "r-cpus": "applied: 2 CPUs", "r-mem": "applied: 512 MB"}
	for k, prefix := range want {
		if !strings.HasPrefix(results[k], prefix) {
			t.Errorf("%s: %q, want %q", k, results[k], prefix)
		}
	}
	eng.mu.Lock()
	defer eng.mu.Unlock()
	if eng.cpus != 2e9 || eng.memory != 512<<20 || len(eng.updates) != 2 {
		t.Fatalf("Docker was asked: %v (cpus %d, memory %d)", eng.updates, eng.cpus, eng.memory)
	}
}

// Each setting the site may change is a HEART property of the same name, and both routes write it the same way.
func TestSettingsAreProperties(t *testing.T) {
	dir := t.TempDir()
	sock := filepath.Join(dir, "d.sock")
	ln, err := net.Listen("unix", sock)
	if err != nil {
		t.Fatal(err)
	}
	eng := &labelledEngine{cpus: 1e9, memory: 256 << 20}
	es := httptest.NewUnstartedServer(eng)
	es.Listener = ln
	es.Start()
	defer es.Close()
	h, err := New(Options{Engine: "unix://" + sock, Root: dir, Addr: "127.0.0.1:0", PollEvery: 50 * time.Millisecond, DiskPercent: 101, Logf: t.Logf,
		Monitor: MonitorOptions{Settings: true}})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go func() { _ = h.Run(ctx) }()
	eventually(t, "listening", func() bool { return h.Port() != 0 })
	call := func(method, path, key, body string) (int, map[string]any) {
		req, _ := http.NewRequest(method, fmt.Sprintf("http://127.0.0.1:%d%s", h.Port(), path), bytes.NewBufferString(body))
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
	_, card := call("GET", "/.well-known/heart-card.json", "", "")
	if mods := card["data"].(map[string]any)["modules"].([]any); len(mods) != 1 || mods[0] != "properties" {
		t.Fatalf("with settings the Card lists the properties module: %v", card)
	}
	if s, page := call("GET", "/heart/v1/properties", "", ""); s != 200 || len(page["items"].([]any)) != 0 {
		t.Fatalf("the properties are private: %d %v", s, page)
	}
	if s, _ := call("GET", "/heart/v1/properties/web.cpus", "", ""); s != 404 {
		t.Fatalf("to anyone but the owner a private property does not exist: %d", s)
	}
	_, page := call("GET", "/heart/v1/properties", h.ownerKey, "")
	got := map[string]map[string]any{}
	for _, it := range page["items"].([]any) {
		e := it.(map[string]any)
		d := e["data"].(map[string]any)
		if e["type"] != "heart.property" || e["heartprivacy"] != "private" || d["writable"] != true || d["privacy"] != "private" {
			t.Fatalf("a writable private heart.property: %v", e)
		}
		got[d["name"].(string)] = d
	}
	if got["web.cpus"]["value"] != float64(1) || got["web.cpus"]["unit"] != "{CPU}" || got["web.memory"]["unit"] != "MiBy" || len(got) != 2 {
		t.Fatalf("properties: %v", got)
	}
	if s, p := call("PUT", "/heart/v1/properties/web.cpus", h.ownerKey, `{"value": 3}`); s != 422 || p["code"] != "out-of-range" {
		t.Fatalf("above the label's limit: %d %v", s, p)
	}
	if s, _ := call("PUT", "/heart/v1/properties/web.cpus", "", `{"value": 2}`); s != 404 {
		t.Fatalf("only the owner may write: %d", s)
	}
	s, p := call("PUT", "/heart/v1/properties/web.cpus", h.ownerKey, `{"value": 1.5}`)
	if s != 200 || p["data"].(map[string]any)["value"] != 1.5 {
		t.Fatalf("PUT: %d %v", s, p)
	}
	eng.mu.Lock()
	cpus := eng.cpus
	eng.mu.Unlock()
	if cpus != 15e8 {
		t.Fatalf("Docker was asked for %d", cpus)
	}
	// The site's form of the same values: a setting's name is the property it writes.
	m := &monitor{h: h, opt: MonitorOptions{Settings: true}}
	for _, st := range m.reportBody(ctx)["settings"].([]setting) {
		if got[st.Name] == nil {
			t.Fatalf("setting %s is not a property", st.Name)
		}
	}
}
