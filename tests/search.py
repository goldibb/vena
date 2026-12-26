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

from compact import FUNCTION, reseal, search_key, symbol_key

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


# Rows of graph_symbols in one file.
IN_FILE = "file_id=(select file_id from graph_files where path=?)"


def alter(db, sql, *values, sealed=None):
    """Change one row. With sealed, make the seals of that file fit again."""
    with sqlite3.connect(db) as con:
        assert con.execute(sql, values).rowcount == 1, sql
        if sealed:
            reseal(con, sealed)
    con.close()


def lookup_and_refresh():
    files = {"a.ts": "export function save() {}", "b.tsx": "function save() {}"}
    write(files)
    index()
    db = next(cache.glob("*.db"))
    with sqlite3.connect(db) as con:
        resolver, token = con.execute("select resolver, token from graph_meta").fetchone()
        legacy, = con.execute("select token from vena_snapshot").fetchone()
        assert resolver == "syntax-v2" and token != legacy
        assert con.execute("select count(*) from graph_symbols where flags & 1").fetchone() == (2,)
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
        alter(db, f"{mutation} where {IN_FILE} and name='save'", "b.tsx")
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "save", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    alter(db, "update graph_files set conditional=1 where path='b.tsx'", sealed="b.tsx")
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
    assert rows[4]["id"] == "id:" + symbol_key("e_linux.go", "p", "save")
    for name, spans in [("saveAs", [[13, 19], [13, 29], [22, 29]]), ("café", [[25, 30], [16, 35], [33, 35]])]:
        hit, = query("symbol", name)["results"]
        assert hit["line"] == (2 if name == "café" else 1)
        assert [hit[k+"Span"] for k in ("name", "declaration", "body")] == spans
    assert paths(query("symbol", "outer")["results"]) == ["h.ts"]
    for name in ("ave", "%", "s_", "'", "cafe\u0301", "put", "inner", "Box", "é"*128):
        assert not query("search", name)["results"]
    assert paths(query("search", "Save")["results"]) == ["g.ts"]
    module = symbol_key("a.ts", "", "")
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
    # Plausible values can still contradict the seal, or the facts they follow from.
    image = db.read_bytes()
    for path, change in (("a.ts", "line_no=999"), ("a.ts", "flags=flags+8"), ("a.ts", "flags=flags+4"), ("a.ts", "id_hash=id_hash+1"),
                         ("a.ts", "flags=flags+64"), ("a.ts", "sym_id=999, search_ord=search_ord||x'00'")):
        alter(db, f"update graph_symbols set {change} where {IN_FILE} and name='save'", path)
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "save", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # The renamed row keeps its count and place in the prefix page.
    alter(db, "update graph_symbols set name='saveAt' where name='saveAs'")
    for mode in ("--strict", "--snapshot-only"):
        query("search", "sav", mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    # Change facts and seal, leaving strict source bytes as the independent oracle.
    accent, = query("symbol", "café")["results"]
    alter(db, "update graph_symbols set start_byte=24, end_byte=29 where name='café'", sealed="f.ts")
    for target in ("café", accent["id"]):
        query("symbol", target, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)
    alter(db, "update graph_files set conditional=0 where path='e_linux.go'", sealed="e_linux.go")
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", rows[4]["id"], mode, error="INDEX_UNAVAILABLE")
    db.write_bytes(image)


def inventory_and_safe_reads():
    write({"empty.ts": "// no declarations", "helper.ts": "function helper() {}"})
    index()
    helper, = query("symbol", "helper")["results"]
    assert helper["path"] == "helper.ts"
    db = next(cache.glob("*.db"))
    image = db.read_bytes()
    # Every search checks these fields of every file.
    for change in ("digest=x'00'", "pkg='p'", "conditional=1", "conditional=2", "decl_count=1", "decl_count=-1", "decl_count='x'", "path='other.ts'", "path=x'00'"):
        alter(db, f"update graph_files set {change} where path='empty.ts'")
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "helper", mode, error="INDEX_UNAVAILABLE")
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # A search reads the seals of the files it returns. A refresh reads all.
    for path, error in (("empty.ts", None), ("helper.ts", "INDEX_UNAVAILABLE")):
        alter(db, "update graph_files set decl_seal=site_seal where path=?", path)
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "helper", mode, error=error)
        index("--discover", status=1)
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

    def displace(start, key):
        db.write_bytes(image)
        alter(db, "update graph_symbols set search_ord=? where name='f' and start_byte=?", search_key("f", "x.ts", key), start)
    # Push the first match beyond both the page and the ambiguity choices.
    displace(9, 999)
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--limit", "1", error="INDEX_UNAVAILABLE")
        query("symbol", "f", mode, error="INDEX_UNAVAILABLE")
        query("search", "f", mode, "--offset", "1", "--snapshot", page["snapshot"], "--limit", "1", error="INDEX_UNAVAILABLE")
    # Keep the first hit in place but displace a later choice.
    displace(109, 999)
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--limit", "2", error="INDEX_UNAVAILABLE")
        query("symbol", "f", mode, error="INDEX_UNAVAILABLE")
    # Move the second declaration to the front. The page then ends at the
    # requested rank but starts one too early.
    displace(109, 1)
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--offset", "1", "--snapshot", page["snapshot"], "--limit", "2", error="INDEX_UNAVAILABLE")


