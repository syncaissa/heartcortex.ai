// HEART Basic starter for Go. Template: heart/embeddedstandard/go/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
//
// Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
// a check of the main job every pulseSec seconds, and escalation to a person.
// Standard library only. Run: go run main.go
// Change the lines marked CHANGE, and write checkMainFunction().
package main

import (
	"crypto/rand"
	"encoding/json"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

const (
	template = "heart/embeddedstandard/go/v1.2611.6"
	systemID = "org.example.my-product" // CHANGE: reverse-DNS name under a domain you own
	name     = "My Product"             // CHANGE
	version  = "0.1.0"                  // CHANGE
	instance = "unit-1"                 // CHANGE: must not identify a person
	bind     = "127.0.0.1"              // Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway.
	pulseSec = 30
)

var apiRoots = map[string]bool{}

func init() {
	for _, r := range strings.Fields("actions ai arrhythmias artifacts ask audit batch capabilities card components config consents core custom data dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve") {
		apiRoots[r] = true
	}
}

// checkMainFunction — CHANGE: return true while the product does its main job,
// else false and what is wrong in plain words. This demo fails while fault.flag exists.
func checkMainFunction() (bool, string) {
	if _, err := os.Stat("fault.flag"); err == nil {
		return false, "The product has stopped doing its main job. It needs attention."
	}
	return true, ""
}

// escalate — CHANGE: tell a person, by a route the owner chose.
func escalate(a map[string]any) { log.Printf("HEART escalate: %v", a["summary"]) }

type obj = map[string]any

var (
	mu       sync.Mutex
	sequence = 0
	status   = "unknown"
	alerts   []obj
	port     = 43278 // CHANGE only if 43278 is taken: the Card then gives the real port
)

func uuid() string {
	b := make([]byte, 16)
	rand.Read(b)
	b[6], b[8] = b[6]&0x0f|0x40, b[8]&0x3f|0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:])
}

func now() string { return time.Now().UTC().Format("2006-01-02T15:04:05Z") }

func envelope(kind string, data any) obj {
	return obj{"specversion": "1.0", "id": uuid(), "source": "/heart/" + systemID + "/" + instance, "type": kind,
		"time": now(), "datacontenttype": "application/json", "heartversion": "1.0", "heartprivacy": "public", "data": data}
}

func publicAlert(a obj) obj {
	out := obj{}
	for _, k := range []string{"id", "code", "severity", "status", "detectedAt", "resolvedAt"} {
		if v, ok := a[k]; ok {
			out[k] = v
		}
	}
	return out
}

func tend() {
	ok, why := checkMainFunction()
	mu.Lock()
	defer mu.Unlock()
	sequence++
	var open obj
	for _, a := range alerts {
		if a["status"] != "resolved" {
			open = a
		}
	}
	if !ok && open == nil {
		a := obj{"id": uuid(), "code": "system.main-function-lost", "severity": "critical",
			"status": "escalated", "detectedAt": now(), "summary": "Main function lost", "explanation": why}
		alerts = append(alerts, a)
		if len(alerts) > 100 {
			alerts = alerts[1:]
		}
		escalate(a)
	}
	if ok && open != nil {
		open["status"], open["resolvedAt"] = "resolved", now()
	}
	if ok {
		status = "healthy"
	} else {
		status = "failing"
	}
}

func send(w http.ResponseWriter, code int, body any, ctype string) {
	raw, _ := json.Marshal(body)
	w.Header().Set("Content-Type", ctype)
	w.Header().Set("Heart-Version", "1.0")
	w.WriteHeader(code)
	w.Write(raw)
}

func problem(w http.ResponseWriter, code int, c, detail string) {
	send(w, code, obj{"type": "https://heartcortex.ai/problems/" + c, "title": strings.ReplaceAll(c, "-", " "),
		"status": code, "detail": detail, "code": c}, "application/problem+json")
}

const ce = "application/cloudevents+json"

func handle(w http.ResponseWriter, r *http.Request) {
	path := strings.TrimRight(r.URL.Path, "/")
	mu.Lock()
	defer mu.Unlock()
	if r.Method == http.MethodGet {
		switch {
		case path == "/.well-known/heart-card.json":
			send(w, 200, envelope("heart.card", obj{"system": obj{"id": systemID, "name": name, "version": version}, "featureSet": "basic",
				"bindings": []string{"http-server"}, "endpoints": obj{"api": fmt.Sprintf("http://%s:%d/heart/v1", bind, port)},
				"pulse": obj{"intervalSec": pulseSec}, "modules": []string{}, "shares": obj{"pulse": "public"},
				"autonomy": obj{"level": 1}, "template": template}), ce)
			return
		case path == "/heart/v1/pulse":
			send(w, 200, envelope("heart.pulse", obj{"system": obj{"id": systemID, "name": name, "version": version, "instance": instance},
				"status": status, "sequence": sequence, "intervalSec": pulseSec}), ce)
			return
		case path == "/heart/v1/arrhythmias":
			items := []obj{}
			for i := len(alerts) - 1; i >= 0; i-- {
				items = append(items, envelope("heart.arrhythmia", publicAlert(alerts[i])))
			}
			send(w, 200, obj{"items": items, "nextCursor": nil}, "application/json")
			return
		case strings.HasPrefix(path, "/heart/v1/arrhythmias/"):
			id := path[strings.LastIndex(path, "/")+1:]
			for _, a := range alerts {
				if a["id"] == id {
					send(w, 200, envelope("heart.arrhythmia", publicAlert(a)), ce)
					return
				}
			}
			problem(w, 404, "not-found", "No such alert")
			return
		}
	}
	parts := strings.Split(path, "/")
	if len(parts) > 3 && parts[1] == "heart" && parts[2] == "v1" && apiRoots[parts[3]] {
		problem(w, 501, "not-implemented", "Not offered by this system")
		return
	}
	problem(w, 404, "not-found", "No such operation")
}

func main() {
	tend()
	go func() {
		for range time.Tick(pulseSec * time.Second) {
			tend()
		}
	}()
	ln, err := net.Listen("tcp", fmt.Sprintf("%s:%d", bind, port))
	if err != nil {
		log.Fatalf("HEART: cannot bind %d: %v. Free it, or set port to another port: the Card then gives the real port", port, err)
	}
	log.Printf(`{"heart": %q, "listening": "%s:%d"}`, template, bind, port)
	log.Fatal(http.Serve(ln, http.HandlerFunc(handle)))
}
