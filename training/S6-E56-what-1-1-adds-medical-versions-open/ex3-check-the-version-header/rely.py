#!/usr/bin/env python3
"""A client's one new duty in HEART-CORTEX 1.1: check Heart-Version before relying on a 1.1 behaviour.

    python3 rely.py http://127.0.0.1:43278/heart/v1/pulse   # ask a HEART, read its Heart-Version, decide
    python3 rely.py --header 1.1                            # only the decision, for a header value you give
    python3 rely.py --table                                 # the decision for some typical header values

Part 4, HC 4.4.1(3) and (3)(a): a client that relies on a behaviour introduced in 1.1 (a deadline, the source of
an input, judgement, the tool-route rules) checks that each response it relies on says major version 1 and minor
version 1 or higher, and never uses an answer whose Heart-Version is missing or says 1.0 as if that behaviour had
been applied. A 1.0 server ignores request fields it does not know, so only the header says the new field was read.

Standard library only. It sends one GET when given a URL, and writes nothing.
"""
import sys
import urllib.error
import urllib.request

sys.dont_write_bytecode = True  # never leave a __pycache__ behind


def decide(header):
    """The client's rule for one response: (may I rely on a 1.1 behaviour?, why)."""
    if header is None:
        return False, "no header, so no 1.1 behaviour to rely on"
    try:
        major, minor = (int(x) for x in header.strip().split("."))
    except ValueError:
        return False, f"Heart-Version {header!r} is not 1.<minor>: do not rely on it"
    if major != 1:
        # /heart/v1 serves every 1.x version; any other major is not this API.
        return False, f"major {major} is not /heart/v1, which serves 1.x"
    if minor == 0:
        return False, "a 1.0 server ignores 1.1 fields: apply your own rule"
    return True, "1.1 or later: you may rely on it"


def show(header):
    ok, why = decide(header)
    print(f"{header or 'missing':<8}{'RELY' if ok else 'DO NOT RELY':<13}{why}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--header"] and len(args) == 2:
        show(args[1])
    elif args == ["--table"]:
        for h in (None, "1.0", "1.1", "1.2", "2.0"):
            show(h)
    elif len(args) == 1 and args[0].startswith("http"):
        try:
            with urllib.request.urlopen(args[0], timeout=5) as r:
                status, header = r.status, r.headers.get("Heart-Version")
        except urllib.error.HTTPError as e:      # a problem answer carries the header too
            status, header = e.code, e.headers.get("Heart-Version")
        except OSError as e:
            sys.exit(f"Could not reach {args[0]}: {e}")
        print(f"HTTP {status} from {args[0]}")
        show(header)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
