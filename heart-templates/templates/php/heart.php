<?php
// HEART Basic starter for PHP. Template: heart/embeddedstandard/php/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
//
// Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
// a check of the main job, and escalation to a person. PHP keeps no memory
// between requests, so state lives in heart-state.json, and the main job is
// checked whenever HEART is read (at most every PULSE_SEC seconds).
// Run: php -S 127.0.0.1:43278 heart.php   (another port only if 43278 is taken: the Card gives the real port)
// Change the lines marked CHANGE, and write check_main_function().
const TEMPLATE = 'heart/embeddedstandard/php/v1.2611.6';
const SYSTEM_ID = 'org.example.my-product'; // CHANGE: reverse-DNS name under a domain you own
const NAME = 'My Product';                  // CHANGE
const VERSION = '0.1.0';                    // CHANGE
const INSTANCE = 'unit-1';                  // CHANGE: must not identify a person
const PULSE_SEC = 30;
const STATE_FILE = __DIR__ . '/heart-state.json';
const API_ROOTS = ['actions', 'ai', 'arrhythmias', 'artifacts', 'ask', 'audit', 'batch', 'capabilities', 'card', 'components', 'config',
    'consents', 'core', 'custom', 'data', 'dependencies', 'diagnostics', 'evolution', 'feedback', 'fleet', 'inbox', 'lifecycle', 'logs',
    'memory', 'metrics', 'native', 'peers', 'platform', 'properties', 'provisioning', 'pulse', 'reason', 'receipts', 'rhythm', 'schedules',
    'security', 'serve', 'software', 'subscriptions', 'systems', 'tending', 'valve'];

// CHANGE: return null while the product does its main job, else what is wrong in plain words.
// This demo fails while a file named fault.flag exists.
function check_main_function(): ?string {
    return file_exists(__DIR__ . '/fault.flag') ? 'The product has stopped doing its main job. It needs attention.' : null;
}

// CHANGE: tell a person, by a route the owner chose.
function escalate(array $alert): void { error_log('HEART escalate: ' . $alert['summary']); }

function now(): string { return gmdate('Y-m-d\TH:i:s\Z'); }

function uuid(): string {
    $b = random_bytes(16);
    $b[6] = chr(ord($b[6]) & 0x0f | 0x40);
    $b[8] = chr(ord($b[8]) & 0x3f | 0x80);
    return vsprintf('%s%s-%s-%s-%s-%s%s%s', str_split(bin2hex($b), 4));
}

function envelope(string $type, array $data): array {
    return ['specversion' => '1.0', 'id' => uuid(), 'source' => '/heart/' . SYSTEM_ID . '/' . INSTANCE, 'type' => $type, 'time' => now(),
        'datacontenttype' => 'application/json', 'heartversion' => '1.0', 'heartprivacy' => 'public', 'data' => $data];
}

function public_alert(array $a): array {
    return array_intersect_key($a, array_flip(['id', 'code', 'severity', 'status', 'detectedAt', 'resolvedAt']));
}

function send(int $code, $body, string $type = 'application/cloudevents+json'): void {
    http_response_code($code);
    header("Content-Type: $type");
    header('Heart-Version: 1.0');
    echo json_encode($body, JSON_UNESCAPED_SLASHES);
}

function problem(int $code, string $c, string $detail): void {
    send($code, ['type' => "https://heartcortex.ai/problems/$c", 'title' => str_replace('-', ' ', $c), 'status' => $code,
        'detail' => $detail, 'code' => $c], 'application/problem+json');
}

// Minimum Tending, under a file lock so concurrent requests agree.
$fh = fopen(STATE_FILE, 'c+');
flock($fh, LOCK_EX);
$state = json_decode(stream_get_contents($fh) ?: '', true) ?: ['sequence' => 0, 'status' => 'unknown', 'alerts' => [], 'checked' => 0];
if (time() - $state['checked'] >= PULSE_SEC || $state['status'] === 'unknown') {
    $why = check_main_function();
    $state['sequence']++;
    $state['checked'] = time();
    $open = null;
    foreach ($state['alerts'] as $i => $a) if ($a['status'] !== 'resolved') $open = $i;
    if ($why !== null && $open === null) {
        $alert = ['id' => uuid(), 'code' => 'system.main-function-lost', 'severity' => 'critical',
            'status' => 'escalated', 'detectedAt' => now(), 'summary' => 'Main function lost', 'explanation' => $why];
        $state['alerts'] = array_slice(array_merge($state['alerts'], [$alert]), -100);
        escalate($alert);
    }
    if ($why === null && $open !== null) { $state['alerts'][$open]['status'] = 'resolved'; $state['alerts'][$open]['resolvedAt'] = now(); }
    $state['status'] = $why === null ? 'healthy' : 'failing';
    ftruncate($fh, 0); rewind($fh); fwrite($fh, json_encode($state));
}
flock($fh, LOCK_UN);
fclose($fh);

$path = rtrim(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH), '/');
$host = $_SERVER['HTTP_HOST'] ?? '127.0.0.1:43278';
if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    if ($path === '/.well-known/heart-card.json') {
        return send(200, envelope('heart.card', ['system' => ['id' => SYSTEM_ID, 'name' => NAME, 'version' => VERSION], 'featureSet' => 'basic',
            'bindings' => ['http-server'], 'endpoints' => ['api' => "http://$host/heart/v1"], 'pulse' => ['intervalSec' => PULSE_SEC],
            'modules' => [], 'shares' => ['pulse' => 'public'], 'autonomy' => ['level' => 1], 'template' => TEMPLATE]));
    }
    if ($path === '/heart/v1/pulse') {
        return send(200, envelope('heart.pulse', ['system' => ['id' => SYSTEM_ID, 'name' => NAME, 'version' => VERSION, 'instance' => INSTANCE],
            'status' => $state['status'], 'sequence' => $state['sequence'], 'intervalSec' => PULSE_SEC]));
    }
    if ($path === '/heart/v1/arrhythmias') {
        $items = array_map(fn($a) => envelope('heart.arrhythmia', public_alert($a)), array_reverse($state['alerts']));
        return send(200, ['items' => $items, 'nextCursor' => null], 'application/json');
    }
    if (preg_match('#^/heart/v1/arrhythmias/([^/]+)$#', $path, $m)) {
        foreach ($state['alerts'] as $a) if ($a['id'] === $m[1]) return send(200, envelope('heart.arrhythmia', public_alert($a)));
        return problem(404, 'not-found', 'No such alert');
    }
}
$parts = explode('/', $path);
if (($parts[1] ?? '') === 'heart' && ($parts[2] ?? '') === 'v1' && in_array($parts[3] ?? '', API_ROOTS, true)) {
    return problem(501, 'not-implemented', 'Not offered by this system');
}
problem(404, 'not-found', 'No such operation');
