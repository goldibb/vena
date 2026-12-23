"""Synthetic checkout oracle. Compare every transition with a new database."""
import fcntl
import time
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

from stdio_client import start_client, close_client

binary = Path(sys.argv[1]).resolve()


def put(name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def run(*args, status=0):
    p = subprocess.run([binary, *args], cwd=root, text=True, capture_output=True,
                       timeout=20, env=dict(os.environ, VENA_TRACE_DIR=str(trace)))
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    return p


def facts(folder):
    with sqlite3.connect(next(folder.glob("*.db")).as_uri() + "?mode=ro", uri=True) as db:
        return [sorted(db.execute("SELECT * FROM vena_" + name))
                for name in ("files", "defs", "calls", "snapshot")]


def compare(names, stats):
    p = run("index", "--cache", cache, "--discover", "--explain")
    assert p.stdout.strip() == stats, p
    fresh = Path(tempfile.mkdtemp(dir=base))
    run("index", "--cache", fresh, "--full", "--discover")
    rows = facts(cache)
    assert rows == facts(fresh)
    assert {str(Path(row[0]).relative_to(root)) for row in rows[0]} == names, rows
    return json.loads(p.stderr.splitlines()[-1])


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    root, cache, trace = (base / x for x in ("tree", "cache", "trace"))
    for folder in root, cache, trace:
        folder.mkdir(mode=0o700)
    (base / ".gitignore").write_text("*\n")
    (base / "outside.go").write_text("invalid")
    put(".gitignore", "*.ts\n!api.ts\ndrop/\n!drop/bad.go\n")
    put("web/.gitignore", "!ok.ts\n")
    for excluded in ("drop/bad.go", ".git/config.go", "vendor/bad.go", "node_modules/bad.tsx",
                     "other/.git", "other/bad.go", "ignored.ts", "secrets.tsx", ".env.go"):
        put(excluded, "invalid")
    (root / "link.go").symlink_to(base / "outside.go")
    (root / "escape").symlink_to(base)
    os.mkfifo(root / "pipe.go")
    (root / "binary.go").write_bytes(b"\0")
    put("large.go", "x" * (1024 * 1024 + 1))
    put("a/api.go", "package p\nfunc Target() {}\n")
    put("a/use.go", "package p\nfunc Use() { Target() }\n")
    put("b/use.go", "package p\nfunc Foreign() { Target() }\n")
    put("a/ext_test.go", "package p_test\nfunc External() { Target() }\n")
    put("web/ok.ts", "export function ok() {}")
    put("web/main.tsx", "export const View = () => <div/>")
    names = {"a/api.go", "a/use.go", "a/ext_test.go", "b/use.go", "web/ok.ts", "web/main.tsx"}
    before = set(root.rglob("*"))
    diag = compare(names, "parsed=6 reused=0 removed=0")
    assert before == set(root.rglob("*"))
    for reason in ("ignored", "dependency", "repository", "secret", "unsafe", "binary", "oversized"):
        assert diag["skip_" + reason] > 0, diag
    assert run("callers", "Target", "--cache", cache).stdout == "a/use.go:2 Use\n"
    query = run("callers", "Target", "--cache", cache, "--explain")
    counters = json.loads(query.stderr.splitlines()[-1])
    assert counters["candidates"] == 3 and counters["excluded"] == 2, counters
    proc, timer, send, call = start_client(binary, cache, "--cache", root)
    try:
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        old = call("Target")["snapshot"]
        compare(names, "parsed=0 reused=6 removed=0")
        assert call("Target")["snapshot"] == old
        put("new.go", "package q\n")
        assert call("Target")["error"] == "STALE_INDEX"
        names.add("new.go")
        compare(names, "parsed=1 reused=6 removed=0")
        assert call("Target", snapshot=old)["error"] == "STALE_CONTEXT"
        put("new.go", "package r\n")
        compare(names, "parsed=1 reused=6 removed=0")
        (root / "new.go").rename(root / "renamed.go")
        names.remove("new.go")
        names.add("renamed.go")
        compare(names, "parsed=1 reused=6 removed=1")
        (root / "renamed.go").unlink()
        names.remove("renamed.go")
        compare(names, "parsed=0 reused=6 removed=1")
        put("web/.gitignore", "")
        assert call("Target")["error"] == "STALE_INDEX"
        names.remove("web/ok.ts")
        compare(names, "parsed=0 reused=5 removed=1")
        previous = facts(cache)
        # A failed scan must not publish a partial replacement.
        unreadable = root / "a/api.go"
        if os.getuid() != 0:
            unreadable.chmod(0)
            try:
                failure = run("index", "--cache", cache, "--discover", "--explain", status=1)
                assert json.loads(failure.stderr.splitlines()[-1])["outcome"] == "DISCOVERY_FAILED"
                assert call("Target")["error"] == "STALE_INDEX"
                assert facts(cache) == previous
            finally:
                unreadable.chmod(0o600)
        (root / "a").rename(root / "vendor/saved")
        (root / "a").symlink_to(base)
        assert call("Target")["error"] == "STALE_INDEX"
        (root / "a").unlink()
        (root / "vendor/saved").rename(root / "a")
        (root / "a/.gitignore").symlink_to(base / "outside.go")
        run("index", "--cache", cache, "--discover", status=1)
        assert facts(cache) == previous
        (root / "a/.gitignore").unlink()
        put("broken.go", "invalid")
        run("index", "--cache", cache, "--discover", status=1)
        assert facts(cache) == previous
        (root / "broken.go").unlink()
        alias = root / ".GitIgnore"
        (root / ".gitignore").rename(alias)
        if (root / ".gitignore").exists():
            # The filesystem resolves this alias even though readdir preserves case.
            assert "error" not in call("Target")
            compare(names, "parsed=0 reused=5 removed=0")
            nested = root / "web/.GitIgnore"
            (root / "web/.gitignore").rename(nested)
            nested.write_text("!ok.ts\n")
            assert call("Target")["error"] == "STALE_INDEX"
            nested.unlink()
            nested.symlink_to(base / "outside.go")
            run("index", "--cache", cache, "--discover", status=1)
            nested.unlink()
            alias.unlink()
            alias.symlink_to(base / "outside.go")
            run("index", "--cache", cache, "--discover", status=1)
            assert facts(cache) == previous
        alias.unlink()
        put(".gitignore", "*.ts\ndrop/\n")
        with next(cache.glob("*.lock")).open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            writer = subprocess.Popen([binary, "index", "--cache", cache, "--discover"],
                                      cwd=root, stdout=subprocess.PIPE, text=True)
            time.sleep(0.2)
            assert writer.poll() is None
            put(".gitignore", "*\n")
            fcntl.flock(lock, fcntl.LOCK_UN)
            output, _ = writer.communicate(timeout=10)
            assert writer.returncode == 0 and output == "parsed=0 reused=0 removed=5\n", output
        compare(set(), "parsed=0 reused=0 removed=0")
        put(".gitignore", "*.ts\ndrop/\n")
        put("a/x\ny.go", "package p\nfunc Strange() { Target() }\n")
        run("index", "--cache", cache, "--discover")
        hits = run("callers", "Target", "--cache", cache).stdout.splitlines()
        assert len(hits) == 2 and json.loads(hits[1]) == "a/x\ny.go:2 Strange", hits
        put("a/x\ny.go", "invalid")
        failed = run("index", "--cache", cache, "--discover", "--explain", status=1)
        assert len(failed.stderr.splitlines()) == 2, failed.stderr
        assert json.loads(failed.stderr.splitlines()[-1])["outcome"] == "EXTRACTION_FAILED"
        run("index", "--cache", cache, "a/api.go")
        assert "error" not in call("Target")
    finally:
        close_client(proc, timer)
    run("index", "--db", "bad.db", "--discover", status=2)
    assert not (root / "bad.db").exists()
    run("index", "--cache", root, "--discover", status=2)
    run("index", "--cache", cache, "--discover", "a/api.go", status=2)
    assert list(trace.glob("*.jsonl"))
    for path in trace.glob("*.jsonl"):
        for word in ("Target", "secrets.tsx", "api.go", str(root)):
            assert word not in path.read_text()

    root = base / "readonly"
    root.mkdir()
    cache = base / "second"
    cache.mkdir()
    rules = "\ufeffbuild/**\n!build/keep.ts\n!secrets.tsx\n!.env.go\n!vendor/\n"
    ignore = put(".gitignore", rules)
    put("build/keep.ts", "export function keep() {}")
    put("view.tsx", 'import { keep } from "./build/keep";\nexport function View() { keep() }')
    for invalid in ("build/no.go", "vendor/no.go", "secrets.tsx", ".env.go"):
        put(invalid, "invalid")
    os.link(base / "outside.go", root / "hard.go")
    (root / "bytes.go").write_bytes(b"\xff")
    names = {"view.tsx", "build/keep.ts"}
    original = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    directories = [root, root / "vendor", root / "build"]
    try:
        for path in original:
            path.chmod(0o444)
        for directory in directories:
            directory.chmod(0o555)
        diag = compare(names, "parsed=2 reused=0 removed=0")
        assert diag["skip_binary"] == diag["skip_unsafe"] == diag["skip_dependency"] == 1
        assert diag["skip_secret"] == 2
        assert run("callers", "keep", "--cache", cache).stdout == "view.tsx:2 View\n"
        assert original == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    finally:
        for directory in directories:
            directory.chmod(0o755)
        for path in original:
            path.chmod(0o644)
    db = next(cache.glob("*.db"))
    run("callers", "keep", "--db", db, status=1)
    proc, timer, send, call = start_client(binary, db, "--db", root)
    try:
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        assert call("keep")["error"] == "STALE_INDEX"
    finally:
        close_client(proc, timer)
    snapshot = facts(cache)
    ignore.write_text(rules + "# no effective change\n")
    compare(names, "parsed=0 reused=2 removed=0")
    assert facts(cache) == snapshot
    for bad in (b"\xff", b"\0", b"#" * (1048576 + 1)):
        ignore.write_bytes(bad)
        run("index", "--cache", cache, "--discover", status=1)
        assert facts(cache) == snapshot
    ignore.unlink()
    os.link(base / "outside.go", ignore)
    run("index", "--cache", cache, "--discover", status=1)
    assert facts(cache) == snapshot
    ignore.unlink()
    ignore.mkdir()
    run("index", "--cache", cache, "--discover", status=1)
    assert facts(cache) == snapshot
    ignore.rmdir()
    ignore.write_text(rules)
    run("index", "--cache", cache, *sorted(names))
    assert facts(cache)[-1] != snapshot[-1]
    compare(names, "parsed=0 reused=2 removed=0")
    assert facts(cache) == snapshot
print("Discovery checks passed")
