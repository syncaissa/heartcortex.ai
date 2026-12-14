# S2-E09: One Port: 43278 and the Gateway

**Try it yourself:** see the one-port rules with your own program. A taken port stops a HEART with an error and
never sends a client somewhere else; Linux needs the port reserved once per machine; and where several systems share
one machine, one Gateway holds the port for all of them and routes by system ID.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-no-fallback-port](ex1-no-fallback-port/) | Start your HEART, try a second copy on the same port, move a copy to another port on purpose, then ask 43278 when nothing listens there | Rules for listeners and clients; deliberately no fallback port |
| [ex2-reserve-the-port](ex2-reserve-the-port/) | Check whether 43278 is inside your Linux ephemeral range and reserved, with `check_port.py` (it only reads) | The Linux ephemeral range and `ip_local_reserved_ports` |
| [ex3-one-gateway-two-hearts](ex3-one-gateway-two-hearts/) | Run two HEARTs behind a toy Gateway on 43278: join with a Card, list, read a Pulse by system ID, see caller headers stripped, then stop the Gateway | One port, many systems: joining, addressing, discovery, forwarding |

Examples 1 and 3 start from fresh copies of the Python template made with `start.sh` from
[S1-E05 Example 1](../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). You need Python 3.8 or newer and
`curl`, on Linux, macOS or WSL (Example 2 is for Linux and WSL). Nothing here contacts the internet: the template's
`MONITOR` is off, every program listens only on 127.0.0.1, and no AI model is used.
