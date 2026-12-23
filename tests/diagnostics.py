#!/usr/bin/env python3
"""Black-box checks for Vena callers diagnostics and trace events."""

import json
import os
from pathlib import Path
import select
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace


ROOT_CANARY = "DiagRootCanary91c7"
PATH_CANARY = "diag_path_canary_91c7"
DB_CANARY = "diag_db_canary_91c7"
SOURCE_CANARY = "DiagSourceCanary91c7"
TARGET = "DiagTargetCanary91c7"
CALLER = "DiagCallerCanary91c7"
RENAMED = "DiagRenamedCanary91c7"
CANARIES = (ROOT_CANARY, PATH_CANARY, DB_CANARY, SOURCE_CANARY, TARGET, CALLER)
STATES = {"direct", "unchecked", "checked", "stale"}
MISSING = object()


def run_cli(binary, args, *, env=None, cwd=None):
    return subprocess.run(
        [str(binary), *(str(arg) for arg in args)],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        timeout=20,
    )


def clean_env(trace=None):
    env = os.environ.copy()
    env.pop("VENA_TRACE_DIR", None)
    if trace is not None:
        env["VENA_TRACE_DIR"] = str(trace)
    return env


def make_trace_dir(path):
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    assert stat.S_IMODE(path.stat().st_mode) == 0o700
    return path


def make_fixture(binary, root, name, *, index=True):
    root.mkdir(parents=True, exist_ok=True)
    case = root / f"{ROOT_CANARY}_{name}"
    case.mkdir()
    source = case / f"{PATH_CANARY}_service.go"
    caller = case / f"{PATH_CANARY}_caller.go"
    source.write_text(
        f"package diag\n\n// {SOURCE_CANARY}\nfunc {TARGET}() {{}}\n"
    )
    caller.write_text(f"package diag\nfunc {CALLER}() {{ {TARGET}() }}\n")
    db = root / f"{name}_{DB_CANARY}.db"
    fixture = SimpleNamespace(root=case, source=source, caller=caller, db=db)
    if index:
        refresh(binary=binary, fixture=fixture)
    return fixture


def refresh(*, binary, fixture):
    result = run_cli(
        binary,
        ["index", "--db", fixture.db, fixture.source, fixture.caller],
    )
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)


def json_objects(text):
    objects = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, dict):
            objects.append(value)
    return objects


