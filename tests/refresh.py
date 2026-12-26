"""No-op, damage and drift through the command line.

Each test drives the binary in a synthetic checkout and checks exact stdout,
exit status, and whether the published database file was replaced. "Untouched"
means equal inode, st_mtime_ns and bytes, and no .next file left behind.
"""
import errno
import json
import os
import resource
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

from compact import caller_rows
from stdio_client import close_client, start_client

binary = Path(sys.argv[1]).resolve()

TABLES = ("vena_calls", "vena_defs", "vena_files", "vena_meta", "vena_snapshot",
          "graph_coverage", "graph_decisions", "graph_deps", "graph_edges",
          "graph_file_prep", "graph_files", "graph_meta", "graph_preparation",
          "graph_sites", "graph_streams", "graph_symbols")


def db_file(folder):
    return next(folder.glob("*.db"))


def connect(folder, text=str):
    db = sqlite3.connect(db_file(folder))
    db.text_factory = text
    return db


def image(folder, text=str):
    """All rows of every vena_* and graph_* table, sorted.

    graph_meta.generation may differ after a repair, and graph_meta.token is
    derived from generation (see graph_token in graph_storage.blood), so it
    changes with it. Every other column must match. Damaged text needs bytes.
    Callers rows compare by path, since a refresh gives a changed file a new
    number.
    """
    with connect(folder, text) as db:
        result = {}
        for table in TABLES:
            rows = sorted(db.execute(f"SELECT * FROM {table}").fetchall())
            if table == "graph_meta":
                # Skip generation (index 3) and token (index 6).
                rows = [(*r[:3], *r[4:6], *r[7:]) for r in rows]
            result[table] = rows
        for name, rows in caller_rows(db).items():
            result["vena_" + name] = rows
        return result


def state(folder):
    """(inode, st_mtime_ns, bytes, has_next) of the published database."""
    p = db_file(folder)
    st = p.stat()
    return (st.st_ino, st.st_mtime_ns, p.read_bytes(), p.with_name(p.name + ".next").exists())


def insert_without_index(path, index, sql, values=()):
    """Hide one index while inserting a row, then restore it without that entry."""
    db = sqlite3.connect(path, isolation_level=None)
    row = db.execute("select type,name,tbl_name,rootpage,sql from sqlite_master where name=?",
                     (index,)).fetchone()
    db.execute("pragma writable_schema=on")
    db.execute("delete from sqlite_master where name=?", (index,))
    db.close()
    db = sqlite3.connect(path, isolation_level=None)
    result = db.execute(sql, values)
    assert result.rowcount == 1
    db.execute("pragma writable_schema=on")
    db.execute("insert into sqlite_master values(?,?,?,?,?)", row)
    version, = db.execute("pragma schema_version").fetchone()
    db.execute(f"pragma schema_version={version + 1}")
    db.close()


CACHE_REBUILD = "Build it again: vena index --cache DIR --full --discover, or the list of files instead of --discover.\n"
DB_REBUILD = "Build it again: vena index --db FILE --full, then the list of files.\n"
CACHE_AS_DB = "This index was written with --cache. Name another FILE for --db.\n"
OLDER = "An older version of Vena wrote this index. "
OTHER_RESOLVER = "This index uses different resolution rules. "
UNKNOWN = "This version of Vena does not know the format of this index. Choose another "
DAMAGED = "index failed: Error.Corrupt\nThis index is damaged. " + CACHE_REBUILD


def damage_sql(*statements):
    def apply(path):
        db = sqlite3.connect(path)
        db.execute("pragma foreign_keys=off")
        for sql in statements:
            db.execute(sql)
        db.commit()
        db.close()
    return apply


def damage_page(index):
    def apply(path):
        db = sqlite3.connect(path)
        rootpage, = db.execute("select rootpage from sqlite_master where name=?", (index,)).fetchone()
        page_size, = db.execute("pragma page_size").fetchone()
        db.close()
        data = bytearray(path.read_bytes())
        data[(rootpage - 1) * page_size:rootpage * page_size] = b"\xff" * page_size
        path.write_bytes(data)
    return apply


def damage_freelist(path):
    data = bytearray(path.read_bytes())
    data[36:40] = struct.pack(">I", 5)
    path.write_bytes(data)


def scatter(path):
    """Move the last row of a.ts past b.ts, preserving the facts and their order within each file."""
    with sqlite3.connect(path) as db:
        for table in ("vena_calls", "vena_defs"):
            file, = db.execute("SELECT file_id FROM vena_files WHERE path LIKE '%/a.ts'").fetchone()
            rows = db.execute(f"SELECT rowid, file_id FROM {table} ORDER BY rowid").fetchall()
            last = max(row for row, key in rows if key == file)
            assert last < rows[-1][0] and rows[0][1] == file
            db.execute(f"UPDATE {table} SET rowid=? WHERE rowid=?", (rows[-1][0] + 1, last))
            actual = db.execute(f"SELECT file_id FROM {table} ORDER BY rowid").fetchall()
            assert actual[0] == actual[-1] == (file,) and actual[-2] != (file,)
    db.close()


class RefreshCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root, self.cache = self.base / "src", self.base / "cache"
        self.root.mkdir()
        self.cache.mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def run_vena(self, *args, status=0, timeout=30):
        proc = subprocess.run([binary, *args], cwd=self.root,
                              capture_output=True, text=True, timeout=timeout)
        self.assertIn(proc.returncode, status if isinstance(status, tuple) else (status,), (args, proc.stderr, proc.stdout))
        return proc

    def discover(self, *flags, **options):
        return self.run_vena("index", "--cache", self.cache, *flags, "--discover", **options)

    def cache_list(self, *files, **options):
        return self.run_vena("index", "--cache", self.cache, *files, **options)

    def db_list(self, *files, **options):
        return self.run_vena("index", "--db", self.base / "test.db", *files, **options)

    def assert_untouched(self, folder, before):
        after = state(folder)
        self.assertEqual(after[0], before[0], "inode changed")
        self.assertEqual(after[1], before[1], "st_mtime_ns changed")
        self.assertEqual(after[2], before[2], "bytes changed")
        self.assertFalse(after[3], ".next file left behind")

    def assert_published(self, folder, before):
        self.assertNotEqual(state(folder)[0], before[0], "inode did not change")

    def seed(self, mode="discover"):
        """Write two files and run a first refresh in the given mode."""
        self.write("a.ts", "export function f() {}\nexport function g() { f(); f() }\n")
        self.write("b.ts", 'import { f } from "./a"\nexport function h() { f() }\n')
        if mode == "discover":
            self.discover()
        else:
            self.cache_list("a.ts", "b.ts")

    def check_like_new(self):
        """The refreshed index equals that of a new cache."""
        actual = image(self.cache)
        self.cache = Path(tempfile.mkdtemp(dir=self.base))
        self.discover()
        wanted = image(self.cache)
        actual.pop("graph_meta"), wanted.pop("graph_meta")  # The instance is random.
        self.assertEqual(actual, wanted)

    def check_advice(self):
        """The command from the message works, or its own message leads to one that does."""
        proc = self.discover("--full", status=(0, 1))
        if proc.returncode:
            path = db_file(self.cache)
            self.assertEqual(proc.stderr, f"index failed: Error.Corrupt\nThis index cannot be repaired. Delete {path.resolve()} and run vena index again.\n")
            path.unlink()
            self.discover("--full")
        self.assertIn("a.ts:1 f", self.run_vena("symbol", "f", "--cache", self.cache).stdout)


