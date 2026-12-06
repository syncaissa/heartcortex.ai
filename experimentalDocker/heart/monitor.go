// SPDX-License-Identifier: Apache-2.0

package heart

// Reporting to a HEART Monitor site (spec/HEART-Monitor-1.0.md), such as https://heartcortex.ai.
// Off unless HEART_MONITOR_URL is set. Outbound only: the device says hello, then reports its public
// Pulse and alerts. Two lists are added only when turned on here, on the device:
//
//	HEART_MONITOR_FIGURES=1   numbers about the host and the labelled containers (Section 5.3)
//	HEART_MONITOR_SETTINGS=1  CPU and memory of the labelled containers, as writable HEART properties
//	                          (<alias>.cpus, <alias>.memory), which the owner may then change from the
//	                          site, inside the limits set here (Section 7.2)
//
// A container takes part only if it carries the label org.heartaispec.alias=<short name>, which is the
// only name the site ever sees. org.heartaispec.cpus.max (default 4) and org.heartaispec.memory.max (MB,
// default 2048) bound what the owner may choose. A change arrives only as the owner's request, signed with
// the site key pinned at the first hello; it is checked again here, and applied with Docker's own
// POST /containers/{id}/update, exactly as `docker update` would. Each setting is a HEART property of the same
// name: the site's request writes that property, exactly as PUT /heart/v1/properties/{name} does.

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

const (
	labelAlias    = "org.heartaispec.alias"
	labelCPUMax   = "org.heartaispec.cpus.max"
	labelMemMax   = "org.heartaispec.memory.max"
	requestMaxAge = 300 * time.Second
)

// MonitorOptions configure reporting. Zero values take the defaults.
type MonitorOptions struct {
	URL      string // the monitor site, https only (http only to 127.0.0.1, for tests)
	Figures  bool   // share figures
	Settings bool   // offer CPU and memory of labelled containers to the owner
	MaxWait  time.Duration
}

type identity struct {
	ID        string `json:"id"`
	ClaimCode string `json:"claimCode"`
	Key       string `json:"key"`
	SiteKey   string `json:"siteKey,omitempty"`
	// The owner requests already handled, newest last: a request is never applied twice, even after a restart.
	Handled []string `json:"handled,omitempty"`
}

// property is one writable HEART property of a labelled container, such as web.cpus. The owner's setting on
// the monitor site has the same name: a setting is this property offered to the site (HEART Hub, Section 5.3),
// and a request to change it is a write of this property (API Standard 6.3, "One value, one target").
type property struct {
	Name  string
	Title string
	Value float64
	Min   float64
	Max   float64
	Step  float64
	Unit  string // as the site shows it: CPUs or MB
	ucum  string // as the property gives it (UCUM): {CPU} or MiBy
	id    string // container
	kind  string // cpus or memory
}

// setting is the form the monitor site reads (HEART Hub, Section 5.3).
type setting struct {
	Name  string  `json:"name"`
	Title string  `json:"title"`
	Value float64 `json:"value"`
	Min   float64 `json:"min"`
	Max   float64 `json:"max"`
	Step  float64 `json:"step"`
	Unit  string  `json:"unit"`
}

func (p property) setting() setting {
	return setting{Name: p.Name, Title: p.Title, Value: p.Value, Min: p.Min, Max: p.Max, Step: p.Step, Unit: p.Unit}
}

// data is the heart.property message: private, because it is the owner's container's limit.
func (p property) data() map[string]any {
	return map[string]any{"name": p.Name, "privacy": "private", "unit": p.ucum, "writable": true, "quality": "good", "value": p.Value,
		"ext": map[string]any{systemID: map[string]any{"title": p.Title, "min": p.Min, "max": p.Max, "step": p.Step}}}
}

type figure struct {
	Name  string  `json:"name"`
	Title string  `json:"title"`
	Value float64 `json:"value"`
	Unit  string  `json:"unit,omitempty"`
}

type result struct {
	RequestID string `json:"requestId"`
	Status    string `json:"status"`
	Detail    string `json:"detail,omitempty"`
}

type monitor struct {
	h       *Heart
	opt     MonitorOptions
	ident   identity
	path    string
	seen    map[string]bool
	results []result
	client  *http.Client
}

