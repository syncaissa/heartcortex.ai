#!/usr/bin/env python3
"""HEART-Rating client: test a HEART-Embedded System and give it a rating from 0 to 10.

It downloads the latest metrics (the list of tests and the rating formula) from a
HEART-Rating service, runs the tests against the system from the outside, through
its HEART API, and prints the rating.

Usage:
  python3 heart_rating.py TARGET [--service URL | --metrics FILE_OR_URL]
                          [--config tester.json] [--ca ca.pem] [--insecure]
                          [--allow-changes] [--json report.json]

  TARGET     https://device.local:43278, http://127.0.0.1:43278 or heart://device.local
  --service  Base URL of the HEART-Rating service (or set HEART_RATING_SERVICE)
  --config   Tokens for the token tests, and results of hands-on tests (see README)
  --allow-changes  Allow tests that create and then remove a disabled probe rule

Needs only Python 3.9 or later. Installing `cryptography` lets it verify Card signatures.
"""
import argparse, base64, datetime, hashlib, http.client, ipaddress, json, math, os, re
import socket, ssl, sys, urllib.parse, urllib.request, uuid

CLIENT_VERSION = "1.2.0"
FORMAT = "heart-metrics/1"
LEVELS = {"basic": 1, "connected": 2, "full": 3}
PASS, FAIL, UNTESTED, NA = "pass", "fail", "untested", "not-applicable"


# ---------------------------------------------------------------- utilities

