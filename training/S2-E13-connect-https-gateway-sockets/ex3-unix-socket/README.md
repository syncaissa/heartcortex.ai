# Example 3: the same API on a Unix socket, for one user only

From episode S2-E13, *Five Ways to Connect, Part 1*.

**What it shows.** Programs on the same machine as a HEART Gateway talk to it through socket files, with no network
port: the same HTTP API, without TLS. Three rules apply (HEART Part 4, Section 10):

1. the socket file is never open to other users, but file permissions alone are not the security boundary;
2. the connecting process is confirmed by the operating system itself, with peer credentials (`SO_PEERCRED` on
   Linux): a system's socket accepts only the Gateway's user, and anyone else is cut off before anything is read;
3. the socket path is internal: it never appears in a public Card.

[`on_socket.py`](on_socket.py) loads your `heart.py` **unchanged**, runs it as usual on its port, and serves the same
handler, with the same state, on a socket file as well. Not told who the Gateway's user is, it takes its own user, as
the standard allows; `GATEWAY_UID` pretends the Gateway runs as someone else.

## Prerequisites

- Linux (WSL counts), Python 3.8 or newer, and `curl` 7.40 or newer (for `--unix-socket`).
- Your `my-heart` folder from S1-E05. To start fresh, from this folder:

  ```sh
  rm -rf ~/my-heart
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

## Steps

**1. Run your HEART on a socket too.** In a first terminal, from this folder:

```sh
python3 on_socket.py ~/my-heart/heart.py
```

```text
socket: /home/you/my-heart/heart.sock
socket: mode 600, accepting uid 1000 only
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Look at the socket file.** In a second terminal:

```sh
ls -l ~/my-heart/heart.sock
```

```text
srw------- 1 you you 0 … /home/you/my-heart/heart.sock
```

**3. Ask for the Pulse through the socket, then through the port.** curl still wants a host name in the address;
with `--unix-socket` it goes nowhere but the socket file.

```sh
cd ~/my-heart
curl -s --unix-socket heart.sock localhost/heart/v1/pulse | python3 -m json.tool | grep -E '"type"|"status"'
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep -E '"type"|"status"'
```

```text
    "type": "heart.pulse",
        "status": "healthy",
    "type": "heart.pulse",
        "status": "healthy",
```

The first terminal logs who connected through the socket:

```text
socket: peer pid 58669 uid 1000: accepted
```

**4. Look for the socket in the public Card.**

```sh
curl -s --unix-socket heart.sock localhost/.well-known/heart-card.json | grep -c heart.sock
```

```text
0
```

**5. Pretend the Gateway is another user.** Stop the first terminal with Ctrl+C, then start it again with the
Gateway's user set to root (uid 0):

```sh
GATEWAY_UID=0 python3 on_socket.py ~/my-heart/heart.py
```

In the second terminal, still in `~/my-heart`, ask again:

```sh
curl -sS --unix-socket heart.sock localhost/heart/v1/pulse
```

```text
curl: (56) Recv failure: Connection reset by peer
```

And the first terminal says why:

```text
socket: peer pid 57422 uid 1000: refused, not the Gateway's user (0)
```

> These outputs come from a real run. That run used a test port in `heart.py`, so its `listening` line showed that
> port; on the default you see 43278, as above. Your home folder, user name, uid and pids differ.

## What to notice

- **Same API, no port.** The socket answers with the same Pulse envelope as port 43278, from the same running HEART.
  On a server, a pump station, a scheduler and a business system can each sit behind a socket like this, with one
  open port and one firewall rule, at the Gateway.
- **`srw-------`:** the file gives other users no access at all (rule 1).
- **The kernel, not the request, says who is calling.** `SO_PEERCRED` gives the connecting process's pid and uid;
  nothing the client sends can change them. The wrong user is cut off before a byte of its request is read (rule 2).
- **The Card does not name the socket** (rule 3). It still lists only `http-server` and its loopback address.
- **No TLS,** and that is allowed: a local Unix socket is a link that never leaves the machine.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal).
`on_socket.py` removes `heart.sock` as it stops. Nothing else was written, so
`~/my-heart` is as it was.