// MonitorFromEnv reads HEART_MONITOR_URL, HEART_MONITOR_FIGURES and HEART_MONITOR_SETTINGS.
func MonitorFromEnv() MonitorOptions {
	o := MonitorOptions{URL: os.Getenv("HEART_MONITOR_URL"), Figures: os.Getenv("HEART_MONITOR_FIGURES") == "1", Settings: os.Getenv("HEART_MONITOR_SETTINGS") == "1"}
	if v, err := strconv.Atoi(os.Getenv("HEART_MONITOR_MAX_WAIT_SEC")); err == nil && v > 0 {
		o.MaxWait = time.Duration(v) * time.Second
	}
	return o
}

func (h *Heart) stateDir() string {
	if h.opt.StateDir != "" {
		return h.opt.StateDir
	}
	return filepath.Join(h.opt.Root, "heart")
}

// runMonitor reports to the monitor site until ctx ends. Errors only delay it: noticing goes on regardless.
func (h *Heart) runMonitor(ctx context.Context, opt MonitorOptions) {
	u, err := url.Parse(opt.URL)
	if err != nil || !(u.Scheme == "https" || (u.Scheme == "http" && (u.Hostname() == "127.0.0.1" || u.Hostname() == "localhost"))) {
		h.opt.Logf("HEART Monitor: refusing %q: https only", opt.URL)
		return
	}
	m := &monitor{h: h, opt: opt, path: filepath.Join(h.stateDir(), "monitor.json"), seen: map[string]bool{}, client: &http.Client{Timeout: 15 * time.Second}}
	if err := m.loadIdentity(false); err != nil {
		h.opt.Logf("HEART Monitor: %v", err)
		return
	}
	phase, wait := "hello", time.Duration(0)
	for {
		select {
		case <-ctx.Done():
			return
		case <-time.After(wait):
		}
		if phase == "hello" {
			status, reply, err := m.post(ctx, "/v1/devices/"+m.ident.ID+"/hello", map[string]any{
				"claimHash": sha256hex("heart-claim:" + m.ident.ClaimCode), "keyHash": sha256hex(m.ident.Key), "template": Template}, "")
			switch {
			case err != nil:
				wait = m.cap(60 * time.Second)
			case status == 200 || status == 201:
				if k, _ := reply["siteKey"].(string); k != "" && m.ident.SiteKey == "" { // pinned once, at the first hello
					m.ident.SiteKey = k
					_ = m.save()
				}
				phase, wait = "report", 0
			case status == 409:
				_ = m.loadIdentity(true)
				wait = 0
			default:
				wait = m.cap(time.Hour)
			}
			continue
		}
		body := m.reportBody(ctx)
		status, reply, err := m.post(ctx, "/v1/devices/"+m.ident.ID+"/report", body, m.ident.Key)
		next := time.Duration(h.opt.PulseSec) * time.Second
		switch {
		case err != nil:
			next = m.cap(60 * time.Second) // offline: try later; the results are kept for the next report
		case status == 200:
			m.results = nil
			if v, ok := reply["nextSec"].(float64); ok && v >= 10 {
				next = time.Duration(v) * time.Second
			}
			m.handleRequests(ctx, reply["requests"])
			if len(m.results) > 0 {
				next = 10 * time.Second // tell the owner soon what happened
			}
		case status == 202 || status == 429:
			if v, ok := reply["nextSec"].(float64); ok && v >= 10 {
				next = time.Duration(v) * time.Second
			}
		case status == 404:
			phase = "hello"
		case status == 401:
			h.opt.Logf("HEART Monitor: the site refused this device's key. Reporting has stopped.")
			return
		default:
			next = m.cap(time.Hour) // a report it will not take: never retry it at once
		}
		wait = m.cap(next)
	}
}

func (m *monitor) cap(d time.Duration) time.Duration {
	if m.opt.MaxWait > 0 && d > m.opt.MaxWait {
		return m.opt.MaxWait
	}
	return d
}

const crockford = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

