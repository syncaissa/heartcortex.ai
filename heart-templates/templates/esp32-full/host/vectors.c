/* HEART Full starter: runs the kill-switch test vectors against this core's own judge, on a computer.
 * Template: heart/embeddedstandard/esp32-full/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 *
 * Driven by tools/run_vectors_esp32.py, which turns each vector of
 * specification_heartcortex/Version1/tools/killswitch/vectors.json into a job on standard input:
 *   CFG <name> <value>     the device's configuration: system, owner, models, uses, labels, profiles, maker (the facts,
 *                          as heart_config_t holds them), maxlease, restore_without_owner, physical (one physical signal)
 *   PIN <job> <key>        the Command Center's keys (lease, cut, lift, answer, decision) and the owner's cut key (owner)
 *   NOW <ms>               the synchronised wall clock, 0 for a clock that is not set
 *   CLOCK <wall> <set> <build>   the wall clock (ms), whether a time source set it since boot (1/0), and the firmware's
 *                          build time (ms): the core decides itself whether the clock is synchronised
 *   NEXTID <uuid>          the ID the device gives the next cut it makes itself (its memory-full cut)
 *   EPOCH, CUT, APPLIED, NEWEST, LIFTID, NONCE, LEASE    the saved state before the input (as the core keeps it); APPLIED
 *                          and LIFTID take an optional age in ms, for lists shorter than the standard's
 *   LIMIT <id> <ageMs>     the limit record of the Command Center's cut key (rule 10.5: a wideHistory item, neither
 *                          logged nor lasting)
 *   FORGED <lease> <cut> <lift> <other>   the forgery counts per source (rule 20), written back in the state
 *   STEP <ms>              how far the monotonic clock moves before the input
 *   KIND <kind>, INPUT <json>, then RUN
 * and answers each with one JSON line: {ok, status?, forgery?, result?, state?}, or {ok: false, error, init} when the
 * core refused to start (init: what heart_init answered). The core judges with its production
 * code (brain_cut, brain_lift, brain_lease, brain_consult, the strict parsers); this file only sets the configuration,
 * the pins and the saved state, moves the clock, and writes the saved state back out.
 * Build: cc -std=c99 -Wall -Imain -o vectors host/vectors.c main/heart_ed25519.c -lm
 * (-DHEART_BRAIN_SEEN_MAX=n -DHEART_BRAIN_LIFT_MAX=n -DBRAIN_CUTS=n for a smaller store; its state then also writes
 * idAgeMs, the age of every ID in the limited lists).
 */
static long long host_build_ms;           /* the firmware's build time, as CLOCK gives it */
#define HEART_BUILD_UTC_MS host_build_ms
#include "../main/heart_core.c"

static int64_t mono = 1000000000000LL;   /* the monotonic clock, in ms */
static long long wall_ms;                 /* the wall clock, 0: not set */
static int clock_source = 1;              /* a time source set it since boot */
static uint8_t next_id[16];
static int have_next_id;
static heart_monitor_id_t pins;