def corrupt_name_index():
    write({name: "function f() {}" for name in ("a.ts", "b.ts", "c.ts")})
    index()
    db = next(cache.glob("*.db"))
    answer = query("search", "f")
    healthy, token = answer["results"], answer["snapshot"]
    assert paths(healthy) == ["a.ts", "b.ts", "c.ts"]
    with sqlite3.connect(db) as con:
        first, second, third = (row[0] for row in con.execute("select sym_id from graph_symbols where name='f' order by search_ord"))
    con.close()
    image = db.read_bytes()

    def entry(name, path, sym):
        # An entry of the sort index: record header, key and a one-byte row number.
        key = search_key(name, path, 9)
        return bytes([3, 12 + 2*len(key), 1]) + key + bytes([sym])

    a, b = entry("f", "a.ts", first), entry("f", "b.ts", second)
    assert 1 < first < second < third < 128 and image.count(a) == image.count(b) == 1 and image.count(a + b) == 0
    # Every case keeps the number of entries. A refresh without changes looks up
    # each key and builds the graph again.
    for new_a, new_b, found in (
            (a, entry("f", "b.ts", first), None),                               # b.ts leads to the row of a.ts
            (a, entry("f", "b.ts", third), None),                               # b.ts leads to the row of c.ts
            (entry("f", "a.ts", 99), b, None),                                  # a.ts leads to no row
            (entry("f", "a.ts", second), entry("f", "b.ts", first), healthy),   # exchanged rows, all on the page
            (entry("e", "a.ts", first), b, None)):                              # a.ts is no match
        db.write_bytes(image.replace(a, b"?"*len(a)).replace(b, new_b).replace(b"?"*len(a), new_a))
        for mode in ("--strict", "--snapshot-only"):
            if found is None:
                query("search", "f", mode, error="INDEX_UNAVAILABLE")
                query("symbol", "f", mode, error="INDEX_UNAVAILABLE")
                # Pages of two with a wrong first or a wrong last row.
                query("search", "f", mode, "--limit", "2", error="INDEX_UNAVAILABLE")
                query("search", "f", mode, "--limit", "2", "--snapshot", token, "--offset", "1", error="INDEX_UNAVAILABLE")
            else:
                assert query("search", "f", mode)["results"] == found
                # The first entry leads to b.ts. The engine sorts all rows up to
                # the end of a page, so the second page is right.
                query("search", "f", mode, "--limit", "1", error="INDEX_UNAVAILABLE")
                assert query("search", "f", mode, "--limit", "1", "--snapshot", token, "--offset", "1")["results"] == found[1:2]
        index()
        assert query("search", "f")["results"] == healthy
    # The entry of a.ts twice. Its key repeats, which the engine refuses to write to.
    db.write_bytes(image.replace(b, a))
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, error="INDEX_UNAVAILABLE")
    index("--discover", status=1)
    db.write_bytes(image)
    index()
    assert db.read_bytes() == image

    # An entry too many: insert a row and delete it while the index is hidden.
    def hidden_index(change):
        con = sqlite3.connect(db)
        con.execute("pragma writable_schema=on")
        entry_of_index = con.execute("select * from sqlite_master where name='graph_symbols_ord'").fetchone()
        con.execute("delete from sqlite_master where name='graph_symbols_ord'")
        con.commit()
        con.close()
        con = sqlite3.connect(db)
        con.execute(change)
        con.execute("pragma writable_schema=on")
        con.execute("insert into sqlite_master values (?,?,?,?,?)", entry_of_index)
        con.commit()
        con.close()

    extra = entry("g", "a.ts", 99)
    for key in (search_key("g", "a.ts", 9), "g", 7654321):
        db.write_bytes(image)
        with sqlite3.connect(db) as con:
            con.execute("insert into graph_symbols select 99, file_id, flags, start_byte, end_byte, line_no, extent_start, extent_end, body_start, body_end, sig_end, impl_start, id_hash, name, ? from graph_symbols where sym_id=?",
                        (key, first))
        con.close()
        hidden_index("delete from graph_symbols where sym_id=99")
        damaged = db.read_bytes()
        assert damaged.count(extra) == isinstance(key, bytes)
        # The entry leads to no row, or to a row that has its own.
        if isinstance(key, bytes):
            other = damaged.replace(extra, entry("g", "a.ts", first))
        else:
            old = bytes([3, 15, 1]) + b"g" + bytes([99]) if key == "g" else bytes([3, 3, 1]) + key.to_bytes(3, "big") + bytes([99])
            assert damaged.count(old) == 1
            other = damaged.replace(old, old[:-1] + bytes([first]))
        for content in (damaged, other):
            db.write_bytes(content)
            # No function is called g. The engine compares a key with the row
            # its entry leads to, and stops at an entry without a row.
            for mode in ("--strict", "--snapshot-only"):
                assert query("search", "f", mode)["results"] == healthy
                if content == damaged and isinstance(key, bytes):
                    query("search", "g", mode, error="INDEX_UNAVAILABLE")
                else:
                    assert query("search", "g", mode)["results"] == []
            index()
            assert query("search", "f")["results"] == healthy
            with sqlite3.connect(db) as con:
                assert con.execute("pragma integrity_check").fetchone() == ("ok",)
            con.close()


