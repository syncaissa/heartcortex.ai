#!/usr/bin/env python3
"""Serve your HEART's API on a Unix socket too: the same HTTP API, with no network port.

HEART Part 4, Section 10:
  1. the socket file gives no access to other users (mode 0600 here);
  2. a connection is accepted only from the Gateway's user, confirmed by the operating system's peer credentials
     (SO_PEERCRED), and closed before anything is read otherwise. Not told who the Gateway's user is, a system
     may take its own user, as this script does; set GATEWAY_UID to pretend the Gateway runs as another user;
  3. the socket path is internal: it never appears in the public Card.

  python3 on_socket.py ~/my-heart/heart.py [socket path, default heart.sock beside heart.py]

It loads your heart.py unchanged and runs it as usual (on 127.0.0.1:43278), and serves the same handler, with the
same state, on the socket. Linux only (SO_PEERCRED), which includes WSL. Standard library only.
"""
import importlib.util, os, select, signal, socket, socketserver, struct, sys, threading

sys.dont_write_bytecode = True          # leave no __pycache__ folder beside your heart.py


def load(path):
    """Import heart.py from its own folder, so its files (fault.flag and the rest) are found there."""
    os.chdir(os.path.dirname(os.path.abspath(path)))
    spec = importlib.util.spec_from_file_location("heart", os.path.abspath(path))
    heart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(heart)
    return heart


def main():
    if len(sys.argv) not in (2, 3) or not hasattr(socket, "SO_PEERCRED"):
        sys.exit(__doc__ if len(sys.argv) not in (2, 3) else "This needs Linux (SO_PEERCRED), for example WSL.")
    sock_path = os.path.abspath(sys.argv[2] if len(sys.argv) == 3 else
                                os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "heart.sock"))
    heart = load(sys.argv[1])
    gateway_uid = int(os.environ.get("GATEWAY_UID", os.getuid()))   # default: our own user

    class SocketServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True
        server_port = heart.PORT          # heart.py's Card reads it; the Card keeps the TCP address, not the socket

        def finish_request(self, request, client_address):
            # Rule 2: ask the kernel who is on the other end, before reading a single byte.
            pid, uid, gid = struct.unpack("3i", request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                                   struct.calcsize("3i")))
            ok = uid == gateway_uid
            print(f"socket: peer pid {pid} uid {uid}: " + ("accepted" if ok else
                  f"refused, not the Gateway's user ({gateway_uid})"), file=sys.stderr, flush=True)
            if ok:
                super().finish_request(request, client_address)   # heart.py's own handler, as on its port
            else:
                select.select([request], [], [], 2)   # let the client finish connecting; read nothing
            # the server then closes the connection

    if os.path.exists(sock_path):
        os.unlink(sock_path)              # a socket file left by an earlier run
    old = os.umask(0o177)                 # rule 1: created as 0600, never open to other users
    server = SocketServer(sock_path, heart.Handler)
    os.umask(old)
    print(f"socket: {sock_path}", file=sys.stderr)
    print(f"socket: mode {oct(os.stat(sock_path).st_mode & 0o777)[2:]}, accepting uid {gateway_uid} only",
          file=sys.stderr, flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # on kill too, remove the socket file below
    try:
        heart.main()                      # your HEART as usual: tending, and its own port on loopback
    finally:
        os.unlink(sock_path)


if __name__ == "__main__":
    main()