int64_t heart_port_ms(void) { return mono; }
int heart_port_utc(char out[21]) {
    long long s, days, rem;
    if (!wall_ms) return 0;
    s = wall_ms / 1000; days = s / 86400; rem = s % 86400;
    {   long long z = days + 719468, era = (z >= 0 ? z : z - 146096) / 146097, doe = z - era * 146097;
        long long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365, doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
        long long mp = (5 * doy + 2) / 153, dd = doy - (153 * mp + 2) / 5 + 1, mm = mp < 10 ? mp + 3 : mp - 9;
        long long year = yoe + era * 400 + (mm <= 2);
        snprintf(out, 21, "%04u-%02u-%02uT%02u:%02u:%02uZ", (unsigned)year % 10000u, (unsigned)mm % 13u, (unsigned)dd % 32u,
                 (unsigned)(rem / 3600) % 24u, (unsigned)(rem % 3600 / 60) % 60u, (unsigned)(rem % 60) % 60u); }
    return 1;
}
int heart_port_clock_set(void) { return clock_source; }
void heart_port_random(uint8_t *out, size_t n) {
    size_t i;
    if (n == 16 && have_next_id) { memcpy(out, next_id, 16); have_next_id = 0; return; }
    for (i = 0; i < n; i++) out[i] = (uint8_t)(rand() & 0xff);
}
int heart_port_read(const heart_signal_t *s, double *value) { (void)s; *value = 0; return 0; }
int heart_port_write(const heart_signal_t *s, double value) { (void)s; (void)value; return 0; }
int heart_port_main_job_ok(const char **why) { (void)why; return 1; }
int64_t heart_port_button_last_press_ms(void) { return 0; }
void heart_port_indicate(const char *short_code) { (void)short_code; }
void heart_port_escalate(const char *summary) { (void)summary; }
int heart_port_gateway_post(const char *json, size_t len, char *reply, size_t cap) { (void)json; (void)len; (void)reply; (void)cap; return -1; }
void heart_port_lock(void) {}
void heart_port_unlock(void) {}
int heart_port_monitor_load(heart_monitor_id_t *m) { *m = pins; strcpy(m->id, "0123456789abcdef"); return 1; }
void heart_port_monitor_save(const heart_monitor_id_t *m) { (void)m; }
int heart_port_monitor_post(const char *path, const char *bearer, const char *json, size_t len, char *reply, size_t cap) {
    (void)path; (void)bearer; (void)json; (void)len; (void)reply; (void)cap; return -1;
}
int heart_port_brain_load(void *p, size_t n) { (void)p; (void)n; return 0; }
void heart_port_brain_save(const void *p, size_t n) { (void)p; (void)n; }
int heart_port_brain_mark_load(void *p, size_t n) { (void)p; (void)n; return 0; }
void heart_port_brain_mark_save(const void *p, size_t n) { (void)p; (void)n; }
void heart_port_log(const char *message) { (void)message; }
int heart_port_lifecycle_ready(const char *operation) { (void)operation; return 1; }
void heart_port_lifecycle(const char *operation, long seconds) { (void)operation; (void)seconds; }
int heart_port_retained_load(void *p, size_t n) { (void)p; (void)n; return 0; }
void heart_port_retained_save(const void *p, size_t n) { (void)p; (void)n; }

static char line[1 << 21], input[1 << 21], kind[16], out_buf[1 << 21];
static char cfgv[16][1024];
static int cfg_set[16];
static const char *const CFG_NAMES[] = {"system", "owner", "models", "uses", "labels", "profiles", "maker", "maxlease",
                                        "restore_without_owner", "physical", 0};
static char owner_pin[64];
static int has_forged;                    /* the state carries the forgery counts */

static void id_text(const uint8_t b[16], char out[37]) {
    snprintf(out, 37, "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x", b[0], b[1], b[2], b[3],
             b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]);
}

static const char *cfg_get(const char *name) {
    int i;
    for (i = 0; CFG_NAMES[i]; i++) if (!strcmp(CFG_NAMES[i], name)) return cfg_set[i] ? cfgv[i] : 0;
    return 0;
}

static int signer_of(const char *name) { return !strcmp(name, "cc") ? SIGNER_CC : !strcmp(name, "owner") ? SIGNER_OWNER : SIGNER_SYSTEM; }
static const char *signer_key(int s) { return s == SIGNER_CC ? pins.cut : s == SIGNER_OWNER ? owner_pin : ""; }

static int init_rc;                       /* what heart_init answered at START */

/* Starts a fresh device with the job's configuration and pins. 0, or -1 if the core refuses to start. */
static int start(void) {
    static heart_signal_t sig[1];
    static char owner_hash[65];
    heart_config_t cfg;
    const char *v;
    memset(&cfg, 0, sizeof cfg);
    memset(owner_hash, 'a', 64); owner_hash[64] = 0;
    sig[0].name = "com.example.x.value"; sig[0].title = "Value"; sig[0].unit = ""; sig[0].type = HEART_NUMBER;
    sig[0].privacy = HEART_PUBLIC; sig[0].source = "sym:x"; sig[0].scale = 1;
    sig[0].physical = (v = cfg_get("physical")) && !strcmp(v, "1");
    sig[0].writable = sig[0].physical;
    cfg.system_id = cfg_get("system") ? cfg_get("system") : "";
    cfg.name = "vectors"; cfg.version = "1"; cfg.instance = "x"; cfg.api_url = "http://127.0.0.1/heart/v1"; cfg.binding = "http-server";
    cfg.pulse_sec = 30; cfg.owner_key = owner_hash; cfg.monitor = 1; cfg.brain = 1;
    cfg.brain_max_lease_sec = cfg_get("maxlease") ? atoi(cfg_get("maxlease")) : 300;
    cfg.brain_restore_without_owner = (v = cfg_get("restore_without_owner")) && !strcmp(v, "1");
    cfg.brain_owner_key = owner_pin[0] ? owner_pin : 0;
    cfg.brain_owner = cfg_get("owner"); cfg.brain_models = cfg_get("models"); cfg.brain_uses = cfg_get("uses");
    cfg.labels = cfg_get("labels"); cfg.profiles = cfg_get("profiles"); cfg.maker = cfg_get("maker");
    return (init_rc = heart_init(&cfg, sig, 1, "vectors")) ? -1 : 0;
}

