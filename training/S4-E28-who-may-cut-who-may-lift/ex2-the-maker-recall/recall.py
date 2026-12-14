#!/usr/bin/env python3
"""recall.py: the book's greenhouse example, "a maker recalls a model", judged by the repository's own code.
Standard library only.

A greenhouse controller is configured with two models, example/model-large 2026-10-01 and example/robot-small 3.1,
uses explain, propose and plan, owner acme-farms and profile greenhouse. Its owner pinned the model's maker as a cut
authority with scope model:example/robot-small. Every message goes to the repository's device-side judge, the second
implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, apply_cut, consult)
Nothing here decides: the judge does, by API Standard 7.4 rule 9.2. A device obeys a cut only when
  1. the signer may cut that scope (the cut's scope lies within one of the signer's), and
  2. the device's own facts, from its configuration alone, fall inside the cut's scope.

One more rule shows up here: a broad cut (every scope but device: and owner:) from anyone but the owner reaches
devices in steps (rule 9.8, HC 14.7.4(33)). Each device has a bucket from 0 to 9,999 for each cut, a hash of the
signer's key, the cut's ID and the device's ID. Without a public log (no root is pinned here) only step 1 exists:
the devices whose bucket is below 100, about 1 %. The others answer "staged" and record nothing. This greenhouse,
greenhouse-162, is in step 1 for the recall.

Run:  python3 recall.py
The keys come from fixed seeds, so your output matches the README.
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

NO_CLOCK = 0                     # the judge's "now": 0 means this device's clock was never set (a cut needs none)
LARGE = {"id": "example/model-large", "version": "2026-10-01"}
SMALL = {"id": "example/robot-small", "version": "3.1"}
USES = ["explain", "propose", "plan"]


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E28 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte and the RFC 8785 JSON: the type is part of what is signed."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


def device(system, config, maker_scopes):
    """One device: what it pinned (its Command Center's five keys, its owner, the maker with its scopes),
    its facts (from its configuration only) and an empty saved state."""
    pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
            "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"},
                               {"id": "maker", "key": pub("maker"), "by": "cut-authority", "scopes": maker_scopes}],
            "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
            "warden": None}
    return {"system": system, "pins": pins, "facts": hs.facts_from_config(dict(config, system=system)),
            "state": hs.new_state()}


def lease(d, models):
    """A renewal (fresh nonce, current cut epoch) and the Command Center's lease that answers it."""
    nonce = hs.b64u_encode(hashlib.sha256(b"nonce " + d["system"].encode()).digest()[:16])
    d["state"]["nonces"].append({"nonce": nonce, "ageMs": 0})
    L = {"type": "lease", "system": d["system"], "lease": "00000000-0000-4000-8000-000000000001", "nonce": nonce,
         "cutEpoch": d["state"]["cutEpoch"], "models": models, "uses": USES,
         "issuedAt": "2026-12-14T10:00:00Z", "expiresAt": "2026-12-14T10:05:00Z"}
    return {"lease": L, "signature": sign("cc-lease", "lease", L)}


def cut(d, n, kind, scope, model=None):
    """A cut signed by the maker's key, for this device."""
    s = {"type": "cut", "id": "00000000-0000-4000-8000-0000000000c%d" % n, "kind": kind, "scope": scope,
         "at": "2026-12-14T10:01:00Z", "system": d["system"], "by": "cut-authority", "key": pub("maker")}
    if model:
        s["model"] = model
    return {"signal": s, "signature": sign("maker", "cut", s)}


def bucket(w, system):
    """This device's bucket for a broad cut (rule 9.8): 0 to 9,999."""
    return hs.bucket(hs.key_bytes(w["signal"]["key"]), w["signal"]["id"], system)


def judge(d, what, fn, msg):
    """Run one check of the judge and print its verdict on one line."""
    try:
        r = fn(d["pins"], d["facts"], d["state"], msg, NO_CLOCK)
        out = f"{r['outcome']}, cut epoch {r['cutEpoch']}" if "outcome" in r else "accepted"
    except hs.Refuse as e:
        out = f"REFUSED ({e.status}): {e.why}"
    print(f"{what:<33} {out}")


def ask(d, model):
    """May the device consult this model for `explain` now?"""
    try:
        hs.consult(d["state"], {"model": model, "use": "explain"})
        out = "yes"
    except hs.Refuse as e:
        out = "no: " + e.why.split(" 0000")[0]
    print(f"{'  ask ' + model['id'].split('/')[1] + ' to explain?':<33} {out}")


print("THE GREENHOUSE: models model-large and robot-small 3.1; the maker may cut model:example/robot-small")
gh = device("org.example.greenhouse-162", {"owner": "acme-farms", "profiles": ["greenhouse"], "models": [LARGE, SMALL],
                                       "uses": USES}, ["model:example/robot-small"])
judge(gh, "lease for both models", hs.accept_lease, lease(gh, [LARGE, SMALL]))
recall = cut(gh, 1, "revoke-model", "model:example/robot-small@3.1", SMALL)
print(f"  (its bucket for the recall: {bucket(recall, gh['system'])}, below 100: step 1 reaches it)")
judge(gh, "1. recall model:…robot-small@3.1", hs.apply_cut, recall)
ask(gh, LARGE)
ask(gh, SMALL)
judge(gh, "2. brain-off owner:acme-farms", hs.apply_cut, cut(gh, 2, "brain-off", "owner:acme-farms"))
judge(gh, "   brain-off all", hs.apply_cut, cut(gh, 3, "brain-off", "all"))
reached = sum(bucket(recall, "org.example.greenhouse-%d" % n) < 100 for n in range(1, 1001))
print(f"(with no public log, the same recall reaches {reached} of 1,000 greenhouses: step 1 only)")
print()
print("A PUMP whose configuration states no models; it pinned the same maker, with the same scope")
pump = device("org.example.pump", {"owner": "acme-farms", "uses": USES}, ["model:example/robot-small"])
judge(pump, "recall model:…robot-small@3.1", hs.apply_cut,
      cut(pump, 1, "revoke-model", "model:example/robot-small@3.1", SMALL))
judge(pump, "brain-off model:…robot-small", hs.apply_cut, cut(pump, 2, "brain-off", "model:example/robot-small"))
