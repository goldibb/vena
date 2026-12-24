"""Independent scoped graph CLI oracle. Run with python3 tests/search.py ./vena."""
import errno
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

binary = Path(sys.argv[1]).resolve()


def run(*args, status=0):
    p = subprocess.run([binary, *args], cwd=root, capture_output=True, timeout=30)
    assert p.returncode in (status if isinstance(status, tuple) else (status,)), p
    if status == 2:
        assert not p.stdout and b"usage:" in p.stderr
    return p


def index(*paths, status=0):
    run("index", "--cache", cache, *(paths or ["--discover"]), status=status)


def query(verb, name, *flags, error=None):
    status = 0 if not error else 3 if error in ("TARGET_NOT_FOUND", "AMBIGUOUS_TARGET") else 1 if error == "RESULT_TOO_LARGE" else 4
    p = run(verb, name, "--cache", cache, "--json", *flags, status=status)
    assert not p.stderr and p.stdout.endswith(b"\n") and p.stdout.count(b"\n") == 1
    assert len(p.stdout) <= 60001
    data = json.loads(p.stdout)
    assert data["schema"] == 1 and data["warnings"] == ["FUNCTIONS_ONLY"] and data["coverage"] == "partial"
    if error:
        assert data["error"]["code"] == error and not data["results"] and data["nextOffset"] is None, data
    else:
        assert data["error"] is None
    if status in (1, 4):
        assert data["snapshot"] is None
        assert data["freshness"] == ("stale" if error == "STALE_INDEX" else "unchecked")
    else:
        assert len(data["snapshot"]) == 64
        assert data["freshness"] == ("unchecked" if "--snapshot-only" in flags else "checked")
    return data


def update_manifest(con):
    # Recompute the publisher hashes so that only the rule under test can refuse.
    def compact(value):
        return json.dumps(value, separators=(",", ":"))
    entries = [compact(row) for row in con.execute("select path,digest,extractor from graph_files")]
    entries.append(con.execute("select format from vena_meta").fetchone()[0])
    manifest = hashlib.sha256(compact(sorted(entries)).encode()).hexdigest()
    instance, generation, resolver = con.execute("select instance,generation,resolver from graph_meta").fetchone()
    token = hashlib.sha256(f"{instance}:{generation}:{manifest}:{resolver}".encode()).hexdigest()
    con.execute("update graph_meta set manifest=?,token=?", (manifest, token))


def write(files):
    for name, source in files.items():
        (root / name).write_bytes(source.encode())


def paths(rows):
    return [r["path"] for r in rows]


