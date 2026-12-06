#!/usr/bin/env python3
"""A small Modbus TCP simulator of a pump station, for trying heartd.

Register 40001 is the tank level in tenths of a centimetre.
Register 40021 is the flow target.
"""
import socketserver
import struct
import threading
import time


class State:
    def __init__(self):
        self.registers = {0: 1824, 20: 0}
        self.writes = []
        self.write_delay = 0.0
        self.lock = threading.Lock()


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        state = self.server.state
        while True:
            head = self.request.recv(8)
            if len(head) < 8:
                return
            transaction, _, _, unit, function = struct.unpack(">HHHBB", head)
            body = self.request.recv(4)
            address, word = struct.unpack(">HH", body)
            if function == 3:
                with state.lock:
                    values = [state.registers.get(address + i, 0) for i in range(word)]
                payload = bytes([len(values) * 2]) + b"".join(struct.pack(">H", v) for v in values)
            elif function == 6:
                time.sleep(state.write_delay)
                with state.lock:
                    state.registers[address] = word
                    state.writes.append((address, word))
                payload = struct.pack(">HH", address, word)
            else:
                self.request.sendall(struct.pack(">HHHBBB", transaction, 0, 3, unit, function | 0x80, 1))
                continue
            self.request.sendall(struct.pack(">HHHBB", transaction, 0, len(payload) + 2, unit, function) + payload)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start(port=1502):
    server = Server(("127.0.0.1", port), Handler)
    server.state = State()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    start()
    print("Pump simulator on 127.0.0.1:1502")
    threading.Event().wait()