def altered_sort_key():
    # Neither a shorter answer nor a miss, but an error: f of a.ts, seen as z.
    write({"a.ts": "export function f() {}\nexport function g() { f() }\n", "b.ts": "export function h() {}\nexport function fx() {}\n"})
    index()
    db = next(cache.glob("*.db"))
    image = db.read_bytes()
    known = query("symbol", "h")["results"][0]["id"]
    key = search_key("z", "a.ts", 16)
    for name in ("f", "z"):
        db.write_bytes(image)
        alter(db, "update graph_symbols set search_ord=?, name=? where name='f'", key, name)
        for mode in ("--strict", "--snapshot-only"):
            for command, target in (("search", "f"), ("symbol", "f"), ("search", "z"), ("symbol", "z"), ("symbol", "g"), ("symbol", "h"), ("symbol", known)):
                query(command, target, mode, error="INDEX_UNAVAILABLE")
        # A refresh reads the facts of a.ts.
        index("--discover", status=1)
        index("--full", "--discover")
        assert paths(query("symbol", "f")["results"]) == ["a.ts"]
    # A digest that does not fit is replaced.
    db.write_bytes(image)
    alter(db, "update graph_meta set sort_digest='x'")
    query("search", "f", error="INDEX_UNAVAILABLE")
    index()
    assert paths(query("symbol", "f")["results"]) == ["a.ts"]


def lost_path_entry():
    write({name: "function f() {}" for name in ("a.ts", "b.ts", "c.ts")})
    index()
    db = next(cache.glob("*.db"))
    wanted = query("search", "f")["results"][1]
    image = db.read_bytes()
    entry = bytes([3, 21, 1]) + b"b.ts" + bytes([2])
    assert image.count(entry) == 1
    db.write_bytes(image.replace(entry, entry.replace(b"b.ts", b"b.tt")))
    query("symbol", wanted["id"], error="INDEX_UNAVAILABLE")
    index()
    assert query("symbol", wanted["id"])["results"] == [wanted]


