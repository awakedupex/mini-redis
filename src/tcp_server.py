import socket
from concurrent.futures import ThreadPoolExecutor
from typing import Tuple

from .protocol import SocketReader, decode, error
from .commands import COMMANDS


def handle_client(conn: socket.socket, addr: Tuple, store) -> None:
    reader = SocketReader(conn)
    try:
        while True:
            args = decode(reader)
            if args is None:
                break
            if not args:
                continue
            cmd = args[0].upper()
            if cmd == "QUIT":
                conn.sendall(b"+OK\r\n")
                break
            handler = COMMANDS.get(cmd)
            if handler is None:
                response = error(f"unknown command '{cmd}'")
            else:
                response = handler(args[1:], store)
            conn.sendall(response)
    except (ConnectionError, BrokenPipeError, OSError):
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def serve(host: str, port: int, max_threads: int, store) -> None:
    pool = ThreadPoolExecutor(max_workers=max_threads)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen()
    try:
        while True:
            conn, addr = sock.accept()
            pool.submit(handle_client, conn, addr, store)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        pool.shutdown(wait=False)