// The ID, claim code and key: made once from a cryptographic random source, never from a host name or address.
func (m *monitor) loadIdentity(fresh bool) error {
	if !fresh {
		if b, err := os.ReadFile(m.path); err == nil && json.Unmarshal(b, &m.ident) == nil && m.ident.ID != "" {
			for _, id := range m.ident.Handled {
				m.seen[id] = true
			}
			return nil
		}
	}
	b := make([]byte, 8+20+32)
	if _, err := rand.Read(b); err != nil {
		return err
	}
	code := make([]byte, 20)
	for i := range code {
		code[i] = crockford[b[8+i]&31]
	}
	m.ident = identity{ID: hex.EncodeToString(b[:8]), ClaimCode: string(code), Key: base64.RawURLEncoding.EncodeToString(b[28:])}
	if err := os.MkdirAll(filepath.Dir(m.path), 0o700); err != nil {
		return err
	}
	if err := m.save(); err != nil {
		return err
	}
	c := m.ident.ClaimCode
	// Shown once, in the daemon's log, to the person who runs this host: never sent anywhere.
	m.h.opt.Logf("HEART Monitor: register this device at %s/register?id=%s with claim code %s-%s-%s-%s",
		strings.TrimRight(m.opt.URL, "/"), m.ident.ID, c[0:5], c[5:10], c[10:15], c[15:20])
	return nil
}

func (m *monitor) save() error {
	b, _ := json.Marshal(m.ident)
	return os.WriteFile(m.path, b, 0o600)
}

func sha256hex(s string) string {
	sum := sha256.Sum256([]byte(s))
	return hex.EncodeToString(sum[:])
}

func (m *monitor) post(ctx context.Context, path string, body any, bearer string) (int, map[string]any, error) {
	raw, _ := json.Marshal(body)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(m.opt.URL, "/")+path, bytes.NewReader(raw))
	if err != nil {
		return 0, nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "heart-docker/1.0")
	if bearer != "" {
		req.Header.Set("Authorization", "Bearer "+bearer)
	}
	resp, err := m.client.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	var out map[string]any
	_ = json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&out)
	return resp.StatusCode, out, nil
}

