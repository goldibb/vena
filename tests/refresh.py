"""No-op, damage and drift through the command line.

Each test drives the binary in a synthetic checkout and checks exact stdout,
exit status, and whether the published database file was replaced. "Untouched"
means equal inode, st_mtime_ns and bytes, and no .next file left behind.
"""
import errno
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

binary = Path(sys.argv[1]).resolve()

TABLES = ("vena_calls", "vena_defs", "vena_files", "vena_meta", "vena_snapshot",
          "graph_coverage", "graph_decisions", "graph_edges", "graph_files",
          "graph_lookups", "graph_meta", "graph_preparation", "graph_seals",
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
    """
    with connect(folder, text) as db:
        result = {}
        for table in TABLES:
            rows = sorted(db.execute(f"SELECT * FROM {table}").fetchall())
            if table == "graph_meta":
                # Skip generation (index 3) and token (index 6).
                rows = [(r[0], r[1], r[2], r[4], r[5]) for r in rows]
            result[table] = rows
        return result


def state(folder):
    """(inode, st_mtime_ns, bytes, has_next) of the published database."""
    p = db_file(folder)
    st = p.stat()
    return (st.st_ino, st.st_mtime_ns, p.read_bytes(), p.with_name(p.name + ".next").exists())


def lose(path, index, table, where):
    """Hide the index, add a row it does not know, then show it again.

    After this, the table holds a duplicate row that the index cannot see.
    """
    db = sqlite3.connect(path, isolation_level=None)
    row = db.execute("select type,name,tbl_name,rootpage,sql from sqlite_master where name=?",
                     (index,)).fetchone()
    db.execute("pragma writable_schema=on")
    db.execute("delete from sqlite_master where name=?", (index,))
    db.close()
    db = sqlite3.connect(path, isolation_level=None)
    db.execute(f"insert into {table} select * from {table} where {where} limit 1")
    db.execute("pragma writable_schema=on")
    db.execute("insert into sqlite_master values(?,?,?,?,?)", row)
    version, = db.execute("pragma schema_version").fetchone()
    db.execute(f"pragma schema_version={version + 1}")
    db.close()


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
    """Repeat a call and a declaration of a.ts after the rows of b.ts."""
    damage_sql("insert into vena_calls select * from vena_calls where path like '%a.ts' limit 1",
               "insert into vena_defs select * from vena_defs where path like '%a.ts' limit 1")(path)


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
        self.assertEqual(proc.returncode, status, (args, proc.stderr, proc.stdout))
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

    def test_removed_file_publishes(self):
        self.check_publish_then_noop(
            lambda: (self.root / "b.ts").unlink(),
            "parsed=0 reused=1 removed=1\n", 1)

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
            shown = db.execute("SELECT path, display FROM vena_calls ORDER BY path").fetchall()
        absolute_b = str(self.root / "b.ts")
        self.assertEqual(shown, [(absolute_a, absolute_a)] * 3 + [(absolute_b, "b.ts")] * 2)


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

    def test_repair_snapshot_token(self):
        self.check_repair(damage_sql("update vena_snapshot set token='x'"))

    def test_repair_snapshot_root(self):
        self.check_repair(damage_sql("update vena_snapshot set root='/x'"))

    def test_repair_snapshot_duplicate(self):
        self.check_repair(damage_sql("insert into vena_snapshot select * from vena_snapshot"))

    def test_repair_snapshot_missing(self):
        self.check_repair(damage_sql("delete from vena_snapshot"))

    def test_repair_format(self):
        self.check_repair(damage_sql("update vena_meta set format='vena-graph-explicit-v1'"))

    def test_repair_call_display(self):
        # The other call of the file keeps its display, so the file has two.
        self.check_repair(damage_sql("update vena_calls set display='zzz' where rowid=1"))

    def test_edit_replaces_scattered_rows(self):
        self.seed("discover")
        original = image(self.cache)
        scatter(db_file(self.cache))
        self.assertNotEqual(image(self.cache), original)
        self.write("a.ts", "// edit\n")
        self.assertEqual(self.discover().stdout, "parsed=1 reused=1 removed=0\n")
        with connect(self.cache) as db:
            left = [db.execute(f"SELECT DISTINCT path FROM {t}").fetchall() for t in ("vena_calls", "vena_defs")]
        self.assertEqual(left, [[(str(self.root / "b.ts"),)]] * 2)
        self.seed("discover")
        self.assertEqual(image(self.cache), original)

    def test_repair_graph_resolver(self):
        self.check_repair(damage_sql("update graph_meta set resolver='old'"))

    def test_repair_graph_manifest(self):
        self.check_repair(damage_sql("update graph_meta set manifest='x'"))


class RefusalTest(RefreshCase):
    """Group 5: corruption is refused with status 1 and Error.Corrupt, and the file stays untouched. A no-op does not notice a lost index entry."""

    def check_refusal(self, damage):
        self.seed("discover")
        damage(db_file(self.cache))
        damaged = state(self.cache)
        proc = self.discover(status=1)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr, "index failed: Error.Corrupt\n")
        self.assert_untouched(self.cache, damaged)

    def test_refuse_corrupt_index_page(self):
        self.check_refusal(damage_page("graph_dependencies"))

    def test_refuse_freelist_overflow(self):
        self.check_refusal(damage_freelist)

    def test_refuse_dangling_edge(self):
        self.check_refusal(damage_sql("update graph_edges set target='nobody' where rowid=1"))

    def test_refuse_changed_seal(self):
        self.check_refusal(damage_sql("update graph_seals set digest='x' where ref=1"))

    def test_refuse_scoped_index_as_db(self):
        self.seed("discover")
        before = state(self.cache)
        proc = self.run_vena("index", "--db", db_file(self.cache), "a.ts", "b.ts", status=1)
        self.assertEqual((proc.stdout, proc.stderr), ("", "index failed: Error.Unsupported\n"))
        self.assert_untouched(self.cache, before)

    def check_lost_index(self, index, table, edit):
        self.seed("discover")
        # Copy the database to a fresh cache so the damage is isolated.
        fresh = self.base / "fresh"
        fresh.mkdir()
        source = db_file(self.cache)
        target = fresh / source.name
        target.write_bytes(source.read_bytes())
        lose(target, index, table, "path like '%a.ts'")
        damaged = state(fresh)
        if edit:
            self.write("a.ts", "export function f() {}\nexport function g() { f() }\n// edit\n")
            proc = self.run_vena("index", "--cache", fresh, "--discover", status=1)
            self.assertEqual(proc.stdout, "")
            self.assertEqual(proc.stderr, "index failed: Error.Corrupt\n")
        else:
            proc = self.run_vena("index", "--cache", fresh, "--discover")
            self.assertEqual(proc.stdout, "parsed=0 reused=2 removed=0\n")
        self.assert_untouched(fresh, damaged)

    def test_refuse_lost_calls_path_edit(self):
        self.check_lost_index("vena_calls_path", "vena_calls", edit=True)

    def test_refuse_lost_calls_path_noop(self):
        self.check_lost_index("vena_calls_path", "vena_calls", edit=False)

    def test_refuse_lost_defs_path_edit(self):
        self.check_lost_index("vena_defs_path", "vena_defs", edit=True)

    def test_refuse_lost_defs_path_noop(self):
        self.check_lost_index("vena_defs_path", "vena_defs", edit=False)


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
    """Group 7: work must not grow with the number of files times the size of the index."""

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
        self.assertLess(noop, full / 4, f"no-op {noop:.3f}s, full {full:.3f}s")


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

    def test_unreadable_values_are_restored(self):
        def check(table, damage):
            original, before = image(self.cache), state(self.cache)
            damage()
            self.assertEqual(self.discover().stdout, "parsed=0 reused=2 removed=0\n")
            self.assert_published(self.cache, before)
            self.assertEqual(image(self.cache), original)
        self.each(check, ("vena_calls", "display"), ("vena_snapshot", "token"), ("vena_snapshot", "root"))

    def check_path(self, edit, stats, *flags):
        def check(table, damage):
            before = Counter(image(self.cache, bytes)[table])
            damage()
            after = Counter(image(self.cache, bytes)[table])
            edit()
            self.assertEqual(self.discover(*flags).stdout, stats)
            actual = image(self.cache, bytes)
            self.cache = Path(tempfile.mkdtemp(dir=self.base))
            self.discover()
            wanted = image(self.cache, bytes)
            # The damaged row stays. Only --full also stores the lost one again.
            expected = Counter(wanted.pop(table)) + (after - before) - (Counter() if flags else before - after)
            self.assertEqual(Counter(actual.pop(table)), expected)
            actual.pop("graph_meta"), wanted.pop("graph_meta")  # The instance is random.
            self.assertEqual(actual, wanted)
        self.each(check, ("vena_calls", "path"), ("vena_defs", "path"))

    def test_unreadable_path_and_no_change(self):
        self.check_path(lambda: None, "parsed=0 reused=2 removed=0\n")

    def test_unreadable_path_and_an_edit(self):
        self.check_path(lambda: self.write("a.ts", "export function f() {}\n"), "parsed=1 reused=1 removed=0\n")

    def test_unreadable_path_and_a_removed_file(self):
        self.check_path(lambda: (self.root / "a.ts").unlink(), "parsed=0 reused=1 removed=1\n")

    def test_unreadable_path_and_a_full_refresh(self):
        self.check_path(lambda: None, "parsed=2 reused=0 removed=0\n", "--full")

    def test_unreadable_files_and_format_are_refused(self):
        def check(table, damage):
            damage()
            before = state(self.cache)
            proc = self.discover(status=1)
            self.assertEqual((proc.stdout, proc.stderr), ("", "index failed: Error.Corrupt\n"))
            self.assert_untouched(self.cache, before)
        self.each(check, ("vena_files", "path"), ("vena_files", "digest"), ("vena_meta", "format"))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
