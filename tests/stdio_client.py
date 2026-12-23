"""Synchronous stdio client shared by the synthetic probes."""
import json
import subprocess
from threading import Timer


def start_client(binary, db, flag="--db", cwd=None):
    proc = subprocess.Popen([binary, "mcp", flag, db], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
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

    def call(target, **extra):
        result = send("tools/call", 4, {"name": "vena_callers", "arguments": {"target": target, **extra}})["result"]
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
    proc.stdout.close()