class NoOpTest(RefreshCase):
    """Group 1: a second refresh leaves the file untouched."""

    def test_noop_discover(self):
        self.seed("discover")
        before = state(self.cache)
        proc = self.discover()
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_untouched(self.cache, before)

    def test_noop_cache_list(self):
        self.seed("list")
        before = state(self.cache)
        proc = self.cache_list("a.ts", "b.ts")
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_untouched(self.cache, before)

    def test_noop_db_list(self):
        self.write("a.ts", "export function f() {}\n")
        self.write("b.ts", "export function g() {}\n")
        self.db_list("a.ts", "b.ts")
        before = state(self.base)
        proc = self.db_list("a.ts", "b.ts")
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_untouched(self.base, before)


class PublishTest(RefreshCase):
    """Group 2: each kind of change publishes, a further refresh is untouched."""

    def check_publish_then_noop(self, mutate, expected_stdout, reused_after):
        self.seed("discover")
        before = state(self.cache)
        mutate()
        proc = self.discover()
        self.assertEqual(proc.stdout, expected_stdout)
        self.assert_published(self.cache, before)
        settled = state(self.cache)
        again = self.discover()
        self.assertEqual(again.stdout, f"parsed=0 reused={reused_after} removed=0\n")
        self.assert_untouched(self.cache, settled)

    def test_edited_file_publishes(self):
        self.check_publish_then_noop(
            lambda: self.write("a.ts", "export function f() {}\nexport function g() { f() }\n// edit\n"),
            "parsed=1 reused=1 removed=0\n", 2)

    def test_added_file_publishes(self):
        self.check_publish_then_noop(
            lambda: self.write("c.ts", "export function c() {}\n"),
            "parsed=1 reused=2 removed=0\n", 3)

    def test_control_characters_in_caller_text(self):
        name = "a\u009b\u202e.ts"
        path = self.write(name, "export function f() {}\nfunction g() { f() }\n")
        expected = json.dumps(name + ":2 g") + "\n"
        self.assertEqual(self.run_vena("callers", "f", name).stdout, expected)
        self.cache_list(name)
        self.assertEqual(self.run_vena("callers", "f", "--cache", self.cache).stdout, expected)
        target = "missing\u2028name"
        self.assertIn(json.dumps(target), self.run_vena("callers", target, name, status=3).stderr)
        for text, reason in (("function broken(", "parse failure"), (None, "cannot read")):
            if text is None:
                path.unlink()
            else:
                self.write(name, text)
            for args in (("callers", "f", name), ("index", "--cache", self.cache, name)):
                with self.subTest(args=args, reason=reason):
                    error = self.run_vena(*args, status=1).stderr
                    self.assertIn(reason, error)
                    self.assertIn(r"a\u009b\u202e.ts", error)

    def test_control_characters_in_input_errors(self):
        prefix = "bad\x1b[31m\u009b\u202e\u2028"
        loop = prefix + "-loop.ts"
        (self.root / loop).symlink_to(loop)
        name = prefix + ".ts"
        self.write(name, "function f() {}\n")
        other = "sub/" + prefix + ".go"
        self.write("a.go", "package p\n")
        self.write(other, "package p\n")
        for reason, status, files in (
                ("unsupported extension: ", 2, [prefix + ".txt"]),
                ("cannot resolve ", 1, [loop]),
                ("ambiguous or duplicate input: ", 2, [name, name]),
                ("expected one Go directory: ", 2, ["a.go", other])):
            for args in (("callers", "f"), ("index", "--cache", self.cache)):
                with self.subTest(reason=reason, verb=args[0]):
                    proc = self.run_vena(*args, *files, status=status)
                    self.assertEqual(proc.stdout, "")
                    self.assertEqual(proc.stderr, reason + json.dumps(files[-1]) + "\n")

    def test_removed_file_publishes(self):
        self.check_publish_then_noop(
            lambda: (self.root / "b.ts").unlink(),
            "parsed=0 reused=1 removed=1\n", 1)

    def remove_call_file(self, calls):
        self.write("a.ts", "export function a() {\n" + " f()\n"*500 + "}\n")
        self.write("b.ts", "export function b() {\n" + " f()\n"*calls + "}\n")
        self.db_list("a.ts", "b.ts")
        before = db_file(self.base).stat().st_size
        self.assertEqual(self.db_list("a.ts").stdout, "parsed=0 reused=1 removed=1\n")
        with connect(self.base) as db:
            free = db.execute("pragma freelist_count").fetchone()[0]
            pages = db.execute("pragma page_count").fetchone()[0]
        return before, free, pages

    def test_keep_one_quarter_free(self):
        # Removing b.ts leaves exactly 4 of the 16 pages free.
        before, free, pages = self.remove_call_file(400)
        self.assertEqual(4 * free, pages)
        self.assertEqual(db_file(self.base).stat().st_size, before)

    def test_pack_above_one_quarter_free(self):
        # This split puts more than a quarter of the pages on the freelist.
        before, free, _ = self.remove_call_file(600)
        self.assertEqual(free, 0)
        self.assertLess(db_file(self.base).stat().st_size, before)

    def test_renamed_file_publishes(self):
        def rename():
            (self.root / "b.ts").rename(self.root / "c.ts")
        self.check_publish_then_noop(rename, "parsed=1 reused=1 removed=1\n", 2)

    def test_full_publishes(self):
        self.seed("discover")
        before = state(self.cache)
        proc = self.discover("--full")
        self.assertEqual(proc.stdout, "parsed=2 reused=0 removed=0\n")
        self.assert_published(self.cache, before)
        settled = state(self.cache)
        again = self.discover()
        self.assertEqual(again.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_untouched(self.cache, settled)

    def test_full_publishes_empty_checkout(self):
        self.assertEqual(self.discover().stdout, "parsed=0 reused=0 removed=0\n")
        before = state(self.cache)
        self.discover()
        self.assert_untouched(self.cache, before)
        self.assertEqual(self.discover("--full").stdout, "parsed=0 reused=0 removed=0\n")
        self.assert_published(self.cache, before)

    def test_discover_list_switch_publishes(self):
        self.seed("discover")
        before = state(self.cache)
        proc = self.cache_list("a.ts", "b.ts")
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.cache, before)
        before = state(self.cache)
        proc = self.discover()
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.cache, before)


class RespellTest(RefreshCase):
    """Group 3: --db with a different spelling of the same file publishes."""

    def test_db_respell_both_directions(self):
        self.write("a.ts", "export function f() {}\n")
        self.write("b.ts", 'import { f } from "./a"; export function g() { f() }\n')
        absolute_a = str((self.root / "a.ts").resolve())
        absolute_b = str((self.root / "b.ts").resolve())

        # relative -> absolute
        self.db_list("a.ts", "b.ts")
        self.assertEqual(self.run_vena("callers", "f", "--db", self.base / "test.db").stdout,
                         "b.ts:1 g\n")
        before = state(self.base)
        proc = self.db_list(absolute_a, absolute_b)
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.base, before)
        self.assertEqual(self.run_vena("callers", "f", "--db", self.base / "test.db").stdout,
                         f"{absolute_b}:1 g\n")

        # absolute -> relative
        before = state(self.base)
        proc = self.db_list("a.ts", "b.ts")
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.base, before)
        self.assertEqual(self.run_vena("callers", "f", "--db", self.base / "test.db").stdout,
                         "b.ts:1 g\n")

    def test_db_partial_respelling_keeps_other(self):
        for name in ("a.ts", "b.ts"):
            self.write(name, "function f() {}\nfunction g() { f(); f() }\n")
        absolute_a = str(self.root / "a.ts")
        self.db_list("a.ts", "b.ts")
        scatter(db_file(self.base))
        before = state(self.base)
        proc = self.db_list(absolute_a, "b.ts")
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.base, before)
        with connect(self.base) as db:
            shown = db.execute("SELECT f.path, f.display FROM vena_calls c"
                               " JOIN vena_files f ON f.file_id = c.file_id ORDER BY f.path").fetchall()
        absolute_b = str(self.root / "b.ts")
        self.assertEqual(shown, [(absolute_a, absolute_a)] * 2 + [(absolute_b, "b.ts")] * 2)