def lookup_and_refresh():
    files = {"a.ts": "export function save() {}", "b.tsx": "function save() {}"}
    write(files)
    index()
    db = next(cache.glob("*.db"))
    with sqlite3.connect(db) as con:
        resolver, token = con.execute("select resolver, token from graph_meta").fetchone()
        legacy, = con.execute("select token from vena_snapshot").fetchone()
        assert resolver == "syntax-v2" and token != legacy
        assert con.execute("select count(*) from graph_symbols where kind='function'").fetchone() == (2,)
    con.execute("begin exclusive")
    query("search", "save", error="INDEX_BUSY")
    con.rollback()
    con.close()
    for args in [("--db", db), ("--cache", root), ("--cache", b"\xff"), ("--cache", cache, "--offset", "0")]:
        run("symbol", "save", *args, "--json", status=2)
    # A case-insensitive volume reaches the checkout through another spelling.
    (root/"inside").mkdir()
    if (base/"ROOT").exists():
        run("symbol", "save", "--cache", base/"ROOT"/"inside", status=2)
    (root/"inside").rmdir()
    page = query("search", "save", "--limit", "1", "--offset", "0")
    assert page["snapshot"] == token and paths(page["results"]) == ["a.ts"]
    assert page["omitted"] == page["nextOffset"] == 1
    choices = query("symbol", "save", error="AMBIGUOUS_TARGET")["error"]["choices"]
    assert paths(choices) == ["a.ts", "b.tsx"]
    image = db.read_bytes()
    for mutation in ("delete from graph_symbols", "update graph_symbols set name='other'"):
        with sqlite3.connect(db) as con:
            assert con.execute(mutation+" where path='b.tsx' and name='save'").rowcount == 1
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "save", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    with sqlite3.connect(db) as con:
        con.execute("update graph_files set facts=json_set(facts,'$.conditional',json('true')) where path='b.tsx'")
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "save", mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    expected = dict(id="id:0000000973796d626f6c2d76310000000374737800000005622e7473780000000000000005622e747378000000000000000866756e6374696f6e000000047361766500000000",
                    name="save", kind="function", language="tsx", path="b.tsx", package="", conditional=False,
                    visibility="local", line=1, nameSpan=[9, 13], declarationSpan=[0, 18], bodySpan=[16, 18])
    assert choices[1] == expected
    assert query("symbol", expected["id"], "--snapshot", token)["results"] == [expected]
    query("search", "save", "--snapshot", legacy, error="STALE_CONTEXT")
    stale = run("search", "save", "--cache", cache, "--snapshot", legacy, status=4)
    assert not stale.stdout and ("currentSnapshot="+token).encode() in stale.stderr
    files.update({"c.ts": "function save(x: string): string;\nfunction save(x: string) { return x }",
                  "d.ts": "export const saveAs = () => 1", "e_linux.go": "package p\nfunc save() {}",
                  "f.ts": "// 😀\r\nexport function café() {}", "g.ts": "function Save() {} function unsaved() {}",
                  "h.ts": "import { save as put } from './a'; class Box { save() {} } function outer(){ function inner() {} put() }"})
    write(files)
    pin = ("--snapshot", token)
    query("search", "save", *pin, "--offset", "1", error="STALE_INDEX")
    assert query("search", "save", *pin, "--snapshot-only")["results"] == choices
    index()
    token = query("search", "save", *pin, error="STALE_CONTEXT")["error"]["currentSnapshot"]
    pin = ("--snapshot", token)
    rows = query("search", "sav", *pin)["results"]
    assert paths(rows) == ["a.ts", "b.tsx", "c.ts", "c.ts", "e_linux.go", "d.ts"]
    for offset in (0, 2, 4, 6, 99, 2147483647):
        page = query("search", "save", "--offset", str(offset), *pin, "--limit", "2")
        assert page["results"] == rows[offset:offset+2] and page["omitted"] == max(0, 4-offset)
        assert page["nextOffset"] == (offset+2 if offset < 4 else None)
    assert query("symbol", "save", error="AMBIGUOUS_TARGET")["error"]["choices"] == rows[:5]
    for row in rows:
        assert query("symbol", row["id"], *pin)["results"] == [row]
    assert rows[2]["id"].endswith("@9") and rows[3]["id"].endswith("@43")
    assert rows[2]["bodySpan"] is None and rows[3]["bodySpan"] == [59, 71]
    assert rows[4]["conditional"] and rows[4]["package"] == "p" and rows[4]["nameSpan"] == [15, 19]
    for name, spans in [("saveAs", [[13, 19], [13, 29], [22, 29]]), ("café", [[25, 30], [16, 35], [33, 35]])]:
        hit, = query("symbol", name)["results"]
        assert hit["line"] == (2 if name == "café" else 1)
        assert [hit[k+"Span"] for k in ("name", "declaration", "body")] == spans
    assert paths(query("symbol", "outer")["results"]) == ["h.ts"]
    for name in ("ave", "%", "s_", "'", "cafe\u0301", "put", "inner", "Box", "é"*128):
        assert not query("search", name)["results"]
    assert paths(query("search", "Save")["results"]) == ["g.ts"]
    con = sqlite3.connect(db)
    module, = con.execute("select id from graph_symbols where kind='module' limit 1").fetchone()
    con.close()
    for name in ("sav", "id:00", "id:"+module):
        query("symbol", name, error="TARGET_NOT_FOUND")
    for name in (b"\xff", "", "--x", "a b", "a\x7f", "é"*129, "id:", "id:aa@01", "id:ff@-1", "id:aa@4294967296", "id:AAA", "id:"+"ab"*16385):
        run("symbol", name, "--cache", cache, "--json", status=2)
    for flags in [("--limit", x) for x in ("0", "101", "1.5")] + [
            ("--offset", "1"), ("--offset", "2147483648", *pin), ("--snapshot", "A"*64),
            ("--json",), ("--strict", "--snapshot-only"), ("--explain",), ("--root", ".")]:
        run("search", "x", "--cache", cache, "--json", *flags, status=2)
    run("symbol", "x", "--cache", cache, "--limit", "1", status=2)
    ambiguity = run("symbol", "save", "--cache", cache, status=3)
    assert not ambiguity.stdout and b"AMBIGUOUS_TARGET" in ambiguity.stderr and b"a.ts:1 save" in ambiguity.stderr
    assert b"b.tsx:1 save function id:" in run("search", "save", "--cache", cache).stdout
    index()
    query("search", "save", *pin)
    check_corrupt_declarations(db, rows)
    stamp = (root/"a.ts").stat().st_mtime_ns
    write({"a.ts": files["a.ts"].replace("save", "Save")})
    os.utime(root/"a.ts", ns=(stamp, stamp))
    query("symbol", "missing", "--snapshot", legacy, error="STALE_INDEX")
    write({k: "\n"+files[k] for k in ("a.ts", "c.ts")})
    index()
    query("symbol", rows[2]["id"], *pin, error="STALE_CONTEXT")
    query("symbol", rows[2]["id"], error="TARGET_NOT_FOUND")
    changed = query("search", "save")["results"]
    assert changed[0]["id"] == rows[0]["id"] and changed[0]["line"] == 2
    assert changed[2]["id"].endswith("@10") and changed[3]["id"].endswith("@44")
    write({"a.ts": "function ("})
    index(status=1)
    assert query("search", "save", "--snapshot-only")["results"] == changed
    write(files)
    index()
    assert query("search", "save")["snapshot"] != token
    check_missing_and_replaced_source(files["a.ts"])
    index("--full", *reversed(files))
    write({"new.ts": "function save() {}"})
    assert query("search", "save")["results"] == rows
    check_missing_and_replaced_source(files["a.ts"])
    for f in root.iterdir():
        f.unlink()
    index()
    assert not query("search", "save")["results"]
    query("symbol", "save", error="TARGET_NOT_FOUND")


