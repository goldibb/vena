"""Read back synthetic adapter publications with an independent SQLite client."""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()


def refresh(folder, *flags, status=0, timeout=30):
    proc = subprocess.run([binary, "index", "--cache", folder, *flags, "--discover"],
                          cwd=root, capture_output=True, text=True, timeout=timeout)
    assert proc.returncode == status, proc
    return proc.stdout


def image(folder):
    with sqlite3.connect(next(folder.glob("*.db")).as_uri() + "?mode=ro", uri=True) as db:
        return {name: sorted(db.execute("SELECT * FROM graph_" + name))
                for name in ("streams", "preparation", "coverage", "seals", "symbols", "files")}


def check(parsed):
    assert refresh(cache).startswith(f"parsed={parsed} ")
    fresh = Path(tempfile.mkdtemp(dir=base))
    refresh(fresh, "--full")
    actual = image(cache)
    assert actual == image(fresh)
    return actual


with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    root, cache = base / "src", base / "cache"
    root.mkdir()
    cache.mkdir()
    go = root / "f.go"
    go.write_text("package p\nfunc Ż(\n x int,\n) int { return x }\nfunc ż() {}")
    web = root / "web.ts"
    web.write_text("export const f = (x: number) => x + 1;\n"
                   "function G() {\n f();\n f(); /* first\n last */\n missing();\n}\n"
                   "export default function D() {}")
    (root / "u.ts").write_text('import { f } from "./web"; function U() { f() }')
    result = check(3)
    assert check(0) == result
    db_path = next(cache.glob("*.db"))
    names = {name: key for key, path, name, kind, _ in result["symbols"] if kind == "function"}
    files = {path: json.loads(raw) for path, _, _, raw in result["files"]}
    upper, lower = files["f.go"]["declarations"]
    assert (upper["extent"], upper["signature_end"], upper["exposure"]) == (10, 32, "export")
    assert lower["exposure"] == "local"
    arrow, caller, default = files["web.ts"]["declarations"]
    assert (arrow["extent"], arrow["signature_end"], arrow["body"], arrow["body_end"]) == (13, 31, 32, 37)
    assert default["exposure"] == "default"
    first, second, miss = files["web.ts"]["sites"]
    assert web.read_bytes()[first["line_start"]:first["line_end"]] == b" f();\n"
    assert second["line_end"] == 0
    rows = [json.loads(entry) for _, entry in result["streams"]]
    keys = ("tag", "endpoint", "path", "start", "stop", "role", "relation", "site", "source", "target")
    tuples = [tuple(row[k] for k in keys) for row in rows]
    assert tuples == sorted(set(tuples))
    assert [r["path"] for r in rows if r["tag"] == "incoming" and r["endpoint"] == names["f"]] == [
        "u.ts", "web.ts", "web.ts"]
    assert [r["start"] for r in rows if r["tag"] == "probe"] == [miss["start"]]
    summary = json.loads(dict(result["coverage"])[names["G"]])
    assert summary["outgoing"]["missing"] == 1 and summary["partial"]
    counts = json.loads(result["preparation"][0][1])
    assert counts["declarations"] == 6 and counts["decisions"] == 6
    assert counts["entries"] == len(rows) and 0 < counts["largest"] < counts["bytes"]
    with sqlite3.connect(db_path) as db:
        db.execute("DROP INDEX graph_stream_unique")
        db.execute("CREATE INDEX graph_stream_unique ON graph_streams(entry)")
    assert check(3) == result
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE graph_meta SET format='vena-graph-v1'")
        for table in ("streams", "preparation", "coverage", "seals"):
            db.execute("DROP TABLE graph_" + table)
    assert check(3) == result
    with sqlite3.connect(db_path) as db:
        raw, = db.execute("SELECT facts FROM graph_files WHERE path='web.ts'").fetchone()
        damaged = json.loads(raw)
        damaged["declarations"][0]["signature_end"] = 37
        db.execute("UPDATE graph_files SET facts=? WHERE path='web.ts'", (json.dumps(damaged),))
    original = db_path.read_bytes()
    refresh(cache, status=1)
    assert original == db_path.read_bytes()
    refresh(cache, "--full")
    assert image(cache) == result
    web.write_text("export function other() {}")
    changed = check(1)
    assert all(json.loads(row)["tag"] != "incoming" for _, row in changed["streams"])
    assert any(json.loads(row)["tag"] == "probe" for _, row in changed["streams"])

# A header scan that restarts per comment needs close to a minute here.
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp).resolve()
    root, cache = base / "src", base / "cache"
    root.mkdir()
    cache.mkdir()
    comments = "/**/" * 64000
    (root / "f.go").write_text("package p\nfunc F()" + comments + "{}")
    (root / "web.ts").write_text("function f()" + comments + "{}\nconst g = () =>" + comments + "1")
    refresh(cache, timeout=10)
    ends = {(path, d["name"]): d["signature_end"] - d["extent"]
            for path, _, _, raw in image(cache)["files"] for d in json.loads(raw)["declarations"]}
    assert ends == {("f.go", "F"): 8, ("web.ts", "f"): 12, ("web.ts", "g"): 9}
print("Graph extension checks passed")