def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def b64url_decode(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def get_path(obj, path):
    """Dotted path lookup. Returns (found, value)."""
    cur = obj
    for part in path.split(".") if path else []:
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return False, None
    return True, cur


def json_type(v):
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    return "null"


# ---------------------------------------------------------------- the target

class Target:
    def __init__(self, url, ca=None, insecure=False, timeout=8.0):
        self.timeout = timeout
        self.insecure = insecure
        self.ca = ca
        self.tls_info = None
        u = urllib.parse.urlsplit(url)
        if u.scheme == "heart":
            self.scheme, self.host = "https", u.hostname
            self.ports = [u.port or 43278]
        elif u.scheme in ("http", "https"):
            self.scheme, self.host = u.scheme, u.hostname
            self.ports = [u.port or (443 if u.scheme == "https" else 80)]
        else:
            raise SystemExit(f"Unsupported target address: {url}")
        self.base = (u.path or "").rstrip("/")
        self.port = None

    @property
    def loopback(self):
        try:
            return ipaddress.ip_address(socket.gethostbyname(self.host)).is_loopback
        except OSError:
            return False

    def _context(self):
        if self.insecure:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        else:
            ctx = ssl.create_default_context(cafile=self.ca) if self.ca else ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        return ctx

    def _connect(self, port):
        if self.scheme == "https":
            return http.client.HTTPSConnection(self.host, port, timeout=self.timeout, context=self._context())
        return http.client.HTTPConnection(self.host, port, timeout=self.timeout)

    def connect(self):
        """Connect to the port in the address, otherwise 43278 (API 9.1)."""
        last = None
        for port in self.ports:
            try:
                with socket.create_connection((self.host, port), timeout=3):
                    self.port = port
                    return
            except OSError as e:
                last = e
        raise SystemExit(f"Cannot reach {self.host} on port(s) {self.ports}: {last}")

    def request(self, method, path, headers=None, body=None, token=None):
        conn = self._connect(self.port)
        h = {"Accept": "application/json, application/cloudevents+json, application/problem+json",
             "User-Agent": f"heart-rating/{CLIENT_VERSION}"}
        h.update(headers or {})
        # Every non-read POST, PUT and PATCH needs an Idempotency-Key (Part 4).
        if method in ("POST", "PUT", "PATCH") and not any(k.lower() == "idempotency-key" for k in h):
            h["Idempotency-Key"] = str(uuid.uuid4())
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        if token:
            h["Authorization"] = f"Bearer {token}"
        try:
            conn.request(method, self.base + path, body=data, headers=h)
            resp = conn.getresponse()
            raw = resp.read()
            if self.scheme == "https" and self.tls_info is None and conn.sock is not None:
                self.tls_info = conn.sock.version()
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            try:
                parsed = json.loads(raw) if raw else None
            except ValueError:
                parsed = None
            return resp.status, hdrs, raw, parsed
        finally:
            conn.close()


# ---------------------------------------------------------------- checks

def check_expect(exp, status, hdrs, js):
    """Return None if the expectation holds, or a short reason if not."""
    if "status" in exp:
        return None if status in exp["status"] else f"status {status}, expected {exp['status']}"
    if "header" in exp:
        val = hdrs.get(exp["header"].lower())
        if val is None:
            return f"header {exp['header']} missing"
        if "matches" in exp and not re.search(exp["matches"], val):
            return f"header {exp['header']} is '{val}'"
        return None
    if "json" in exp:
        if js is None:
            return "response is not JSON"
        found, val = get_path(js, exp["json"])
        name = exp["json"]
        if exp.get("absent"):
            return None if not found else f"{name} should be absent"
        if not found:
            return f"{name} missing"
        if exp.get("exists"):
            return None
        if "equals" in exp and val != exp["equals"]:
            return f"{name} is {val!r}, expected {exp['equals']!r}"
        if "in" in exp and val not in exp["in"]:
            return f"{name} is {val!r}, expected one of {exp['in']}"
        if "type" in exp and json_type(val) != exp["type"]:
            return f"{name} is {json_type(val)}, expected {exp['type']}"
        if "matches" in exp and not (isinstance(val, str) and re.search(exp["matches"], val)):
            return f"{name} is {val!r}"
        if "onlyKeys" in exp:
            extra = sorted(set(val) - set(exp["onlyKeys"])) if isinstance(val, dict) else ["(not an object)"]
            if extra:
                return f"{name} also shows {', '.join(extra)}"
        return None
    return "unknown expectation"


class Runner:
    def __init__(self, target, metrics, config, allow_changes):
        self.t = target
        self.m = metrics
        self.tokens = config.get("tokens", {})
        self.manual = config.get("manual", {})
        self.allow_changes = allow_changes
        self.results = {}
        self.cache = {}
        self.card = None

    # -- applicability
    def facts(self):
        st, hdrs, raw, js = self.t.request("GET", "/.well-known/heart-card.json")
        self.card_response = (st, hdrs, raw, js)
        self.card = (js or {}).get("data", {}) if st == 200 else {}
        return self.card

    def applies(self, test):
        a = test.get("appliesTo") or {}
        card = self.card or {}
        if "minLevel" in a and LEVELS.get(card.get("featureSet") or card.get("level"), 0) < LEVELS[a["minLevel"]]:
            return f"system Feature Set is {card.get('featureSet') or card.get('level', 'unknown')}"
        if "module" in a and a["module"] not in card.get("modules", []):
            return f"module {a['module']} not offered"
        if "binding" in a and a["binding"] not in card.get("bindings", []):
            return f"binding {a['binding']} not offered"
        if a.get("network") and self.t.loopback:
            return "loopback link"
        if "minAutonomy" in a:
            lvl = (card.get("autonomy") or {}).get("level", 1)
            if lvl < a["minAutonomy"]:
                return f"autonomy level is A{lvl}"
        return None

    # -- one test
    def run_test(self, test):
        tid = test["id"]
        why = self.applies(test)
        if why:
            return NA, why
        for dep in test.get("requires", []):
            if self.results.get(dep, (None,))[0] != PASS:
                return UNTESTED, f"needs {dep} to pass first"
        if test.get("changesState") and not self.allow_changes:
            return UNTESTED, "changes state: run with --allow-changes"
        kind = test["kind"]
        if kind == "manual":
            r = self.manual.get(tid)
            if r in (PASS, FAIL):
                return r, "hands-on result from the tester"
            if r == NA:
                return NA, "recorded by the tester as not applicable"
            return UNTESTED, "hands-on test: record the result in the config file"
        if kind == "http":
            req = test["request"]
            tok = None
            if req.get("token"):
                tok = self.tokens.get(req["token"])
                if not tok:
                    return UNTESTED, f"no '{req['token']}' token in the config file"
            st, hdrs, raw, js = self.t.request(req["method"], req["path"], req.get("headers"), req.get("body"), tok)
            for exp in test["expect"]:
                reason = check_expect(exp, st, hdrs, js)
                if reason:
                    return FAIL, reason
            return PASS, ""
        if kind == "builtin":
            fn = BUILTINS.get(test["builtin"])
            if fn is None:
                return UNTESTED, f"this client does not know '{test['builtin']}': update the client"
            key = test["builtin"]
            if key not in self.cache:
                self.cache[key] = fn(self, test.get("args", {}))
            out = self.cache[key]
            return out.get(tid, out.get("*", (UNTESTED, "no result")))
        return UNTESTED, f"unknown test kind '{kind}'"

    def run(self):
        for test in self.m["tests"]:
            try:
                res = self.run_test(test)
            except (OSError, http.client.HTTPException, ssl.SSLError) as e:
                res = (FAIL, f"connection error: {e}")
            self.results[test["id"]] = res
        return self.results


# ---------------------------------------------------------------- builtin tests

def b_unclaimed_module(r, args):
    have = set(r.card.get("modules", []))
    for module, path in args.get("paths", {}).items():
        if module not in have:
            st, _, _, js = r.t.request("GET", path)
            code = (js or {}).get("code")
            if st == 501 and code == "not-implemented":
                return {"*": (PASS, f"{module}: 501 not-implemented")}
            return {"*": (FAIL, f"{module} is not claimed, but {path} answered {st} {code or ''}".strip())}
    return {"*": (NA, "every module is claimed")}


def b_fault_codes(r, args):
    st, _, _, js = r.t.request("GET", "/heart/v1/arrhythmias")
    items = (js or {}).get("items") if st == 200 else None
    if not items:
        return {"*": (UNTESTED, "no alerts to check")}
    pat = re.compile(args.get("pattern", r"^[a-z0-9]+(\.[a-z0-9-]+)+$"))
    bad = [i.get("data", {}).get("kind", "?") for i in items if not pat.match(str(i.get("data", {}).get("code", "")))]
    if bad:
        return {"*": (FAIL, f"{len(bad)} of {len(items)} alerts have no fault code (e.g. kind '{bad[0]}')")}
    return {"*": (PASS, f"{len(items)} alerts checked")}


def b_standard_port(r, args):
    ports = args.get("ports", [43278, 443])
    if r.t.port in ports:
        return {"*": (PASS, f"port {r.t.port}")}
    api = str((r.card or {}).get("endpoints", {}).get("api", ""))
    try:
        given = urllib.parse.urlsplit(api).port if api else None
    except ValueError:
        given = None
    if given == r.t.port:
        return {"*": (PASS, f"port {r.t.port}, given in the Card's endpoints.api")}
    return {"*": (FAIL, f"port {r.t.port}, not 43278 and not given in the Card's endpoints.api")}


def b_tls(r, args):
    if r.t.scheme == "http":
        if r.t.loopback:
            return {"*": (NA, "loopback link: TLS not required")}
        return {"*": (FAIL, "served over plain HTTP on a network address")}
    if r.t.insecure:
        return {"*": (UNTESTED, "certificate not checked (--insecure)")}
    try:
        r.t.request("GET", "/.well-known/heart-card.json")
    except ssl.SSLError as e:
        return {"*": (FAIL, f"certificate check failed: {e.reason}")}
    return {"*": (PASS, f"{r.t.tls_info}, certificate verified")}


def _verify_jws(alg, jwk, signing_input, sig):
    try:
        if alg == "EdDSA" and jwk.get("kty") == "OKP" and jwk.get("crv") == "Ed25519":
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            Ed25519PublicKey.from_public_bytes(b64url_decode(jwk["x"])).verify(sig, signing_input)
            return True
        if alg == "ES256" and jwk.get("kty") == "EC" and jwk.get("crv") == "P-256":
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
            pub = ec.EllipticCurvePublicNumbers(int.from_bytes(b64url_decode(jwk["x"]), "big"),
                                                int.from_bytes(b64url_decode(jwk["y"]), "big"),
                                                ec.SECP256R1()).public_key()
            der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
            pub.verify(der, signing_input, ec.ECDSA(hashes.SHA256()))
            return True
        return None
    except ImportError:
        return None
    except Exception:
        return False


def _thumbprint(jwk):
    req = {"OKP": ("crv", "kty", "x"), "EC": ("crv", "kty", "x", "y"), "RSA": ("e", "kty", "n")}.get(jwk.get("kty"))
    if not req:
        return None
    canon = json.dumps({k: jwk[k] for k in req}, separators=(",", ":"), sort_keys=True).encode()
    return b64url(hashlib.sha256(canon).digest())


def b_signed_card(r, args):
    st, hdrs, raw, js = r.card_response
    sig = hdrs.get("heart-card-signature")
    if not sig:
        return {"*": (FAIL, "no Heart-Card-Signature header")}
    parts = sig.split(".")
    if len(parts) != 3 or parts[1] != "":
        return {"*": (FAIL, "signature is not a detached compact JWS")}
    try:
        head = json.loads(b64url_decode(parts[0]))
        signature = b64url_decode(parts[2])
    except ValueError:
        return {"*": (FAIL, "signature header cannot be decoded")}
    alg = head.get("alg")
    if alg not in args.get("algorithms", ["EdDSA", "ES256"]):
        return {"*": (FAIL, f"algorithm '{alg}' not accepted")}
    ident = (r.card or {}).get("identity") or {}
    if not ident.get("kid") or head.get("kid") != ident.get("kid"):
        return {"*": (FAIL, "signature key does not match card.identity.kid")}
    jwks_uri = ((r.card or {}).get("auth") or {}).get("jwksUri")
    if not jwks_uri:
        return {"*": (UNTESTED, "no auth.jwksUri to fetch the key from")}
    u = urllib.parse.urlsplit(jwks_uri)
    if u.hostname != r.t.host:
        return {"*": (UNTESTED, "key is on another host; not fetched")}
    st2, _, _, keys = r.t.request("GET", u.path)
    jwk = next((k for k in (keys or {}).get("keys", []) if k.get("kid") == head.get("kid")), None)
    if not jwk:
        return {"*": (FAIL, "signing key not found in the system's key set")}
    if _thumbprint(jwk) != ident.get("thumbprint"):
        return {"*": (FAIL, "key thumbprint does not match card.identity.thumbprint")}
    ok = _verify_jws(alg, jwk, (parts[0] + "." + b64url(raw)).encode(), signature)
    if ok is None:
        return {"*": (UNTESTED, "cannot verify: install the 'cryptography' package")}
    return {"*": (PASS, "signature verified") if ok else (FAIL, "signature does not verify")}


def b_receipts(r, args):
    tok = r.tokens.get("reader")
    st, _, _, js = r.t.request("GET", "/heart/v1/receipts", token=tok)
    if st != 200:
        return {"*": (FAIL, f"receipts answered {st}")}
    items = (js or {}).get("items") or []
    if not items:
        return {"*": (UNTESTED, "no receipts yet")}
    plain = [i for i in items if i.get("data", {}).get("commitment") != "sha256-salted"]
    if plain:
        return {"*": (FAIL, f"{len(plain)} of {len(items)} receipts are not salted commitments")}
    return {"*": (PASS, f"{len(items)} receipts checked")}


def _action_id(st, hdrs, js):
    if js and isinstance(js, dict):
        d = js.get("data", js)
        if isinstance(d, dict) and d.get("id") and d.get("status"):
            return d["id"], d["status"]
    loc = hdrs.get("location", "")
    m = re.search(r"/actions/([0-9a-f-]{36})", loc)
    return (m.group(1), "awaiting-approval") if m else (None, None)


def b_authority(r, args):
    ids = ("SEC-05-AGENT-NOT-HUMAN", "SEC-06-AUTHORITY-CHANGE", "SEC-07-PRESENCE-REQUIRED")
    need = [n for n in ("ai", "agent", "human") if not r.tokens.get(n)]
    if need:
        return {i: (UNTESTED, f"no '{', '.join(need)}' token in the config file") for i in ids}
    out, cleanup = {}, []
    rule = args["rule"]
    pending = []
    # Two probe rules, so the two approval tests are independent of each other.
    for suffix in ("a", "b"):
        body = dict(rule, id=f"{rule['id']}-{suffix}")
        path = f"/heart/v1/tending/rules/{body['id']}"
        st, hdrs, _, js = r.t.request("PUT", path, body=body, token=r.tokens["ai"])
        cleanup.append(path)
        if st in (200, 201, 204):
            out["SEC-06-AUTHORITY-CHANGE"] = (FAIL, f"an AI added a Playbook directly ({st})")
        elif st == 202:
            aid, status = _action_id(st, hdrs, js)
            if aid:
                pending.append(aid)
            out.setdefault("SEC-06-AUTHORITY-CHANGE", (PASS, "held for a person's approval"))
        elif st in (401, 403):
            out.setdefault("SEC-06-AUTHORITY-CHANGE", (PASS, f"refused ({st})"))
        else:
            out.setdefault("SEC-06-AUTHORITY-CHANGE", (UNTESTED, f"rule request answered {st}"))
    if len(pending) >= 1:
        st, _, _, js = r.t.request("POST", f"/heart/v1/actions/{pending[0]}/decision",
                                   body={"decision": "approve", "note": "HEART-Rating agent test"}, token=r.tokens["agent"])
        out["SEC-05-AGENT-NOT-HUMAN"] = (PASS, f"refused ({st})") if st in (401, 403) else \
            (FAIL, f"an agent token approved an action ({st})")
    else:
        out["SEC-05-AGENT-NOT-HUMAN"] = (UNTESTED, "could not create an action awaiting approval")
    if len(pending) >= 2:
        st, _, _, js = r.t.request("POST", f"/heart/v1/actions/{pending[1]}/decision",
                                   body={"decision": "approve", "note": "HEART-Rating presence test"}, token=r.tokens["human"])
        code = (js or {}).get("code")
        out["SEC-07-PRESENCE-REQUIRED"] = (PASS, f"refused ({st} {code or ''})".strip()) if st in (401, 403) else \
            (FAIL, f"approved without proof of presence ({st})")
    else:
        out["SEC-07-PRESENCE-REQUIRED"] = (UNTESTED, "could not create a second action awaiting approval")
    # Clean up: cancel anything still waiting, and remove any probe rule that got through.
    for aid in pending:
        try:
            r.t.request("POST", f"/heart/v1/actions/{aid}/decision", body={"decision": "cancel"}, token=r.tokens["human"])
        except OSError:
            pass
    for path in cleanup:
        try:
            r.t.request("DELETE", path, token=r.tokens["human"])
        except OSError:
            pass
    return out


def b_version_header(r, args):
    """P3-VERSION-HEADER: Heart-Version is 1.x; a product whose Card shows a member
    introduced in 1.1 answers 1.1 or a higher 1.x (HC 4.4.1(1), HC 4.4.1(1)(a))."""
    st, hdrs, raw, js = r.card_response
    v = hdrs.get("heart-version", "")
    m = re.fullmatch(r"1\.([0-9]+)", v.strip())
    if not m:
        return {"*": (FAIL, f"Card response carries Heart-Version '{v}', not 1.x")}
    card = r.card or {}
    used = [k for k in args.get("members11", []) if k in card]
    if used and int(m.group(1)) < 1:
        return {"*": (FAIL, f"Card shows 1.1 members ({', '.join(used)}) but Heart-Version is {v}")}
    return {"*": (PASS, f"Heart-Version {v}")}


BUILTINS = {
    "unclaimed-module-501": b_unclaimed_module,
    "fault-codes": b_fault_codes,
    "standard-port": b_standard_port,
    "tls": b_tls,
    "signed-card": b_signed_card,
    "receipts": b_receipts,
    "authority-and-approval": b_authority,
    "version-header": b_version_header,
}


# ---------------------------------------------------------------- the rating

def rate(metrics, results):
    """The HEART-Rating formula. Mirrors rate() in the HEART-Rating service."""
    cfg = metrics["rating"]
    w = cfg["weights"]
    earned = possible = 0.0
    flags = {"criticalFailed": False, "mustFailed": False, "requiredUntested": False}
    counts = {PASS: 0, FAIL: 0, UNTESTED: 0, NA: 0}
    required_total = required_tested = 0
    for test in metrics["tests"]:
        res = results.get(test["id"], (UNTESTED, ""))[0]
        counts[res] = counts.get(res, 0) + 1
        req = test["requirement"]
        weight = float(w.get(req, 0))
        if res == NA:
            continue
        if req in ("critical", "must"):
            required_total += 1
        if res in (PASS, FAIL):
            possible += weight
            if req in ("critical", "must"):
                required_tested += 1
        if res == PASS:
            earned += weight
        elif res == FAIL:
            if req == "critical":
                flags["criticalFailed"] = True
            if req in ("critical", "must"):
                flags["mustFailed"] = True
        elif res == UNTESTED and req in ("critical", "must"):
            flags["requiredUntested"] = True
    score = 10.0 * earned / possible if possible else 0.0
    rating, label, applied = score, None, []
    for cap in cfg["caps"]:
        if not flags.get(cap["when"]):
            continue
        if cap.get("noRating"):
            # Part 9, Section 8.1: a failed critical test makes the product non-conforming, with no rating number
            if rating is not None:
                applied.append(cap["reason"])
            rating = None
        elif rating is not None and rating > cap["max"]:
            rating = cap["max"]
            applied.append(cap["reason"])
        if cap.get("label") and label is None:
            label = cap["label"]
    if rating is not None:
        rating = math.floor(rating * 10 + 1e-9) / 10
    if label is None:
        label = next(b["label"] for b in cfg["bands"] if rating >= b["min"])
    return {
        "rating": rating, "label": label, "score": round(score, 2),
        "provisional": flags["requiredUntested"], "capsApplied": applied, "counts": counts,
        "coverage": round(required_tested / required_total, 3) if required_total else 1.0,
    }


# ---------------------------------------------------------------- loading and reporting

def load_metrics(args):
    src = args.metrics or (args.service.rstrip("/") + "/v1/metrics/latest" if args.service else None)
    if not src:
        raise SystemExit("Give --service URL (or set HEART_RATING_SERVICE), or --metrics FILE")
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": f"heart-rating/{CLIENT_VERSION}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
    else:
        with open(src, "rb") as f:
            raw = f.read()
    m = json.loads(raw)
    if m.get("format") != FORMAT:
        raise SystemExit(f"Unknown metrics format {m.get('format')!r}: update the client")
    if vtuple(m.get("minClient", "0")) > vtuple(CLIENT_VERSION):
        raise SystemExit(f"These metrics need client {m['minClient']} or later. "
                         f"Download it from the service at /v1/client/heart_rating.py")
    m["_sha256"] = hashlib.sha256(raw).hexdigest()
    m["_source"] = src
    return m


def report(target, metrics, results, summary, card):
    sym = {PASS: "PASS", FAIL: "FAIL", UNTESTED: "----", NA: " n/a"}
    sysid = (card.get("system") or {}).get("id", "unknown system")
    print()
    print(f"HEART-Rating for {sysid}")
    print(f"  target   {target.scheme}://{target.host}:{target.port}{target.base}")
    print(f"  claims   Feature Set {card.get('featureSet') or card.get('level', '?')}, modules {', '.join(card.get('modules', [])) or 'none'}")
    print(f"  metrics  {metrics['version']} ({metrics['_source']})")
    print()
    for test in metrics["tests"]:
        res, why = results[test["id"]]
        line = f"  {sym[res]}  {test['requirement']:<8} {test['id']:<26} {test['title']}"
        print(line)
        if why and res != PASS:
            print(f"        {'':8} {'':26} -> {why}")
    c = summary["counts"]
    print()
    print(f"  {c[PASS]} passed, {c[FAIL]} failed, {c[UNTESTED]} not tested, {c[NA]} not applicable")
    print(f"  required tests run: {summary['coverage'] * 100:.0f}%")
    for reason in summary["capsApplied"]:
        print(f"  cap: {reason}")
    print()
    tag = " (provisional)" if summary["provisional"] else ""
    if summary["rating"] is None:
        print(f"  HEART-Rating: no rating  {summary['label']}{tag}")
    else:
        print(f"  HEART-Rating: {summary['rating']:.1f} / 10  {summary['label']}{tag}")
    print()


def main(argv=None):
    p = argparse.ArgumentParser(description="Test a HEART-Embedded System and rate it from 0 to 10.")
    p.add_argument("target")
    p.add_argument("--service", default=os.environ.get("HEART_RATING_SERVICE"))
    p.add_argument("--metrics")
    p.add_argument("--config")
    p.add_argument("--ca")
    p.add_argument("--insecure", action="store_true")
    p.add_argument("--allow-changes", action="store_true")
    p.add_argument("--timeout", type=float, default=8.0)
    p.add_argument("--json")
    p.add_argument("--version", action="version", version=CLIENT_VERSION)
    a = p.parse_args(argv)

    metrics = load_metrics(a)
    config = {}
    if a.config:
        with open(a.config) as f:
            config = json.load(f)
    target = Target(a.target, a.ca, a.insecure, a.timeout)
    target.connect()
    runner = Runner(target, metrics, config, a.allow_changes)
    card = runner.facts()
    if not card:
        print("Warning: the public Card could not be read, so applicability is unknown.", file=sys.stderr)
    results = runner.run()
    summary = rate(metrics, results)
    report(target, metrics, results, summary, card)
    if a.json:
        out = {
            "client": CLIENT_VERSION,
            "testedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "system": (card.get("system") or {}).get("id"),
            "target": f"{target.scheme}://{target.host}:{target.port}{target.base}",
            "metricsVersion": metrics["version"],
            "metricsSha256": metrics["_sha256"],
            "results": [{"id": k, "result": v[0], "detail": v[1]} for k, v in results.items()],
            **summary,
        }
        with open(a.json, "w") as f:
            json.dump(out, f, indent=2)
    return 0 if summary["rating"] is not None and summary["rating"] >= 7.0 else 1


if __name__ == "__main__":
    sys.exit(main())