def lost_name_entry():
    # The engine reads the table instead of the index if it expects more than a
    # few hundred matches. A search for fewer must notice that the index is short.
    count = 2000
    write({"a.ts": "".join(f"function f{i:04}() {{}}\n" for i in range(count))})
    index()
    db = next(cache.glob("*.db"))
    healthy = query("search", "f1999")["results"]
    assert len(healthy) == 1
    with sqlite3.connect(db) as con:
        root_page, = con.execute("select rootpage from sqlite_master where name='graph_symbols_ord'").fetchone()
    con.close()
    image = bytearray(db.read_bytes())
    size = int.from_bytes(image[16:18], "big")

    def number_at(place, width=2):
        return int.from_bytes(image[place:place+width], "big")

    page = (root_page-1)*size
    assert image[page] == 2
    while image[page] == 2:             # the last child of an inner page
        page = (number_at(page+8, 4)-1)*size
    entries = number_at(page+3)
    last = page+8+2*(entries-1)
    assert image[page] == 10 and entries > 1 and number_at(last) == number_at(page+5)
    image[page+3:page+5] = (entries-1).to_bytes(2, "big")
    image[page+5:page+7] = image[last-2:last]
    db.write_bytes(image)
    for mode in ("--strict", "--snapshot-only"):
        for name in ("f1999", "f199"):
            query("search", name, mode, error="INDEX_UNAVAILABLE")
        assert query("search", "f0000", mode)["results"][0]["name"] == "f0000"
        # So many matches that the engine reads the table. The last page is complete.
        first = query("search", "f", mode)
        last = query("search", "f", mode, "--snapshot", first["snapshot"], "--offset", str(count-3))
        assert first["omitted"] == count-20 and [hit["name"] for hit in last["results"]] == ["f1997", "f1998", "f1999"]
    index()
    assert query("search", "f1999")["results"] == healthy


def repeated_row_on_earlier_page():
    # The entry of f190 leads to f127. The engine sorts up to 256 rows itself
    # and then returns f127 twice, which moves f189 to the place of f190.
    write({"a.ts": "".join(f"function f{i:03}() {{}}\n" for i in range(200))})
    index()
    db = next(cache.glob("*.db"))
    token = query("search", "f")["snapshot"]
    with sqlite3.connect(db) as con:
        rows = {name: (sym, bytes(key)) for name, sym, key in con.execute("select name, sym_id, search_ord from graph_symbols")}
    con.close()

    def entry(key, sym):
        return bytes([3, 12 + 2*len(key), 2]) + key + sym.to_bytes(2, "big")

    sym, key = rows["f190"]
    image = db.read_bytes()
    assert image.count(entry(key, sym)) == 1
    db.write_bytes(image.replace(entry(key, sym), entry(key, rows["f127"][0])))
    for mode in ("--strict", "--snapshot-only"):
        query("search", "f", mode, "--limit", "100", "--offset", "190", "--snapshot", token, error="INDEX_UNAVAILABLE")


def moved_key_border():
    # The first byte of a key goes to the end of the one before it.
    write({"a.ts": "function alpha() {}", "b.ts": "function beta() {}"})
    index()
    db = next(cache.glob("*.db"))
    with sqlite3.connect(db) as con:
        keys = [bytes(key) for key, in con.execute("select search_ord from graph_symbols order by sym_id")]
    con.close()
    assert len(keys) == 4
    alter(db, "update graph_symbols set search_ord=? where sym_id=3", keys[2] + keys[3][:1])
    alter(db, "update graph_symbols set search_ord=? where sym_id=4", keys[3][1:])
    for mode in ("--strict", "--snapshot-only"):
        for command in ("search", "symbol"):
            query(command, "beta", mode, error="INDEX_UNAVAILABLE")