class RepairTest(RefreshCase):
    """Group 4: damage through sqlite3, one refresh publishes and restores the rows."""

    def check_repair(self, damage):
        self.seed("discover")
        original = image(self.cache)
        before = state(self.cache)
        damage(db_file(self.cache))
        proc = self.discover()
        self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_published(self.cache, before)
        self.assertEqual(image(self.cache), original)

    def test_repair_out_of_range_ids(self):
        # Give each table distinct endpoints so either missing bound is observable.
        self.write("a.ts", "function a() { missing(); other() }\nfunction idle() {}\n")
        self.write("b.ts", "function b() {}\n")
        self.discover()
        original = image(self.cache)
        clean = db_file(self.cache).read_bytes()
        for table, key in (("graph_files", "file_id"), ("graph_symbols", "sym_id"), ("graph_sites", "site_id")):
            for end, value in (("min", 0), ("min", -(2**63)), ("max", 2**63 - 1)):
                with self.subTest(table=table, value=value):
                    db_file(self.cache).write_bytes(clean)
                    damage_sql(f"update {table} set {key}={value} where {key}=(select {end}({key}) from {table})")(db_file(self.cache))
                    self.assertEqual(self.discover().stdout, "parsed=2 reused=0 removed=0\n")
                    self.assertEqual(image(self.cache), original)
                    with connect(self.cache) as db:
                        self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])

    def test_repair_lowest_file_number_with_lost_path_entry(self):
        # Keep all references valid and lose just the entry of the smallest
        # possible integer key. A scan that starts strictly above it skips it.
        self.write("a.ts", "function f() {}\n")
        self.write("b.ts", "function g() {}\n")
        self.discover()
        original = image(self.cache)
        path = db_file(self.cache)
        with connect(self.cache) as db:
            row = db.execute("select * from graph_files where path='a.ts'").fetchone()
            db.execute("delete from graph_files where file_id=?", (row[0],))
            for table in ("graph_symbols", "graph_file_prep"):
                db.execute(f"update {table} set file_id=? where file_id=?", (-(2**63), row[0]))
        db.close()
        insert_without_index(path, "graph_files_path", "insert into graph_files values (?,?,?,?,?,?,?,?,?,?,?)",
                             (-(2**63), *row[1:]))
        with connect(self.cache) as db:
            self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])
            self.assertIn("missing from index graph_files_path", str(db.execute("pragma integrity_check").fetchall()))
        self.discover()
        self.assertEqual(image(self.cache), original)
        with connect(self.cache) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchall(), [("ok",)])

    def test_repair_snapshot_token(self):
        self.check_repair(damage_sql("update vena_snapshot set token='x'"))

    def test_repair_snapshot_root(self):
        self.check_repair(damage_sql("update vena_snapshot set root='/x'"))

    def test_repair_snapshot_duplicate(self):
        self.check_repair(damage_sql("insert into vena_snapshot select * from vena_snapshot"))

    def test_repair_snapshot_missing(self):
        self.check_repair(damage_sql("delete from vena_snapshot"))

    def test_repair_format(self):
        # A current format name that this refresh did not compute is rewritten.
        self.check_repair(damage_sql("update vena_meta set format='vena-graph-explicit-v3'"))

    def test_repair_call_display(self):
        # The stored display of the file differs from every input spelling.
        self.check_repair(damage_sql("update vena_files set display='zzz' where rowid=1"))

    def test_edit_replaces_scattered_rows(self):
        self.seed("discover")
        original = image(self.cache)
        scatter(db_file(self.cache))
        self.assertEqual(image(self.cache), original)
        self.write("a.ts", "// edit\n")
        self.assertEqual(self.discover().stdout, "parsed=1 reused=1 removed=0\n")
        with connect(self.cache) as db:
            left = [db.execute(f"SELECT DISTINCT f.path FROM {t} c JOIN vena_files f ON f.file_id = c.file_id"
                               f" ORDER BY f.path").fetchall() for t in ("vena_calls", "vena_defs")]
        self.assertEqual(left, [[(str(self.root / "b.ts"),)]] * 2)
        self.seed("discover")
        self.assertEqual(image(self.cache), original)

    def test_repair_graph_resolver(self):
        self.check_repair(damage_sql("update graph_meta set resolver='old'"))

    def test_repair_graph_manifest(self):
        self.check_repair(damage_sql("update graph_meta set manifest='x'"))

    def test_repair_unreadable_graph_meta(self):
        for column in ("manifest", "resolver", "token"):
            with self.subTest(column=column):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.check_repair(damage_sql(f"update graph_meta set {column}=x'ff'"))

    def test_repair_instance(self):
        """An index with a damaged instance is worth nothing to a search, so it gets a new one."""
        for value in ("'x'||substr(instance,2)", "''", "x'ff'", "upper(instance)||'0'"):
            with self.subTest(value=value):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.seed()
                damage_sql(f"update graph_meta set instance={value}")(db_file(self.cache))
                self.run_vena("search", "f", "--cache", self.cache, status=4)
                self.discover()
                self.run_vena("search", "f", "--cache", self.cache)
                self.check_like_new()

    def test_repair_added_site(self):
        self.seed()
        original = image(self.cache)
        with sqlite3.connect(db_file(self.cache)) as db:
            columns = [row[1] for row in db.execute("pragma table_info(graph_sites)")]
        db.close()
        copied = ",".join({"site_id": "999", "file_id": "999"}.get(name, name) for name in columns)
        damage_sql(f"insert into graph_sites select {copied} from graph_sites limit 1")(db_file(self.cache))
        self.discover()
        self.assertEqual(image(self.cache), original)

    def test_oversized_fact_leaves_no_empty_pages(self):
        """No stream is stored only to be deleted again."""
        self.write("a.ts", "export function " + "\\u0041"*150000 + "() {}\n")
        for i in range(30):
            self.write(f"m{i}.ts", "export function f() {}\nexport function g() {\n" + "  f()\n"*1000 + "}\n")
        self.discover()
        with connect(self.cache) as db:
            self.assertEqual(db.execute("select count(*) from graph_streams").fetchone(), (0,))
            self.assertEqual(db.execute("pragma freelist_count").fetchone(), (0,))

    def test_repair_row_that_its_indexes_still_know(self):
        """The rows of a table are counted in the table, however small an index is."""
        self.write("a.ts", "export function f() {}\nexport function g() {\n" + "  f()\n"*500 + "}\n")
        self.discover()
        original = image(self.cache)
        path = db_file(self.cache)
        hidden = "from sqlite_master where type='index' and tbl_name='graph_streams'"
        with sqlite3.connect(path) as db:
            indexes = db.execute("select * " + hidden).fetchall()
            db.execute("pragma writable_schema=on")
            db.execute("delete " + hidden)
        db.close()
        with sqlite3.connect(path) as db:
            db.execute("delete from graph_streams where stream_id=7")
            db.execute("pragma writable_schema=on")
            db.executemany("insert into sqlite_master values (?,?,?,?,?)", indexes)
        db.close()
        self.assertEqual(len(indexes), 2)
        self.assertEqual(self.discover().stdout, "parsed=1 reused=0 removed=0\n")
        self.assertEqual(image(self.cache), original)

    def test_repair_graph_token(self):
        self.check_repair(damage_sql("update graph_meta set token='x'"))
        self.run_vena("search", "f", "--cache", self.cache)