def check_missing_and_replaced_source(source):
    path = root/"a.ts"
    path.unlink()
    query("search", "save", error="STALE_INDEX")
    query("symbol", "save", error="STALE_INDEX")
    stale = run("search", "save", "--cache", cache, status=4)
    assert not stale.stdout and b"STALE_INDEX" in stale.stderr and b"freshness=stale" in stale.stderr
    # Neither target adds a discoverable file. Both contain the original bytes.
    for target in (root/"copy.txt", base/"outside"):
        target.write_text(source)
        path.symlink_to(target)
        query("search", "save", error="STALE_INDEX")
        query("symbol", "save", error="STALE_INDEX")
        path.unlink()
        target.unlink()
    path.write_text(source)
    assert query("search", "save")["results"][0]["path"] == "a.ts"


def check_corrupt_declarations(db, rows):
    # Valid JSON and syntactically valid IDs can still contradict FileFacts.
    image = db.read_bytes()
    for sql in (
        "update graph_symbols set declaration=json_set(declaration,'$.line',999) where name='save' and path='a.ts'",
        "update graph_symbols set declaration=json_set(declaration,'$.visibility','invalid') where name='save' and path='a.ts'",
        "update graph_symbols set id=id||'@16' where path='a.ts' and name='save'",
        "update graph_symbols set id=substr(id,1,length(id)-2) where path='c.ts' and id like '%@9'",
    ):
        with sqlite3.connect(db) as con:
            assert con.execute(sql).rowcount == 1
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "save", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # The renamed row keeps its count and place in the prefix page.
    with sqlite3.connect(db) as con:
        assert con.execute("update graph_symbols set name='saveAt' where name='saveAs'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "sav", mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    # Change both stored copies, leaving strict source bytes as the independent oracle.
    accent, = query("symbol", "café")["results"]
    with sqlite3.connect(db) as con:
        con.execute("update graph_symbols set declaration=json_set(declaration,'$.start',24,'$.stop',29) where name='café'")
        con.execute("update graph_files set facts=json_set(facts,'$.declarations[0].start',24,'$.declarations[0].stop',29) where path='f.ts'")
    con.close()
    for target in ("café", accent["id"]):
        query("symbol", target, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    with sqlite3.connect(db) as con:
        con.execute("update graph_files set facts=json_set(facts,'$.conditional',json('false')) where path='e_linux.go'")
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", rows[4]["id"], mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)


def inventory_and_safe_reads():
    write({"empty.ts": "// no declarations", "helper.ts": "function helper() {}"})
    index()
    assert paths(query("symbol", "helper")["results"]) == ["helper.ts"]
    db = next(cache.glob("*.db"))
    image = db.read_bytes()
    # Valid JSON bytes stored as a BLOB still violate the TEXT contract.
    blob = b'{"pkg":"","conditional":false,"declarations":[],"sites":[]}'
    for broken in (blob, '{"pkg":"","conditional":false,"declarations":[', None, "{}", '{"pkg":"","conditional":false,"declarations":null}',
                   '{"pkg":"","conditional":false,"declarations":{}}'):
        with sqlite3.connect(db) as con:
            assert con.execute("update graph_files set facts=? where path='empty.ts'", (broken,)).rowcount == 1
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "helper", mode, error="INDEX_UNAVAILABLE")
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    index("helper.ts")
    with (root/"helper.ts").open("wb") as stream:
        stream.truncate((1 << 30) + 1)
    query("symbol", "helper", error="STALE_INDEX")
    (root/"helper.ts").unlink()
    write({"link.ts": "function linked() {}"})
    os.link(root/"link.ts", root/"alias.ts")
    index("link.ts")
    query("symbol", "linked", error="STALE_INDEX")
    (root/"alias.ts").unlink()
    (root/"link.ts").unlink()
    nested = root/"nested"
    nested.mkdir()
    (nested/".git").mkdir()
    write({"nested/local.ts": "function nestedLocal() {}"})
    index("nested/local.ts")
    query("symbol", "nestedLocal", error="STALE_INDEX")


def corrupt_page_boundary():
    write({"x.ts": "function f() {}" + " "*85 + "function f() {}"*20})
    index()
    db = next(cache.glob("*.db"))
    page = query("search", "f", "--limit", "1")
    assert page["results"][0]["id"].endswith("@9") and page["omitted"] == 20
    image = db.read_bytes()
    # Push the first match beyond both the page and the ambiguity choices.
    with sqlite3.connect(db) as con:
        assert con.execute("update graph_symbols set declaration=json_set(declaration,'$.start',999) where id like '%@9'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--limit", "1", error="INDEX_UNAVAILABLE")
        query("symbol", "f", mode, error="INDEX_UNAVAILABLE")
        query("search", "f", mode, "--offset", "1", "--snapshot", page["snapshot"], "--limit", "1", error="INDEX_UNAVAILABLE")

    # Keep the first hit in place but displace a later choice.
    db.write_bytes(image)
    with sqlite3.connect(db) as con:
        assert con.execute("update graph_symbols set declaration=json_set(declaration,'$.start',999) where id like '%@109'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--limit", "2", error="INDEX_UNAVAILABLE")
        query("symbol", "f", mode, error="INDEX_UNAVAILABLE")

    # Move the second declaration to the front. The page then ends at the
    # requested rank but starts one too early.
    db.write_bytes(image)
    with sqlite3.connect(db) as con:
        assert con.execute("update graph_symbols set declaration=json_set(declaration,'$.start',1) where id like '%@109'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--offset", "1", "--snapshot", page["snapshot"], "--limit", "2", error="INDEX_UNAVAILABLE")


def corrupt_name_index():
    write({name: "function f() {}" for name in ("a.ts", "b.ts", "c.ts")})
    index()
    db = next(cache.glob("*.db"))
    assert paths(query("search", "f")["results"]) == ["a.ts", "b.ts", "c.ts"]
    with sqlite3.connect(db) as con:
        first, second = (row[0] for row in con.execute("select rowid from graph_symbols where name='f' order by path limit 2"))
    con.close()
    # A graph_names entry holds a record header, the name and a one-byte rowid.
    # Pointing b.ts at the row of a.ts keeps the count and both page ends.
    image, entry = db.read_bytes(), b"\x03\x0f\x01f"
    assert 1 < first < second < 128 and image.count(entry + bytes([second])) == 1
    db.write_bytes(image.replace(entry + bytes([second]), entry + bytes([first])))
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, error="INDEX_UNAVAILABLE")
        query("symbol", "f", mode, error="INDEX_UNAVAILABLE")


