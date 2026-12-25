"""Process-level publication, crash recovery and stale-context checks."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import argparse
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
from stdio_client import start_client, close_client

parser = argparse.ArgumentParser()
parser.add_argument("binary", nargs="?", type=Path, default=Path("./vena"))
parser.add_argument("--stress", action="store_true", help="Exercise the rename/open race more often")
args = parser.parse_args()
binary = args.binary.resolve()
rotations, rounds = (150, 600) if args.stress else (12, 32)


def run(*args):
    return subprocess.run([binary, *args], text=True, timeout=12, capture_output=True)


def checked(*args):
    result = run(*args)
    assert result.returncode == 0, result
    return result.stdout.strip()


with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
    root = Path(tmp)
    db = root / "index.db"
    source = root / "service.go"
    fifo = root / "blocked.go"
    os.mkfifo(fifo)
    index = ["index", "--db", db, source]
    source.write_text("package p\nfunc F(){}\nfunc Old(){F()}")
    checked(*index)
    clients = []
    for _ in range(8):
        proc, timer, send, call = start_client(binary, db)
        stack.callback(close_client, proc, timer)
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        clients.append(call)
    pool = stack.enter_context(ThreadPoolExecutor(max_workers=16))

    def read_all():
        return list(pool.map(lambda client: client("F"), clients))

    old = clients[0]("F")
    assert old["results"] == [f"{source}:3 Old"]
    token = old["snapshot"]
    assert len(token) == 64 and read_all() == [old] * 8

    # A FIFO pauses the writer before commit, without production test hooks.
    writer = subprocess.Popen([binary, *index, fifo])
    try:
        deadline = time.monotonic() + 5
        while not Path(str(db) + ".next").exists():
            assert writer.poll() is None and time.monotonic() < deadline
            time.sleep(.01)
        assert read_all() == [old] * 8
        busy = run(*index)
        assert busy.returncode == 1 and "INDEX_BUSY" in busy.stderr and not busy.stdout, busy
    finally:
        writer.kill()
        writer.wait(timeout=5)
    assert read_all() == [old] * 8
    assert "reused=1" in checked(*index)
    assert not Path(str(db) + ".next").exists()
    assert clients[0]("F", snapshot=token) == old

    source.write_text("package p\nfunc F(){}\nfunc New(){F()}")
    assert clients[0]("F")["error"] == "STALE_INDEX"
    writes = [pool.submit(checked, *index) for _ in range(8)]
    stats = [f.result() for f in writes]
    assert stats.count("parsed=1 reused=0 removed=0") == 1, stats
    assert stats.count("parsed=0 reused=1 removed=0") == 7, stats
    new = clients[0]("F")
    assert new["results"] == [f"{source}:3 New"] and new["snapshot"] != token
    assert clients[1]("F", snapshot=token)["error"] == "STALE_CONTEXT"
    assert read_all() == [new] * 8
    checked("index", "--db", db, "--full", source)
    assert clients[0]("F", snapshot=new["snapshot"]) == new

    # Alternate two complete manifests while source contents remain fixed.
    other = root / "other.go"
    other.write_text("package p\nfunc Other(){F()}")
    checked(*index, other)
    both = clients[0]("F")
    assert both["results"] == [f"{other}:2 Other", f"{source}:3 New"]
    assert both["snapshot"] != new["snapshot"]

    def rotate():
        for _ in range(rotations):
            checked(*index)
            checked(*index, other)

    rotating = pool.submit(rotate)
    for _ in range(rounds):
        for result in read_all():
            assert result in (both, new), result
    rotating.result()
    assert read_all() == [both] * 8
    with sqlite3.connect(db) as reader:
        assert reader.execute("pragma integrity_check").fetchone() == ("ok",)

print("Eight readers, serialized writers, snapshot checks and SIGKILL recovery passed")


def continuous_readers(flag):
    """Keep independent CLI and MCP readers active until the last publication."""
    from threading import Barrier, Event
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp) / "checkout"
        cache = Path(tmp) / "cache"
        root.mkdir()
        cache.mkdir()
        (root / "a.go").write_text("package p\nfunc F(){}\nfunc A(){F()}")
        dest = cache if flag == "--cache" else cache / "index.db"

        def cli(*command):
            p = subprocess.run([binary, *command], cwd=root, capture_output=True,
                               text=True, timeout=10)
            assert p.returncode == 0, p
            return p.stdout.strip()

        cli("index", flag, dest, "a.go")
        ready = Barrier(13, timeout=10)
        done = Event()

        def reader(call):
            ready.wait()
            count = 0
            while not done.is_set() or not count:
                if call:
                    data = call("F")
                    assert data.get("results") == ["a.go:3 A"], data
                else:
                    assert cli("callers", "F", flag, dest) == "a.go:3 A"
                count += 1
            return count

        calls = []
        for _ in range(8):
            proc, timer, send, call = start_client(binary, dest, flag, root)
            stack.callback(close_client, proc, timer)
            send("initialize", 1, {"protocolVersion": "2025-11-25"})
            send("notifications/initialized")
            calls.append(call)
        with ThreadPoolExecutor(max_workers=12) as pool:
            reads = [pool.submit(reader, call) for call in calls + [None] * 4]
            try:
                ready.wait()
                file = next(cache.glob("*.db"))
                for _ in range(40):
                    # An unchanged refresh publishes nothing. The open file keeps
                    # its inode from being used again.
                    with open(file, "rb") as old:
                        cli("index", flag, dest, "--full", "a.go")
                        assert os.fstat(old.fileno()).st_ino != file.stat().st_ino
            finally:
                done.set()
            counts = [f.result() for f in reads]
            print(flag, "continuous MCP reads", sum(counts[:8]), "CLI reads", sum(counts[8:]))


for mode in ("--db", "--cache"):
    continuous_readers(mode)
