#!/usr/bin/env python3
"""A model is its hash: compute a model's fingerprint, modelDigest, with your own HEART's canonical JSON.

HEART Model Lifecycle 1.1, HC 20.2(1): modelDigest is the lower-case hex SHA-256 over the canonical JSON (RFC 8785)
of {"provider", "model", "version", "weights", "runtime"}, where
  - weights is the SHA-256 of the weights file, or null for a model at a provider that the device can't hash;
  - runtime holds every setting that changes the model's answers: engine and version, quantization, tokenizer,
    adapters, sampling, output and context length, a fixed prompt template. The owner's instructions are NOT in it.

The canonical JSON comes from canonical() in your own heart.py (the Python template's RFC 8785 code, the one it uses
for every digest and signature). The rules are specified, not built: the reference Core has no fingerprints yet.
The key names inside runtime are this example's own: the standard lists what runtime holds, not its field names.

It uses the heart.py in ~/my-heart (from S1-E05's start.sh); --heart names another folder.

Usage:
  python3 fingerprint.py model.json
  python3 fingerprint.py model.json --set quantization.bits=4        # compared with model.json as it is
  python3 fingerprint.py other/model.json --pinned <digest>          # compared with a digest you kept
  python3 fingerprint.py provider.json
"""
import argparse, hashlib, importlib.util, json, pathlib, sys

sys.dont_write_bytecode = True  # leave no __pycache__ next to your heart.py


def load_heart(folder):
    """Import heart.py from your my-heart folder. Importing it starts nothing: the server starts only in main()."""
    path = pathlib.Path(folder).expanduser() / "heart.py"
    if not path.exists():
        sys.exit(f"Not found: {path} (run S1-E05's start.sh first)")
    spec = importlib.util.spec_from_file_location("heart", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOP = ("provider", "model", "version", "weightsFile", "runtime", "instructions")


def set_path(obj, dotted, text):
    """--set a.b.c=value: the value is read as JSON when it can be (4, 0.8, null), else as a string.
    A path that doesn't start with a top-level member is a runtime setting: quantization.bits = runtime.quantization.bits."""
    try:
        value = json.loads(text)
    except ValueError:
        value = text
    keys = dotted.split(".")
    if keys[0] not in TOP:
        keys = ["runtime"] + keys
    for k in keys[:-1]:
        obj = obj.setdefault(k, {})
    obj[keys[-1]] = value


def fingerprint(heart, desc_path, desc):
    """The five members of HC 20.2(1), and the SHA-256 of their RFC 8785 JSON, made by your heart.py."""
    # weights: the SHA-256 of the file, or null when the device can't hash the model (HC 20.2(1), item 1).
    if desc.get("weightsFile"):
        weights = hashlib.sha256((desc_path.parent / desc["weightsFile"]).read_bytes()).hexdigest()
    else:
        weights = None
    # Exactly these five members. Anything else in the description (the owner's instructions) is left out.
    ident = {"provider": desc["provider"], "model": desc["model"], "version": desc["version"],
             "weights": weights, "runtime": desc.get("runtime", {})}
    return ident, hashlib.sha256(heart.canonical(ident)).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Compute a model's modelDigest (HC 20.2(1)).")
    ap.add_argument("model", help="a model description: provider, model, version, weightsFile, runtime")
    ap.add_argument("--set", action="append", default=[], metavar="PATH=VALUE", help="change one setting first")
    ap.add_argument("--pinned", help="the pinned digest to compare with (default with --set: the file as it is)")
    ap.add_argument("--heart", default="~/my-heart", help="your my-heart folder, with heart.py in it")
    ap.add_argument("--digest-only", action="store_true", help="print only the digest")
    a = ap.parse_args()

    heart = load_heart(a.heart)
    desc_path = pathlib.Path(a.model)
    desc = json.load(open(desc_path))
    pinned = a.pinned
    if a.set and not pinned:
        pinned = fingerprint(heart, desc_path, desc)[1]   # the pin: the description as it is, before --set
    for s in a.set:
        path, _, value = s.partition("=")
        set_path(desc, path, value)
    ident, digest = fingerprint(heart, desc_path, desc)
    weights = ident["weights"]

    if a.digest_only:
        print(digest)
        return 0
    print(f"model     {ident['provider']} {ident['model']} version {ident['version']}")
    print(f"weights   " + (weights[:16] + "…" if weights else "null, opaque: true (at a provider: not hashable)"))
    print(f"runtime   " + ", ".join(sorted(ident["runtime"])))
    if "instructions" in desc:
        print("left out  the owner's instructions")
    print(f"modelDigest {digest}")
    if pinned:
        if pinned == digest:
            print("same as the pin: the same model")
        else:
            # HC 20.3.1(1): any route to a new modelDigest is a change of the pin, risk destructive.
            print("NOT the pin: a new model")
            print("  changing the pin is destructive: a person decides")
    return 0


if __name__ == "__main__":
    sys.exit(main())
