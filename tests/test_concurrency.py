import os
import sys
import socket
import subprocess
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def wait_for_server(host: str, port: int, timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return
        except (ConnectionRefusedError, OSError):
            time.sleep(0.05)
    raise TimeoutError(f"server did not start on {host}:{port} within {timeout}s")


def send_command(sock: socket.socket, cmd: str) -> None:
    sock.sendall((cmd + "\r\n").encode())


def read_response(sock: socket.socket) -> str:
    data = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("connection closed")
        data += chunk
        if data.endswith(b"\r\n"):
            break
    return data.decode().strip()


class TestConcurrency(unittest.TestCase):

    def test_50_threads_10000_ops(self) -> None:
        port = find_free_port()
        proc = subprocess.Popen(
            [sys.executable, "-m", "src.server", "--port", str(port), "--threads", "16"],
            cwd=os.path.join(os.path.dirname(__file__), ".."),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_server("127.0.0.1", port)
        except TimeoutError:
            proc.kill()
            raise

        NUM_THREADS = 50
        OPS_PER_THREAD = 100
        errors = []
        lock = threading.Lock()

        def worker(tid: int) -> None:
            try:
                sock = socket.create_connection(("127.0.0.1", port), timeout=10)
                for i in range(OPS_PER_THREAD):
                    key = f"k_{tid}_{i}"
                    val = f"v_{tid}_{i}"
                    send_command(sock, f"SET {key} {val}")
                    resp = read_response(sock)
                    if resp != "+OK":
                        with lock:
                            errors.append(f"SET fail: {key} -> {resp}")

                for i in range(OPS_PER_THREAD):
                    key = f"k_{tid}_{i}"
                    val = f"v_{tid}_{i}"
                    send_command(sock, f"GET {key}")
                    resp = read_response(sock)
                    expected = f"${len(val)}\r\n{val}" if val else "$-1"
                    actual_clean = resp.replace("\r\n", "\\r\\n")
                    if resp.replace("\r\n", "") != f"${len(val)}".replace("\r\n", "") + val.replace("\r\n", ""):
                        if val not in resp:
                            with lock:
                                errors.append(f"GET mismatch: {key} expected={val}, got={resp!r}")

                sock.close()
            except Exception as e:
                with lock:
                    errors.append(f"thread {tid} exception: {e}")

        threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(NUM_THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)

        proc.kill()
        proc.wait(timeout=5)

        self.assertEqual(len(errors), 0, f"Errors occurred: {errors[:10]}")


if __name__ == "__main__":
    unittest.main()