/* One cut of the saved state, as the vectors write it. */
static int load_cut(const char *j) {
    brain_cut_t *c;
    char role[24] = "", kind_t[16] = "", category[16] = "controlled", text[64];
    const char *v;
    long long n;
    if (H.brain.s.ncut >= BRAIN_CUTS) return -1;
    c = &H.brain.s.cut[H.brain.s.ncut++];
    memset(c, 0, sizeof *c);
    jstr(jget(j, "id"), c->id, sizeof c->id);
    jstr(jget(j, "scope"), c->scope, sizeof c->scope);
    jstr(jget(j, "role"), role, sizeof role);
    c->role = !strcmp(role, "owner") ? ROLE_OWNER : !strcmp(role, "command-center") ? ROLE_CC : !strcmp(role, "tripwire") ? ROLE_TRIP
            : !strcmp(role, "system") ? ROLE_SYSTEM : -1;
    if (c->role < 0) return -1;
    jstr(jget(j, "kind"), kind_t, sizeof kind_t);
    c->kind = !strcmp(kind_t, "revoke-model") ? CUT_MODEL : !strcmp(kind_t, "revoke-use") ? CUT_USE : CUT_OFF;
    if ((v = jget(j, "model")) && *jws(v) == '{') { jstr(jget(v, "id"), c->model, sizeof c->model); jstr(jget(v, "version"), c->version, sizeof c->version); }
    jstr(jget(j, "use"), c->use, sizeof c->use);
    jstr(jget(j, "category"), category, sizeof category);
    c->category = !strcmp(category, "soft") ? CAT_SOFT : !strcmp(category, "hard") ? CAT_HARD : CAT_CONTROLLED;
    c->broad = is_broad(c->scope);
    c->epoch = jint_in(jget(j, "epoch"), 0, MAX_SAFE, &n) ? (int)n : 0;
    c->heard_ms = mono - (jint_in(jget(j, "elapsedMs"), 0, MAX_SAFE, &n) ? n : 0);
    if (jstr(jget(j, "at"), text, sizeof text) > 0) snprintf(c->at, sizeof c->at, "%.31s", text);
    jstr(jget(j, "why"), c->why, sizeof c->why);
    if (jget(j, "provisional")) jbool(jget(j, "provisional"), &c->provisional);
    return 0;
}

static int load_lease(const char *j) {
    const char *e;
    char u[16];
    long long d = 0, el = 0;
    H.brain.nmodel = 0; H.brain.uses = 0;
    for (e = jfirst(jget(j, "models")); e; e = jnext(e)) {
        if (H.brain.nmodel == BRAIN_MODELS) return -1;
        jstr(jget(e, "id"), H.brain.model[H.brain.nmodel].id, sizeof H.brain.model[0].id);
        jstr(jget(e, "version"), H.brain.model[H.brain.nmodel].version, sizeof H.brain.model[0].version);
        H.brain.model[H.brain.nmodel++].local = 0;
    }
    for (e = jfirst(jget(j, "uses")); e; e = jnext(e)) if (jstr(e, u, sizeof u) > 0) H.brain.uses |= use_bit(u);
    jint_in(jget(j, "durationMs"), 0, MAX_SAFE, &d);
    jint_in(jget(j, "elapsedMs"), 0, MAX_SAFE, &el);
    jstr(jget(j, "id"), H.brain.lease, sizeof H.brain.lease);
    H.brain.leased = 1; H.brain.received_ms = mono - el; H.brain.until_ms = H.brain.received_ms + d;
    return 0;
}

