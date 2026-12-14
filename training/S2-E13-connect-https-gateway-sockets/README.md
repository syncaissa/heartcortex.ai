# S2-E13: Five Ways to Connect, Part 1: HTTPS, the Gateway and Unix Sockets

**Try it yourself:** reach your own HEART the ways this episode describes. You translate a `heart://` address, make
the first request every consumer makes, retry a restart without it ever running twice, and serve the same API on a
Unix socket that only the right user may use.

All three build on your `my-heart` folder from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). Each works from a fresh one.

| Example | What you'll see | Episode idea |
|---|---|---|
| [ex1-heart-address](ex1-heart-address/) | `heart_url.py` turns `heart://plant-server/systems/pump-station/pulse` into the HTTPS address it means, then fetches the Card and the Pulse from your HEART: no login, a `Heart-Version` header on every reply, and one error format | `heart://`, port 43278, the first request, TLS except on loopback |
| [ex2-retry-never-twice](ex2-retry-never-twice/) | With restart turned on, you send the same restart twice with one Idempotency-Key: it restarts once, and the retry gets the original Action back. The same key with another body is refused with 422 | Retries that never act twice |
| [ex3-unix-socket](ex3-unix-socket/) | `on_socket.py` serves your unchanged HEART on a socket file too. The file is `0600`, the kernel says who is connecting (`SO_PEERCRED`), the wrong user is cut off before a byte is read, and the Card never names the socket | Unix sockets: the same machine, no port |

You need Python 3.8 or newer and `curl`. Example 3 needs Linux (WSL counts), for peer credentials. Everything runs
on `127.0.0.1` or a local socket file: nothing leaves your machine, and `MONITOR` stays off.

The HEART Gateway itself (routed and pushed systems, signed caller headers, the command channel) lives in the
reference daemon in Rust; these examples stay with Python and `curl`.