def check_private(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
    for canary in CANARIES:
        assert canary not in encoded, f"diagnostic leaked canary {canary}: {encoded}"


def check_diag(value, *, entry_point, snapshot_state, outcome, result_count):
    assert isinstance(value, dict), value
    required = {
        "schema_version",
        "operation",
        "entry_point",
        "result_count",
        "snapshot_state",
        "outcome",
    }
    assert required <= value.keys(), (required - value.keys(), value)
    assert type(value["schema_version"]) is int and value["schema_version"] == 1
    assert value["operation"] == "callers"
    assert value["entry_point"] == entry_point
    assert type(value["result_count"]) is int and value["result_count"] >= 0
    assert value["result_count"] == result_count, value
    assert value["snapshot_state"] in STATES
    assert value["snapshot_state"] == snapshot_state, value
    assert isinstance(value["outcome"], str) and value["outcome"]
    assert value["outcome"] == outcome, value
    check_private(value)


def explained_cli(binary, args, *, expected_state):
    plain = run_cli(binary, args, env=clean_env())
    assert plain.returncode == 0, (plain.returncode, plain.stdout, plain.stderr)
    explained = run_cli(binary, [*args, "--explain"], env=clean_env())
    assert explained.returncode == plain.returncode, (
        explained.returncode,
        explained.stdout,
        explained.stderr,
    )
    assert explained.stdout == plain.stdout, (plain.stdout, explained.stdout)
    objects = json_objects(explained.stderr)
    assert len(objects) == 1, explained.stderr
    count = len([line for line in plain.stdout.splitlines() if line])
    check_diag(
        objects[0],
        entry_point="cli",
        snapshot_state=expected_state,
        outcome="ok",
        result_count=count,
    )
    return plain.stdout


def read_events(trace):
    events = []
    files = sorted(trace.glob("vena-*.jsonl"))
    for path in files:
        for line in path.read_text().splitlines():
            if line.strip():
                value = json.loads(line)
                assert isinstance(value, dict), (path, value)
                events.append(value)
    return files, events


class McpClient:
    def __init__(self, binary, db, *, env=None, cwd=None):
        self.proc = subprocess.Popen(
            [str(binary), "mcp", "--db", str(db)],
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.ident = 0

    def send(self, method, params=None, *, notification=False):
        message = {"jsonrpc": "2.0", "method": method}
        if not notification:
            self.ident += 1
            message["id"] = self.ident
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        if notification:
            return None
        ready, _, _ = select.select([self.proc.stdout], [], [], 15)
        assert ready, f"timed out waiting for {method}"
        line = self.proc.stdout.readline()
        assert line, f"MCP closed during {method}: {self.proc.stderr.read()}"
        return json.loads(line)

    def initialize(self):
        response = self.send(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "diagnostics-probe", "version": "1"},
            },
        )
        assert "result" in response, response
        self.send("notifications/initialized", notification=True)

    def call(self, target=TARGET, *, explain=MISSING):
        arguments = {"target": target}
        if explain is not MISSING:
            arguments["explain"] = explain
        return self.send(
            "tools/call",
            {"name": "vena_callers", "arguments": arguments},
        )

    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        self.proc.stdout.close()
        self.proc.stderr.close()

    def __enter__(self):
        self.initialize()
        return self

    def __exit__(self, *_):
        self.close()


def successful_data(response):
    assert "result" in response, response
    result = response["result"]
    assert result.get("isError") is False, result
    data = result.get("structuredContent")
    assert isinstance(data, dict) and "error" not in data, result
    return data


def test_cli_explain(binary, root):
    fixture = make_fixture(binary, root, "cli")
    direct_args = ["callers", TARGET, fixture.source, fixture.caller]
    explained_cli(binary, direct_args, expected_state="direct")
    db_args = ["callers", TARGET, "--db", fixture.db]
    explained_cli(binary, db_args, expected_state="unchecked")


def test_mcp_explain(binary, root):
    fixture = make_fixture(binary, root, "mcp-explain")
    with McpClient(binary, fixture.db) as client:
        plain = successful_data(client.call())
        false = successful_data(client.call(explain=False))
        assert false["results"] == plain["results"]
        explained = successful_data(client.call(explain=True))
        assert explained["results"] == plain["results"]
        diagnostics = explained.get("diagnostics")
        check_diag(
            diagnostics,
            entry_point="mcp",
            snapshot_state="checked",
            outcome="ok",
            result_count=len(explained["results"]),
        )
        rejected = client.call(explain=None)
        assert rejected.get("error", {}).get("code") == -32602, rejected


def test_cli_trace(binary, root):
    fixture = make_fixture(binary, root, "cli-trace")
    trace = make_trace_dir(root / "cli-trace-events")
    env = clean_env(trace)
    direct = run_cli(
        binary, ["callers", TARGET, fixture.source, fixture.caller], env=env, cwd=fixture.root
    )
    assert direct.returncode == 0, direct.stderr
    files, events = read_events(trace)
    assert len(files) == 1 and len(events) == 1, (files, events)
    check_diag(
        events[0],
        entry_point="cli",
        snapshot_state="direct",
        outcome="ok",
        result_count=1,
    )

    cached = run_cli(binary, ["callers", TARGET, "--db", fixture.db], env=env, cwd=fixture.root)
    assert cached.returncode == 0, cached.stderr
    files, events = read_events(trace)
    assert len(files) == 2 and len(events) == 2, (files, events)
    cached_events = [event for event in events if event.get("snapshot_state") == "unchecked"]
    assert len(cached_events) == 1, events
    check_diag(
        cached_events[0],
        entry_point="cli",
        snapshot_state="unchecked",
        outcome="ok",
        result_count=1,
    )