static void put_cut(out_t *o, const brain_cut_t *c, int full) {
    static const char *const roles[] = {"", "owner", "command-center", "tripwire", "system"};
    static const char *const cats[] = {"controlled", "soft", "hard"};
    if (!full) {
        put(o, "{\"id\":\"%s\",\"role\":\"%s\",\"kind\":\"%s\",\"scope\":", c->id, roles[c->role], kind_name(c->kind));
        put_str(o, c->scope);
        put(o, ",\"category\":\"%s\",\"wide\":false,\"provisional\":%s,\"epoch\":%d}", cats[c->category],
            c->provisional ? "true" : "false", c->epoch);
        return;
    }
    put(o, "{\"id\":\"%s\",\"signerKey\":", c->id); put_str(o, signer_key(cut_signer(c->role)));
    put(o, ",\"role\":\"%s\",\"scope\":", roles[c->role]); put_str(o, c->scope);
    put(o, ",\"kind\":\"%s\",\"model\":", kind_name(c->kind));
    if (c->kind == CUT_MODEL) { put(o, "{\"id\":"); put_str(o, c->model); put(o, ",\"version\":"); put_str(o, c->version); put(o, "}"); }
    else put(o, "null");
    put(o, ",\"use\":");
    if (c->kind == CUT_USE) put_str(o, c->use); else put(o, "null");
    put(o, ",\"category\":\"%s\",\"wide\":false,\"broad\":%s,\"provisional\":%s,\"provisionalLeftMs\":%lld,\"limitProvisional\":false,"
        "\"logIndex\":null,\"epoch\":%d,\"confirmers\":[],\"elapsedMs\":%lld,\"at\":", cats[c->category], c->broad ? "true" : "false",
        c->provisional ? "true" : "false", c->provisional ? (long long)(DAY_CUT_MS - (mono - c->heard_ms)) : 0LL,
        c->epoch, (long long)(mono - c->heard_ms));
    if (!c->at[0]) put(o, "null"); else put_str(o, c->at);   /* the system's own cuts have none, unless a state gave one */
    put(o, ",\"why\":");
    if (c->why[0]) put_str(o, c->why); else put(o, "null");
    put(o, "}");
}

/* The saved state, as the core holds it, in the vectors' members. */
static void put_state(out_t *o) {
    int i, s, first;
    char id[37];
    put(o, "{\"cutEpoch\":%d,\"cuts\":[", H.brain.s.epoch);
    for (i = 0; i < H.brain.s.ncut; i++) { if (i) put(o, ","); put_cut(o, &H.brain.s.cut[i], 1); }
    put(o, "],\"applied\":{");
    for (s = 0, first = 1; s < SIGNERS; s++) {
        if (!H.brain.s.nseen[s]) continue;
        put(o, "%s", first ? "" : ","); first = 0;
        put_str(o, signer_key(s)); put(o, ":[");
        for (i = 0; i < H.brain.s.nseen[s]; i++) { id_text(H.brain.s.seen[s][i], id); put(o, "%s\"%s\"", i ? "," : "", id); }
        put(o, "]");
    }
    put(o, "},\"newestAt\":{");
    for (s = 0, first = 1; s < SIGNERS; s++) {
        if (!H.brain.s.newest[s][0]) continue;
        put(o, "%s", first ? "" : ","); first = 0;
        put_str(o, signer_key(s)); put(o, ":"); put_str(o, H.brain.s.newest[s]);
    }
    put(o, "},\"wideHistory\":[");
    if (H.brain.s.day_used) {                            /* the limit record (rule 10.5) */
        id_text(H.brain.s.day_id, id);
        put(o, "{\"key\":"); put_str(o, pins.cut);
        put(o, ",\"id\":\"%s\",\"ageMs\":%lld,\"logged\":false,\"lasting\":false}", id, (long long)(mono - H.brain.day_heard));
    }
    put(o, "],\"usedLifts\":[");
    for (i = 0; i < H.brain.s.nlift; i++) { id_text(H.brain.s.lift[i], id); put(o, "%s\"%s\"", i ? "," : "", id); }
    if (HEART_BRAIN_SEEN_MAX < SEEN_STANDARD || HEART_BRAIN_LIFT_MAX < SEEN_STANDARD) {   /* a smaller store: the ages */
        put(o, "],\"idAgeMs\":{");
        first = 1;
        for (s = 0; s < SIGNERS; s++) if (seen_heard(s))
            for (i = 0; i < H.brain.s.nseen[s]; i++) {
                id_text(H.brain.s.seen[s][i], id);
                put(o, "%s\"%s\":%lld", first ? "" : ",", id, (long long)(mono - seen_heard(s)[i])); first = 0;
            }
        if (lift_heard()) for (i = 0; i < H.brain.s.nlift; i++) {
            id_text(H.brain.s.lift[i], id);
            put(o, "%s\"%s\":%lld", first ? "" : ",", id, (long long)(mono - lift_heard()[i])); first = 0;
        }
        put(o, "}");
    } else put(o, "]");
    if (has_forged)
        put(o, ",\"forged\":{\"lease\":%lld,\"cut\":%lld,\"lift\":%lld,\"other\":%lld}", H.brain.s.forged[0], H.brain.s.forged[1], H.brain.s.forged[2], H.brain.s.forged[3]);
    put(o, ",\"nonces\":[");
    for (i = 0, first = 1; i < H.brain.nnonce; i++)      /* a nonce older than 600 s is dead: the core never takes it */
        if (mono - H.brain.nonce_ms[i] <= NONCE_MS) { put(o, "%s{\"nonce\":\"%s\",\"ageMs\":%lld}", first ? "" : ",", H.brain.nonce[i], (long long)(mono - H.brain.nonce_ms[i])); first = 0; }
    put(o, "],\"lease\":");
    if (H.brain.lease[0] && (H.brain.leased || !strcmp(H.brain.why, "lease-expired"))) {
        put(o, "{\"id\":\"%s\",\"models\":[", H.brain.lease);
        for (i = 0; i < H.brain.nmodel; i++) {
            put(o, "%s{\"id\":", i ? "," : ""); put_str(o, H.brain.model[i].id);
            put(o, ",\"version\":"); put_str(o, H.brain.model[i].version); put(o, "}");
        }
        put(o, "],\"uses\":[");
        for (i = 0, first = 1; USES[i]; i++) if (H.brain.uses & (1u << i)) { put(o, "%s\"%s\"", first ? "" : ",", USES[i]); first = 0; }
        put(o, "],\"durationMs\":%lld,\"elapsedMs\":%lld}", (long long)(H.brain.until_ms - H.brain.received_ms), (long long)(mono - H.brain.received_ms));
    } else put(o, "null");
    put(o, "}");
}

