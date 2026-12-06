#!/usr/bin/env python3
"""Adds the HEART to a Moby (Docker Engine) source tree. EXPERIMENTAL.
SPDX-License-Identifier: Apache-2.0

Usage: python3 apply_patch.py <moby source tree>

What it changes, and nothing else:
  1. adds the package daemon/heart (heart/*.go here, without go.mod), standard library only;
  2. in daemon/command/daemon.go, imports it, and once every Engine API listener is serving
     (right after notifyReady), starts it: heart.Start(ctx, cli.Config.Hosts, cli.Config.Root).
The HEART reads the daemon only through its own Engine API socket, so no other code changes.
Running it twice changes nothing more. It refuses a tree it does not recognise.
"""
import pathlib, shutil, sys

HERE = pathlib.Path(__file__).resolve().parent
IMPORT_AFTER = '\t"github.com/moby/moby/v2/daemon/config"\n'
IMPORT = '\t"github.com/moby/moby/v2/daemon/heart"\n'
HOOK_AT = "\t\tnotifyReady()\n\t}\n"
HOOK = ("\t\tnotifyReady()\n\t}\n\n"
        "\t// HEART (experimental, https://heartcortex.ai): a small, standard health API on loopback,\n"
        "\t// reading this daemon only through its own Engine API. HEART=off turns it off.\n"
        "\theart.Start(ctx, cli.Config.Hosts, cli.Config.Root)\n")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tree = pathlib.Path(sys.argv[1]).resolve()
    target = tree / "daemon" / "command" / "daemon.go"
    mod = (tree / "go.mod").read_text() if (tree / "go.mod").exists() else ""
    if not target.exists() or "module github.com/moby/moby/v2" not in mod:
        sys.exit(f"{tree} is not a Moby v2 source tree")
    pkg = tree / "daemon" / "heart"
    pkg.mkdir(parents=True, exist_ok=True)
    for f in sorted((HERE / "heart").glob("*.go")):
        shutil.copy(f, pkg / f.name)
    src = target.read_text()
    if "daemon/heart\"" not in src:
        if src.count(IMPORT_AFTER) != 1 or src.count(HOOK_AT) != 1:
            sys.exit("daemon/command/daemon.go is not as expected: the hook points were not found exactly once")
        src = src.replace(IMPORT_AFTER, IMPORT_AFTER + IMPORT).replace(HOOK_AT, HOOK)
        target.write_text(src)
        print("patched daemon/command/daemon.go")
    else:
        print("daemon/command/daemon.go already has the HEART")
    print(f"daemon/heart: {', '.join(sorted(p.name for p in pkg.glob('*.go')))}")


if __name__ == "__main__":
    main()
