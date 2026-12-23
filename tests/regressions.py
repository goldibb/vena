"""Cross-layer checks for the first implementation review."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

BIN = Path(sys.argv.pop(1) if len(sys.argv) > 1 else "./vena").resolve()


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = self.root / "test.db"

    def cli(self, *args, status=0, cwd=None, data=None):
        p = subprocess.run([BIN, *args], cwd=cwd or self.root, timeout=15,
                           text=True, input=data, capture_output=True)
        self.assertEqual(p.returncode, status, (args, p.stderr, p.stdout))
        return p.stdout.splitlines()

    def index(self, *paths, status=0):
        return self.cli("index", "--db", self.db, *paths, status=status)

    def mcp(self, target):
        requests = [
            dict(id=1, method="initialize", params=dict(protocolVersion="2025-11-25",
                 capabilities={}, clientInfo=dict(name="probe", version="1"))),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/call", params=dict(name="vena_callers", arguments=dict(target=target))),
        ]
        data = "".join(json.dumps(dict(jsonrpc="2.0", **r)) + "\n" for r in requests)
        out = self.cli("mcp", "--db", self.db, cwd=self.root.parent, data=data)
        return json.loads(out[-1])["result"]["structuredContent"]

    def test_link_freshness(self):
        (self.root / "api.ts").write_text("export function F(){}")
        (self.root / "g.ts").write_text("import {F} from './api'; function G(){F()}")
        (self.root / "z.ts").write_text("function Z(){}")
        link = self.root / "client.ts"
        link.symlink_to("g.ts")
        self.index("api.ts", "client.ts")
        self.assertEqual(self.mcp("F")["results"], ["client.ts:1 G"])
        link.unlink()
        link.symlink_to("z.ts")
        self.assertEqual(self.mcp("F")["error"], "STALE_INDEX")
        self.index("api.ts", "client.ts")
        self.assertEqual(self.mcp("F")["results"], [])

    def test_link_import(self):
        (self.root / "api.ts").write_text("export function F(){}")
        (self.root / "public.ts").symlink_to("api.ts")
        (self.root / "g.ts").write_text("import {F} from './public'; function G(){F()}")
        paths = ["public.ts", "g.ts"]
        self.assertEqual(self.cli("callers", "F", *paths), ["g.ts:1 G"])
        self.index(*paths)
        self.assertEqual(self.mcp("F")["results"], ["g.ts:1 G"])
        self.index(*paths, "api.ts", status=2)

    def test_go_directories(self):
        (self.root / "b").mkdir()
        (self.root / "f.go").write_text("package p\nfunc F(){}")
        (self.root / "b/g.go").write_text("package p\nfunc G(){F()}")
        self.index("f.go")
        self.cli("callers", "F", "f.go", "b/g.go", status=2)
        self.index("f.go", "b/g.go", status=2)
        self.assertEqual(self.mcp("F")["results"], [])

    def check_web_sites(self, sources, expected):
        for name, body in sources.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        self.assertEqual(self.cli("callers", "save", *sources), expected)
        self.index(*sources)
        self.assertEqual(self.cli("callers", "save", "--db", self.db), expected)
        self.assertEqual(self.mcp("save")["results"], expected)

    def test_directory_imports(self):
        sources = {"sub.ts": "export function save() {}"}
        for path, spec in [("sub/a.ts", "./"), ("sub/nested/b.ts", "../"),
                           ("c.ts", "./sub/"), ("d.ts", "./sub/.")]:
            sources[path] = "import {save} from '" + spec + "'; function Client(){save()}"
        self.check_web_sites(sources, [])

    def test_web_scope_boundaries(self):
        self.check_web_sites({
            "api.ts": "export function save() {}",
            "x.tsx": """import {save} from './api'