def test_mcp_trace_and_stale(binary, root):
    fixture = make_fixture(binary, root, "mcp-trace")
    trace = make_trace_dir(root / "mcp-trace-events")
    client = McpClient(binary, fixture.db, env=clean_env(trace), cwd=fixture.root)
    try:
        client.initialize()
        assert read_events(trace)[1] == [], "handshake emitted a trace event"
        success = successful_data(client.call())
        events = read_events(trace)[1]
        assert len(events) == 1, events
        check_diag(
            events[0],
            entry_point="mcp",
            snapshot_state="checked",
            outcome="ok",
            result_count=len(success["results"]),
        )
        fixture.source.write_text(
            fixture.source.read_text().replace(TARGET, RENAMED)
        )
        stale_response = client.call()
        assert "result" in stale_response, stale_response
        stale = stale_response["result"]
        assert stale.get("isError") is True, stale
        assert stale.get("structuredContent", {}).get("error") == "STALE_INDEX", stale
        events = read_events(trace)[1]
        assert len(events) == 2, events
        check_diag(
            events[1],
            entry_point="mcp",
            snapshot_state="stale",
            outcome="STALE_INDEX",
            result_count=0,
        )
    finally:
        client.close()
    assert len(read_events(trace)[1]) == 2, "shutdown emitted a trace event"


def test_trace_disabled(binary, root):
    fixture = make_fixture(binary, root, "disabled")
    isolated = root / "disabled-output"
    isolated.mkdir()
    env = clean_env()
    env["HOME"] = str(isolated)
    result = run_cli(
        binary,
        ["callers", TARGET, fixture.source, fixture.caller],
        env=env,
        cwd=isolated,
    )
    assert result.returncode == 0, result.stderr
    with McpClient(binary, fixture.db, env=env, cwd=isolated) as client:
        successful_data(client.call())
    assert not list(isolated.rglob("vena-*.jsonl")), "tracing was enabled by default"


def test_failed_trace_path(binary, root):
    case_root = root / "failed-trace"
    case_root.mkdir()
    fixture = make_fixture(binary, case_root, "fixture")
    plain = run_cli(
        binary, ["callers", TARGET, fixture.source, fixture.caller], env=clean_env()
    )
    assert plain.returncode == 0, plain.stderr
    bad_path = case_root / "not-a-directory"
    bad_path.write_text("sentinel")
    traced = run_cli(
        binary,
        ["callers", TARGET, fixture.source, fixture.caller],
        env=clean_env(bad_path),
    )
    assert traced.returncode == plain.returncode, (plain, traced)
    assert traced.stdout == plain.stdout, (plain.stdout, traced.stdout)
    assert bad_path.read_text() == "sentinel"
    assert not list(case_root.rglob("vena-*.jsonl"))


def test_concurrent_cli_trace(binary, root):
    fixture = make_fixture(binary, root, "concurrent")
    trace = make_trace_dir(root / "concurrent-events")
    env = clean_env(trace)
    command = [str(binary), "callers", TARGET, str(fixture.source), str(fixture.caller)]
    processes = []
    try:
        processes = [
            subprocess.Popen(
                command,
                env=env,
                cwd=fixture.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for _ in range(16)
        ]
        results = [process.communicate(timeout=20) for process in processes]
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.communicate()
    for process, (stdout, stderr) in zip(processes, results):
        assert process.returncode == 0, (process.returncode, stdout, stderr)
    assert len({stdout for stdout, _ in results}) == 1
    files, events = read_events(trace)
    assert len(files) == 16 and len(events) == 16, (len(files), len(events))
    for event in events:
        check_diag(
            event,
            entry_point="cli",
            snapshot_state="direct",
            outcome="ok",
            result_count=1,
        )


def tree_snapshot(root):
    snapshot = {}
    for path in [root, *root.rglob("*")]:
        relative = "." if path == root else str(path.relative_to(root))
        mode = stat.S_IMODE(path.lstat().st_mode)
        if path.is_dir():
            snapshot[relative] = ("directory", mode)
        else:
            snapshot[relative] = ("file", mode, path.read_bytes())
    return snapshot


def make_read_only(root):
    for path in sorted(root.rglob("*"), reverse=True):
        path.chmod(0o555 if path.is_dir() else 0o444)
    root.chmod(0o555)


def restore_modes(root):
    root.chmod(0o755)
    for path in root.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)


