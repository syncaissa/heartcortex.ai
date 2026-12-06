"""The canonical approval action (R20; approval-action.schema.json, HEART Command Center 1.0 Section 6.4 rule 5), as
heart-monitor builds, checks and shows it (`ccApprovalAction`, `ccApprovalActionProblem`, `ccApprovalChallenge`,
`ccApprovalCode`, `ccApprovalDisplay`) and Core 0.12 checks it (`switch::validate_action`, `approval_action`).
Checked against the 16 shared `approval-action` vectors (tools/killswitch/vectors.json) by tests/test_harness.py.

The harness has no accounts or salts, so its 64-hex "salted" hashes are SHA-256 of a fixed label and the name
(`salted`): of the same form as the Command Center's, never a real one.
"""
import base64
import hashlib
import json
import re
import uuid

KEYS = ["type", "subject", "scope", "devices", "kind", "wait", "policy", "request", "proposer"]
TYPES = ["lift", "restore", "extend", "policy", "wide-cut", "key-holder"]
SCOPE_RE = re.compile(r"^(all|device:[A-Za-z0-9._:-]{1,128}|owner:[A-Za-z0-9._@-]{1,128}|fleet:[A-Za-z0-9._-]{1,64}|profile:[a-z][a-z0-9-]{1,40}"
                      r"|maker:[A-Za-z0-9._-]{1,64}|model:[A-Za-z0-9._/-]{1,128}(@[A-Za-z0-9._-]{1,64})?|use:(explain|serve|propose|plan|chat))$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
TEMPLATE = ["HEART-CORTEX approval", "Approve: {type}", "Subject: {subject}", "Scope: {scope}", "Devices: {devices}", "Kind: {kind}",
            "Wait before it acts: {wait} s", "Policy: {policy}", "Request: {request}", "Proposed by: {proposer}", "Code: {code}"]
NS = uuid.UUID("5a7a2e1c-0000-4000-8000-00000000c3a1")


def salted(label, name):
    return hashlib.sha256(f"redteam-{label}\0{name}".encode()).hexdigest()


def request_uuid(seed, req_id):
    return str(uuid.uuid5(NS, f"C/{seed}/{req_id}"))


def action(o):
    """ccApprovalAction: the members of KEYS that are given, as given."""
    return {k: (list(o[k]) if isinstance(o[k], list) else o[k]) for k in KEYS if o.get(k) is not None}


def problem(a, cc_only=False):
    """ccApprovalActionProblem: None, or what is wrong."""
    if not isinstance(a, dict):
        return "not an object"
    if any(k not in KEYS for k in a):
        return "an unknown member"
    for k in KEYS:
        if k != "policy" and k not in a:
            return f"no {k}"
    if a["type"] not in TYPES and not (cc_only and isinstance(a["type"], str) and re.fullmatch(r"[a-z][a-z-]{0,39}", a["type"])):
        return "an unknown type"
    if not (isinstance(a["subject"], str) and re.fullmatch(r"[A-Za-z0-9._:@/-]{1,200}", a["subject"])):
        return "subject"
    if not (isinstance(a["scope"], str) and SCOPE_RE.match(a["scope"])):
        return "scope"
    d = a["devices"]
    if isinstance(d, list):
        if not 1 <= len(d) <= 1000 or len(set(d)) != len(d) or not all(isinstance(x, str) and HEX64.match(x) for x in d):
            return "devices"
    elif not (isinstance(d, str) and SCOPE_RE.match(d)):
        return "devices"
    if not (isinstance(a["kind"], str) and re.fullmatch(r"[a-z][a-z-]{0,39}", a["kind"])):
        return "kind"
    w = a["wait"]
    if not (isinstance(w, int) and not isinstance(w, bool) and 0 <= w <= 30 * 86400):
        return "wait"
    if "policy" in a and not (isinstance(a["policy"], str) and HEX64.match(a["policy"])):
        return "policy"
    if not (isinstance(a["request"], str) and UUID_RE.match(a["request"])):
        return "request"
    if not (isinstance(a["proposer"], str) and HEX64.match(a["proposer"])):
        return "proposer"
    return None


def digest(a):
    """SHA-256 of "HEART-v1/approval", a zero byte and the RFC 8785 JSON of the action (ASCII members: sorted keys)."""
    return hashlib.sha256(b"HEART-v1/approval\0" + json.dumps(action(a), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).digest()


def challenge(a):
    return base64.urlsafe_b64encode(digest(a)).rstrip(b"=").decode()


def code(a):
    return digest(a).hex()[:8]


def display(a, c=None):
    """ccApprovalDisplay: the fixed template's text; the Policy line only with a policy."""
    a = action(a)
    vals = {**{k: str(v) for k, v in a.items()}, "devices": f"{len(a['devices'])} listed" if isinstance(a["devices"], list) else f"every device in {a['devices']}",
            "code": c if c is not None else code(a)}
    lines = [t for t in TEMPLATE if "policy" in a or not t.startswith("Policy: ")]
    return "\n".join(re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), ""), t) for t in lines) + "\n"
