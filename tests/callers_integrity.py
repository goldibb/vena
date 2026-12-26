"""Exercise damaged callers data through the CLI, stdio MCP and both refresh paths."""
import hashlib
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path

from compact import caller_rows, check_caller_proofs
from refresh import CACHE_REBUILD, DB_REBUILD, RefreshCase, binary, db_file, insert_without_index, state
from stdio_client import close_client, start_client

GO = {
    "target.go": "package p\nfunc ZTarget() {}\nfunc Helper() {}\n",
    "a.go": "package p\nfunc First() { Helper(); ZTarget() }\n",
    "b.go": "package p\nfunc Second() { ZTarget() }\n",
}
GO_HITS = ["a.go:2 First", "b.go:2 Second"]
MODES = ("discovery", "explicit", "db")


class CallersIntegrity(RefreshCase):
    @contextmanager
    def indexed(self, mode, sources):
        for name, text in sources.items():
            self.write(name, text)
        self.folder = Path(tempfile.mkdtemp(dir=self.base))
        self.where = ("--db", self.folder / "test.db") if mode == "db" else ("--cache", self.folder)
        self.scope = ("--discover",) if mode == "discovery" else tuple(sources)
        self.run_vena("index", *self.where, *self.scope)
        self.path = db_file(self.folder)
        proc, timer, send, self.call = start_client(binary, self.where[1], self.where[0], self.root)
        try:
            send("initialize", 1, {"protocolVersion": "2025-11-25"})
            send("notifications/initialized")
            yield
        finally:
            close_client(proc, timer)

    def change_one(self, sql):
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute(sql).rowcount, 1, sql)

    def lose_entry(self, table, selector):
        """Restore the identical row, including its rowid, with only the file index hidden."""
        index = table + "_file"
        with closing(sqlite3.connect(self.path)) as db, db:
            cursor = db.execute(f"SELECT rowid, * FROM {table} WHERE {selector}")
            columns = ",".join(col[0] for col in cursor.description)
            row, = cursor
            db.execute(f"DELETE FROM {table} WHERE rowid=?", (row[0],))
        sql = f"INSERT INTO {table}({columns}) VALUES({','.join('?' for _ in row)})"
        insert_without_index(self.path, index, sql, row)
        with closing(sqlite3.connect(self.path)) as db:
            errors = [msg for msg, in db.execute("PRAGMA integrity_check")]
            self.assertTrue(any("missing" in msg and index in msg for msg in errors), errors)

    def swap_ids(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            a, b = [n for n, in db.execute(
                "SELECT file_id FROM vena_files WHERE path LIKE '%/a.go' OR path LIKE '%/b.go'")]
            for old, new in ((a, 9999), (b, a), (9999, b)):
                self.assertEqual(db.execute("UPDATE vena_files SET file_id=? WHERE file_id=?", (new, old)).rowcount, 1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def check_answers(self, hits, mcp_error=None):
        ambiguous = mcp_error == "AMBIGUOUS_TARGET"
        cli = self.run_vena("callers", "ZTarget", *self.where, status=3 if ambiguous else 0)
        self.assertEqual(cli.stdout, "".join(line + "\n" for line in hits))
        if ambiguous:
            self.assertIn("expected one definition of ZTarget, found 2", cli.stderr)
        reply = self.call("ZTarget")
        if mcp_error:
            self.assertEqual(reply, {"error": mcp_error})
        else:
            self.assertEqual(reply["results"], hits)

    def damaged_message(self, operation, full=False):
        if full:
            advice = f"This index cannot be repaired. Delete {self.path} and run vena index again.\n"
        else:
            hint = DB_REBUILD if self.where[0] == "--db" else CACHE_REBUILD
            advice = "This index is damaged. " + hint
        return f"{operation}: Error.Corrupt\n" + advice

    def refresh(self, *, full=False, header=False):
        """A refusal must leave the published database intact."""
        flags = ("--full",) if full else ()
        status = 0 if full else (0, 1)
        if header:
            status = 1  # Even --full must not overwrite an unidentified cache.
        before = state(self.folder)
        result = self.run_vena("index", *self.where, *flags, *self.scope, status=status)
        if result.returncode:
            self.assertEqual(result.stderr, self.damaged_message("index failed", full))
            self.assertEqual(result.stdout, "")
            self.assert_untouched(self.folder, before)
            return False
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            check_caller_proofs(db)
        return True

    def check_damage(self, changes, hits=GO_HITS, mcp_error=None, *, header=False):
        self.check_answers(hits, mcp_error)
        clean = self.path.read_bytes()
        with closing(sqlite3.connect(self.path)) as db:
            rows = caller_rows(db)
        for name, change in changes.items():
            with self.subTest(damage=name):
                self.path.write_bytes(clean)
                if callable(change):
                    change()
                else:
                    self.change_one(change)
                damaged = state(self.folder)
                with self.subTest(operation="read"):
                    cli = self.run_vena("callers", "ZTarget", *self.where, status=(0, 1, 3))
                    reply = self.call("ZTarget")
                    self.assertEqual((cli.returncode, cli.stdout, reply), (1, "", {"error": "INDEX_UNAVAILABLE"}))
                    self.assertEqual(cli.stderr, self.damaged_message("cannot read index"))
                    self.assert_untouched(self.folder, damaged)

                # Both refreshes start from the same damage, even if the first repaired it.
                for full in (False, True):
                    with self.subTest(operation="full" if full else "refresh"):
                        self.path.write_bytes(damaged[2])
                        if self.refresh(full=full, header=header):
                            with closing(sqlite3.connect(self.path)) as db:
                                self.assertEqual(caller_rows(db), rows)
                            self.check_answers(hits, mcp_error)

    def test_go_rows_and_indexes(self):
        changes = {
            "missing call": "DELETE FROM vena_calls WHERE owner='Second'",
            "extra call": "INSERT INTO vena_calls SELECT * FROM vena_calls WHERE owner='Second'",
            "owner": "UPDATE vena_calls SET owner='Wrong' WHERE owner='Second'",
            "line": "UPDATE vena_calls SET line_no=77 WHERE owner='Second'",
            "negative line": "UPDATE vena_calls SET line_no=-1 WHERE owner='Second'",
            "invalid text": "UPDATE vena_calls SET owner=cast(x'ff' AS text) WHERE owner='Second'",
            "callee": "UPDATE vena_calls SET name='Helper' WHERE owner='Second'",
            "missing definition": "DELETE FROM vena_defs WHERE name='ZTarget'",
            "extra definition": "INSERT INTO vena_defs SELECT * FROM vena_defs WHERE name='ZTarget'",
            "renamed definition": "UPDATE vena_defs SET name='Lost' WHERE name='ZTarget'",
            "invalid visibility": "UPDATE vena_defs SET visibility=-1 WHERE name='ZTarget'",
            "package": "UPDATE vena_files SET pkg='other' WHERE path LIKE '%/b.go'",
            "swapped file IDs": self.swap_ids,
            "call index": lambda: self.lose_entry("vena_calls", "owner='Second'"),
            "definition index": lambda: self.lose_entry("vena_defs", "name='ZTarget'"),
        }
        for mode in MODES:
            with self.subTest(mode=mode), self.indexed(mode, GO):
                self.check_damage(changes)

    def test_cache_header(self):
        for mode in ("discovery", "explicit"):
            with self.subTest(mode=mode), self.indexed(mode, GO):
                self.check_damage({
                    "missing": "DELETE FROM graph_meta",
                    "duplicate": "INSERT INTO graph_meta SELECT * FROM graph_meta",
                    "wrong root": "UPDATE graph_meta SET root='/elsewhere'",
                }, header=True)

    def test_manual_index_cannot_have_a_checkout_root(self):
        with self.indexed("db", GO):
            self.check_damage({"spurious checkout": "UPDATE vena_snapshot SET root='/elsewhere'"})

    def test_scoped_database_stays_protected_without_a_snapshot(self):
        with self.indexed("discovery", GO):
            self.change_one("DELETE FROM vena_snapshot")
            before = state(self.folder)
            result = self.run_vena("callers", "ZTarget", "--db", self.path, status=1)
            self.assertEqual(result.stdout, "")
            self.assertEqual(result.stderr, "snapshot outside checkout\n")
            self.assert_untouched(self.folder, before)

    def test_nonpositive_row_number(self):
        with self.indexed("discovery", GO):
            # The only row in b.go still has the same fields and position
            # within the file. Only the impossible writer row number changed.
            self.check_damage({"row number": "UPDATE vena_calls SET rowid=-1 WHERE owner='Second'"})

    def test_large_name_filter(self):
        for size in (16, 17, 150, 300, 4100):
            with self.subTest(size=size):
                names = [f"n{i}" for i in range(size - 1)]
                text = "package p\nfunc Many() { " + "".join(f"{n}();" for n in names) + " }\n"
                with self.indexed("db", {"many.go": text, "def.go": f"package p\nfunc {names[-1]}() {{}}\n"}):
                    with closing(sqlite3.connect(self.path)) as db:
                        check_caller_proofs(db)
                        length, = db.execute("SELECT length(proof) FROM vena_files WHERE path LIKE '%/many.go'").fetchone()
                    self.assertEqual(length - 64, min(8192, 1 << (size * 2 - 1).bit_length()))
                    self.assertEqual(self.call(names[-1])["results"], ["many.go:2 Many"])
                    self.assertEqual(self.call("Absent"), {"error": "TARGET_NOT_FOUND"})

    def test_row_disagrees_with_file_index(self):
        # A change in the table alone leaves a file_id search pointing to
        # the original row. Its other columns still fit the original seal.
        with self.indexed("discovery", GO):
            def reassign(table, selector):
                sql = (f"UPDATE {table} SET file_id=(SELECT file_id FROM vena_files"
                       f" WHERE path LIKE '%/a.go') WHERE {selector}")
                insert_without_index(self.path, table + "_file", sql)

            self.check_damage({
                "definition": lambda: reassign("vena_defs", "name='ZTarget'"),
                "call": lambda: reassign("vena_calls", "owner='Second'"),
            })

    def test_validate_filter_before_skipping_a_file(self):
        extra = {"other.go": "package p\nfunc Other() {}\n"}
        with self.indexed("discovery", {**GO, **extra}):
            with closing(sqlite3.connect(self.path)) as db:
                check_caller_proofs(db)
            self.check_damage({
                "short": "UPDATE vena_files SET proof=x'00' WHERE path LIKE '%/b.go'",
                "wrong type": "UPDATE vena_files SET proof='x' WHERE path LIKE '%/b.go'",
                "lost name bits": "UPDATE vena_files SET proof=cast(zeroblob(32) || substr(proof,33) AS blob)"
                                  " WHERE path LIKE '%/b.go'",
                "changed seal": "UPDATE vena_files SET proof=cast(substr(proof,1,32) || zeroblob(32) ||"
                                " substr(proof,65) AS blob) WHERE path LIKE '%/other.go'",
                "wrong header": "UPDATE vena_files SET proof=cast(substr(proof,1,64) || zeroblob(32) AS blob)"
                                " WHERE path LIKE '%/other.go'",
            })

    def test_filter_miss_skips_only_the_unrelated_rows(self):
        other = {"other.go": "package p\nfunc Other() {}\n"}
        with self.indexed("discovery", {**GO, **other}):
            self.change_one("DELETE FROM vena_defs WHERE name='Other'")
            self.check_answers(GO_HITS)
            self.assertEqual(self.call("Other"), {"error": "INDEX_UNAVAILABLE"})
            if self.refresh():
                self.assertEqual(self.call("Other")["results"], [])

    def test_false_positive_needs_an_exact_name_match_and_a_valid_seal(self):
        # Each trio contributes the bits of a name that this file does not use.
        names = [54, 106, 158, 12, 30, 174]
        other = "package p\n" + "".join(f"func Aux{i}() {{}}\n" for i in names)
        with self.indexed("discovery", {**GO, "other.go": other}):
            with closing(sqlite3.connect(self.path)) as db:
                check_caller_proofs(db)
                proof, = db.execute("SELECT proof FROM vena_files WHERE path LIKE '%/other.go'").fetchone()
                self.assertEqual(len(proof), 96)
                self.assertNotEqual(proof[:32], bytes([255]) * 32)
                for target in (b"ZTarget", b"Unknown"):
                    for bit in hashlib.sha256(target).digest()[:3]:
                        self.assertTrue(proof[bit // 8] & (1 << (bit % 8)))
            self.check_answers(GO_HITS)
            self.assertEqual(self.call("Aux54")["results"], [])
            self.assertEqual(self.call("Unknown"), {"error": "TARGET_NOT_FOUND"})
            self.check_damage({"false positive": "DELETE FROM vena_defs WHERE name='Aux54'"})

    def test_empty_cli_name_does_not_verify_every_row(self):
        with self.indexed("discovery", GO):
            self.change_one("DELETE FROM vena_calls WHERE owner='Second'")
            cli = self.run_vena("callers", "", *self.where, status=3)
            self.assertEqual(cli.stdout, "")
            self.assertIn("found 0", cli.stderr)
            self.assertFalse(self.refresh())

    def test_restore_caller_indexes_before_reusing_tables(self):
        sources = {"a.go": "package p\nfunc ZTarget() {}\nfunc F() { ZTarget() }\n"}
        indexes = {
            "vena_calls_file": "CREATE INDEX vena_calls_file ON vena_calls(file_id)",
            "vena_defs_file": "CREATE INDEX vena_defs_file ON vena_defs(file_id)",
            "vena_files_path": "CREATE UNIQUE INDEX vena_files_path ON vena_files(path)",
        }
        for mode in MODES:
            with self.subTest(mode=mode), self.indexed(mode, sources):
                clean = self.path.read_bytes()
                for index, sql in indexes.items():
                    for partial, edit in ((False, True), (True, True), (False, False)):
                        with self.subTest(index=index, partial=partial, edit=edit):
                            self.path.write_bytes(clean)
                            self.write("a.go", sources["a.go"])
                            with closing(sqlite3.connect(self.path)) as db, db:
                                db.execute("DROP INDEX " + index)
                                if partial:
                                    db.execute(sql + " WHERE 0")
                            with self.subTest(operation="read"):
                                cli = self.run_vena("callers", "ZTarget", *self.where, status=1)
                                self.assertEqual(cli.stderr, self.damaged_message("cannot read index"))
                                self.assertEqual(self.call("ZTarget"), {"error": "INDEX_UNAVAILABLE"})
                            if edit:
                                with (self.root / "a.go").open("a") as out:
                                    out.write("// edit\n")
                            self.assertTrue(self.refresh())
                            with closing(sqlite3.connect(self.path)) as db:
                                actual = db.execute("SELECT sql FROM sqlite_master WHERE name=?", (index,)).fetchone()
                                self.assertEqual(actual, (sql,))
                            self.check_answers(["a.go:3 F"])
                            self.assertTrue(self.refresh())

    def test_phantom_index_entry_when_every_file_changes(self):
        source = "package p\nfunc ZTarget() {}\nfunc F() { ZTarget() }\n"
        for mode in MODES:
            with self.subTest(mode=mode), self.indexed(mode, {"a.go": source}):
                # Only the index retains this entry. It will match the next file number.
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("PRAGMA foreign_keys=OFF")
                    next_id, = db.execute("SELECT max(file_id) + 1 FROM vena_files").fetchone()
                    db.execute("INSERT INTO vena_calls(rowid,file_id,line_no,name,spec,owner) "
                               "VALUES(900,?,3,'ZTarget','','F')", (next_id,))
                insert_without_index(self.path, "vena_calls_file", "DELETE FROM vena_calls WHERE rowid=900")
                with closing(sqlite3.connect(self.path)) as db:
                    errors = db.execute("PRAGMA integrity_check").fetchall()
                    self.assertTrue(any("vena_calls_file" in msg for msg, in errors), errors)
                self.write("a.go", source + "// edited\n")
                if not self.refresh():
                    self.assertTrue(self.refresh(full=True))
                self.check_answers(["a.go:3 F"])

    def test_restore_missing_caller_tables_in_a_known_format(self):
        for mode in MODES:
            with self.subTest(mode=mode), self.indexed(mode, GO):
                clean = self.path.read_bytes()
                for table in ("vena_calls", "vena_defs", "vena_files"):
                    for full in (False, True):
                        with self.subTest(table=table, full=full):
                            self.path.write_bytes(clean)
                            with closing(sqlite3.connect(self.path)) as db, db:
                                db.execute("DROP TABLE " + table)
                            self.assertEqual(self.call("ZTarget"), {"error": "INDEX_UNAVAILABLE"})
                            self.assertTrue(self.refresh(full=full))
                            self.check_answers(GO_HITS)

    def test_import_and_visibility(self):
        sources = {
            "target.ts": "export function ZTarget() {}\n",
            "use.ts": 'import { ZTarget } from "./target"\nexport function First() { ZTarget() }\n',
        }
        with self.indexed("discovery", sources):
            self.check_damage({
                "specifier": "UPDATE vena_calls SET spec='./wrong' WHERE name='ZTarget' AND spec='./target'",
                "visibility": "UPDATE vena_defs SET visibility=0 WHERE name='ZTarget' AND visibility=1",
            }, ["use.ts:2 First"])

    def test_lost_ambiguity(self):
        with self.indexed("discovery", {**GO, "extra.go": "package p\nfunc ZTarget() {}\n"}):
            self.check_damage({
                "second definition lost": "DELETE FROM vena_defs WHERE name='ZTarget' AND file_id="
                                          "(SELECT file_id FROM vena_files WHERE path LIKE '%/extra.go')",
            }, [], "AMBIGUOUS_TARGET")

    def test_damage_beyond_mcp_limit(self):
        sources = {
            "target.go": GO["target.go"],
            "many.go": "package p\nfunc Many() {\n" + " ZTarget()\n" * 105 + "}\n",
        }
        with self.indexed("discovery", sources):
            self.check_damage({
                "last call": "UPDATE vena_calls SET owner='Wrong' WHERE line_no=107",
            }, [f"many.go:{n} Many" for n in range(3, 108)], "RESULT_TOO_LARGE")

    def test_mcp_overflow_still_verifies_later_files(self):
        sources = {"target.go": GO["target.go"]}
        hits = []
        for name in ("First", "Last"):
            path = name + ".go"
            sources[path] = f"package p\nfunc {name}() {{\n" + " ZTarget()\n" * 105 + "}\n"
            hits.extend(f"{path}:{line} {name}" for line in range(3, 108))
        with self.indexed("discovery", sources):
            self.check_damage({
                "last selected caller file": "DELETE FROM vena_calls WHERE line_no=107 AND file_id="
                                             "(SELECT max(file_id) FROM vena_calls)",
            }, hits, "RESULT_TOO_LARGE")

    def test_mcp_checks_freshness_before_call_rows(self):
        with self.indexed("discovery", GO):
            token = self.call("ZTarget")["snapshot"]
            other = ("0" if token[0] != "0" else "1") + token[1:]
            self.change_one("DELETE FROM vena_calls WHERE owner='Second'")
            self.assertEqual(self.call("ZTarget", snapshot=other), {"error": "STALE_CONTEXT", "currentSnapshot": token})
            with self.subTest(snapshot="current"):
                self.assertEqual(self.call("ZTarget", snapshot=token), {"error": "INDEX_UNAVAILABLE"})
            self.write("b.go", GO["b.go"] + "\n")
            for expected in (token, other):
                self.assertEqual(self.call("ZTarget", snapshot=expected), {"error": "STALE_INDEX"})

    def test_edit_cannot_republish_damaged_rows_of_reused_file(self):
        with self.indexed("discovery", GO):
            self.change_one("DELETE FROM vena_calls WHERE owner='Second'")
            self.write("a.go", GO["a.go"] + "// edit\n")
            if self.refresh():
                self.check_answers(GO_HITS)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