def corrupt_facts_outside_page():
    write({"a.ts": "function f() {}", "b.ts": "function g() {}", "c.ts": "function f() {}", "d.ts": "function f() {}"})
    index()
    db = next(cache.glob("*.db"))
    first = query("search", "f", "--limit", "1")
    page = ("--limit", "1", "--snapshot", first["snapshot"], "--offset")
    last, = query("search", "f", *page, "2")["results"]
    assert last["path"] == "d.ts"
    image = db.read_bytes()
    # A repeated fact and a forged row balance the totals and boundary ranks.
    with sqlite3.connect(db) as con:
        con.execute("update graph_files set facts=json_insert(facts,'$.declarations[#]',json_extract(facts,'$.declarations[0]')) where path='a.ts'")
        assert con.execute("update graph_symbols set name='f' where path='b.ts' and name='g'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, *page, "2", error="INDEX_UNAVAILABLE")
    # Each case breaks one rule for `function g() {}`, whose name is [9,10),
    # declaration [0,15) and body [13,15).
    for broken in (dict(line=0), dict(visibility="bogus"), dict(visibility="go"), dict(stop=0), dict(name="", stop=9), dict(stop=11),
                   dict(extent=10), dict(end=9, signature_end=9, body=0, body_end=0, implementation=0), dict(body=9), dict(body=14),
                   dict(implementation=15), dict(body_end=16), dict(signature_end=9), dict(signature_end=14), dict(exposure=""), dict(exposure="bogus"),
                   dict(body=0, body_end=0, implementation=0), dict(signature_end=15, body=0, body_end=0), dict(signature_end=15, body=0, implementation=0)):
        db.write_bytes(image)
        with sqlite3.connect(db) as con:
            for field, value in broken.items():
                con.execute("update graph_files set facts=json_set(facts,?,?) where path='b.ts'", (f"$.declarations[0].{field}", value))
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("search", "f", mode, *page, "2", error="INDEX_UNAVAILABLE")
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    write({"p.go": "package p\nfunc g() {}"})
    index()
    image = db.read_bytes()
    for path, field, value in (("p.go", "pkg", ""), ("b.ts", "pkg", "p"), ("p.go", "declarations[0].visibility", "local")):
        with sqlite3.connect(db) as con:
            assert con.execute("update graph_files set facts=json_set(facts,?,?) where path=?", (f"$.{field}", value, path)).rowcount == 1
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)


