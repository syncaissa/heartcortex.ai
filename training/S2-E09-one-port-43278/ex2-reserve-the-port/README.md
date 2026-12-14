# Example 2: is 43278 safe on your Linux machine?

**What it shows.** In [S2-E09](../README.md), the first practical note is about Linux. Port 43278 sits inside the
range the kernel hands out for *outgoing* connections (by default 32768 to 60999). So an outgoing socket can briefly
hold 43278, and your HEART then fails to start, maybe only after a reboot. The standard (Part 4, rule HC 4.3.2(2))
says to reserve the port once per machine with the kernel setting `net.ipv4.ip_local_reserved_ports=43278`.

[`check_port.py`](check_port.py) reads the two kernel settings and tells you whether your machine is protected. It
only reads; it changes nothing.

## Prerequisites

- Linux (or WSL), with Python 3.8 or newer. On macOS the script says it is for Linux only.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. Look at the two settings yourself.**

```sh
cat /proc/sys/net/ipv4/ip_local_port_range
cat /proc/sys/net/ipv4/ip_local_reserved_ports
```

```text
32768	60999

```

The first is the ephemeral range. The second is the list of reserved ports: on most machines it is empty.

**2. Run the check.** From this folder:

```sh
python3 check_port.py; echo "exit=$?"
```

```text
Ephemeral range (outgoing connections): 32768 to 60999
Reserved ports: (none)
WARNING: 43278 is inside the range and NOT reserved: an outgoing
connection can briefly hold it, and a HEART may then fail to start.
Fix it once per machine (needs root):
  sudo sysctl -w net.ipv4.ip_local_reserved_ports=43278
and keep it after a reboot:
  echo 'net.ipv4.ip_local_reserved_ports = 43278' | sudo tee /etc/sysctl.d/90-heart.conf
exit=1
```

**3. See what "reserved" looks like, without changing anything.** `--reserved` checks a list you give instead of
the machine's own:

```sh
python3 check_port.py --reserved 43278
```

```text
Ephemeral range (outgoing connections): 32768 to 60999
Reserved ports: 43278
OK: 43278 is inside the range, but reserved: the kernel never hands it out.
```

If your machine already reserves other ports, the fix it prints keeps them:

```sh
python3 check_port.py --reserved 50000-50010 | grep sysctl
```

```text
  sudo sysctl -w net.ipv4.ip_local_reserved_ports=50000-50010,43278
  echo 'net.ipv4.ip_local_reserved_ports = 50000-50010,43278' | sudo tee /etc/sysctl.d/90-heart.conf
```

**4. (Optional, on your own machine.)** To protect it for real, run the two `sudo` lines that step 2 printed, then
run `python3 check_port.py` again: it now says `OK`. This changes a kernel setting, so do it only on a machine you
look after. (We did not run it in the test that produced these outputs.)

> These outputs come from a real run on a Linux machine with the default range. Yours may show another range or
> list.

## What to notice

- **The default range contains 43278.** 32768 to 60999 is the Linux default, and 43278 is inside it. Nothing is
  wrong with your HEART: the clash comes from other programs' outgoing connections.
- **Reserving is once per machine**, the job of an installer, not of each program. A reserved port can still be
  listened on; the kernel just never gives it to an outgoing socket.
- **The setting replaces the whole list.** That is why the script adds 43278 to any ports already reserved.
- The book's list of common mistakes ends with this one: forgetting to reserve the port on Linux.

## Clean up

Nothing to clean up: the script changes nothing.
