import argparse
import signal
import sys

from .store import Store
from .tcp_server import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-Redis: in-memory key-value store")
    parser.add_argument("--port", type=int, default=6379, help="TCP port")
    parser.add_argument("--threads", type=int, default=16, help="thread pool size")
    parser.add_argument("--load", type=str, default="dump.db", help="snapshot file to load on startup")
    args = parser.parse_args()

    store = Store()
    store.load(args.load)
    store.start_evictor()

    def shutdown(signum, frame):
        print("\nSaving snapshot...")
        store.save(args.load)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"Mini-Redis listening on 0.0.0.0:{args.port}  (threads={args.threads})")
    try:
        serve("0.0.0.0", args.port, args.threads, store)
    finally:
        store.save(args.load)


if __name__ == "__main__":
    main()