def test_read_only_source_tree(binary, root):
    fixture = make_fixture(binary, root, "read-only", index=False)
    trace = make_trace_dir(root / "read-only-events")
    env = clean_env(trace)
    try:
        make_read_only(fixture.root)
        before = tree_snapshot(fixture.root)
        refresh(binary=binary, fixture=fixture)
        assert tree_snapshot(fixture.root) == before, "index wrote to the source tree"
        direct = run_cli(
            binary,
            ["callers", TARGET, fixture.source, fixture.caller],
            env=env,
            cwd=fixture.root,
        )
        assert direct.returncode == 0, direct.stderr
        cached = run_cli(
            binary, ["callers", TARGET, "--db", fixture.db], env=env, cwd=fixture.root
        )
        assert cached.returncode == 0, cached.stderr
        with McpClient(binary, fixture.db, env=env, cwd=fixture.root) as client:
            successful_data(client.call())
        assert tree_snapshot(fixture.root) == before, "query wrote to the source tree"
        assert not list(fixture.root.rglob("vena-*.jsonl"))
    finally:
        restore_modes(fixture.root)


def test_old_token(binary, root):
    fixture = make_fixture(binary, root, "token")
    with McpClient(binary, fixture.db, env=clean_env(), cwd=fixture.root) as client:
        old = successful_data(client.call())["snapshot"]
        with fixture.caller.open("a") as out:
            out.write(f"func Extra() {{ {TARGET}() }}\n")
        refresh(binary=binary, fixture=fixture)
        response = client.send("tools/call", {"name": "vena_callers", "arguments": {
            "target": TARGET, "snapshot": old, "explain": True}})
        data = response["result"]["structuredContent"]
        assert data["error"] == "STALE_CONTEXT" and data["currentSnapshot"] != old
        assert data["diagnostics"]["candidates"] == 0, data
        assert successful_data(client.call(explain=True))["diagnostics"]["candidates"] == 2


def test_usage_trace(binary, root):
    logs = make_trace_dir(root / "usage")
    for args in [["callers", TARGET, "--cache", root / "missing"],
                 ["callers", TARGET, "--db", ""],
                 ["index", "--cache", root / "missing", "x.go"],
                 ["index", "--db", root / "unused.db", "--full"]]:
        p = run_cli(binary, [*args, "--explain"], env=clean_env(logs))
        assert p.returncode == 2 and not json_objects(p.stderr), p.stderr
    assert not list(logs.iterdir())


def test_invalidated_cache(binary, root):
    import shutil
    fixture = make_fixture(binary, root, "scope", index=False)
    cache = make_trace_dir(root / "scope-cache")
    other = make_fixture(binary, root, "foreign", index=False)
    def build(case):
        p = run_cli(binary, ["index", "--cache", cache, case.source], cwd=case.root)
        assert p.returncode == 0, p.stderr
    build(fixture)
    first, = cache.glob("*.db")
    build(other)
    second, = set(cache.glob("*.db")) - {first}
    shutil.copyfile(first, second)
    p = run_cli(binary, ["callers", TARGET, "--cache", cache, "--explain"], cwd=other.root)
    assert p.returncode == 1
    data = json_objects(p.stderr)[-1]
    assert data["snapshot_state"] == "stale" and data["outcome"] == "OUTSIDE_CHECKOUT", data


