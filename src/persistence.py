import json
import threading
import time


def save(store, path: str = "dump.db") -> None:
    now = time.time()
    snapshot = {}
    for i in range(store.N_SHARDS):
        shard = store.shards[i]
        with shard.lock:
            for key, (value, expiry) in shard.data.items():
                remaining = None
                if expiry is not None:
                    remaining = max(0, int(expiry - now))
                    if remaining <= 0:
                        continue
                snapshot[key] = [value, remaining]
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(snapshot, f)
    import os
    os.replace(tmp, path)


def load(store, path: str = "dump.db") -> None:
    try:
        with open(path, "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        return
    now = time.time()
    for key, (value, remaining) in data.items():
        expiry = None if remaining is None else now + remaining
        shard = store.shards[hash(key) & (store.N_SHARDS - 1)]
        with shard.lock:
            shard.data[key] = (value, expiry)