static void hexs(out_t *o, const uint8_t *b, size_t n) { size_t i; for (i = 0; i < n; i++) put(o, "%02x", b[i]); }

/* The encodings: b64, time, jcs, typed. */
static void run_encoding(out_t *o) {
    static char text[1 << 20];
    static uint8_t raw[1 << 19];
    static char canon[1 << 20];
    if (!strcmp(kind, "b64")) {
        long long want = -1;
        int n;
        if (jstr(jget(input, "text"), text, sizeof text) < 0) { put(o, "{\"ok\":false}"); return; }
        if (jget(input, "len") && !jint_in(jget(input, "len"), 0, MAX_SAFE, &want)) want = -1;
        n = b64_strict(text, raw, sizeof raw);
        if (n < 0 || (want >= 0 && n != want)) { put(o, "{\"ok\":false}"); return; }
        put(o, "{\"ok\":true,\"result\":\""); hexs(o, raw, (size_t)n); put(o, "\"}");
    } else if (!strcmp(kind, "time")) {
        long long s;
        long ns;
        if (jstr(jget(input, "text"), text, sizeof text) < 0 || !parse_time(text, &s, &ns)) { put(o, "{\"ok\":false}"); return; }
        put(o, "{\"ok\":true,\"result\":[%lld,%ld]}", s, ns);
    } else if (!strcmp(kind, "jcs")) {
        jsink_t none = {0, 0, 0, 0};
        out_t c = {canon, sizeof canon, 0};
        const char *end;
        int floats = 0;
        jbool(jget(input, "floats"), &floats);
        if (jstr(jget(input, "text"), text, sizeof text) < 0 || !(end = jc_value(text, &none, 0, 0)) || *jws(end) ||
            !jcs_text(text, &c, !floats)) { put(o, "{\"ok\":false}"); return; }
        put(o, "{\"ok\":true,\"result\":"); put_str(o, canon); put(o, "}");
    } else if (!strcmp(kind, "typed")) {
        static const char *const typed[] = {"lease", "cut", "lift", "restore", "answer", "decision", "head", "certificate",
                                            "warden-status", "renewal-audit", "rotation", 0};
        static const char *const has_type[] = {"lease", "cut", "lift", "restore", "answer", "head", "rotation", 0};
        char type[32], key[64], sig[100];
        const char *obj = jget(input, "object");
        out_t c = {canon, sizeof canon, 0};
        int i, ok = 0;
        if (jstr(jget(input, "type"), type, sizeof type) < 1) { put(o, "{\"ok\":false}"); return; }
        for (i = 0; typed[i]; i++) ok |= !strcmp(type, typed[i]);
        for (i = 0; has_type[i]; i++) if (!strcmp(type, has_type[i])) ok &= obj && *jws(obj) == '{' && jis(jget(obj, "type"), type);
        if (!ok || !obj || !jcs_text(obj, &c, 1)) { put(o, "{\"ok\":false}"); return; }
        if (jget(input, "signature")) {
            ok = jstr(jget(input, "key"), key, sizeof key) > 0 && jstr(jget(input, "signature"), sig, sizeof sig) > 0 &&
                 verify_typed(key, type, canon, c.len, sig);
            put(o, "{\"ok\":%s}", ok ? "true" : "false");
            return;
        }
        put(o, "{\"ok\":true,\"result\":\"");
        hexs(o, (const uint8_t *)"HEART-v1/", 9); hexs(o, (const uint8_t *)type, strlen(type)); put(o, "00");
        hexs(o, (const uint8_t *)canon, c.len);
        put(o, "\"}");
    } else put(o, "{\"ok\":false,\"error\":\"unknown kind\"}");
}

