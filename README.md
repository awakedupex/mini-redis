# Mini-Redis

In-memory key-value store built from scratch in Python — TCP server, RESP protocol, sharded concurrent store, TTL eviction, and JSON persistence. Zero external dependencies.

```
$ redis-cli -p 6379
127.0.0.1:6379> SET username alice
OK
127.0.0.1:6379> GET username
"alice"
127.0.0.1:6379> EXPIRE username 10
(integer) 1
127.0.0.1:6379> TTL username
(integer) 8
```

## Features

- **TCP server** with `ThreadPoolExecutor` — handles concurrent clients without blocking
- **RESP protocol** — wire-compatible with `redis-cli` (supports inline commands too)
- **Sharded data store** — 16 shards, each with its own lock, minimizing contention
- **TTL with lazy eviction** — expired keys removed on access (zero cost for hot keys)
- **Active eviction daemon** — background thread scans all shards every 100ms
- **JSON snapshot persistence** — `SAVE`/load with ordered lock acquisition (deadlock-free)
- **`SET key value EX seconds`** — TTL support directly on SET

## Architecture

```
  TCP clients           TCP Server                  Store (16 shards)
  ──────────     ┌─────────────────────┐     ┌──────────────────────┐
                 │  socket.accept()    │     │  Shard 0             │
  redis-cli ────▶│  ThreadPoolExecutor │────▶│  ├─ Lock             │
                 │  handle_client()    │     │  └─ dict{key: (val, │
  telnet   ────▶│  ┌──────────────┐   │     │       expiry)}       │
                 │  │decode (RESP) │   │     │  ...                 │
                 │  │route (handler)│   │     │  Shard 15           │
                 │  │encode (RESP) │   │     │  ├─ Lock             │
                 │  └──────────────┘   │     │  └─ dict{...}       │
                 └─────────────────────┘     └──────────────────────┘
                                                     │
                                            ┌────────▼────────┐
                                            │ Active Evictor   │
                                            │ (daemon, 100ms)  │
                                            └─────────────────┘
```

## Quick Start

```bash
# Start the server
python src/server.py --port 6379 --threads 16

# In another terminal — use redis-cli
redis-cli -p 6379

# Or use raw TCP
echo -e "PING\r\n" | nc localhost 6379
# +PONG
```

### Docker

```bash
docker compose up --build
```

## Commands

| Command | Example | Response |
|---|---|---|
| `PING` | `PING` | `+PONG` |
| `SET` | `SET key value` | `+OK` |
| `GET` | `GET key` | `$5\r\nvalue` or `$-1` (not found) |
| `DEL` | `DEL key1 key2` | `:2` (count deleted) |
| `EXPIRE` | `EXPIRE key 10` | `:1` or `:0` |
| `TTL` | `TTL key` | `:5`, `:-1` (no expiry), `:-2` (missing) |
| `SAVE` | `SAVE` | `+OK` |

`SET` also supports: `SET key value EX seconds`

## Benchmarks

Measured on localhost with 500 SET + 500 GET operations per client.

```
Concurrency    Operations    Time (s)    Throughput (ops/s)    Errors
──────────────────────────────────────────────────────────────────────
     1             1000         0.04          27,480              0
     2             2000         0.03          72,684              0
     4             4000         0.07          58,955              0
     8             8000         0.14          57,503              0
    16            16000         0.41          38,998              0
    32            32000         0.82          38,951              0
```

Run your own:

```bash
python -m benchmarks.benchmark
```

## Concurrency Test

50 concurrent client threads, 10,000 total operations, 0% data loss:

```bash
python -m tests.test_concurrency -v
```

## Project Structure

```
mini-redis/
├── src/
│   ├── server.py           Entry point (argparse: --port, --threads, --load)
│   ├── tcp_server.py       Accept loop + ThreadPoolExecutor
│   ├── protocol.py         RESP decoder/encoder + SocketReader
│   ├── store.py            Sharded store (16 shards, lazy + active eviction)
│   ├── commands.py         Command handlers (PING/SET/GET/DEL/EXPIRE/TTL/SAVE)
│   └── persistence.py      JSON snapshot (ordered lock acquisition)
├── tests/
│   └── test_concurrency.py 50-thread stress test
├── benchmarks/
│   └── benchmark.py        Throughput at 1–32 concurrency
├── Dockerfile
└── docker-compose.yml
```

## Design Decisions

| Decision | Rationale |
|---|---|
| **Sharded locks** (16) | Fine-grained — only 1/16 of operations contend on the same lock. Better than a single global lock. |
| **Lazy + active eviction** | Lazy is free for hot keys. Active prevents stale keys from accumulating. Redis uses the same two-strategy approach. |
| **Ordered lock acquisition** | SAVE acquires locks shard 0→15 in ascending order. Deadlock-free by construction. |
| **Thread pool** vs thread-per-connection | Bounds resource usage. Backlogged connections queue in the kernel listen backlog. |
| **Zero dependencies** | Forces implementation of sockets, threading, protocol parsing, and serialization from scratch. |
| **Inline + RESP** | RESP for `redis-cli` compatibility, inline for `telnet`/`nc` debugging. |

## Limitations (Interview-Ready)

- **Not globally consistent on SAVE**: Shard locks are acquired one at a time. A write to shard 0 after it was snapshot but before shard 15 is excluded. Fix: pause writes globally, or implement copy-on-write.
- **GIL bottleneck**: Python's GIL serializes bytecode execution. Peak throughput at 2 threads. Fix: use multiprocessing or C extension.
- **No replication**: Single point of failure. Fix: leader-follower async replication with WAL.
