"""Black-box stdio protocol test using only synthetic inputs."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Timer
import tempfile

binary = Path(sys.argv[1] if len(sys.argv) > 1 else "./vena").resolve()
def start_client(db):
    proc = subprocess.Popen([binary, "mcp", "--db", db], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    watchdog = Timer(60, proc.kill)
    watchdog.start()

    def send(method, ident=None, params=None):
        data = {"jsonrpc": "2.0", "method": method}
        if ident is not None:
            data["id"] = ident
        if params is not None:
            data["params"] = params
        proc.stdin.write(json.dumps(data).encode() + b"\n")
        proc.stdin.flush()
        if ident is not None:
            response = json.loads(proc.stdout.readline())
            assert response["id"] == ident, response
            return response

    def call(target):
        result = send("tools/call", 4, {"name": "vena_callers", "arguments": {"target": target}})["result"]
        data = json.loads(result["content"][0]["text"])
        assert data == result["structuredContent"]
        assert result["isError"] == ("error" in data)
        return data

    return proc, watchdog, send, call


def close_client(proc, watchdog):
    watchdog.cancel()
    proc.stdin.close()
    proc.wait(timeout=5)
    assert proc.returncode == 0 and not proc.stdout.read()


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    source = root / "service.go"
    source.write_text("package p\nfunc CreateProject() {}\n")
    caller = root / "caller.go"
    caller.write_text("package p\nfunc Handle() { CreateProject() }\n")
    db = root / "index.db"

    def refresh():
        subprocess.run([binary, "index", "--db", db, source, caller], check=True)

    refresh()
    proc, watchdog, send, call = start_client(db)
    try:
        assert "error" in send("tools/list", 0)
        init = send("initialize", 1, {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "probe", "version": "1"}})
        assert init["result"]["protocolVersion"] == "2025-11-25"
        assert send("initialize", 5, {"protocolVersion": "2025-11-25"})["error"]["code"] == -32600
        send("notifications/initialized")
        assert send("initialize", 6, {"protocolVersion": "2025-11-25"})["error"]["code"] == -32600
        tools = send("tools/list", "1")["result"]["tools"]
        assert [t["name"] for t in tools] == ["vena_callers"]
        created = call("CreateProject")
        assert created["coverage"] == "indexed manifest only"
        assert created["results"] == [f"{caller}:2 Handle"]
        source.write_text("package p\nfunc Renamed() {}\n")
        assert call("CreateProject")["error"] == "STALE_INDEX"
        refresh()
        assert call("CreateProject")["error"] == "TARGET_NOT_FOUND"
        assert call("Renamed")["results"] == []
        caller.write_text("package p\nfunc Renamed() {}\n")
        refresh()
        assert call("Renamed")["error"] == "AMBIGUOUS_TARGET"
        caller.unlink()
        assert call("Renamed")["error"] == "STALE_INDEX"
        db.unlink()
        assert call("Renamed")["error"] == "INDEX_UNAVAILABLE"
        assert not db.exists()
        assert send("unknown", 2)["error"]["code"] == -32601
        for args in [{}, {"target": ""}, {"target": "Renamed", "path": "/tmp"}]:
            assert send("tools/call", 3, {"name": "vena_callers", "arguments": args})["error"]["code"] == -32602
        for bad, code in [(b"{", -32700), (b'{"jsonrpc":"2.0","id":null,"method":"ping"}', -32600), (b"x"*65537, -32600)]:
            proc.stdin.write(bad + b"\n")
            proc.stdin.flush()
            assert json.loads(proc.stdout.readline())["error"]["code"] == code
        assert send("ping", 9)["result"] == {}
    finally:
        close_client(proc, watchdog)


def check_limits(root):
    case = root / "limits"
    case.mkdir()
    service = case / "service.go"
    service.write_text("package p\nfunc CreateProject() {}\n")
    db = case / "index.db"

    def write_callers(count, long_names=False):
        paths = []
        for i in range(count):
            path = case / f"caller{i:03}.go"
            owner = f"Handle{i:03}" + ("x" * 900 if long_names else "")
            path.write_text(f"package p\nfunc {owner}() {{ CreateProject() }}\n")
            paths.append(path)
        return paths

    def refresh(files):
        subprocess.run([binary, "index", "--db", db, service, *files], check=True, stdout=subprocess.DEVNULL)

    callers = write_callers(100)
    refresh(callers)
    proc, watchdog, send, call = start_client(db)
    try:
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        data = call("CreateProject")
        assert len(data["results"]) == 100
        assert data["coverage"] == "indexed manifest only"
        assert send("ping", 10)["result"] == {}

        # Exactly 100 hits still exceeds the serialized data byte cap with long owners.
        refresh(write_callers(100, long_names=True))
        assert call("CreateProject")["error"] == "RESULT_TOO_LARGE"
        assert send("ping", 11)["result"] == {}

        # The hit-count cap is independent of the serialized byte cap.
        callers = write_callers(100)
        extra = case / "caller100.go"
        extra.write_text("package p\nfunc Handle100() { CreateProject() }\n")
        refresh([*callers, extra])
        assert call("CreateProject")["error"] == "RESULT_TOO_LARGE"
        assert send("ping", 12)["result"] == {}
    finally:
        close_client(proc, watchdog)


def check_foreign(root):
    db = root / "foreign.db"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE notes(body TEXT)")
    connection.commit()
    connection.close()
    proc, watchdog, send, call = start_client(db)
    try:
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        assert call("CreateProject") == {"error": "INDEX_UNAVAILABLE"}
        assert send("ping", 20)["result"] == {}
    finally:
        close_client(proc, watchdog)


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    check_limits(root)
    check_foreign(root)

print("MCP acceptance checks passed")