class RefusalTest(RefreshCase):
    """Group 5: corruption is refused with status 1 and Error.Corrupt, and the file stays untouched. The message says what to do."""

    def check_refusal(self, damage):
        self.seed("discover")
        damage(db_file(self.cache))
        damaged = state(self.cache)
        proc = self.discover(status=1)
        self.assertEqual((proc.stdout, proc.stderr), ("", DAMAGED))
        self.assert_untouched(self.cache, damaged)
        self.check_advice()

    def test_refuse_index_without_format_or_root(self):
        for damage in ("delete from vena_meta", "insert into vena_meta select * from vena_meta", "delete from graph_meta", "insert into graph_meta select * from graph_meta",
                       "update graph_meta set root='/x'"):
            with self.subTest(damage=damage):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.check_refusal(damage_sql(damage))
                damage_sql(damage)(db_file(self.cache))
                proc = self.run_vena("search", "f", "--cache", self.cache, status=4)
                self.assertTrue(proc.stderr.endswith("\nThis index is damaged. " + CACHE_REBUILD))

    def test_refuse_corrupt_index_page(self):
        self.check_refusal(damage_page("graph_deps_probe"))

    def test_refuse_freelist_overflow(self):
        self.check_refusal(damage_freelist)

    def test_refuse_dangling_edge(self):
        self.check_refusal(damage_sql("update graph_edges set target_sym=999 where rowid=1"))

    def test_refuse_changed_seal(self):
        self.check_refusal(damage_sql("update graph_files set decl_seal='x' where file_id=1"))

    def test_refuse_changed_module_row(self):
        self.check_refusal(damage_sql("update graph_symbols set name='x', line_no=5 where flags=0 and file_id=1"))

    def test_refuse_file_numbers_out_of_range(self):
        # A new file gets the number after the highest one.
        for number in (2**63-1, 2**62, 0, -1):
            with self.subTest(number=number):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.check_refusal(damage_sql(*(f"update {table} set file_id={number} where file_id=(select file_id from vena_files where path like '%b.ts')"
                                                for table in ("vena_calls", "vena_defs", "vena_files"))))

    def test_refuse_scoped_index_as_db(self):
        self.seed("discover")
        before = state(self.cache)
        for flags in ((), ("--full",)):
            proc = self.run_vena("index", "--db", db_file(self.cache), *flags, "a.ts", "b.ts", status=1)
            self.assertEqual((proc.stdout, proc.stderr), ("", "index failed: Error.Unsupported\n" + CACHE_AS_DB))
            self.assert_untouched(self.cache, before)
        # So does a cache of the first version with --discover.
        damage_sql("update vena_meta set format='vena-discovery-v1'")(db_file(self.cache))
        for flags in ((), ("--full",)):
            proc = self.run_vena("index", "--db", db_file(self.cache), *flags, "a.ts", "b.ts", status=1)
            self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + CACHE_AS_DB)

    def check_lost_index(self, index, table, edit):
        self.seed("discover")
        # Copy the database to a fresh cache so the damage is isolated.
        fresh = self.base / "fresh"
        fresh.mkdir()
        source = db_file(self.cache)
        target = fresh / source.name
        target.write_bytes(source.read_bytes())
        insert_without_index(target, index, f"insert into {table} select * from {table} "
                             "where file_id = (select file_id from vena_files where path like '%a.ts') limit 1")
        damaged = state(fresh)
        if edit:
            self.write("a.ts", "export function f() {}\nexport function g() { f() }\n// edit\n")
        proc = self.run_vena("index", "--cache", fresh, "--discover", status=1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr, DAMAGED)
        self.assert_untouched(fresh, damaged)

    def test_refuse_lost_calls_file_edit(self):
        self.check_lost_index("vena_calls_file", "vena_calls", edit=True)

    def test_refuse_lost_calls_file_without_edit(self):
        self.check_lost_index("vena_calls_file", "vena_calls", edit=False)

    def test_refuse_lost_defs_file_edit(self):
        self.check_lost_index("vena_defs_file", "vena_defs", edit=True)

    def test_refuse_lost_defs_file_without_edit(self):
        self.check_lost_index("vena_defs_file", "vena_defs", edit=False)



V3_SCHEMA = """
CREATE TABLE vena_meta(format TEXT NOT NULL);
INSERT INTO vena_meta VALUES ('vena-callers-v3');
CREATE TABLE vena_files(path TEXT PRIMARY KEY, digest TEXT NOT NULL, pkg TEXT NOT NULL);
CREATE TABLE vena_defs(path TEXT NOT NULL, name TEXT NOT NULL, visibility TEXT NOT NULL);
CREATE TABLE vena_calls(path TEXT NOT NULL, name TEXT NOT NULL, spec TEXT NOT NULL, display TEXT NOT NULL, line_no INTEGER NOT NULL, owner TEXT NOT NULL);
CREATE INDEX vena_defs_name ON vena_defs(name);
CREATE INDEX vena_calls_name ON vena_calls(name);
CREATE INDEX vena_calls_path ON vena_calls(path);
CREATE INDEX vena_defs_path ON vena_defs(path);
"""


def build_v3(path, root, key):
    """An index of the obsolete vena-callers-v3 format, written as SQL.

    root is the vena_snapshot root: "" for an explicit database, the checkout
    for a scoped cache. key is the stored path of the one indexed file.
    """
    db = sqlite3.connect(path)
    db.executescript(V3_SCHEMA)
    db.execute("CREATE TABLE vena_snapshot(token TEXT NOT NULL, root TEXT NOT NULL)")
    db.execute("INSERT INTO vena_files VALUES (?, ?, ?)", (key, "v3.1:x", ""))
    db.execute("INSERT INTO vena_defs VALUES (?, ?, ?)", (key, "f", "export"))
    db.execute("INSERT INTO vena_calls VALUES (?, ?, ?, ?, ?, ?)", (key, "f", "", key, 1, "g"))
    db.execute("INSERT INTO vena_snapshot VALUES (?, ?)", ("0" * 64, root))
    db.commit()
    db.close()