def numeric_order():
    write({"x.ts": "function f() {}"+" "*85+"function f() {}", "z.ts": "function saveA() {}",
           "a.ts": "function saveZ() {}", "zz.ts": "function save() {}"})
    index()
    db = next(cache.glob("*.db"))
    assert paths(query("search", "save")["results"]) == ["zz.ts", "z.ts", "a.ts"]
    with sqlite3.connect(db) as con:
        con.executescript("""
            create temp table original as select * from graph_symbols;
            delete from graph_symbols;
            insert into graph_symbols select * from original order by id;
        """)
        assert con.execute("select id from graph_symbols where name='f' order by rowid").fetchone()[0].endswith("@109")
    con.close()
    assert query("search", "f", "--limit", "1")["results"][0]["id"].endswith("@9")
    assert query("search", "f")["results"][1]["id"].endswith("@109")
    image = db.read_bytes()
    survivor, removed = query("search", "f")["results"]
    for mutation in ("delete from graph_symbols", "update graph_symbols set kind='module'",
                     "update graph_symbols set id=id||'0'"):
        with sqlite3.connect(db) as con:
            assert con.execute(mutation+" where id like '%@109'").rowcount == 1
        con.close()
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "f", mode, error="INDEX_UNAVAILABLE")
            query("symbol", removed["id"], mode, error="INDEX_UNAVAILABLE")
            assert query("symbol", survivor["id"], mode)["results"] == [survivor]
        db.write_bytes(image)

    write({"x.ts": "function f() {}"})
    index()
    unique, = query("symbol", "f")["results"]
    assert unique["id"] == survivor["id"].split("@")[0]
    assert query("search", "f")["results"] == [unique]
    for old in (survivor, removed):
        query("symbol", old["id"], error="TARGET_NOT_FOUND")


