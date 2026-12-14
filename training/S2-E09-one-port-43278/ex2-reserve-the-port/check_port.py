#!/usr/bin/env python3
"""Is the HEART port safe from the Linux ephemeral range on this machine?

On Linux, 43278 lies inside the default range the kernel hands out for outgoing connections
(32768 to 60999). An outgoing socket can then briefly hold 43278 and stop a HEART from starting.
The standard (Part 4, HC 4.3.2(2)) says an operator should reserve the port once per machine:
    sysctl net.ipv4.ip_local_reserved_ports=43278

This script only READS two kernel settings and says what it finds. It changes nothing.

Usage:
    python3 check_port.py                    # check 43278 on this machine
    python3 check_port.py 43279              # check another port
    python3 check_port.py --reserved 43278   # "what if": pretend this is the reserved list
Standard library only. Linux only (other systems have no /proc/sys).
"""
import sys

RANGE_FILE = "/proc/sys/net/ipv4/ip_local_port_range"        # two numbers: first and last ephemeral port
RESERVED_FILE = "/proc/sys/net/ipv4/ip_local_reserved_ports"  # a list such as "43278,50000-50010", often empty


def parse_list(text):
    """Turn "43278,50000-50010" into a list of (first, last) pairs."""
    pairs = []
    for item in text.replace(" ", "").split(","):
        if not item:
            continue
        first, _, last = item.partition("-")
        pairs.append((int(first), int(last or first)))
    return pairs


def main(argv):
    reserved_text = None
    if "--reserved" in argv:                      # the "what if" list, instead of the machine's own
        i = argv.index("--reserved")
        reserved_text = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    port = int(argv[0]) if argv else 43278

    try:
        low, high = (int(x) for x in open(RANGE_FILE).read().split())
        if reserved_text is None:
            reserved_text = open(RESERVED_FILE).read().strip()
    except OSError:
        print("No /proc/sys/net/ipv4 here: this check is for Linux only. Other systems have their own range.")
        return 0

    reserved = parse_list(reserved_text)
    print(f"Ephemeral range (outgoing connections): {low} to {high}")
    print(f"Reserved ports: {reserved_text or '(none)'}")

    if not low <= port <= high:
        print(f"OK: {port} is outside the ephemeral range, so no outgoing socket is given it.")
        return 0
    if any(a <= port <= b for a, b in reserved):
        print(f"OK: {port} is inside the range, but reserved: the kernel never hands it out.")
        return 0

    # Not reserved: say how to fix it, keeping any ports the machine already reserves.
    wanted = ",".join(([reserved_text] if reserved_text else []) + [str(port)])
    print(f"WARNING: {port} is inside the range and NOT reserved: an outgoing")
    print("connection can briefly hold it, and a HEART may then fail to start.")
    print("Fix it once per machine (needs root):")
    print(f"  sudo sysctl -w net.ipv4.ip_local_reserved_ports={wanted}")
    print("and keep it after a reboot:")
    print(f"  echo 'net.ipv4.ip_local_reserved_ports = {wanted}' | sudo tee /etc/sysctl.d/90-heart.conf")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