class ObsoleteTest(RefreshCase):
    """Recovery advice for older, unknown or inconsistent index formats."""

    def assert_cache_advice(self, advice):
        for verb, status in (("callers", 1), ("search", 4), ("symbol", 4)):
            with self.subTest(verb=verb):
                proc = self.run_vena(verb, "f", "--cache", self.cache, status=status)
                self.assertEqual(proc.stdout, "")
                self.assertTrue(proc.stderr.endswith("\n" + advice), proc.stderr)

    def test_v3_refused_and_rebuilt_db(self):
        self.write("a.ts", "export function f() {}\nexport function g() { f() }\n")
        build_v3(self.base / "test.db", "", str(self.root / "a.ts"))
        # Refused as v2 is today: same exit code and first stderr line.
        proc = self.run_vena("callers", "f", "--db", self.base / "test.db", status=1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr.splitlines()[0], "cannot read index: Error.Unsupported")
        proc = self.db_list("a.ts", status=1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr.splitlines()[0], "index failed: Error.Unsupported")
        # --full rebuilds it.
        proc = self.db_list("--full", "a.ts")
        self.assertEqual(proc.stdout, "parsed=1 reused=0 removed=0\n")
        with connect(self.base) as db:
            self.assertEqual(db.execute("SELECT format FROM vena_meta").fetchall(),
                             [("vena-callers-v5",)])
        self.assertEqual(self.run_vena("callers", "f", "--db", self.base / "test.db").stdout, "a.ts:2 g\n")

    def test_v3_rebuilt_by_cache_refresh(self):
        self.write("a.ts", "export function f() {}\n")
        self.discover()
        target = db_file(self.cache)
        target.unlink()
        build_v3(target, str(self.root), str(self.root / "a.ts"))
        # Search explains the refusal in its text output and keeps the JSON answer.
        for verb in ("search", "symbol"):
            proc = self.run_vena(verb, "f", "--cache", self.cache, status=4)
            self.assertEqual((proc.stdout, proc.stderr), ("", "INDEX_UNAVAILABLE\nfreshness=unchecked coverage=partial omitted=0 nextOffset=null\n" + OLDER + CACHE_REBUILD))
            proc = self.run_vena(verb, "f", "--cache", self.cache, "--json", status=4)
            self.assertEqual((json.loads(proc.stdout)["error"], proc.stderr), ({"code": "INDEX_UNAVAILABLE"}, ""))
        # A normal refresh replaces the v3 tables inside its transaction.
        proc = self.discover()
        self.assertEqual(proc.stdout, "parsed=1 reused=0 removed=0\n")
        with connect(self.cache) as db:
            self.assertEqual(db.execute("SELECT format FROM vena_meta").fetchall(),
                             [("vena-graph-discovery-v3",)])
        self.assertEqual(self.run_vena("callers", "f", "--cache", self.cache).stdout, "")

    def test_every_older_format_is_replaced(self):
        """A cache at any refresh, a database only with --full and never one that a cache wrote."""
        self.seed()
        self.db_list("a.ts", "b.ts")
        for name in ("vena-callers-v1", "vena-callers-v2", "vena-callers-v3", "vena-discovery-v1", "vena-graph-explicit-v1", "vena-graph-discovery-v1",
                     "vena-callers-v4", "vena-graph-explicit-v2", "vena-graph-discovery-v2"):
            with self.subTest(name=name):
                older = damage_sql(f"update vena_meta set format='{name}'")
                older(db_file(self.cache))
                self.assertEqual(self.discover().stdout, "parsed=2 reused=0 removed=0\n")
                self.assertEqual(self.run_vena("callers", "f", "--cache", self.cache).stdout, "a.ts:2 g\na.ts:2 g\nb.ts:2 h\n")
                older(db_file(self.base))
                before = state(self.base)
                cached = "callers" not in name
                advice = CACHE_AS_DB if cached else OLDER + DB_REBUILD
                self.assertEqual(self.db_list("a.ts", "b.ts", status=1).stderr, "index failed: Error.Unsupported\n" + advice)
                self.assert_untouched(self.base, before)
                proc = self.db_list("--full", "a.ts", "b.ts", status=1 if cached else 0)
                if cached:
                    self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + advice)
                    self.assert_untouched(self.base, before)
                else:
                    self.assertEqual(proc.stdout, "parsed=2 reused=0 removed=0\n")

    def test_older_format_leaves_no_free_pages(self):
        """The file shrinks with its rows, as every refresh copies it."""
        self.seed()
        self.db_list("a.ts", "b.ts")
        for folder, refresh in ((self.cache, self.discover), (self.base, lambda: self.db_list("--full", "a.ts", "b.ts"))):
            with self.subTest(folder=folder):
                size = db_file(folder).stat().st_size
                damage_sql("update vena_calls set spec=hex(zeroblob(1000000))", "update vena_meta set format='vena-callers-v3'")(db_file(folder))
                self.assertGreater(db_file(folder).stat().st_size, 10*size)
                refresh()
                self.assertLess(db_file(folder).stat().st_size, 1.5*size)
                with connect(folder) as db:
                    self.assertEqual(db.execute("pragma freelist_count").fetchone(), (0,))
                    self.assertEqual(db.execute("pragma integrity_check").fetchall(), [("ok",)])

    def test_unknown_format_is_kept(self):
        """A refresh never replaces the tables of a format it does not know."""
        self.write("a.ts", "export function f() {}\n")
        self.discover()
        self.db_list("a.ts")
        for folder, refresh, other in ((self.cache, lambda: self.discover("--full", status=1), "DIR for --cache"), (self.cache, lambda: self.discover(status=1), "DIR for --cache"),
                                       (self.base, lambda: self.db_list("--full", "a.ts", status=1), "FILE for --db"), (self.base, lambda: self.db_list("a.ts", status=1), "FILE for --db")):
            damage_sql("update vena_meta set format='vena-callers-v99'")(db_file(folder))
            before = state(folder)
            self.assertEqual(refresh().stderr, "index failed: Error.Unsupported\n" + UNKNOWN + other + ".\n")
            self.assert_untouched(folder, before)

    def test_unknown_format_prevents_upgrade(self):
        """One unknown marker rules out rebuilding, even if the other looks old."""
        self.seed()
        path = db_file(self.cache)
        clean = path.read_bytes()
        advice = UNKNOWN + "DIR for --cache.\n"
        for format_name, graph, resolver in (
                ("vena-graph-discovery-v4", "vena-graph-v3", "syntax-v3"),
                ("vena-graph-discovery-v4", "vena-graph-v2", "syntax-v2"),
                ("vena-graph-discovery-v1", "vena-graph-v99", "syntax-v2"),
                ("vena-callers-v5", "vena-graph-v99", "syntax-v2")):
            with self.subTest(format=format_name, graph=graph, resolver=resolver):
                path.write_bytes(clean)
                damage_sql(f"update vena_meta set format='{format_name}'",
                           f"update graph_meta set format='{graph}', resolver='{resolver}'")(path)
                before = state(self.cache)
                self.assert_cache_advice(advice)
                for flags in ((), ("--full",)):
                    proc = self.discover(*flags, status=1)
                    self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + advice)
                self.assert_untouched(self.cache, before)

    def test_unknown_visibility_is_refused(self):
        self.write("a.ts", "export function f() {}\n")
        self.db_list("a.ts")
        damage_sql("update vena_defs set visibility=9")(self.base / "test.db")
        proc = self.run_vena("callers", "f", "--db", self.base / "test.db", status=1)
        self.assertEqual(proc.stderr, "cannot read index: Error.Corrupt\nThis index is damaged. " + DB_REBUILD)

    def test_other_graph_format_hint(self):
        self.write("a.ts", "export function f() {}\n")
        self.discover()
        for number, advice in ((2, OLDER + CACHE_REBUILD), (99, UNKNOWN + "DIR for --cache.\n")):
            damage_sql(f"update graph_meta set format='vena-graph-v{number}'")(db_file(self.cache))
            proc = self.run_vena("callers", "f", "--cache", self.cache, status=1)
            self.assertEqual(proc.stderr, "cannot read index: Error.Unsupported\n" + advice)

    def test_damaged_format_hint(self):
        """A format that Vena never wrote to this place still gets advice."""
        self.seed()
        damaged = "This index is damaged. " + CACHE_REBUILD
        for change, advice in (("graph_meta set format=''", UNKNOWN + "DIR for --cache.\n"), ("vena_meta set format='vena-callers-v5'", damaged),
                               ("graph_meta set format='vena-graph-v2', resolver=x'ff'", OLDER + CACHE_REBUILD)):
            with self.subTest(change=change):
                self.discover("--full")
                original = db_file(self.cache).read_bytes()
                damage_sql(f"update {change}")(db_file(self.cache))
                for args, status in ((("search", "f"), 4), (("callers", "f"), 1)):
                    self.assertTrue(self.run_vena(*args, "--cache", self.cache, status=status).stderr.endswith("\n" + advice))
                db_file(self.cache).write_bytes(original)

    def test_old_cache_with_missing_or_duplicate_graph_header(self):
        """A graph_meta table needs one row. The cache marker alone rules out --db."""
        self.seed()
        path = db_file(self.cache)
        clean = path.read_bytes()
        for change in ("delete from graph_meta", "insert into graph_meta select * from graph_meta"):
            with self.subTest(change=change):
                path.write_bytes(clean)
                damage_sql("update vena_meta set format='vena-graph-discovery-v1'", change)(path)
                before = state(self.cache)
                self.assert_cache_advice("Build a fresh index in another DIR for --cache.\n")
                proc = self.run_vena("callers", "f", "--db", path, status=1)
                self.assertEqual(proc.stderr, "cannot read index: Error.Unsupported\n" + CACHE_AS_DB)
                proc = self.run_vena("index", "--db", path, "--full", "a.ts", status=1)
                self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + CACHE_AS_DB)
                self.discover("--full", status=1)
                self.assert_untouched(self.cache, before)

    def test_cache_with_database_only_format(self):
        """A database-only marker means damage even with an older graph header."""
        self.seed()
        path = db_file(self.cache)
        clean = path.read_bytes()
        for change in ("delete from graph_meta", "update graph_meta set format='vena-graph-v2'"):
            with self.subTest(change=change):
                path.write_bytes(clean)
                damage_sql("update vena_meta set format='vena-callers-v5'", change)(path)
                before = state(self.cache)
                self.assert_cache_advice("This index is damaged. " + CACHE_REBUILD)
                self.assert_untouched(self.cache, before)
                self.check_advice()

    def test_repair_advice_escapes_the_cache_path(self):
        self.cache = self.base / "cache\u009b\u202e\u2028"
        self.cache.mkdir()
        self.seed()
        path = db_file(self.cache)
        path.write_bytes(path.read_bytes()[:500])
        quoted = json.dumps(str(path), ensure_ascii=False).replace(self.cache.name, r"cache\u009b\u202e\u2028")
        advice = f"This index cannot be repaired. Delete {quoted} and run vena index again.\n"
        for verb, arg, status in (("search", "f", 4), ("symbol", "f", 4), ("callers", "f", 1), ("index", "--discover", 1)):
            with self.subTest(verb=verb):
                args = (verb, "--cache", self.cache, arg) if verb == "index" else (verb, arg, "--cache", self.cache)
                error = self.run_vena(*args, status=status).stderr
                self.assertTrue(error.endswith(advice), repr(error))
                if verb in ("search", "symbol"):
                    proc = self.run_vena(*args, "--json", status=status)
                    self.assertEqual((proc.stderr, json.loads(proc.stdout)["error"]), ("", {"code": "INDEX_UNAVAILABLE"}))

    def test_file_that_is_no_database(self):
        """Not even --full can build it again, so the advice is another one."""
        self.seed()
        self.db_list("a.ts", "b.ts")
        broken = [(lambda data: data[:-4096], "Truncated"), (lambda data: data[:500], "Truncated"), (lambda data: b"x" + data[1:], "InvalidHeader"), (lambda data: b"# notes\n"*200, "InvalidHeader")]
        for folder, flag, refresh in ((self.cache, "--cache", self.discover), (self.base, "--db", lambda *a, **k: self.db_list(*a, "a.ts", "b.ts", **k))):
            path = db_file(folder)
            original = path.read_bytes()
            advice = f"This index cannot be repaired. Delete {path.resolve()} and run vena index again.\n" if flag == "--cache" else "This file is damaged or is not an index. Name another FILE for --db.\n"
            for damage, error in broken:
                with self.subTest(flag=flag, error=error):
                    path.write_bytes(damage(original))
                    before = path.read_bytes()
                    target = folder if flag == "--cache" else path
                    self.assertEqual(self.run_vena("callers", "f", flag, target, status=1).stderr, f"cannot read index: Error.{error}\n{advice}")
                    if flag == "--cache":
                        self.assertTrue(self.run_vena("search", "f", flag, target, status=4).stderr.endswith("\n" + advice))
                    for full in ((), ("--full",)):
                        self.assertEqual(refresh(*full, status=1).stderr, f"index failed: Error.{error}\n{advice}")
                    self.assertEqual(path.read_bytes(), before)
            path.unlink()
            self.assertEqual(refresh().stdout, "parsed=2 reused=0 removed=0\n")

    def test_unsupported_header_and_records(self):
        """A writer can refuse the file before it reads the Vena format."""
        self.write("a.ts", "function f() {}\nfunction g() { f() }\n")
        for folder, flag, refresh, other in ((self.cache, "--cache", self.cache_list, "DIR"),
                                              (self.base, "--db", self.db_list, "FILE")):
            refresh("a.ts")
            path = db_file(folder)
            target = folder if flag == "--cache" else path
            clean = path.read_bytes()
            with connect(folder) as db:
                size = db.execute("pragma page_size").fetchone()[0]
                pages = dict(db.execute("select name, rootpage from sqlite_master where type='table'"))
            db.close()
            advice = f"Build a fresh index in another {other} for {flag}.\n"
            for part in ("header", "vena_calls", "vena_meta"):
                with self.subTest(flag=flag, part=part):
                    data = bytearray(clean)
                    if part == "header":
                        # The reader accepts this schema format. The writer refuses it.
                        data[47] = 0
                    else:
                        # A single small record with one-byte payload size, rowid
                        # and header size. Serial type 11 is reserved. For file_id
                        # the change from 9 to 11 flips one bit.
                        page = (pages[part] - 1) * size
                        self.assertEqual(data[page], 13)
                        cell = page + int.from_bytes(data[page+8:page+10], "big")
                        self.assertLess(max(data[cell:cell+3]), 128)
                        if part == "vena_calls":
                            self.assertEqual(data[cell+3], 9)
                        data[cell+3] = 11
                    path.write_bytes(data)
                    for flags in ((), ("--full",)):
                        proc = refresh(*flags, "a.ts", status=1)
                        self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + advice)
                    if part != "header":
                        proc = self.run_vena("callers", "f", flag, target, status=1)
                        self.assertEqual(proc.stderr, "cannot read index: Error.Unsupported\n" + advice)
                    if part == "vena_meta" and flag == "--cache":
                        proc = self.run_vena("search", "f", flag, target, status=4)
                        self.assertTrue(proc.stderr.endswith("\n" + advice))
                    self.assertEqual(path.read_bytes(), data)

    def test_full_cannot_rewrite_an_unsupported_page(self):
        """A readable format marker must not lead back to the failed --full command."""
        key = str(self.write("a.ts", "export function f() {}\n"))
        self.discover()
        cache = db_file(self.cache)
        current = cache.read_bytes()
        cache.unlink()
        build_v3(cache, str(self.root), key)
        build_v3(self.base / "test.db", "", key)

        def check(folder, flag, other, reason, rebuild):
            path = db_file(folder)
            data = bytearray(path.read_bytes())
            data[47] = 0  # Readable header, unsupported by the writer.
            path.write_bytes(data)
            before = state(folder)
            target = folder if flag == "--cache" else path
            proc = self.run_vena("index", flag, target, "a.ts", status=1)
            self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + reason + rebuild)
            proc = self.run_vena("index", flag, target, "--full", "a.ts", status=1)
            self.assertEqual(proc.stderr, f"index failed: Error.Unsupported\nBuild a fresh index in another {other} for {flag}.\n")
            self.assert_untouched(folder, before)

        with self.subTest(format="v3 database"):
            check(self.base, "--db", "FILE", OLDER, DB_REBUILD)
        with self.subTest(format="v3 cache"):
            check(self.cache, "--cache", "DIR", OLDER, CACHE_REBUILD)
        for change, reason in (("update graph_meta set resolver='old'", OTHER_RESOLVER),
                               ("update vena_meta set format='vena-callers-v5'", "This index is damaged. ")):
            with self.subTest(change=change):
                cache.write_bytes(current)
                damage_sql(change)(cache)
                check(self.cache, "--cache", "DIR", reason, CACHE_REBUILD)

    def test_other_resolver_hint(self):
        self.seed()
        for resolver in ("old", "syntax-v3"):
            with self.subTest(resolver=resolver):
                damage_sql(f"update graph_meta set resolver='{resolver}'")(db_file(self.cache))
                proc = self.run_vena("search", "f", "--cache", self.cache, status=4)
                self.assertTrue(proc.stderr.endswith("\n" + OTHER_RESOLVER + CACHE_REBUILD), proc.stderr)
                self.discover("--full")
                self.assertIn("a.ts:1 f", self.run_vena("symbol", "f", "--cache", self.cache).stdout)

    def test_obsolete_hint(self):
        self.write("a.ts", "export function f() {}\n")
        build_v3(self.base / "test.db", "", str(self.root / "a.ts"))
        proc = self.run_vena("callers", "f", "--db", self.base / "test.db", status=1)
        self.assertEqual(proc.stderr, "cannot read index: Error.Unsupported\n" + OLDER + DB_REBUILD)
        proc = self.db_list("a.ts", status=1)
        self.assertEqual(proc.stderr, "index failed: Error.Unsupported\n" + OLDER + DB_REBUILD)
        # No hint for a current index.
        self.db_list("--full", "a.ts")
        proc = self.run_vena("callers", "f", "--db", self.base / "test.db")
        self.assertNotIn("Build it again", proc.stderr)


