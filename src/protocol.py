import socket
from typing import Optional, List


class SocketReader:
    __slots__ = ("conn", "buffer")

    def __init__(self, conn: socket.socket):
        self.conn = conn
        self.buffer = b""

    def _fill(self) -> None:
        data = self.conn.recv(65536)
        if not data:
            raise ConnectionError("client disconnected")
        self.buffer += data

    def readline(self) -> bytes:
        while b"\r\n" not in self.buffer:
            self._fill()
        idx = self.buffer.index(b"\r\n")
        line = self.buffer[:idx]
        self.buffer = self.buffer[idx + 2:]
        return line

    def read(self, n: int) -> bytes:
        while len(self.buffer) < n:
            self._fill()
        data = self.buffer[:n]
        self.buffer = self.buffer[n:]
        return data


def decode(reader: SocketReader) -> Optional[List[str]]:
    line = reader.readline()
    if not line:
        return None

    if line.startswith(b"*"):
        count = int(line[1:])
        cmd = []
        for _ in range(count):
            elem = _decode_bulk(reader)
            if elem is None:
                break
            cmd.append(elem)
        return cmd

    if line.startswith(b"$"):
        cmd = [_decode_bulk_from_line(line, reader)]
        return cmd

    text = line.decode("utf-8")
    return text.split()


def _decode_bulk(reader: SocketReader) -> Optional[str]:
    line = reader.readline()
    return _decode_bulk_from_line(line, reader)


def _decode_bulk_from_line(line: bytes, reader: SocketReader) -> Optional[str]:
    if not line.startswith(b"$"):
        return line.decode("utf-8")
    length = int(line[1:])
    if length == -1:
        return None
    data = reader.read(length)
    reader.readline()
    return data.decode("utf-8")


def ok() -> bytes:
    return b"+OK\r\n"


def error(msg: str) -> bytes:
    return b"-ERR " + msg.encode("utf-8") + b"\r\n"


def bulk_string(s: Optional[str]) -> bytes:
    if s is None:
        return b"$-1\r\n"
    encoded = s.encode("utf-8") if isinstance(s, str) else s
    return b"$%d\r\n" % len(encoded) + encoded + b"\r\n"


def integer(n: int) -> bytes:
    return b":%d\r\n" % n
