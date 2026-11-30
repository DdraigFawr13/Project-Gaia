"""Minimal OSC 1.0 output over UDP (part of GSN-FR-014), standard library only.

Each mapper message becomes ``/garden/<voice>/<target> <value>``: ints are
sent as OSC int32, everything else as float32.
"""

from __future__ import annotations

import socket
import struct


def _pad(b: bytes) -> bytes:
    """OSC strings end with at least one NUL and are padded to 4 bytes."""
    return b + b"\0" * (4 - len(b) % 4)


def encode(address: str, *args: float | int) -> bytes:
    if not address.startswith("/"):
        raise ValueError(f"OSC address must start with '/', got {address!r}")
    tags, data = ",", b""
    for a in args:
        if isinstance(a, bool) or not isinstance(a, (int, float)):
            raise TypeError(f"only int and float arguments are supported, got {a!r}")
        if isinstance(a, int):
            tags += "i"
            data += struct.pack(">i", a)
        else:
            tags += "f"
            data += struct.pack(">f", a)
    return _pad(address.encode("ascii")) + _pad(tags.encode("ascii")) + data


def address_for(voice: str, target: str) -> str:
    return f"/garden/{voice}/{target}"


class OscSender:
    def __init__(self, host: str = "127.0.0.1", port: int = 57120):
        self.addr = (host, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, message) -> None:
        """Send one ``mapper.engine.Message``."""
        self.sock.sendto(encode(address_for(message.voice, message.target), message.value), self.addr)

    def close(self) -> None:
        self.sock.close()