def concurrent_publication():
    write({"a.ts": "function saveZ() {}"})
    write({"x.ts": "function f() {}"})
    index("x.ts", "a.ts")
    old = query("search", "f")
    assert "@" not in old["results"][0]["id"]
    write({"x.ts": "\nfunction f() {}"})
    # Hold the staging writer at its first FIFO read. Replace the path with
    # identical regular bytes before EOF so its second observation can finish.
    gate = root/"gate.ts"
    os.mkfifo(gate)
    writer = subprocess.Popen([binary, "index", "--cache", cache, "a.ts", "x.ts", "gate.ts"],
                              cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic()+10
        while True:
            try:
                fd = os.open(gate, os.O_WRONLY | os.O_NONBLOCK)
                break
            except OSError as exc:
                assert exc.errno == errno.ENXIO and writer.poll() is None and time.monotonic() < deadline
                time.sleep(.01)
        with os.fdopen(fd, "wb") as stream:
            assert query("search", "f", "--snapshot-only") == dict(old, freshness="unchecked")
            gate.unlink()
            gate.write_bytes(b"function fresh() {}")
            stream.write(gate.read_bytes())
        reads = [run("search", "f", "--cache", cache, "--snapshot-only", "--json", status=(0, 4)) for _ in range(6)]
        output = writer.communicate(timeout=10)
        assert writer.returncode == 0, output
    finally:
        if writer.poll() is None:
            writer.kill()
            writer.wait()
    new = query("search", "f")
    assert new["snapshot"] != old["snapshot"] and new["results"][0]["line"] == 2
    assert paths(new["results"]) == ["x.ts", "gate.ts"]
    for read in reads:
        answer = json.loads(read.stdout)
        assert not read.stderr
        if read.returncode == 4:
            assert answer["error"] == {"code": "INDEX_BUSY"} and answer["snapshot"] is None and not answer["results"]
        else:
            assert answer in [dict(p, freshness="unchecked") for p in (old, new)]
    query("search", "f", "--offset", "1", "--snapshot", old["snapshot"], error="STALE_CONTEXT")
    write({"bad\x1b.ts": "function control() {}"})
    index("bad\x1b.ts")
    line = run("symbol", "control", "--cache", cache).stdout
    assert b"\x1b" not in line and b"bad\\u001b.ts" in line


def page_limits():
    write({f"{i:03}.ts": "function x() {}" for i in range(101)})
    index()
    db = next(cache.glob("*.db"))
    page = query("search", "x")
    amb = query("symbol", "x", error="AMBIGUOUS_TARGET")
    assert page["omitted"] == amb["omitted"] == 81 and amb["error"]["choices"] == page["results"]
    image = db.read_bytes()
    with sqlite3.connect(db) as con:
        assert con.execute("update graph_symbols set name='away' where path='100.ts' and name='x'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", "x", mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    first = query("search", "x", "--limit", "100")
    last = query("search", "x", "--offset", "100", "--snapshot", first["snapshot"])
    assert paths(first["results"]+last["results"]) == [f"{i:03}.ts" for i in range(101)]
    write({f"{i:03}"+("a"*210)+".ts": "function large() {}" for i in range(90)})
    index()
    page = query("search", "large", "--limit", "100")
    assert 0 < len(page["results"]) == page["nextOffset"] == 90-page["omitted"] < 90


def deep_offsets():
    files, each, width = 70, 100, 5000
    write({f"{i:02}.ts": "function a() {}" for i in range(files)})
    index()
    db = next(cache.glob("*.db"))
    # Long names reach the engine's 128 MiB sort limit with few rows. Keys follow
    # the publisher framing, and the manifest does not cover facts.
    with sqlite3.connect(db) as con:
        con.execute("delete from graph_symbols where kind='function'")
        for i in range(files):
            path, decls = f"{i:02}.ts", []
            for j in range(each):
                name, start = f"deep{i:02}{j:02}".ljust(width, "x"), 9+j*(width+20)
                stop = start+width
                decls.append(dict(name=name, visibility="local", start=start, stop=stop, line=1,
                                  extent=start-9, end=stop+5, body=stop+3, body_end=stop+5,
                                  signature_end=stop+2, implementation=stop+3, exposure="local"))
                fields = [f.encode() for f in ("symbol-v1", "ts", path, "", path, "function", name, "")]
                framed = [len(f).to_bytes(4, "big")+f for f in fields]
                key = b"".join(framed[:5]+[bytes(4)]+framed[5:]).hex()
                con.execute("insert into graph_symbols values (?,?,?,'function',?)", (key, path, name, json.dumps(decls[-1])))
            facts = json.dumps(dict(pkg="", conditional=False, declarations=decls, sites=[]))
            con.execute("update graph_files set facts=? where path=?", (facts, path))
    con.close()
    total = files*each
    first = query("search", "deep", "--limit", "1", "--snapshot-only")
    assert first["omitted"] == total-1 and first["results"][0]["name"].startswith("deep0000x")
    page = ("--limit", "1", "--snapshot-only", "--snapshot", first["snapshot"], "--offset")
    query("search", "deep", *page, str(total-1), error="RESULT_TOO_LARGE")
    for offset in (total, 2147483647):
        beyond = query("search", "deep", *page, str(offset))
        assert not beyond["results"] and beyond["omitted"] == 0 and beyond["nextOffset"] is None


def grouping_and_signatures():
    write({"left.ts": "function fanA() {} function fanC() {}", "right.ts": "function fanB() {}"})
    index("right.ts", "left.ts")
    assert paths(query("search", "fan")["results"]) == ["left.ts", "right.ts", "left.ts"]
    write({"sig.ts": "function proto(x: string): string;", "impl.ts": "function proto() {}"})
    index("impl.ts", "sig.ts")
    db = next(cache.glob("*.db"))
    assert len(query("symbol", "proto", error="AMBIGUOUS_TARGET")["error"]["choices"]) == 2
    with sqlite3.connect(db) as con:
        assert con.execute("select count(*) from vena_defs where name='proto'").fetchone() == (1,)
        assert con.execute("delete from graph_symbols where path='sig.ts' and name='proto'").rowcount == 1
    con.close()
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", "proto", mode, error="INDEX_UNAVAILABLE")


def oversized_and_invalid_storage():
    write({"x.ts": "function x() {}"})
    write({"huge.ts": "function oversized"+"x"*17000+"() {}"})
    index()
    db = next(cache.glob("*.db"))
    query("search", "oversized", error="RESULT_TOO_LARGE")
    write({"small.ts": "function oversized() {}"})
    index()
    short = query("search", "oversized")
    assert paths(short["results"]) == ["small.ts"] and short["nextOffset"] == short["omitted"] == 1
    query("search", "oversized", "--offset", "1", "--snapshot", short["snapshot"], error="RESULT_TOO_LARGE")
    x, = query("symbol", "x")["results"]
    image = db.read_bytes()
    # Identical rows without the primary key no longer promise unique IDs.
    with sqlite3.connect(db) as con:
        con.executescript("create table copy as select * from graph_symbols; drop table graph_symbols; alter table copy rename to graph_symbols;")
    con.close()
    for target in ("x", x["id"]):
        query("symbol", target, "--snapshot-only", error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    for path, key in [("small.ts", "z"*33000), ("huge.ts", "00"*16500)]:
        with sqlite3.connect(db) as con:
            assert con.execute("update graph_symbols set id=? where path=? and kind='function'", (key, path)).rowcount == 1
        con.close()
        query("search", "oversized", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    for table in ("graph_symbols", "graph_files"):
        with sqlite3.connect(db) as con:
            con.executescript(f"""
                create table copy as select * from {table};
                drop table {table};
                alter table copy rename to {table};
                insert into {table} select * from {table} where path='small.ts';
            """)
            if table == "graph_files":
                update_manifest(con)
        con.close()
        for hit in (short["results"][0], x):
            query("symbol", hit["id"], "--snapshot-only", error="INDEX_UNAVAILABLE")
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "oversized", mode, error="INDEX_UNAVAILABLE")
            query("search", "oversized", "--limit", "1", mode, error="INDEX_UNAVAILABLE")
            query("search", "oversized", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    for sql in ("update graph_meta set root='foreign'", "update graph_meta set generation=generation+1",
                "update graph_meta set manifest=token", "update vena_snapshot set root='foreign'", "update graph_meta set format='vena-graph-v0'",
                "update graph_meta set resolver='syntax-v1'", "update vena_meta set format='vena-callers-v3'",
                "update graph_files set extractor='old'", "update graph_symbols set declaration='{' where name='x'"):
        with sqlite3.connect(db) as con:
            con.execute(sql)
        con.close()
        query("symbol", "x", "--snapshot-only", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # Recompute manifest and token, so that only the named rule can refuse.
    empty = '{"pkg":"","conditional":false,"declarations":[],"sites":[]}'
    added = "insert into graph_files select ?,digest,extractor,? from graph_files where path='x.ts'"
    for sql, *values in [("update graph_meta set generation=0",), ("update graph_meta set instance='short'",),
                         ("update graph_files set digest='short' where path='x.ts'",),
                         ("update vena_meta set format='vena-callers-v3'",), ("update vena_meta set format='vena-discovery-v1'",)] + [
                         (added, path, empty) for path in ("/abs.ts", "../up.ts", "a/../b.ts", "note.txt")]:
        with sqlite3.connect(db) as con:
            assert con.execute(sql, values).rowcount == 1
            update_manifest(con)
        con.close()
        query("symbol", "x", "--snapshot-only", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # The same recomputation without a broken rule stays readable.
    with sqlite3.connect(db) as con:
        con.execute(added, ("added.ts", empty))
        update_manifest(con)
    con.close()
    query("symbol", "x", "--snapshot-only")
    db.write_bytes(image)
    db.unlink()
    query("search", "x", error="INDEX_UNAVAILABLE")
    assert not db.exists()


def bidi_display():
    # Bidi controls, then C1 and the Unicode line and paragraph separators.
    controls = [0x85, 0x9B, 0x2028, 0x2029, 0x202E, 0x061C, 0x200E, 0x200F, *range(0x202A, 0x202E), *range(0x2066, 0x206A)]
    names = [f"a{chr(code)}b.ts" for code in controls] + ["東京.ts", "東京\u202e語.ts"]
    write({name: "function show() {}" for name in names})
    index()
    hits = query("search", "show")["results"]
    assert paths(hits) == sorted(names)
    assert query("symbol", "show", error="AMBIGUOUS_TARGET")["error"]["choices"] == hits
    normal = run("search", "show", "--cache", cache)
    ambiguous = run("symbol", "show", "--cache", cache, status=3)
    assert not normal.stderr and not ambiguous.stdout
    for output in (normal.stdout.decode(), ambiguous.stderr.decode()):
        assert "東京.ts" in output and "東京\\u202e語.ts" in output
        for code in controls:
            assert chr(code) not in output and f"a\\u{code:04x}b.ts" in output, hex(code)


for scenario in (corrupt_page_boundary, corrupt_name_index, corrupt_facts_outside_page, bidi_display, lookup_and_refresh, inventory_and_safe_reads, numeric_order,
                 concurrent_publication, page_limits, deep_offsets, grouping_and_signatures,
                 oversized_and_invalid_storage):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root, cache = base / "root", base / "cache"
        root.mkdir()
        cache.mkdir()
        scenario()

print("Scoped search and symbol checks passed")
