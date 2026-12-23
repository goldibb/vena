"""Synthetic git worktree tests for the --cache scoped option.

Tests that vena's --cache DIR option:
  - Derives a per-scope DB named SHA256(canonical cwd).db inside DIR
  - Keeps two worktrees at the same HEAD with different dirty edits isolated
  - Handles roots with spaces in the path
  - Rejects cache DIR inside the root
  - Rejects scoped index inputs outside the root (symlinks, '..', sibling prefix)
  - Leaves explicit --db DB behavior unchanged

Uses only synthetic repositories created in a temp directory. No network,
no private repos, no benchmarks, no git edits to the project under test.
"""
import hashlib
import os
import shutil
from stdio_client import start_client, close_client
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BIN = Path(sys.argv.pop(1) if len(sys.argv) > 1 else "./vena").resolve()


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class WorktreeCache(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        # External private cache directory, outside any repo root we create.
        self.cache = self.base / "cache"
        self.cache.mkdir()

    def cli(self, *args, status=0, cwd=None, data=None):
        p = subprocess.run([BIN, *args], cwd=cwd, timeout=15,
                           text=True, input=data, capture_output=True)
        self.assertEqual(p.returncode, status,
                         (args, p.returncode, p.stderr, p.stdout))
        return p

    def git(self, *args, cwd):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd, check=True, env=env,
                       capture_output=True, text=True)

    def make_repo(self, name):
        root = self.base / name
        root.mkdir()
        self.git("init", "-q", cwd=root)
        self.git("config", "user.email", "test@example.com", cwd=root)
        self.git("config", "user.name", "Test", cwd=root)
        (root / "service.go").write_text("package p\nfunc CreateProject() {}\n")
        (root / "caller.go").write_text(
            "package p\nfunc Handle() { CreateProject() }\n")
        self.git("add", ".", cwd=root)
        self.git("commit", "-q", "-m", "initial", cwd=root)
        return root

    def expected_db(self, root: Path) -> Path:
        canonical = str(root.resolve())
        return self.cache / (sha256_hex(canonical) + ".db")

    # --- positive cases -------------------------------------------------

    def test_cache_derives_db_from_canonical_cwd(self):
        root = self.make_repo("repo-a")
        self.cli("index", "--cache", str(self.cache), "service.go", "caller.go",
                 cwd=root)
        db = self.expected_db(root)
        self.assertTrue(db.exists(), f"expected {db} to exist")
        out = self.cli("callers", "CreateProject", "--cache", str(self.cache),
                       cwd=root).stdout
        self.assertIn("caller.go:2 Handle", out)

    def test_two_worktrees_same_head_different_dirty_edits(self):
        root = self.make_repo("repo-b")
        wt1 = self.base / "wt1"
        wt2 = self.base / "wt2"
        self.git("worktree", "add", "-q", str(wt1), cwd=root)
        self.git("worktree", "add", "-q", str(wt2), cwd=root)
        # Dirty edit in wt1: rename the callee.
        (wt1 / "service.go").write_text("package p\nfunc Renamed() {}\n")
        # Dirty edit in wt2: add an extra caller.
        (wt2 / "extra.go").write_text(
            "package p\nfunc Extra() { CreateProject() }\n")
        self.cli("index", "--cache", str(self.cache), "service.go", "caller.go",
                 cwd=wt1)
        self.cli("index", "--cache", str(self.cache), "service.go", "caller.go",
                 "extra.go", cwd=wt2)
        db1 = self.expected_db(wt1)
        db2 = self.expected_db(wt2)
        self.assertNotEqual(db1, db2)
        self.assertTrue(db1.exists())
        self.assertTrue(db2.exists())
        out1 = self.cli("callers", "CreateProject", "--cache", str(self.cache),
                        status=3, cwd=wt1).stdout
        self.assertEqual(out1, "")  # callee renamed in wt1, target not found
        out1b = self.cli("callers", "Renamed", "--cache", str(self.cache),
                         cwd=wt1).stdout
        self.assertEqual(out1b, "")  # Renamed defined but no callers (caller.go unchanged)
        out2 = self.cli("callers", "CreateProject", "--cache", str(self.cache),
                        cwd=wt2).stdout
        self.assertIn("caller.go:2 Handle", out2)
        self.assertIn("extra.go:2 Extra", out2)

    def test_retargeted_checkout_alias(self):
        root = self.base / "a"
        other = self.base / "b"
        for folder, name in [(root, "A"), (other, "B")]:
            folder.mkdir()
            (folder / "f.go").write_text(f"package p\nfunc F(){{}}\nfunc {name}(){{F()}}")
        alias = self.base / "alias"
        alias.symlink_to(root)
        self.cli("index", "--cache", self.cache, alias / "f.go", cwd=root)
        proc, timer, send, call = start_client(BIN, self.cache, "--cache", root)
        self.addCleanup(close_client, proc, timer)
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        old = call("F")
        alias.unlink()
        alias.symlink_to(other)
        current = call("F", snapshot=old["snapshot"])
        self.assertEqual(current, old)
        self.assertEqual(current["results"], ["f.go:3 A"])
        self.assertEqual(self.cli("callers", "F", "--cache", self.cache, cwd=root).stdout,
                         "f.go:3 A\n")

    def test_replaced_checkout(self):
        root = self.make_repo("original")
        self.cli("index", "--cache", self.cache, "service.go", "caller.go", cwd=root)
        proc, timer, send, call = start_client(BIN, self.cache, "--cache", root)
        self.addCleanup(close_client, proc, timer)
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        self.assertEqual(call("CreateProject")["results"], ["caller.go:2 Handle"])
        root.rename(self.base / "moved")
        self.make_repo("original")
        self.cli("index", "--cache", self.cache, "service.go", cwd=root)
        self.assertEqual(call("CreateProject")["error"], "STALE_INDEX")

    def test_live_mcp_rechecks_scope(self):
        root = self.make_repo("repo-live")
        nested = root / "nested"
        nested.mkdir()
        (nested / "service.go").write_text("package p\nfunc F(){}")
        self.cli("index", "--cache", self.cache, "service.go", cwd=nested)
        link = root / "alias.go"
        link.symlink_to("service.go")
        self.cli("index", "--cache", self.cache, "alias.go", cwd=root)
        proc, timer, send, call = start_client(BIN, self.cache, "--cache", root)
        self.addCleanup(close_client, proc, timer)
        send("initialize", 1, {"protocolVersion": "2025-11-25"})
        send("notifications/initialized")
        self.assertEqual(call("CreateProject")["results"], [])
        outside = self.base / "outside.go"
        outside.write_bytes(link.read_bytes())
        link.unlink()
        link.symlink_to(outside)
        self.assertEqual(call("CreateProject")["error"], "STALE_INDEX")
        shutil.copyfile(self.expected_db(nested), self.expected_db(root))
        self.assertEqual(call("F")["error"], "STALE_INDEX")
        self.cli("callers", "F", "--cache", self.cache, cwd=root, status=1)

    def test_root_with_spaces(self):
        root = self.make_repo("repo with spaces")
        self.cli("index", "--cache", str(self.cache), "service.go", "caller.go",
                 cwd=root)
        db = self.expected_db(root)
        self.assertTrue(db.exists())
        out = self.cli("callers", "CreateProject", "--cache", str(self.cache),
                       cwd=root).stdout
        self.assertIn("caller.go:2 Handle", out)

    def test_explicit_db_unchanged(self):
        root = self.make_repo("repo-c")
        db = self.base / "explicit.db"
        self.cli("index", "--db", str(db), "service.go", "caller.go", cwd=root)
        self.assertTrue(db.exists())
        out = self.cli("callers", "CreateProject", "--db", str(db),
                       cwd=root).stdout
        self.assertIn("caller.go:2 Handle", out)
        # --cache must not touch the explicit db path.
        self.cli("index", "--cache", str(self.cache), "service.go", cwd=root)
        self.assertTrue(db.exists())

    # --- rejection cases -------------------------------------------------

    def test_reject_cache_dir_inside_root(self):
        root = self.make_repo("repo-d")
        inside = root / "cache-inside"
        inside.mkdir()
        self.cli("index", "--cache", str(inside), "service.go",
                 status=2, cwd=root)

    def test_reject_input_outside_root_via_dotdot(self):
        root = self.make_repo("repo-e")
        outside = self.base / "outside.ts"
        outside.write_text("export function F() {}")
        self.cli("index", "--cache", str(self.cache), "../outside.ts",
                 status=2, cwd=root)

    def test_reject_symlink_escape(self):
        root = self.make_repo("repo-f")
        outside = self.base / "secret.ts"
        outside.write_text("export function F() {}")
        link = root / "link.ts"
        link.symlink_to(outside)
        self.cli("index", "--cache", str(self.cache), "link.ts",
                 status=2, cwd=root)

    def test_reject_sibling_prefix(self):
        # Root is .../repo-g ; a sibling .../repo-g-extra must not be accepted
        # as "inside" the root.
        root = self.make_repo("repo-g")
        sibling = self.base / "repo-g-extra"
        sibling.mkdir()
        (sibling / "evil.ts").write_text("export function F() {}")
        self.cli("index", "--cache", str(self.cache),
                 str(sibling / "evil.ts"), status=2, cwd=root)

    def test_reject_mcp_cache_dir_inside_root(self):
        root = self.make_repo("repo-h")
        inside = root / "cache-inside"
        inside.mkdir()
        self.cli("mcp", "--cache", str(inside), status=2, cwd=root,
                 data="")

    def test_reject_callers_cache_dir_inside_root(self):
        root = self.make_repo("repo-i")
        inside = root / "cache-inside"
        inside.mkdir()
        self.cli("callers", "CreateProject", "--cache", str(inside),
                 status=2, cwd=root)


if __name__ == "__main__":
    unittest.main()
