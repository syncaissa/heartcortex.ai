# HEART Basic starter for Ruby. Template: heart/embeddedstandard/ruby/v1.2611.6
# SPDX-License-Identifier: Apache-2.0
#
# Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
# a check of the main job every PULSE_SEC seconds, and escalation to a person.
# Standard library only. Run: ruby heart.rb
# Change the lines marked CHANGE, and write check_main_function.
require "json"
require "securerandom"
require "socket"
require "time"

TEMPLATE = "heart/embeddedstandard/ruby/v1.2611.6"
SYSTEM_ID = "org.example.my-product" # CHANGE: reverse-DNS name under a domain you own
NAME = "My Product"                  # CHANGE
VERSION = "0.1.0"                    # CHANGE
INSTANCE = "unit-1"                  # CHANGE: must not identify a person
BIND = "127.0.0.1" # Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway.
PULSE_SEC = 30
API_ROOTS = %w[actions ai arrhythmias artifacts ask audit batch capabilities card components config consents core custom data dependencies
               diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning
               pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve].freeze

# CHANGE: return nil while the product does its main job, else what is wrong in plain words.
# This demo fails while a file named fault.flag exists.
def check_main_function
  File.exist?("fault.flag") ? "The product has stopped doing its main job. It needs attention." : nil
end

# CHANGE: tell a person, by a route the owner chose.
def escalate(alert) = warn("HEART escalate: #{alert[:summary]}")

$state = { sequence: 0, status: "unknown", alerts: [] }
$lock = Mutex.new

def now = Time.now.utc.strftime("%Y-%m-%dT%H:%M:%SZ")

def envelope(type, data)
  { specversion: "1.0", id: SecureRandom.uuid, source: "/heart/#{SYSTEM_ID}/#{INSTANCE}", type: type, time: now,
    datacontenttype: "application/json", heartversion: "1.0", heartprivacy: "public", data: data }
end

def public_alert(a) = a.slice(:id, :code, :severity, :status, :detectedAt, :resolvedAt)

def tend
  why = check_main_function
  $lock.synchronize do
    $state[:sequence] += 1
    open = $state[:alerts].find { |a| a[:status] != "resolved" }
    if why && open.nil?
      alert = { id: SecureRandom.uuid, code: "system.main-function-lost", severity: "critical",
                status: "escalated", detectedAt: now, summary: "Main function lost", explanation: why }
      $state[:alerts] = ($state[:alerts] + [alert]).last(100)
      escalate(alert)
    end
    open.merge!(status: "resolved", resolvedAt: now) if why.nil? && open
    $state[:status] = why ? "failing" : "healthy"
  end
end

def reply(client, code, body, type = "application/cloudevents+json")
  raw = JSON.generate(body)
  reason = { 200 => "OK", 404 => "Not Found", 501 => "Not Implemented" }.fetch(code, "Bad Request")
  client.write("HTTP/1.1 #{code} #{reason}\r\nContent-Type: #{type}\r\nContent-Length: #{raw.bytesize}\r\n" \
               "Heart-Version: 1.0\r\nConnection: close\r\n\r\n#{raw}")
end

def problem(client, code, c, detail)
  reply(client, code, { type: "https://heartcortex.ai/problems/#{c}", title: c.tr("-", " "), status: code, detail: detail, code: c },
        "application/problem+json")
end

def handle(client, port)
  method, target = (client.gets || "").split
  path = target.to_s.split("?").first.to_s.sub(%r{/+\z}, "")
  $lock.synchronize do
    if method == "GET"
      case path
      when "/.well-known/heart-card.json"
        return reply(client, 200, envelope("heart.card", { system: { id: SYSTEM_ID, name: NAME, version: VERSION }, featureSet: "basic",
          bindings: ["http-server"], endpoints: { api: "http://#{BIND}:#{port}/heart/v1" }, pulse: { intervalSec: PULSE_SEC },
          modules: [], shares: { pulse: "public" }, autonomy: { level: 1 }, template: TEMPLATE }))
      when "/heart/v1/pulse"
        return reply(client, 200, envelope("heart.pulse", { system: { id: SYSTEM_ID, name: NAME, version: VERSION, instance: INSTANCE },
          status: $state[:status], sequence: $state[:sequence], intervalSec: PULSE_SEC }))
      when "/heart/v1/arrhythmias"
        items = $state[:alerts].reverse.map { |a| envelope("heart.arrhythmia", public_alert(a)) }
        return reply(client, 200, { items: items, nextCursor: nil }, "application/json")
      when %r{\A/heart/v1/arrhythmias/([^/]+)\z}
        found = $state[:alerts].find { |a| a[:id] == Regexp.last_match(1) }
        return found ? reply(client, 200, envelope("heart.arrhythmia", public_alert(found))) : problem(client, 404, "not-found", "No such alert")
      end
    end
  end
  parts = path.split("/")
  return problem(client, 501, "not-implemented", "Not offered by this system") if parts[1..2] == %w[heart v1] && API_ROOTS.include?(parts[3])
  problem(client, 404, "not-found", "No such operation")
end

port = 43278 # CHANGE only if 43278 is taken: the Card then gives the real port
begin
  server = TCPServer.new(BIND, port)
rescue SystemCallError => e
  abort("HEART: cannot bind #{port}: #{e.message}. Free it, or change port: the Card then gives the real port")
end
tend
Thread.new { loop { sleep PULSE_SEC; tend } }
warn(JSON.generate(heart: TEMPLATE, listening: "#{BIND}:#{port}"))
loop do
  client = server.accept
  Thread.new(client) { |c| begin; handle(c, port); ensure; c.close; end }
end
