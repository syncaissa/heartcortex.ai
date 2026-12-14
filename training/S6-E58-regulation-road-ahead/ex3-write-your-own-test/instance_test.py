#!/usr/bin/env python3
"""instance_test.py: a test you write yourself, from the text alone.

The rule (Part 3, HC 3.9(1), marked "no test yet" in the standard):
    "A system shall not put in its instance name the name, address or any other
     identifier of its user or owner."

    python3 instance_test.py [URL] [--name WORD ...]

URL is the HEART's address (default http://127.0.0.1:43278). The test reads the public Pulse,
takes the instance name from it and from the `source` of the envelope, and fails if the
instance name contains, as a whole word, your login name, this computer's host name, or any
WORD you give with --name (a first name, a street, an e-mail name ...).

It is black-box: it talks to the HEART only through its API, so it works on any HEART.
It checks only the identifiers it is told about: a pass is evidence, not proof.
Python 3 standard library only. Exit code 0 = pass, 1 = fail.
"""
import getpass
import json
import re
import socket
import sys
import urllib.request

sys.dont_write_bytecode = True


def words(text):
    """Split a name such as 'alice-laptop.home' into lower-case words: alice, laptop, home."""
    return {w for w in re.split(r"[^0-9a-z]+", text.lower()) if w}


def main(argv):
    url, names = "http://127.0.0.1:43278", []
    while argv:
        a = argv.pop(0)
        if a == "--name" and argv:
            names.append(("given name", argv.pop(0)))
        elif a.startswith("http"):
            url = a.rstrip("/")
        else:
            sys.exit(__doc__)

    # 1. Read the public Pulse, as anyone on the network could.
    with urllib.request.urlopen(url + "/heart/v1/pulse", timeout=5) as r:
        pulse = json.load(r)
    instance = pulse["data"]["system"]["instance"]
    source_instance = pulse["source"].rsplit("/", 1)[-1]      # source is /heart/<system>/<instance>
    print("instance in the Pulse:  " + instance)
    print("instance in the source: " + source_instance)

    # 2. The identifiers of the user or owner that this test knows about.
    #    Their values are not printed unless they are found, so the output can be shared.
    known = [("login name", getpass.getuser()), ("host name", socket.gethostname().split(".")[0])] + names

    # 3. Check: no identifier may appear as a word of the instance name.
    found = [(kind, value) for kind, value in known
             if words(value) and words(value) <= (words(instance) | words(source_instance))]
    for kind, _ in known:
        print("checked: " + kind)
    if found:
        for kind, value in found:
            print("FAIL HC 3.9(1): the instance name holds the %s %r" % (kind, value))
        return 1
    print("PASS HC 3.9(1): no known identifier of the user in the instance name")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