def test_checkout_alias(binary, root):
    fixture = make_fixture(binary, root, "alias", index=False)
    logs = make_trace_dir(fixture.root / "logs")
    alternate = fixture.root.with_name(fixture.root.name.swapcase())
    if not alternate.exists():
        alternate.symlink_to(fixture.root, target_is_directory=True)
    assert alternate.samefile(fixture.root)
    p = run_cli(binary, ["callers", TARGET, fixture.source, fixture.caller],
                env=clean_env(alternate / "logs"), cwd=fixture.root)
    assert p.returncode == 0 and not list(logs.iterdir()), p


def check_limit(binary, root, mcp):
    import resource

    def restrict_size():
        resource.setrlimit(resource.RLIMIT_FSIZE, (128, 128))

    fixture = make_fixture(binary, root, "limit")
    logs = make_trace_dir(root / "logs")
    requests = [
        dict(id=1, method="initialize", params=dict(protocolVersion="2025-11-25")),
        dict(method="notifications/initialized"),
        dict(id=3, method="tools/call", params=dict(name="vena_callers", arguments=dict(target=TARGET))),
        dict(id=4, method="ping"),
    ]
    data = "".join(json.dumps(dict(jsonrpc="2.0", **r)) + "\n" for r in requests)
    args = ["mcp", "--db", fixture.db] if mcp else ["callers", TARGET, "--db", fixture.db, "--explain"]
    p = subprocess.run([binary, *args], input=data, text=True, cwd=fixture.root,
                       env=clean_env(logs), capture_output=True, timeout=10,
                       preexec_fn=restrict_size)
    assert p.returncode == 0, (p.returncode, p.stdout, p.stderr)
    if mcp:
        messages = [json.loads(line) for line in p.stdout.splitlines()]
        assert [msg["id"] for msg in messages] == [1, 3, 4]
        assert not messages[1]["result"]["isError"]
    else:
        assert CALLER in p.stdout and json.loads(p.stderr.splitlines()[-1])["result_count"] == 1
    assert not any(path.stat().st_size for path in logs.iterdir())


def main():
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} BINARY", file=sys.stderr)
        return 2
    binary = Path(sys.argv[1]).resolve()
    if not binary.is_file():
        print(f"not a file: {binary}", file=sys.stderr)
        return 2
    tests = [
        ("old snapshot skips candidates", test_old_token),
        ("usage has no trace", test_usage_trace),
        ("invalidated cache", test_invalidated_cache),
        ("checkout identity", test_checkout_alias),
        ("CLI file limit", lambda b, r: check_limit(b, r / "cli", False)),
        ("MCP file limit", lambda b, r: check_limit(b, r / "mcp", True)),
        ("CLI explain", test_cli_explain),
        ("MCP explain and validation", test_mcp_explain),
        ("CLI trace schema and privacy", test_cli_trace),
        ("MCP trace, handshake and stale state", test_mcp_trace_and_stale),
        ("trace disabled by default", test_trace_disabled),
        ("failed trace path preserves results", test_failed_trace_path),
        ("16 simultaneous CLI traces", test_concurrent_cli_trace),
        ("read-only synthetic source tree", test_read_only_source_tree),
    ]
    failures = []
    with tempfile.TemporaryDirectory(prefix="vena-diagnostics-") as directory:
        root = Path(directory)
        for name, test in tests:
            try:
                test(binary, root)
            except Exception as error:
                failures.append(name)
                print(f"FAIL {name}: {type(error).__name__}: {error}", file=sys.stderr)
            else:
                print(f"PASS {name}")
    if failures:
        print(f"RED: {len(failures)} of {len(tests)} checks failed", file=sys.stderr)
        return 1
    print(f"GREEN: all {len(tests)} diagnostics checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
