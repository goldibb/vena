"""Hand-labelled graph transitions, checked after reopen against a clean image."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from compact import graph_rows
from stdio_client import close_client, start_client

binary = Path(sys.argv[1]).resolve()


def index(folder, *args, status=0):
    proc = subprocess.run([binary, "index", "--cache", folder, *args], cwd=root,
                          text=True, capture_output=True, timeout=30)
    assert proc.returncode == status, proc
    return proc.stdout


def read(folder):
    with sqlite3.connect(next(folder.glob("*.db")).as_uri() + "?mode=ro", uri=True) as db:
        assert not list(db.execute("pragma foreign_key_check"))
        state = {name: sorted(rows, key=str) for name, rows in graph_rows(db).items()}
        db.row_factory = sqlite3.Row
        return state | {"meta": [dict(row) for row in db.execute("select * from graph_meta")]}


def check(*args, parsed=None):
    args = args or ("--discover",)
    stats = index(cache, *args)
    if parsed is not None:
        assert stats.startswith(f"parsed={parsed} "), stats
    actual = read(cache)
    fresh = Path(tempfile.mkdtemp(dir=base))
    index(fresh, "--full", *reversed(args))
    clean = read(fresh)
    for name in actual:
        if name == "meta":
            for key in ("format", "root", "manifest", "resolver"):
                assert actual[name][0][key] == clean[name][0][key], key
        else:
            assert actual[name] == clean[name], (name, actual[name], clean[name])
    return actual


def calls(state, path):
    return [d for d in state["decisions"] if d["path"] == path and d["relation"] == "call"]


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    root, cache = base / "root", base / "cache"
    root.mkdir()
    cache.mkdir()
    api, sibling = root / "api.ts", root / "api.tsx"
    source = 'import { save as put } from "./api"\nexport function run() { put() }\n'
    (root / "client.ts").write_text(source)
    (root / "exact.ts").write_text(source.replace("./api", "./api.ts"))
    api.write_text("export function save() {}")
    state = check()
    site, = [s for s in state["sites"] if s["path"] == "client.ts" and s["evidence"]["role"] == "call"]
    assert tuple(site["evidence"][key] for key in ("start", "stop", "line")) == (60, 63, 2)
    bound, = calls(state, "client.ts")
    assert bound["outcome"] == "bound"
    assert {"api.ts", "api.tsx"} <= {x["probe"] for x in state["lookups"] if x["path"] == "client.ts" and x["kind"] == "module"}
    assert all(d["alternatives"] == [] for d in state["decisions"] if d["outcome"] == "bound")
    symbols = {row["id"]: row for row in state["symbols"]}
    call_edge, = [e for e in state["edges"] if e["site"] == bound["site"]]
    binding, = [e for e in state["edges"] if e["site"] == bound["binding"] and e["relation"] == "import"]
    assert binding["target"] == call_edge["target"]
    # Each call names the import of its own file.
    for path in ("client.ts", "exact.ts"):
        used, = [s for s in state["sites"] if s["path"] == path and s["evidence"]["role"] == "import"]
        assert calls(state, path)[0]["binding"] == used["id"]
    assert symbols[call_edge["source"]]["name"] == "run"
    assert symbols[call_edge["target"]]["name"] == "save"
    assert symbols[call_edge["target"]]["path"] == "api.ts"
    proc, timer, send, call = start_client(binary, cache, "--cache", root)
    try:
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        old = call("save")["snapshot"]
        sibling.write_text("export function other() {}")
        assert call("save", snapshot=old)["error"] == "STALE_INDEX"
        state = check(parsed=1)
        assert call("save", snapshot=old)["error"] == "STALE_CONTEXT"
    finally:
        close_client(proc, timer)
    decision, = calls(state, "client.ts")
    assert (decision["outcome"], decision["reason"]) == ("ambiguous", "module")
    assert decision["alternatives"] == ["api.ts", "api.tsx"]
    assert calls(state, "exact.ts")[0]["outcome"] == "bound"
    assert not any(e["site"] == decision["site"] for e in state["edges"])
    probes = {r["key"] for r in state["streams"] if r["tag"] == "probe" and decision["site"] == "{path}:{start}:{stop}:{role}".format(**r)}
    assert {"m:api.ts", "m:api.tsx"} <= probes
    sibling.unlink()
    assert calls(check(parsed=0), "client.ts")[0]["outcome"] == "bound"
    api.unlink()
    assert calls(check(parsed=0), "client.ts")[0]["outcome"] == "missing"
    api.write_text("export function save() {}")
    restored = check(parsed=1)
    assert calls(restored, "client.ts")[0]["outcome"] == "bound"
    assert check(parsed=0)["meta"] == restored["meta"]
    stamp = api.stat().st_mtime_ns
    api.write_text("export function send() {}")
    os.utime(api, ns=(stamp, stamp))
    assert calls(check(parsed=1), "client.ts")[0]["outcome"] == "missing"
    api.write_text("function save() {}")
    assert calls(check(parsed=1), "client.ts")[0]["reason"] == "export"
    api.write_text("export function save() {}")
    assert check(parsed=1)["meta"][0]["token"] != restored["meta"][0]["token"]
    client = root / "client.ts"
    client.write_text(source.replace("./api", "pkg"))
    assert calls(check(), "client.ts")[0]["outcome"] == "unsupported"
    client.write_bytes(("//😀\r\n" + source).encode())
    valid = check()
    site, = [s for s in valid["sites"] if s["path"] == "client.ts" and s["evidence"]["role"] == "call"]
    assert tuple(site["evidence"][key] for key in ("start", "stop", "line")) == (68, 71, 3)
    db_path = next(cache.glob("*.db"))
    with sqlite3.connect(db_path) as db:
        last, start = db.execute("select max(site_id), start_byte from graph_sites join graph_files using (file_id) where path='client.ts'").fetchone()
        db.execute("update graph_sites set start_byte=3 where site_id=?", (last,))
    original = db_path.read_bytes()
    index(cache, "--discover", status=1)
    assert db_path.read_bytes() == original
    with sqlite3.connect(db_path) as db:
        db.execute("update graph_sites set start_byte=? where site_id=?", (start, last))
    client.write_text("function (")
    index(cache, "--discover", status=1)
    assert read(cache) == valid
    client.write_text(source)
    sibling.write_text("export function other() {}")
    rules = root / ".gitignore"
    rules.write_text("api.tsx\n")
    assert calls(check(), "client.ts")[0]["outcome"] == "bound"
    rules.write_text("*\n")
    empty = check()
    assert not any(rows for name, rows in empty.items() if name != "meta")
    assert calls(check("client.ts", "api.ts"), "client.ts")[0]["outcome"] == "bound"
    manual = subprocess.run([binary, "callers", "save", "--db", db_path], cwd=base, capture_output=True)
    assert manual.returncode == 1 and not manual.stdout
    for file in root.iterdir():
        file.unlink()

    for directory in ("a", "b"):
        (root / directory).mkdir()
        (root / directory / "f.go").write_text("package p\nfunc F() {}")
    g = root / "a/g.go"
    plain = "package p\nfunc G() { F(); F() }"
    g.write_text(plain)
    before = check()
    target, = [s["id"] for s in before["symbols"] if s["path"] == "a/f.go" and s["name"] == "F"]
    frames = [b"symbol-v1", b"go", b"a", b"p", b"a/f.go", b"", b"function", b"F", b""]
    assert target == b"".join(len(part).to_bytes(4, "big") + part for part in frames).hex()
    assert [e["target"] for e in before["edges"]] == [target, target]
    assert sorted(s["evidence"]["start"] for s in before["sites"]) == [21, 26]
    for spec, outcome in [('"fmt"', "bound"), ('F "fmt"', "unsupported"), ('. "fmt"', "unsupported")]:
        g.write_text(f'package p\nimport {spec}\nfunc G() {{ F() }}')
        assert [d["outcome"] for d in calls(check(), "a/g.go")] == [outcome]
    for spec, reason in [('"C"', "build"), ('"example.com/F"', "scope"), ('. "fmt"', "scope")]:
        g.write_text(f'package p\nimport {spec}\nfunc G() {{ F() }}')
        decision, = calls(check(), "a/g.go")
        assert (decision["outcome"], decision["reason"]) == ("unsupported", reason)
    g.write_text("\n" + plain)
    after = check(parsed=1)
    assert sorted(s["evidence"]["start"] for s in after["sites"]) == [22, 27]
    assert [s["id"] for s in before["symbols"]] == [s["id"] for s in after["symbols"]]
    for body, reason in [("G(F func()) { F() }", "parameter"),
                         ("G() { F := func() {}; F() }", "scope")]:
        g.write_text("package p\nfunc " + body)
        state = check()
        assert not state["edges"] and calls(state, "a/g.go")[0]["reason"] == reason
    g.write_text("package p\nfunc G() { x.F(); F() }")
    assert len(check()["edges"]) == 1
    g.write_text(plain)
    (root / "a/f.go").write_text("package p\nfunc H() {}")
    state = check()
    assert [d["outcome"] for d in calls(state, "a/g.go")] == ["missing", "missing"]
    assert target not in {s["id"] for s in state["symbols"]}

    (root / "card.tsx").write_text("export const Card = () => <div/>")
    view = root / "view.tsx"
    render = 'import { Card as C } from "./card"; export function View() { return <C /> }'
    view.write_text(render)
    assert sorted(e["relation"] for e in check()["edges"]) == ["import", "jsx", "module"]
    view.write_text(render.replace("<C />", "C()"))
    assert sorted(e["relation"] for e in check()["edges"]) == ["call", "import", "module"]
    view.write_text(render.replace("import", "import type"))
    assert [e["relation"] for e in check()["edges"]] == ["module"]
    type_binding = 'import type { Card as C } from "./card"; '
    view.write_text(type_binding + 'function C() {} function G(){ C() }')
    assert calls(check(), "view.tsx")[0]["outcome"] == "bound"
    view.write_text(type_binding + render)
    assert sorted(e["relation"] for e in check()["edges"]) == ["import", "jsx", "module", "module"]
    view.write_text(render + "; " + type_binding)
    assert sorted(e["relation"] for e in check()["edges"]) == ["import", "jsx", "module", "module"]
    view.write_text('import { Card as C } from "./card"; ' + render)
    duplicate = check()
    assert [e["relation"] for e in duplicate["edges"]] == ["module", "module"]
    assert [(d["outcome"], d["reason"]) for d in duplicate["decisions"] if d["path"] == "view.tsx" and d["relation"] != "module"] == [
        ("unsupported", "duplicate-import")] * 3
    overload = root / "overload.ts"
    overload.write_text("function F(x: number): void; function F(x: any) {} function G(){F(1)}")
    decision, = calls(check(), "overload.ts")
    assert (decision["outcome"], decision["reason"]) == ("unsupported", "prototype")
    overload.write_text("function F() {} function F() {} function G(){F()}")
    decision, = calls(check(), "overload.ts")
    assert decision["outcome"] == "ambiguous" and len(set(decision["alternatives"])) == 2
    overload.write_text("export function F(x: number): void; export function F(x: any) {}")
    view.write_text('import { F } from "./overload"; function G(){ F(1) }')
    decision, = calls(check(), "view.tsx")
    assert (decision["outcome"], decision["reason"]) == ("unsupported", "prototype")
    view.write_text(render)
    for later, expected in [("", "bound"), (", F = () => {}", "unsupported")]:
        overload.write_text("function F() {} function G(cb = () => F()" + later + ") { cb() }")
        state = check()
        callback, = [s for s in state["sites"] if s["path"] == "overload.ts" and s["evidence"]["callback"]]
        assert [d["outcome"] for d in calls(state, "overload.ts") if d["site"] == callback["id"]] == [expected]
    for parameter, expected in [(r"\u0046", "unsupported"), (r"\u{46}", "unsupported"), ("other", "bound")]:
        overload.write_text("function F() {} function G(" + parameter + ": () => void) { F() }")
        decision, = calls(check(), "overload.ts")
        assert decision["outcome"] == expected, decision
    for escaped in (r"\u0046", r"\u{46}"):
        overload.write_text(f"function {escaped}() {{}} function G(F: () => void) {{ {escaped}() }}")
        decision, = calls(check(), "overload.ts")
        assert (decision["outcome"], decision["reason"]) == ("unsupported", "scope")
        overload.write_text(f"export function {escaped}(x: number): void; export function F(x: any) {{}} function G() {{ F(1) }}")
        view.write_text('import { F } from "./overload"; function G(){ F(1) }')
        state = check()
        for path in ("overload.ts", "view.tsx"):
            decision, = calls(state, path)
            assert (decision["outcome"], decision["reason"]) == ("unsupported", "prototype"), decision
        assert not any(e["relation"] in ("import", "call") for e in state["edges"])
        overload.write_text(f"export function {escaped}() {{}} export function F() {{}}")
        decision, = calls(check(), "view.tsx")
        assert (decision["outcome"], decision["reason"]) == ("unsupported", "scope")
        overload.write_text("export function F() {}")
        view.write_text(f'import {{ F as {escaped} }} from "./overload"; function F() {{}} function G() {{ F() }}')
        decision, = calls(check(), "view.tsx")
        assert (decision["outcome"], decision["reason"]) == ("unsupported", "scope")
    for shadow in ("abstract class F {}", "class F {}", "enum F { A }", "function* F() {}", "with (cb)", ""):
        body = f"function G(cb: (arg: number) => void) {{ {shadow} {{ F() }} }}"
        overload.write_text("export function F() {} " + body)
        view.write_text('import { F } from "./overload"; ' + body)
        state = check()
        for path in ("overload.ts", "view.tsx"):
            decision, = calls(state, path)
            expected = ("unsupported", "scope") if shadow else ("bound", "export" if path == "view.tsx" else "declaration")
            assert (decision["outcome"], decision["reason"]) == expected, (shadow, path, decision)
            edges = [e for e in state["edges"] if e["site"] == decision["site"]]
            assert len(edges) == (0 if shadow else 1), (shadow, path, edges)
    view.write_text(render)
    overload.write_text("function arguments() {} function G() { arguments() }")
    state = check()
    decision, = calls(state, "overload.ts")
    assert (decision["outcome"], decision["reason"]) == ("unsupported", "scope"), decision
    assert not any(e["site"] == decision["site"] for e in state["edges"])
    legacy = subprocess.run([binary, "callers", "arguments", "overload.ts"], cwd=root,
                            text=True, capture_output=True, check=True)
    assert legacy.stdout == "overload.ts:1 G\n", legacy
    overload.write_text('function F() {} function G() { eval("var F = 1"); F() }')
    state = check()
    direct = calls(state, "overload.ts")
    assert [(d["outcome"], d["reason"]) for d in direct] == [("unsupported", "scope")] * 2
    assert not any(e["site"] in {d["site"] for d in direct} for e in state["edges"])
    for key, expected in [("""[eval("var F = () => 1; 'x'")]""", "unsupported"), ("plain", "bound")]:
        overload.write_text("function F() {} function G() { ({" + key + "() {}}); F() }")
        state = check()
        decision, = calls(state, "overload.ts")
        assert decision["outcome"] == expected, decision
        assert decision["reason"] == ("scope" if expected == "unsupported" else "declaration")
        assert any(e["site"] == decision["site"] for e in state["edges"]) == (expected == "bound")
    overload.unlink()
    for filename, expected in [("f_linux.generated.go", "unsupported"), ("f.generated.go", "bound")]:
        generated = root / "a" / filename
        generated.write_text("package p\nfunc F() {}")
        assert [d["outcome"] for d in calls(check(), "a/g.go")] == [expected, expected]
        generated.unlink()
    (root / "a/f_linux.go").write_text("package p\nfunc F() {}")
    assert [d["reason"] for d in calls(check(), "a/g.go")] == ["build", "build"]
    (root / "a/f.go").write_text("package p\nfunc F()")
    mixed = check("a/f_linux.go", "a/f.go", "a/g.go")
    assert [d["reason"] for d in calls(mixed, "a/g.go")] == ["build", "build"]
    (root / "a/f_linux.go").unlink()
    (root / "a/f.go").write_text('package p\nimport "C"\nfunc F() {}')
    assert [d["reason"] for d in calls(check(), "a/g.go")] == ["build", "build"]
    for header, expected in [("//+build linux", "unsupported"), ("//go:build linux", "unsupported"), ("", "bound")]:
        (root / "a/f.go").write_text(header + "\n\npackage p\n" + ("" if header else 'const label = "//go:build"\n') + "func F() {}")
        assert [d["outcome"] for d in calls(check(), "a/g.go")] == [expected, expected]
    previous = check()["meta"][0]
    with sqlite3.connect(db_path) as db:
        db.execute("update graph_meta set resolver='old'")
    refreshed = check(parsed=0)["meta"][0]
    assert refreshed["generation"] == previous["generation"] + 1
    assert refreshed["token"] != previous["token"]
    with sqlite3.connect(db_path) as db:
        db.execute("update graph_files set extractor='old' where path='view.tsx'")
    check(parsed=1)
    with sqlite3.connect(db_path) as db:
        db.execute("update graph_meta set root='foreign'")
    index(cache, "--discover", status=1)

    # One package (Go only), one function and enough parameters to fill
    # the original probe budget. Graph-only imports have a separate budget.
    for suffix, count, header, annotation in [
        ("ts", 8191, 'import type { T } from "./types"; function F(', ""),
        ("go", 13105, 'package p\nimport "fmt"\nfunc F(', " int"),
    ]:
        path = root / ("limit." + suffix)
        fresh_cache = Path(tempfile.mkdtemp(dir=base))
        params = ",".join(f"x{i}{annotation}" for i in range(count))
        for extra in ("", ",overflow" + annotation):
            path.write_text(header + params + extra + ") {}")
            for args in (["callers", "F", path], ["index", "--db", base / "manual.db", path],
                         ["index", "--cache", fresh_cache, path]):
                result = subprocess.run([binary, *args], cwd=root, capture_output=True, timeout=30)
                assert result.returncode == int(bool(extra)), result
print("Graph checks passed")