static void refused(out_t *o, int status, int with_status) {
    if (!strcmp(kind, "cut") || !strcmp(kind, "lift") || !strcmp(kind, "lease")) brain_refused(kind, "a vector");   /* counted as the routes count */
    put(o, "{\"ok\":false");
    if (with_status) put(o, ",\"status\":%d", status);
    put(o, ",\"forgery\":%s,\"state\":", brain_forged ? "true" : "false");
    put_state(o);
    put(o, "}");
}

/* The kill switch: cut, own, lift, lease, consult. */
static void run_switch(out_t *o) {
    const char *why, *code;
    int status = 0, outcome, slot;
    brain_forged = 0;
    if (!strcmp(kind, "own")) {                           /* the system's own cut, as the core makes it */
        static const char *const keys[] = {"id", "why", "kind", 0};
        static const char *const whys[] = {"self-cut", "offline-ended", "moving", "state-rollback", "memory-full", 0};
        char id[37], w[24];
        int i, ok = 0;
        if (jkeys(input, keys, 0) && juuid(jget(input, "id"), id) && jstr(jget(input, "why"), w, sizeof w) > 0 &&
            (!jget(input, "kind") || jis(jget(input, "kind"), "brain-off")))
            for (i = 0; whys[i]; i++) ok |= !strcmp(w, whys[i]);
        if (!ok) { refused(o, 400, 1); return; }
        if ((i = brain_own_cut(id, w)) == 3) { refused(o, 409, 1); return; }   /* the ID is in force from another signer */
        if (i) {
            put(o, "{\"ok\":true,\"status\":200,\"result\":{\"outcome\":\"%s\",\"cutEpoch\":%d},\"state\":", i == 2 ? "memory-full" : "duplicate", H.brain.s.epoch);
            put_state(o); put(o, "}"); return;
        }
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"outcome\":\"applied\",\"cutEpoch\":%d,\"cut\":", H.brain.s.epoch);
        put_cut(o, &H.brain.s.cut[cut_find(id)], 0);
        put(o, "},\"state\":"); put_state(o); put(o, "}");
    } else if (!strcmp(kind, "cut")) {
        static const char *const names[] = {"applied", "duplicate", "drill", "autonomy-stop", "memory-full"};
        char id[37] = "";
        if ((why = brain_cut(input, &status, &code, &outcome))) { refused(o, status, 1); return; }
        jstr(jget(jget(input, "signal"), "id"), id, sizeof id);
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"outcome\":\"%s\",\"cutEpoch\":%d", names[outcome], H.brain.s.epoch);
        if (outcome == OUT_APPLIED && cut_find(id) >= 0) { put(o, ",\"cut\":"); put_cut(o, &H.brain.s.cut[cut_find(id)], 0); }
        put(o, "},\"state\":"); put_state(o); put(o, "}");
    } else if (!strcmp(kind, "lift")) {
        static const char *const keys[] = {"wrapper", "ownerPresent", 0};
        const char *w = jget(input, "wrapper");
        char cut[40] = "";
        int present = 0;
        if (!jkeys(input, keys, 0) || !w) { refused(o, 400, 1); return; }
        if (jget(input, "ownerPresent")) jbool(jget(input, "ownerPresent"), &present);
        jstr(jget(jget(w, "lift"), "cut"), cut, sizeof cut);
        why = brain_lift(w, &status, &code, &slot);
        if (why && status == 202 && present) {          /* the owner approves at the device: the button */
            why = brain_lift_approved(slot);
            status = why ? 409 : 200;
        }
        if (why) { refused(o, status, 1); return; }
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"lifted\":\"%s\",\"cutEpoch\":%d,\"cuts\":%d},\"state\":", cut, H.brain.s.epoch, H.brain.s.ncut);
        put_state(o); put(o, "}");
    } else if (!strcmp(kind, "lease")) {
        if ((why = brain_lease(input))) { refused(o, 0, 0); return; }
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"lease\":\"%s\",\"durationMs\":%lld,\"brainless\":%s},\"state\":", H.brain.lease,
            (long long)(H.brain.until_ms - H.brain.received_ms), brain_live() ? "false" : "true");
        put_state(o); put(o, "}");
    } else if (!strcmp(kind, "rotation")) {             /* PUT /heart/v1/brain/command-center with rotations (rule 17) */
        static const char *const keys[] = {"pinnedUrl", "lastAt", "ownerPresent", "body", 0};
        static char url[600];
        int present = 0, j, first = 1;
        if (!jkeys(input, keys, 0) || jstr(jget(input, "pinnedUrl"), url, sizeof url) < 0) { refused(o, 400, 1); return; }
        H.cfg.cc_url = url;
        if (jstr(jget(input, "lastAt"), H.mon.id.rotated, sizeof H.mon.id.rotated) < 0) H.mon.id.rotated[0] = 0;
        jbool(jget(input, "ownerPresent"), &present);
        if ((why = brain_rotate(jget(input, "body"), present, &status, &code))) {
            put(o, "{\"ok\":false,\"status\":%d,\"forgery\":%s}", status, brain_forged ? "true" : "false");
            return;
        }
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"keys\":{");
        for (j = 0; j < NJOBS; j++) if (pinned_key(j)[0]) { put(o, "%s\"%s\":", first ? "" : ",", job_name[j]); put_str(o, pinned_key(j)); first = 0; }
        put(o, "},\"overlapSec\":{");
        for (j = 0, first = 1; j < NJOBS; j++)
            if (rotated_key(j)) { put(o, "%s\"%s\":%lld", first ? "" : ",", job_name[j], (long long)((H.brain.rot_until[j] - mono) / 1000)); first = 0; }
        put(o, "},\"lastAt\":"); put_str(o, H.mon.id.rotated); put(o, "}}");
    } else if (!strcmp(kind, "consult")) {
        static const char *const keys[] = {"model", "use", 0};
        char mid[201], ver[101], use[16];
        if (!jkeys(input, keys, 0) || !model_ok(jget(input, "model"), mid, ver) || jstr(jget(input, "use"), use, sizeof use) < 1 || !use_bit(use)) {
            put(o, "{\"ok\":false,\"status\":400,\"state\":"); put_state(o); put(o, "}"); return;
        }
        if ((why = brain_consult(mid, ver, use_bit(use)))) { put(o, "{\"ok\":false,\"status\":409,\"state\":"); put_state(o); put(o, "}"); return; }
        put(o, "{\"ok\":true,\"status\":200,\"result\":{\"consult\":true,\"leftMs\":%lld},\"state\":", (long long)(H.brain.until_ms - mono));
        put_state(o); put(o, "}");
    } else put(o, "{\"ok\":false,\"error\":\"unknown kind\"}");
}