class IntegrityTest(RefreshCase):
    """integrity_check and foreign_key_check stay clean."""

    def check_clean(self, folder):
        with connect(folder) as db:
            self.assertEqual(db.execute("pragma integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])

    def test_cache_sequence(self):
        self.write("a.ts", "export function f() {}\nexport function g() { f(); f() }\n")
        self.write("b.ts", 'import { f } from "./a"\nexport function h() { f() }\n')
        self.discover()  # first index
        self.check_clean(self.cache)
        self.write("a.ts", "export function f() {}\n")  # edit
        self.discover()
        self.check_clean(self.cache)
        (self.root / "b.ts").unlink()  # removal
        self.discover()
        self.check_clean(self.cache)
        self.discover("--full")
        self.check_clean(self.cache)

    def test_db_respelling(self):
        self.write("a.ts", "export function f() {}\n")
        self.write("b.ts", 'import { f } from "./a";\nexport function g() { f() }\n')
        self.db_list("a.ts", "b.ts")
        self.check_clean(self.base)
        self.db_list(str(self.root / "a.ts"), "b.ts")  # respelling
        self.check_clean(self.base)
        self.db_list("--full", "a.ts", "b.ts")
        self.check_clean(self.base)


class EditRowsTest(RefreshCase):
    """An edit of one file writes only rows of that file."""

    def test_edit_keeps_other_rows(self):
        self.write("a.ts", "export function f() {}\n")
        self.write("b.ts", 'import { f } from "./a"\nexport function h() { f() }\n')
        self.write("c.ts", "export function c() {}\n")
        self.discover()

        def rows():
            with connect(self.cache) as db:
                return {t: db.execute(f"SELECT rowid, * FROM {t} ORDER BY rowid").fetchall()
                        for t in ("vena_files", "vena_calls", "vena_defs")}

        before = rows()
        old_id = next(r[1] for r in before["vena_files"] if r[2].endswith("b.ts"))
        high = max(r[1] for r in before["vena_files"])
        self.write("b.ts", 'import { f } from "./a"\nexport function h() { f(); f() }\n')
        self.assertEqual(self.discover().stdout, "parsed=1 reused=2 removed=0\n")
        after = rows()
        # The edited file gets the next free number; every other row keeps
        # its rowid and content.
        for t in ("vena_files", "vena_calls", "vena_defs"):
            other_before = [r for r in before[t] if r[1] != old_id]
            other_after = [r for r in after[t] if r[1] != old_id and r[1] != high + 1]
            self.assertEqual(other_before, other_after, t)
        new_id = next(r[1] for r in after["vena_files"] if r[2].endswith("b.ts"))
        self.assertEqual(new_id, high + 1)


class FifoTest(RefreshCase):
    """Group 6: input that changes during a no-op refresh is refused with Busy."""

    def test_fifo_busy(self):
        self.write("a.ts", "export function f() {}\n")
        self.cache_list("a.ts")
        fifo = self.root / "a.ts"
        fifo.unlink()
        os.mkfifo(fifo)
        before = state(self.cache)

        original = "export function f() {}\n"
        changed = "export function changed() {}\n"
        proc = subprocess.Popen([binary, "index", "--cache", self.cache, "a.ts"], cwd=self.root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            # Open the FIFO for writing once the program reads it.
            deadline = time.monotonic() + 10
            while True:
                try:
                    fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                    break
                except OSError as exc:
                    self.assertEqual(exc.errno, errno.ENXIO)
                    self.assertIsNone(proc.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.01)
            with os.fdopen(fd, "wb") as stream:
                # Replace the path by a regular file with the changed text
                # before the first read finishes, so the second read sees
                # different bytes than the indexed ones.
                fifo.unlink()
                (self.root / "a.ts").write_bytes(changed.encode())
                stream.write(original.encode())
            out, err = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(out, "")
            self.assertEqual(err, "index failed: Error.Busy\n")
            self.assert_untouched(self.cache, before)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


class CostTest(RefreshCase):
    """Group 7: a refresh without changes costs much less than a full one."""

    def cost(self, *flags):
        # Processor time, because other checks run beside this one.
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        self.discover(*flags)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        return after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime

    def test_refresh_cost(self):
        calls = "f();\n" * 20
        for i in range(400):
            self.write(f"f{i}.ts", f"function f() {{}}\nfunction g() {{\n{calls}}}\n")
        self.discover()
        noop, full = self.cost(), self.cost("--full")
        # Typically a quarter. A no-op that wrote the index would cost about the same.
        self.assertLess(noop, full / 2, f"no-op {noop:.3f}s, full {full:.3f}s")


class UnreadableTest(RefreshCase):
    """Group 8: stored values that are not valid text, as a blob and as invalid UTF-8."""

    def each(self, check, *columns):
        """Run check with a new index and a function that damages the last row of the column."""
        for table, column in columns:
            for value in ("x'00ff'", "cast(x'ff' as text)"):
                with self.subTest(table=table, column=column, value=value):
                    self.cache = Path(tempfile.mkdtemp(dir=self.base))
                    self.seed()
                    check(table, lambda: damage_sql(f"update {table} set {column}={value} where rowid="
                                                    f"(select max(rowid) from {table})")(db_file(self.cache)))

    def test_full_refresh_replaces_damaged_files(self):
        """A full refresh reads nothing of the old rows that it does not keep."""
        for change in ("conditional=2", "pkg=x'ff'", "extractor=x'ff'", "digest=x'ff'", "path=x'ff'", "decl_count='x'", "decl_count=9223372036854775807",
                       "site_count=-5", "decl_seal=x'ff'", "site_seal=x'ff'", "decl_seal=''"):
            with self.subTest(change=change):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.seed()
                original = image(self.cache)
                damage_sql(f"update graph_files set {change} where file_id=1")(db_file(self.cache))
                self.discover("--full")
                self.assertEqual(image(self.cache), original)

    def test_damaged_counts_are_restored(self):
        """Also counts that are too large to add. The graph is built again."""
        for column in ("decl_count", "site_count"):
            for value in (0, -5, 2**63 - 1):
                with self.subTest(column=column, value=value):
                    self.cache = Path(tempfile.mkdtemp(dir=self.base))
                    self.seed()
                    original = image(self.cache)
                    damage_sql(f"update graph_files set {column}={value} where file_id=1")(db_file(self.cache))
                    self.discover()
                    self.assertEqual(image(self.cache), original)

    def test_unreadable_values_are_restored(self):
        def check(table, damage):
            original, before = image(self.cache), state(self.cache)
            damage()
            self.assertEqual(self.discover().stdout, "parsed=0 reused=2 removed=0\n")
            self.assert_published(self.cache, before)
            self.assertEqual(image(self.cache), original)
        self.each(check, ("vena_files", "display"), ("vena_snapshot", "token"), ("vena_snapshot", "root"))

    def check_wrong_file(self, edit, stats, *flags):
        for table in ("vena_calls", "vena_defs"):
            with self.subTest(table=table):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                (self.root / "c.ts").unlink(missing_ok=True)
                self.seed()
                # A row of no file. The next new file could get its number.
                damage_sql(f"update {table} set file_id=3 where rowid=(select max(rowid) from {table})")(db_file(self.cache))
                edit()
                self.assertEqual(self.discover(*flags).stdout, stats)
                self.check_like_new()

    def test_wrong_file_and_no_change(self):
        self.check_wrong_file(lambda: None, "parsed=2 reused=0 removed=0\n")

    def test_wrong_file_in_an_empty_checkout(self):
        for table, values in (("vena_defs", "99, 1, 'f'"), ("vena_calls", "99, 1, 'f', '', ''")):
            with self.subTest(table=table):
                self.cache = Path(tempfile.mkdtemp(dir=self.base))
                self.discover()
                damage_sql(f"insert into {table} values ({values})")(db_file(self.cache))
                self.discover()
                self.check_like_new()

    def test_wrong_file_and_a_new_file(self):
        self.check_wrong_file(lambda: self.write("c.ts", "export function k() {}\n"), "parsed=3 reused=0 removed=0\n")

    def test_wrong_file_and_a_removed_file(self):
        def edit():
            self.write("a.ts", "export function f() {}\n")
            (self.root / "b.ts").unlink()
        self.check_wrong_file(edit, "parsed=1 reused=0 removed=1\n")

    def test_wrong_file_and_a_full_refresh(self):
        self.check_wrong_file(lambda: None, "parsed=2 reused=0 removed=0\n", "--full")

    def callers(self, name, *where, status=0):
        proc = self.run_vena("callers", name, *where, status=status)
        return proc.stdout if status == 0 else proc.stderr

    def mcp_callers(self, name, flag, target):
        proc, timer, send, call = start_client(binary, target, flag, self.root)
        try:
            send("initialize", 1, {"protocolVersion": "2025-11-25"})
            send("notifications/initialized")
            return call(name)
        finally:
            close_client(proc, timer)

    def test_explicit_cache_requires_graph_format(self):
        self.seed("explicit")
        damage_sql("update vena_meta set format='vena-callers-v5'")(db_file(self.cache))
        where = ("--cache", self.cache)
        before = state(self.cache)
        with self.subTest(reader="CLI"):
            self.assertEqual(self.callers("f", *where, status=1),
                             "cannot read index: Error.Unsupported\nThis index is damaged. " + CACHE_REBUILD)
        with self.subTest(reader="MCP"):
            self.assertEqual(self.mcp_callers("f", *where).get("error"), "INDEX_UNAVAILABLE")
        self.assert_untouched(self.cache, before)
        self.cache_list("--full", "a.ts", "b.ts")
        self.assertEqual(self.callers("f", *where), "a.ts:2 g\na.ts:2 g\nb.ts:2 h\n")

    def test_lost_file_row(self):
        """Callers refuse the index. A refresh must not store the uses of the file twice."""
        for name in ("a.ts", "b.ts"):
            for mode in ("--cache", "--db"):
                with self.subTest(name=name, mode=mode):
                    folder = Path(tempfile.mkdtemp(dir=self.base))
                    where = (mode, folder if mode == "--cache" else folder / "x.db")
                    self.write("a.ts", "export function f() {}\nexport function g() { f() }\n")
                    self.write("b.ts", 'import { f } from "./a"\nexport function h() { f() }\n')
                    self.run_vena("index", *where, "a.ts", "b.ts")
                    damage_sql(f"delete from vena_files where path like '%{name}'")(db_file(folder))
                    rebuild = CACHE_REBUILD if mode == "--cache" else DB_REBUILD
                    self.assertEqual(self.callers("f", *where, status=1), "cannot read index: Error.Corrupt\nThis index is damaged. " + rebuild)
                    self.assertEqual(self.mcp_callers("f", *where)["error"], "INDEX_UNAVAILABLE")
                    self.run_vena("index", *where, "a.ts", "b.ts")
                    self.assertEqual(self.callers("f", *where), "a.ts:2 g\nb.ts:2 h\n")
                    for unused in ("g", "h"):
                        self.assertEqual(self.callers(unused, *where), "")

    def test_changed_file_row(self):
        """An answer names no file that was not read, and misses none."""
        for change in ("path=replace(path, '{0}', 'z.ts')", "display='z.ts'", "display=x'ff'", "digest='x'"):
            for name in ("a.ts", "b.ts"):
                with self.subTest(change=change, name=name):
                    self.cache = Path(tempfile.mkdtemp(dir=self.base))
                    self.seed()
                    damage_sql(f"update vena_files set {change.format(name)} where path like '%{name}'")(db_file(self.cache))
                    self.assertIn("Error.Corrupt", self.callers("f", "--cache", self.cache, status=1))
                    self.assertEqual(self.mcp_callers("f", "--cache", self.cache)["error"], "INDEX_UNAVAILABLE")
                    self.discover()
                    self.check_like_new()

    def test_unreadable_files_and_format_are_refused(self):
        def check(table, damage):
            damage()
            before = state(self.cache)
            proc = self.discover(status=1)
            self.assertEqual((proc.stdout, proc.stderr), ("", DAMAGED))
            self.assert_untouched(self.cache, before)
            if table == "vena_files":
                # The advice of the message works, as --full keeps none of these
                # rows. A file whose path cannot be read counts as removed.
                self.assertRegex(self.discover("--full").stdout, "^parsed=2 reused=0 removed=[01]\n$")
            else:
                self.check_advice()
        self.each(check, ("vena_files", "path"), ("vena_files", "digest"), ("vena_meta", "format"))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