def corrupt_facts_outside_page():
    write({"a.ts": "function f() {}", "b.ts": "function g() {}", "c.ts": "function f() {}", "d.ts": "function f() {}"})
    index()
    db = next(cache.glob("*.db"))
    first = query("search", "f", "--limit", "1")
    page = ("--limit", "1", "--snapshot", first["snapshot"], "--offset")
    last, = query("search", "f", *page, "2")["results"]
    g, = query("symbol", "g")["results"]
    assert last["path"] == "d.ts" and g["path"] == "b.ts"
    image = db.read_bytes()
    # A lost, added or demoted declaration anywhere stops every search.
    copied = "file_id, flags, start_byte, end_byte, line_no, extent_start, extent_end, body_start, body_end, sig_end, impl_start, id_hash, name"
    for sql in (f"delete from graph_symbols where {IN_FILE} and name='g'",
                f"insert into graph_symbols select 999, {copied}, search_ord||x'00' from graph_symbols where {IN_FILE} and name='g'",
                f"insert into graph_symbols select 999, {copied}, x'00' from graph_symbols where {IN_FILE} and name='g'",
                f"update graph_symbols set search_ord=x'00' where {IN_FILE} and name='g'"):
        alter(db, sql, "b.ts")
        for mode in ("--strict", "--snapshot-only"):
            query("search", "f", mode, *page, "2", error="INDEX_UNAVAILABLE")
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # Owner decision D1-a: with equal counts, a search does not notice an altered
    # row of a file it does not return. The next refresh does.
    alter(db, f"update graph_symbols set line_no=2 where {IN_FILE} and name='g'", "b.ts")
    for mode in ("--strict", "--snapshot-only"):
        assert query("search", "f", mode, *page, "2")["results"] == [last]
        query("symbol", "g", mode, error="INDEX_UNAVAILABLE")
    index("--discover", status=1)
    # Each case breaks one rule for `function g() {}`, whose name is [9,10),
    # declaration [0,15) and body [13,15). The seal fits, so only the rule can refuse.
    for broken in ("line_no=0", "flags=9", "end_byte=0", "name='', end_byte=9", "end_byte=11", "extent_start=10",
                   "extent_end=9, sig_end=9, body_start=0, body_end=0, impl_start=0", "body_start=9", "body_start=14",
                   "impl_start=15", "body_end=16", "sig_end=9", "sig_end=14", "body_start=0, body_end=0, impl_start=0",
                   "sig_end=15, body_start=0, body_end=0", "sig_end=15, body_start=0, impl_start=0"):
        db.write_bytes(image)
        alter(db, f"update graph_symbols set {broken} where {IN_FILE} and name='g'", "b.ts", sealed="b.ts")
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", g["id"], mode, error="INDEX_UNAVAILABLE")
            assert query("search", "f", mode, *page, "2")["results"] == [last], broken
    db.write_bytes(image)
    write({"p.go": "package p\nfunc g() {}", "p_linux.go": "package p\nfunc h() {}"})
    index()
    image = db.read_bytes()
    for path, field, value in (("p.go", "pkg", ""), ("p_linux.go", "conditional", 0), ("b.ts", "pkg", "p"), ("b.ts", "conditional", 1)):
        alter(db, f"update graph_files set {field}=? where path=?", value, path, sealed=path)
        for mode in ("--strict", "--snapshot-only"):
            query("symbol", "missing", mode, error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    package, = [hit for hit in query("search", "g")["results"] if hit["path"] == "p.go"]
    alter(db, f"update graph_symbols set flags=1 where {IN_FILE} and name='g'", "p.go", sealed="p.go")
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", package["id"], mode, error="INDEX_UNAVAILABLE")

    # Each declaration is well formed, but two cannot share a position.
    db.write_bytes(image)
    write({"q.ts": "function q() {}\nfunction r() {}"})
    index()
    spans = "start_byte, end_byte, line_no, extent_start, extent_end, body_start, body_end, sig_end, impl_start"
    alter(db, f"update graph_symbols set ({spans}) = (select {spans} from graph_symbols where name='q') where name='r'", sealed="q.ts")
    for mode in ("--strict", "--snapshot-only"):
        query("symbol", "q", mode, error="INDEX_UNAVAILABLE")


def numeric_order():
    write({"x.ts": "function f() {}"+" "*85+"function f() {}", "z.ts": "function saveA() {}",
           "a.ts": "function saveZ() {}", "zz.ts": "function save() {}"})
    index()
    db = next(cache.glob("*.db"))
    assert paths(query("search", "save")["results"]) == ["zz.ts", "z.ts", "a.ts"]
    # Give the second "f" the smaller number.
    with sqlite3.connect(db) as con:
        low, high = (row[0] for row in con.execute("select sym_id from graph_symbols where name='f' order by sym_id"))
        for old, new in ((low, 999), (high, low), (999, high)):
            con.execute("update graph_symbols set sym_id=? where sym_id=?", (new, old))
        assert con.execute("select start_byte from graph_symbols where name='f' order by sym_id").fetchone() == (109,)
        reseal(con, "x.ts")
    con.close()
    assert query("search", "f", "--limit", "1")["results"][0]["id"].endswith("@9")
    assert query("search", "f")["results"][1]["id"].endswith("@109")
    image = db.read_bytes()
    survivor, removed = query("search", "f")["results"]
    # One seal covers the file, so damage to one declaration withholds both.
    for mutation in ("delete from graph_symbols", "update graph_symbols set flags=0", "update graph_symbols set id_hash=0"):
        alter(db, f"{mutation} where name='f' and start_byte=109")
        for mode in ("--strict", "--snapshot-only"):
            for target in ("f", removed["id"], survivor["id"]):
                query("symbol", target, mode, error="INDEX_UNAVAILABLE")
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
    # The first page does not return the last file, see D1-a above.
    alter(db, f"update graph_symbols set name='away' where {IN_FILE} and name='x'", "100.ts")
    for mode in ("--strict", "--snapshot-only"):
        assert query("symbol", "x", mode, error="AMBIGUOUS_TARGET") == amb | {"freshness": "checked" if mode == "--strict" else "unchecked"}
        query("search", "x", mode, "--limit", "20", "--offset", "81", "--snapshot", amb["snapshot"], error="INDEX_UNAVAILABLE")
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
    # The names of all matches take 35 MB and their sort keys as much. For the
    # last page the engine holds the numbers and keys of all rows before it.
    with sqlite3.connect(db) as con:
        con.execute("delete from graph_symbols where flags & 1")
        for i in range(files):
            path = f"{i:02}.ts"
            file, = con.execute("select file_id from graph_files where path=?", (path,)).fetchone()
            for j in range(each):
                name, start = f"deep{i:02}{j:02}".ljust(width, "x"), 9+j*(width+20)
                stop = start+width
                con.execute("insert into graph_symbols values (?,?,?,?,?,1,?,?,?,?,?,?,0,?,?)",
                            (1000+i*each+j, file, FUNCTION, start, stop, start-9, stop+5, stop+3, stop+5, stop+2, stop+3, name, search_key(name, path, start)))
            reseal(con, path)
    con.close()
    total = files*each
    first = query("search", "deep", "--limit", "1", "--snapshot-only")
    assert first["omitted"] == total-1 and first["results"][0]["name"].startswith("deep0000x")
    page = ("--limit", "1", "--snapshot-only", "--snapshot", first["snapshot"], "--offset")
    last = query("search", "deep", *page, str(total-1))
    assert last["omitted"] == 0 and last["results"][0]["name"].startswith(f"deep{files-1:02}{each-1:02}x")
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
    alter(db, f"delete from graph_symbols where {IN_FILE} and name='proto'", "sig.ts")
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
    for path, name in [("small.ts", "z"*33000), ("huge.ts", "00"*16500)]:
        alter(db, f"update graph_symbols set name=? where {IN_FILE} and flags & 1", name, path)
        query("search", "oversized", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    for table in ("graph_symbols", "graph_files"):
        with sqlite3.connect(db) as con:
            con.executescript(f"""
                create table copy as select * from {table};
                drop table {table};
                alter table copy rename to {table};
                insert into {table} select * from {table} where file_id=(select file_id from graph_files where path='small.ts');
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
                "update graph_files set extractor='old'", "update graph_symbols set name='{' where name='x'"):
        with sqlite3.connect(db) as con:
            con.execute(sql)
        con.close()
        query("symbol", "x", "--snapshot-only", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    def add_file(path):
        # A file without functions, complete except for its name.
        with sqlite3.connect(db) as con:
            con.execute("insert into graph_files select 999,?,digest,extractor,pkg,conditional,uncertain,0,0,'','' from graph_files where path='x.ts'", (path,))
            con.execute("insert into graph_symbols values (999,999,0,0,0,0,0,0,0,0,0,0,0,'',x'00')")
            reseal(con, path)
            update_manifest(con)
        con.close()
    # Recompute manifest and token, so that only the named rule can refuse.
    for sql in ("update graph_meta set generation=0", "update graph_meta set instance='short'",
                "update graph_files set digest='short' where path='x.ts'",
                "update vena_meta set format='vena-callers-v3'", "update vena_meta set format='vena-discovery-v1'"):
        with sqlite3.connect(db) as con:
            assert con.execute(sql).rowcount == 1
            update_manifest(con)
        con.close()
        query("symbol", "x", "--snapshot-only", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    for path in ("/abs.ts", "../up.ts", "a/../b.ts", "note.txt"):
        add_file(path)
        query("symbol", "x", "--snapshot-only", error="INDEX_UNAVAILABLE")
        db.write_bytes(image)
    # The same change without a broken rule stays readable.
    add_file("added.ts")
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


for scenario in (corrupt_page_boundary, corrupt_name_index, lost_name_entry, repeated_row_on_earlier_page, moved_key_border, altered_sort_key, lost_path_entry, corrupt_facts_outside_page, bidi_display, lookup_and_refresh, inventory_and_safe_reads, numeric_order,
                 concurrent_publication, page_limits, deep_offsets, grouping_and_signatures,
                 oversized_and_invalid_storage):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root, cache = base / "root", base / "cache"
        root.mkdir()
        cache.mkdir()
        scenario()

print("Scoped search and symbol checks passed")