function Outer() {
    function* gen(save: () => void) { save(); yield 1; }
    const g = function*(save: () => void) { save(); yield 1; };
    const f = function save() { save(); };
    class C { f = () => save(); static { save(); } }
    const D = class { static { save(); } };
    save();
}""",
        }, ["x.tsx:8 Outer"])

    def test_alias_preserves_internal_link(self):
        repo = self.root / "repo"
        repo.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(repo)
        (repo / "self").symlink_to(".")
        (repo / "api.ts").write_text("export function F(){}")
        (repo / "client.ts").write_text("import {F} from './self/api'; function C(){F()}")
        for path in ["self/api.ts", alias / "self/api.ts"]:
            self.assertEqual(self.cli("callers", "F", path, "client.ts", cwd=repo), ["client.ts:1 C"])

    def test_numeric(self):
        (self.root / "x:y.go").write_text("package p\nfunc A(){F()}\n" + "\n"*7 + "func B(){F()}\nfunc F(){}\n")
        expect = ["x:y.go:2 A", "x:y.go:10 B"]
        self.assertEqual(self.cli("callers", "F", "x:y.go"), expect)
        self.index("x:y.go")
        self.assertEqual(self.cli("callers", "F", "--db", self.db), expect)
        self.assertEqual(self.mcp("F")["results"], expect)

    def test_package_rollback(self):
        a = self.root / "a.go"
        b = self.root / "b.go"
        a.write_text("package /* doc */ p\nfunc F(){}\n")
        b.write_text("package p\nfunc A(){F()}\n")
        self.index("a.go", "b.go")
        self.assertEqual(self.mcp("F")["results"], ["b.go:2 A"])
        b.write_text("package /* doc */ q\nfunc A(){F()}\n")
        self.index("a.go", "b.go", status=1)
        self.assertEqual(self.mcp("F")["error"], "STALE_INDEX")
        self.assertEqual(self.cli("callers", "F", "--db", self.db), ["b.go:2 A"])

    def test_nested_import_and_filtered_pages(self):
        api = self.root / "api.ts"
        api.write_text("export function save() {}")
        (self.root / "noise.ts").write_text("import {save} from './other'; function N() {" + "save();" * 110 + "}")
        view = self.root / "view.tsx"
        view.write_text("import {save} from './api'; function Real(){ save() }\n")
        paths = ["noise.ts", api, "view.tsx"]
        self.index(*paths)
        expected = ["view.tsx:1 Real"]
        self.assertEqual(self.mcp("save")["results"], expected)
        view.write_text(view.read_text() + 'declare module "virtual" { import {save} from "./other" }')
        self.assertEqual(self.index(*paths), ["parsed=1 reused=2 removed=0"])
        self.assertEqual(self.cli("callers", "save", *paths), expected)
        self.assertEqual(self.mcp("save")["results"], expected)
        self.index("--full", *paths)
        self.assertEqual(self.mcp("save")["results"], expected)

    def test_obsolete_index(self):
        (self.root / "a.go").write_text("package p\nfunc F(){}\n")
        self.index("a.go")
        with sqlite3.connect(self.db) as db:
            # v1 stored an already rendered hit instead of typed location columns.
            db.executescript("""
                DROP TABLE vena_calls;
                CREATE TABLE vena_calls(path TEXT NOT NULL, name TEXT NOT NULL,
                    spec TEXT NOT NULL, hit TEXT NOT NULL);
                CREATE INDEX vena_calls_name ON vena_calls(name);
                CREATE INDEX vena_calls_path ON vena_calls(path);
                INSERT INTO vena_calls VALUES ('a.go', 'F', '', 'a.go:2 Old');
                UPDATE vena_meta SET format='vena-callers-v1';
                UPDATE vena_files SET digest='v1:obsolete';
            """)
        self.index("a.go", status=1)
        (self.root / "bad.go").write_text("package p\nfunc (")
        self.index("--full", "a.go", "bad.go", status=1)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT hit FROM vena_calls").fetchone(), ("a.go:2 Old",))
        self.cli("callers", "F", "--db", self.db, status=1)
        self.assertEqual(self.mcp("F")["error"], "INDEX_UNAVAILABLE")
        self.assertEqual(self.index("--full", "a.go"), ["parsed=1 reused=0 removed=0"])
        self.assertEqual(self.mcp("F")["results"], [])


if __name__ == "__main__":
    unittest.main()
