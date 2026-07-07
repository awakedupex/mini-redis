import json
import os
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tests.test_concurrency import find_free_port, wait_for_server, send_command, read_response


CONCURRENCY_LEVELS = [1, 2, 4, 8, 16, 32]
OPS_PER_CLIENT = 500
RESULTS_FILE = "benchmark_results.json"


def run_benchmark(concurrency: int) -> dict:
    port = find_free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "src.server", "--port", str(port), "--threads", str(concurrency * 2)],
        cwd=os.path.join(os.path.dirname(__file__), ".."),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server("127.0.0.1", port)
    except TimeoutError:
        proc.kill()
        return {"concurrency": concurrency, "error": "server timeout"}

    errors = []
    lock = threading.Lock()
    start = time.perf_counter()

    def worker(tid: int) -> None:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=10)
            for i in range(OPS_PER_CLIENT):
                key = f"b_{tid}_{i}"
                val = f"v_{tid}_{i}"
                send_command(sock, f"SET {key} {val}")
                resp = read_response(sock)
                if resp != "+OK":
                    with lock:
                        errors.append(f"SET fail: {key} -> {resp}")
            for i in range(OPS_PER_CLIENT):
                key = f"b_{tid}_{i}"
                send_command(sock, f"GET {key}")
                read_response(sock)
            sock.close()
        except Exception as e:
            with lock:
                errors.append(f"thread {tid} exception: {e}")

    threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)

    elapsed = time.perf_counter() - start
    proc.kill()
    proc.wait(timeout=5)

    total_ops = concurrency * OPS_PER_CLIENT * 2
    throughput = round(total_ops / elapsed, 1) if elapsed > 0 else 0

    return {
        "concurrency": concurrency,
        "operations": total_ops,
        "time_seconds": round(elapsed, 2),
        "throughput": throughput,
        "errors": len(errors),
    }


def main() -> None:
    results = []
    header = f"{'Concurrency':>12}  {'Operations':>10}  {'Time (s)':>9}  {'Throughput':>12}  {'Errors':>6}"
    sep = "-" * len(header)
    print(header)
    print(sep)

    for level in CONCURRENCY_LEVELS:
        result = run_benchmark(level)
        results.append(result)
        if "error" in result:
            print(f"{level:>12}  {'ERROR':>10}  {result['error']}")
        else:
            print(f"{level:>12}  {result['operations']:>10}  {result['time_seconds']:>9.2f}  {result['throughput']:>12,.1f}  {result['errors']:>6}")

    with open(RESULTS_FILE, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {RESULTS_FILE}")


if __name__ == "__main__":
    main()