// The report: the public Pulse and alerts, and, if turned on here, figures and settings.
func (m *monitor) reportBody(ctx context.Context) map[string]any {
	h := m.h
	var props []property
	var figures []figure
	if m.opt.Settings || m.opt.Figures {
		props, figures = h.containers(ctx)
	}
	h.mu.Lock()
	pulse := h.envelope("heart.pulse", map[string]any{"system": map[string]any{"id": systemID, "name": "Docker Engine", "version": h.card()["system"].(map[string]any)["version"]},
		"status": h.status, "sequence": h.sequence, "intervalSec": h.opt.PulseSec}, "public")
	alerts := make([]any, 0, 16)
	for i := len(h.alerts) - 1; i >= 0 && len(alerts) < 16; i-- {
		alerts = append(alerts, h.envelope("heart.arrhythmia", publicAlert(h.alerts[i]), "public"))
	}
	if m.opt.Figures {
		keys := make([]string, 0, len(h.vitals))
		for k := range h.vitals {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		titles := map[string]string{"containersRunning": "Containers running", "containersStopped": "Containers stopped",
			"containersUnhealthy": "Containers unhealthy", "images": "Images", "diskUsedPercent": "Disk used under Docker's data root"}
		host := []figure{}
		for _, k := range keys {
			v, ok := toFloat(h.vitals[k])
			if !ok || titles[k] == "" {
				continue
			}
			f := figure{Name: "host." + strings.ToLower(k), Title: titles[k], Value: v}
			if k == "diskUsedPercent" {
				f.Unit = "%"
			}
			host = append(host, f)
		}
		figures = append(host, figures...)
	}
	h.mu.Unlock()
	body := map[string]any{"pulse": pulse, "alerts": alerts}
	if m.opt.Figures && len(figures) > 0 {
		if len(figures) > 16 {
			figures = figures[:16]
		}
		body["figures"] = figures
	}
	if m.opt.Settings && len(props) > 0 {
		if len(props) > 8 {
			props = props[:8]
		}
		settings := make([]setting, len(props))
		for i, p := range props {
			settings[i] = p.setting()
		}
		body["settings"] = settings
	}
	if len(m.results) > 0 {
		body["results"] = m.results
	}
	return body
}

func toFloat(v any) (float64, bool) {
	switch x := v.(type) {
	case int:
		return float64(x), true
	case float64:
		return x, true
	}
	return 0, false
}

type inspected struct {
	ID     string `json:"Id"`
	Config struct {
		Labels map[string]string `json:"Labels"`
	} `json:"Config"`
	State struct {
		Running bool `json:"Running"`
	} `json:"State"`
	HostConfig struct {
		NanoCpus int64 `json:"NanoCpus"`
		Memory   int64 `json:"Memory"`
	} `json:"HostConfig"`
}

var aliasRE = func(s string) bool {
	if s == "" || len(s) > 24 {
		return false
	}
	for _, r := range s {
		if !(r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || r == '-') {
			return false
		}
	}
	return true
}

// containers lists the writable properties and the figures of the labelled containers.
func (h *Heart) containers(ctx context.Context) ([]property, []figure) {
	var list []summary
	filters := url.QueryEscape(`{"label":["` + labelAlias + `"]}`)
	if err := h.get(ctx, "/containers/json?all=1&filters="+filters, &list); err != nil {
		return nil, nil
	}
	var props []property
	var figures []figure
	sort.Slice(list, func(i, j int) bool { return list[i].ID < list[j].ID })
	for _, c := range list {
		var in inspected
		if err := h.get(ctx, "/containers/"+url.PathEscape(c.ID)+"/json", &in); err != nil {
			continue
		}
		alias := in.Config.Labels[labelAlias]
		if !aliasRE(alias) {
			continue
		}
		cpuMax := labelFloat(in.Config.Labels[labelCPUMax], 4)
		memMax := labelFloat(in.Config.Labels[labelMemMax], 2048)
		cpus := float64(in.HostConfig.NanoCpus) / 1e9
		mem := float64(in.HostConfig.Memory) / (1 << 20)
		props = append(props,
			property{Name: alias + ".cpus", Title: "CPUs for " + alias, Value: cpus, Min: 0.5, Max: cpuMax, Step: 0.5, Unit: "CPUs", ucum: "{CPU}", id: in.ID, kind: "cpus"},
			property{Name: alias + ".memory", Title: "Memory for " + alias, Value: math.Round(mem), Min: 64, Max: memMax, Step: 64, Unit: "MB", ucum: "MiBy", id: in.ID, kind: "memory"})
		figures = append(figures, figure{Name: alias + ".cpus-limit", Title: "CPU limit of " + alias, Value: cpus, Unit: "CPUs"},
			figure{Name: alias + ".memory-limit", Title: "Memory limit of " + alias, Value: math.Round(mem), Unit: "MB"})
		if in.State.Running {
			if cpu, used, ok := h.stats(ctx, in.ID); ok {
				figures = append(figures, figure{Name: alias + ".cpu-use", Title: "CPU use of " + alias, Value: cpu, Unit: "CPUs"},
					figure{Name: alias + ".memory-use", Title: "Memory use of " + alias, Value: used, Unit: "MB"})
			}
		}
	}
	return props, figures
}

func labelFloat(s string, def float64) float64 {
	if v, err := strconv.ParseFloat(s, 64); err == nil && v > 0 {
		return v
	}
	return def
}

// stats reads one sample of a container's CPU (in CPUs) and memory use (in MB), as `docker stats` does.
func (h *Heart) stats(ctx context.Context, id string) (float64, float64, bool) {
	var s struct {
		CPU struct {
			Usage struct {
				Total uint64 `json:"total_usage"`
			} `json:"cpu_usage"`
			System uint64 `json:"system_cpu_usage"`
			Online int    `json:"online_cpus"`
		} `json:"cpu_stats"`
		Pre struct {
			Usage struct {
				Total uint64 `json:"total_usage"`
			} `json:"cpu_usage"`
			System uint64 `json:"system_cpu_usage"`
		} `json:"precpu_stats"`
		Memory struct {
			Usage uint64            `json:"usage"`
			Stats map[string]uint64 `json:"stats"`
		} `json:"memory_stats"`
	}
	if err := h.get(ctx, "/containers/"+url.PathEscape(id)+"/stats?stream=false", &s); err != nil {
		return 0, 0, false
	}
	cpu := 0.0
	if dSys := float64(s.CPU.System) - float64(s.Pre.System); dSys > 0 && s.CPU.Online > 0 {
		cpu = (float64(s.CPU.Usage.Total) - float64(s.Pre.Usage.Total)) / dSys * float64(s.CPU.Online)
	}
	used := float64(s.Memory.Usage) - float64(s.Memory.Stats["inactive_file"])
	return math.Round(cpu*100) / 100, math.Round(used/(1<<20)*10) / 10, true
}

// handleRequests checks each owner request (HEART Monitor, Section 7.2) and applies it, or refuses it.
func (m *monitor) handleRequests(ctx context.Context, raw any) {
	list, _ := raw.([]any)
	if len(list) == 0 {
		return
	}
	for _, item := range list {
		r, _ := item.(map[string]any)
		str := func(k string) string { s, _ := r[k].(string); return s }
		id := str("requestId")
		if id == "" || m.seen[id] {
			continue
		}
		m.seen[id] = true
		m.ident.Handled = append(m.ident.Handled, id)
		if len(m.ident.Handled) > 200 {
			m.ident.Handled = m.ident.Handled[len(m.ident.Handled)-200:]
		}
		_ = m.save()
		res := result{RequestID: id, Status: "refused"}
		res.Detail = m.check(r, str)
		if res.Detail == "" {
			// The setting's name is the property it writes: the same write, gate and checks as PUT /heart/v1/properties/{name}.
			v, err := strconv.ParseFloat(str("value"), 64)
			if err != nil {
				res.Detail = "the value must be a number"
			} else {
				res.Status, res.Detail = m.h.writeProperty(ctx, str("setting"), v)
			}
		}
		m.h.opt.Logf("HEART Monitor: owner request %s %s=%s: %s %s", id, str("setting"), str("value"), res.Status, res.Detail)
		m.results = append(m.results, res)
	}
}

func (m *monitor) check(r map[string]any, str func(string) string) string {
	key, err := base64.RawURLEncoding.DecodeString(m.ident.SiteKey)
	if err != nil || len(key) != ed25519.PublicKeySize {
		return "this device has no pinned site key"
	}
	sig, err := base64.RawURLEncoding.DecodeString(str("signature"))
	if err != nil || !ed25519.Verify(key, canonicalFlat(map[string]string{"requestId": str("requestId"), "device": str("device"),
		"setting": str("setting"), "value": str("value"), "at": str("at")}), sig) {
		return "the signature is not the pinned site key's"
	}
	if str("device") != m.ident.ID {
		return "the request is for another device"
	}
	at, err := time.Parse(time.RFC3339, str("at"))
	if err != nil || time.Since(at) > requestMaxAge || time.Until(at) > time.Minute {
		return "the request is too old"
	}
	return ""
}

// writeProperty is the one way a property's value changes, whichever route asks: PUT /heart/v1/properties/{name}
// with the owner key, or the owner's signed setting request from the monitor site. Both are a person's write
// (risk write, not physical), which the gate runs (API Standard 6.3). The value must be inside the property's own
// range; the change is made with Docker's own API, as `docker update --cpus` or `--memory` would.
func (h *Heart) writeProperty(ctx context.Context, name string, v float64) (string, string) {
	props, _ := h.containers(ctx)
	for _, p := range props {
		if p.Name != name {
			continue
		}
		steps := (v - p.Min) / p.Step
		if math.IsNaN(v) || v < p.Min || v > p.Max || math.Abs(steps-math.Round(steps)) > 1e-6 {
			return "refused", fmt.Sprintf("the value must be from %g to %g %s, in steps of %g", p.Min, p.Max, p.Unit, p.Step)
		}
		body := map[string]any{"NanoCpus": int64(math.Round(v * 1e9))}
		detail := fmt.Sprintf("%g CPUs", v)
		if p.kind == "memory" {
			b := int64(v) << 20
			body = map[string]any{"Memory": b, "MemorySwap": b}
			detail = fmt.Sprintf("%g MB", v)
		}
		raw, _ := json.Marshal(body)
		req, _ := http.NewRequestWithContext(ctx, http.MethodPost, h.base+"/containers/"+url.PathEscape(p.id)+"/update", bytes.NewReader(raw))
		req.Header.Set("Content-Type", "application/json")
		resp, err := h.engine.Do(req)
		if err != nil {
			return "refused", "Docker could not be reached"
		}
		msg, _ := io.ReadAll(io.LimitReader(resp.Body, 400))
		resp.Body.Close()
		if resp.StatusCode != http.StatusOK {
			return "refused", "Docker refused: " + strings.TrimSpace(string(msg))
		}
		return "applied", detail
	}
	return "refused", "this device does not offer that setting"
}

// canonicalFlat is RFC 8785 JSON for an object of strings: keys sorted, no spaces.
func canonicalFlat(m map[string]string) []byte {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var b bytes.Buffer
	b.WriteByte('{')
	for i, k := range keys {
		if i > 0 {
			b.WriteByte(',')
		}
		kj, _ := json.Marshal(k)
		vj, _ := json.Marshal(m[k])
		b.Write(kj)
		b.WriteByte(':')
		b.Write(vj)
	}
	b.WriteByte('}')
	return b.Bytes()
}
