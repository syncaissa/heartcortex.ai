// HEART Basic starter for Java. Template: heart/embeddedstandard/java/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
//
// Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
// a check of the main job every PULSE_SEC seconds, and escalation to a person.
// JDK only (com.sun.net.httpserver). Run: java Heart.java   (Java 11+)
// Change the lines marked CHANGE, and write checkMainFunction().
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.*;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public class Heart {
    static final String TEMPLATE = "heart/embeddedstandard/java/v1.2611.6";
    static final String SYSTEM_ID = "org.example.my-product"; // CHANGE: reverse-DNS name under a domain you own
    static final String NAME = "My Product"; // CHANGE
    static final String VERSION = "0.1.0"; // CHANGE
    static final String INSTANCE = "unit-1"; // CHANGE: must not identify a person
    static final String BIND = "127.0.0.1"; // Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway.
    static final int PULSE_SEC = 30;
    static final Set<String> API_ROOTS = new HashSet<>(Arrays.asList(("actions ai arrhythmias artifacts ask audit batch capabilities card components config consents core custom data dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve").split(" ")));

    /** CHANGE: return null while the product does its main job, else what is wrong in plain words.
     *  This demo fails while a file named fault.flag exists. */
    static String checkMainFunction() {
        return Files.exists(Path.of("fault.flag")) ? "The product has stopped doing its main job. It needs attention." : null;
    }

    /** CHANGE: tell a person, by a route the owner chose. */
    static void escalate(String summary) { System.err.println("HEART escalate: " + summary); }

    static final class Alert { String id = UUID.randomUUID().toString(), detected = now(), resolved; }
    static final List<Alert> alerts = new ArrayList<>();
    static int sequence, port = 43278; // CHANGE the port only if 43278 is taken: the Card then gives the real port
    static String status = "unknown";

    static String now() { return Instant.now().truncatedTo(ChronoUnit.SECONDS).toString(); }

    static String envelope(String type, String data) {
        return "{\"specversion\":\"1.0\",\"id\":\"" + UUID.randomUUID() + "\",\"source\":\"/heart/" + SYSTEM_ID + "/" + INSTANCE
            + "\",\"type\":\"" + type + "\",\"time\":\"" + now() + "\",\"datacontenttype\":\"application/json\","
            + "\"heartversion\":\"1.0\",\"heartprivacy\":\"public\",\"data\":" + data + "}";
    }

    static String alertJson(Alert a) {
        return envelope("heart.arrhythmia", "{\"id\":\"" + a.id + "\","
            + "\"code\":\"system.main-function-lost\",\"severity\":\"critical\",\"status\":\"" + (a.resolved == null ? "escalated" : "resolved")
            + "\",\"detectedAt\":\"" + a.detected + "\"" + (a.resolved == null ? "" : ",\"resolvedAt\":\"" + a.resolved + "\"") + "}");
    }

    static synchronized void tend() {
        String why = checkMainFunction();
        sequence++;
        Alert open = alerts.stream().filter(a -> a.resolved == null).findFirst().orElse(null);
        if (why != null && open == null) {
            if (alerts.size() >= 100) alerts.remove(0);
            alerts.add(new Alert());
            escalate("Main function lost");
        }
        if (why == null && open != null) open.resolved = now();
        status = why == null ? "healthy" : "failing";
    }

    static void send(HttpExchange x, int code, String type, String body) throws IOException {
        byte[] raw = body.getBytes(StandardCharsets.UTF_8);
        x.getResponseHeaders().set("Content-Type", type);
        x.getResponseHeaders().set("Heart-Version", "1.0");
        x.sendResponseHeaders(code, raw.length);
        x.getResponseBody().write(raw);
        x.close();
    }

    static void problem(HttpExchange x, int code, String c, String detail) throws IOException {
        send(x, code, "application/problem+json", "{\"type\":\"https://heartcortex.ai/problems/" + c + "\",\"title\":\""
            + c.replace('-', ' ') + "\",\"status\":" + code + ",\"detail\":\"" + detail + "\",\"code\":\"" + c + "\"}");
    }

    static synchronized void handle(HttpExchange x) throws IOException {
        String path = x.getRequestURI().getPath().replaceAll("/+$", "");
        String ce = "application/cloudevents+json";
        if (x.getRequestMethod().equals("GET")) {
            if (path.equals("/.well-known/heart-card.json")) {
                send(x, 200, ce, envelope("heart.card", "{\"system\":{\"id\":\"" + SYSTEM_ID + "\",\"name\":\"" + NAME + "\",\"version\":\""
                    + VERSION + "\"},\"featureSet\":\"basic\",\"bindings\":[\"http-server\"],\"endpoints\":{\"api\":\"http://" + BIND + ":" + port
                    + "/heart/v1\"},\"pulse\":{\"intervalSec\":" + PULSE_SEC + "},\"modules\":[],\"shares\":{\"pulse\":\"public\"},"
                    + "\"autonomy\":{\"level\":1},\"template\":\"" + TEMPLATE + "\"}"));
                return;
            }
            if (path.equals("/heart/v1/pulse")) {
                send(x, 200, ce, envelope("heart.pulse", "{\"system\":{\"id\":\"" + SYSTEM_ID + "\",\"name\":\"" + NAME + "\",\"version\":\""
                    + VERSION + "\",\"instance\":\"" + INSTANCE + "\"},\"status\":\"" + status + "\",\"sequence\":" + sequence
                    + ",\"intervalSec\":" + PULSE_SEC + "}"));
                return;
            }
            if (path.equals("/heart/v1/arrhythmias")) {
                StringJoiner items = new StringJoiner(",");
                for (int i = alerts.size() - 1; i >= 0; i--) items.add(alertJson(alerts.get(i)));
                send(x, 200, "application/json", "{\"items\":[" + items + "],\"nextCursor\":null}");
                return;
            }
            if (path.startsWith("/heart/v1/arrhythmias/")) {
                String id = path.substring(path.lastIndexOf('/') + 1);
                for (Alert a : alerts) if (a.id.equals(id)) { send(x, 200, ce, alertJson(a)); return; }
                problem(x, 404, "not-found", "No such alert");
                return;
            }
        }
        String[] parts = path.split("/");
        if (parts.length > 3 && parts[1].equals("heart") && parts[2].equals("v1") && API_ROOTS.contains(parts[3])) {
            problem(x, 501, "not-implemented", "Not offered by this system");
            return;
        }
        problem(x, 404, "not-found", "No such operation");
    }

    public static void main(String[] args) throws Exception {
        HttpServer server = null;
        try { server = HttpServer.create(new InetSocketAddress(BIND, port), 16); } catch (IOException e) {
            System.err.println("HEART: cannot bind " + port + ": " + e.getMessage() + ". Free it, or set port to another port: the Card then gives the real port");
            System.exit(1);
        }
        tend();
        Executors.newSingleThreadScheduledExecutor().scheduleAtFixedRate(Heart::tend, PULSE_SEC, PULSE_SEC, TimeUnit.SECONDS);
        server.createContext("/", Heart::handle);
        server.start();
        System.err.println("{\"heart\": \"" + TEMPLATE + "\", \"listening\": \"" + BIND + ":" + port + "\"}");
    }
}