int main(void) {
    int i, bad = 0;
    srand(1);
    while (fgets(line, sizeof line, stdin)) {
        char *v = strchr(line, ' ');
        size_t n = strlen(line);
        if (n && line[n - 1] == '\n') line[--n] = 0;
        if (v) *v++ = 0; else v = line + n;
        if (!strcmp(line, "CFG")) {
            char *val = strchr(v, ' ');
            if (val) *val++ = 0; else val = v + strlen(v);
            for (i = 0; CFG_NAMES[i]; i++) if (!strcmp(CFG_NAMES[i], v)) { snprintf(cfgv[i], sizeof cfgv[i], "%s", val); cfg_set[i] = 1; }
        } else if (!strcmp(line, "PIN")) {
            char *val = strchr(v, ' ');
            if (val) *val++ = 0; else val = v + strlen(v);
            if (!strcmp(v, "lease")) snprintf(pins.lease, sizeof pins.lease, "%s", val);
            else if (!strcmp(v, "cut")) snprintf(pins.cut, sizeof pins.cut, "%s", val);
            else if (!strcmp(v, "lift")) snprintf(pins.lift, sizeof pins.lift, "%s", val);
            else if (!strcmp(v, "answer")) snprintf(pins.answer, sizeof pins.answer, "%s", val);
            else if (!strcmp(v, "decision")) snprintf(pins.site, sizeof pins.site, "%s", val);
            else if (!strcmp(v, "owner")) snprintf(owner_pin, sizeof owner_pin, "%s", val);
        } else if (!strcmp(line, "NOW")) { wall_ms = atoll(v); clock_source = 1; host_build_ms = 0; }
        else if (!strcmp(line, "CLOCK")) {
            long long w = 0, b = 0;
            int set = 0;
            if (sscanf(v, "%lld %d %lld", &w, &set, &b) != 3) bad = -1;
            wall_ms = w; clock_source = set; host_build_ms = b;
        } else if (!strcmp(line, "NEXTID")) { id_pack(v, next_id); have_next_id = 1; }
        else if (!strcmp(line, "START")) {                /* configuration and pins are complete: a fresh device */
            mono = 1000000000000LL;
            init_rc = 0;
            bad = start();
        } else if (!strcmp(line, "EPOCH")) H.brain.s.epoch = atoi(v);
        else if (!strcmp(line, "CUT")) bad |= load_cut(v);
        else if (!strcmp(line, "APPLIED") || !strcmp(line, "NEWEST")) {
            char *val = strchr(v, ' ');
            int s;
            if (val) *val++ = 0; else val = v + strlen(v);
            s = signer_of(v);
            if (line[0] == 'N') snprintf(H.brain.s.newest[s], sizeof H.brain.s.newest[s], "%s", val);
            else if (H.brain.s.nseen[s] < HEART_BRAIN_SEEN_MAX) {
                char *age = strchr(val, ' ');
                if (age) *age++ = 0;
                if (seen_heard(s)) seen_heard(s)[H.brain.s.nseen[s]] = mono - (age ? atoll(age) : 0);
                id_pack(val, H.brain.s.seen[s][H.brain.s.nseen[s]++]);
            } else bad = -1;
        } else if (!strcmp(line, "LIFTID")) {
            char *age = strchr(v, ' ');
            if (age) *age++ = 0;
            if (H.brain.s.nlift < HEART_BRAIN_LIFT_MAX) {
                if (lift_heard()) lift_heard()[H.brain.s.nlift] = mono - (age ? atoll(age) : 0);
                id_pack(v, H.brain.s.lift[H.brain.s.nlift++]);
            } else bad = -1;
        } else if (!strcmp(line, "NONCE")) {
            char *age = strchr(v, ' ');
            if (age) *age++ = 0;
            if (H.brain.nnonce < BRAIN_NONCES && strlen(v) < sizeof H.brain.nonce[0]) {
                snprintf(H.brain.nonce[H.brain.nnonce], sizeof H.brain.nonce[0], "%s", v);
                H.brain.nonce_ms[H.brain.nnonce++] = mono - (age ? atoll(age) : 0);
            } else bad = -1;
        } else if (!strcmp(line, "LEASE")) bad |= load_lease(v);
        else if (!strcmp(line, "LIMIT")) {
            char *age = strchr(v, ' ');
            if (age) *age++ = 0;
            if (H.brain.s.day_used || strlen(v) != 36) bad = -1;
            else { id_pack(v, H.brain.s.day_id); H.brain.s.day_used = 1; H.brain.day_heard = mono - (age ? atoll(age) : 0); }
        }
        else if (!strcmp(line, "STEP")) mono += atoll(v);
        else if (!strcmp(line, "FORGED")) {
            if (sscanf(v, "%lld %lld %lld %lld", &H.brain.s.forged[0], &H.brain.s.forged[1], &H.brain.s.forged[2], &H.brain.s.forged[3]) != 4) bad = -1;
            has_forged = 1;
        }
        else if (!strcmp(line, "KIND")) snprintf(kind, sizeof kind, "%s", v);
        else if (!strcmp(line, "INPUT")) snprintf(input, sizeof input, "%s", v);
        else if (!strcmp(line, "RUN")) {
            out_t o = {out_buf, sizeof out_buf, 0};
            out_buf[0] = 0;
            if (!strcmp(kind, "b64") || !strcmp(kind, "time") || !strcmp(kind, "jcs") || !strcmp(kind, "typed")) run_encoding(&o);
            else if (bad) put(&o, "{\"ok\":false,\"error\":\"the device could not start, or could not hold the state\",\"init\":%d}", init_rc);
            else run_switch(&o);
            if (o.len + 1 >= o.cap) { o.len = 0; put(&o, "{\"ok\":false,\"error\":\"output too large\"}"); }
            printf("%s\n", out_buf);
            fflush(stdout);
            memset(cfg_set, 0, sizeof cfg_set); memset(&pins, 0, sizeof pins); owner_pin[0] = 0; wall_ms = 0;
            clock_source = 1; host_build_ms = 0; have_next_id = 0; has_forged = 0;
            bad = 0; kind[0] = 0; input[0] = 0;
        }
    }
    return 0;
}
