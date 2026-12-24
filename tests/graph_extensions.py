"""Read back synthetic adapter publications with an independent SQLite client.

Expected values are labelled by hand. Comparing an update with a full rebuild
cannot catch a mistake that both of them share.
"""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
repository = Path(__file__).resolve().parent.parent
GAPS = ("missing", "ambiguous", "excluded", "unsupported", "other_roles")
ORDER = ("tag", "endpoint", "key", "path", "start", "stop", "role", "relation", "site", "peer")


def connect(folder):
    return sqlite3.connect(next(folder.glob("*.db")))


def image(folder):
    with connect(folder) as db:
        return {name: sorted(db.execute("SELECT * FROM graph_" + name))
                for name in ("streams", "preparation", "coverage", "seals", "symbols", "files")}


def streams(result):
    """Replace the references in every stream row by the names they stand for."""
    symbols = {ref: endpoint for ref, endpoint, *_ in result["coverage"]} | {0: ""}
    files = {ref: path for ref, path, _ in result["seals"]}
    rows = [json.loads(row[-1]) for row in result["streams"]]
    for row in rows:
        row.update(endpoint=symbols[row["endpoint"]], peer=symbols[row["peer"]], path=files[row["file"]])
        row["site"] = "{path}:{start}:{stop}:{role}".format(**row)
    return rows


class GraphCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root, self.cache = self.base / "src", self.base / "cache"
        self.root.mkdir()
        self.cache.mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(text.encode())

    def run_vena(self, *args, status=0, timeout=30):
        proc = subprocess.run([binary, *args], cwd=self.root, capture_output=True, text=True, timeout=timeout)
        self.assertEqual(proc.returncode, status, proc)
        return proc.stdout

    def refresh(self, *flags, folder=None, **options):
        return self.run_vena("index", "--cache", folder or self.cache, *flags, "--discover", **options)

    def check(self, parsed):
        """Refresh, then require the same image from an empty cache."""
        self.assertTrue(self.refresh().startswith(f"parsed={parsed} "))
        fresh = Path(tempfile.mkdtemp(dir=self.base))
        self.refresh("--full", folder=fresh)
        actual = image(self.cache)
        self.assertEqual(actual, image(fresh))
        return actual

    def facts(self):
        return {path: json.loads(raw) for path, _, _, raw in image(self.cache)["files"]}

    def exposures(self, path):
        return {d["name"]: d["exposure"] for d in self.facts()[path]["declarations"]}

    def lines(self, path):
        """Map each use to its published line, or None if withheld."""
        source = (self.root / path).read_bytes()
        return [(s["spelling"], source[s["line_start"]:s["line_end"]].decode() if s["line_end"] else None)
                for s in self.facts()[path]["sites"]]


class RebuildTest(GraphCase):
    def setUp(self):
        super().setUp()
        self.write("f.go", "package p\nfunc Ż(\n x int,\n) int { return x }\nfunc ż() {}")
        self.write("web.ts", "export const f = (x: number) => x + 1;\n"
                   "function G() {\n f();\n f(); /* first\n last */\n missing();\n}\n"
                   "export default function D() {}")
        self.write("u.ts", 'import { f } from "./web"; function U() { f() }')
        self.result = self.check(3)

    def damage(self, *statements):
        with connect(self.cache) as db:
            for sql in statements:
                db.execute(sql)

    def test_published_facts(self):
        result = self.result
        names = {name: key for key, path, name, kind, _ in result["symbols"] if kind == "function"}
        files = self.facts()
        upper, lower = files["f.go"]["declarations"]
        self.assertEqual((upper["extent"], upper["signature_end"], upper["exposure"]), (10, 32, "export"))
        self.assertEqual(lower["exposure"], "local")
        arrow, caller, default = files["web.ts"]["declarations"]
        self.assertEqual((arrow["extent"], arrow["signature_end"], arrow["body"], arrow["implementation"], arrow["body_end"]), (13, 31, 17, 32, 37))
        self.assertEqual((caller["exposure"], default["exposure"]), ("local", "default"))
        rows = streams(result)
        with connect(self.cache) as db:
            self.assertLessEqual({r["site"] for r in rows}, {key for key, in db.execute("SELECT id FROM graph_sites")})
        tuples = [tuple(row[k] for k in ORDER) for row in rows]
        self.assertEqual(tuples, sorted(set(tuples)))
        self.assertEqual([r["path"] for r in rows if r["tag"] == "incoming" and r["endpoint"] == names["f"]],
                         ["u.ts", "web.ts", "web.ts"])
        counts = json.loads(result["preparation"][0][1])
        self.assertEqual((counts["declarations"], counts["decisions"]), (6, 6))
        self.assertEqual(counts["entries"], len(rows))
        self.assertTrue(0 < counts["largest"] < counts["bytes"])

    def test_unchanged_and_edited_input(self):
        self.assertEqual(self.check(0), self.result)
        self.write("web.ts", "export function other() {}")
        rows = streams(self.check(1))
        self.assertNotIn("incoming", [row["tag"] for row in rows])
        self.assertIn("probe", [row["tag"] for row in rows])

    def test_incomplete_extension_is_rebuilt(self):
        for statements in (
            ("DROP INDEX graph_stream_unique", "CREATE INDEX graph_stream_unique ON graph_streams(digest)"),
            ("DROP TABLE graph_coverage",),
            ("DELETE FROM graph_preparation",),
            ("DELETE FROM graph_coverage",),
            ("DELETE FROM graph_streams WHERE seq = 2",),
            ("DELETE FROM graph_seals WHERE path = 'web.ts'",),
        ):
            with self.subTest(statements):
                self.damage(*statements)
                self.assertEqual(self.check(3), self.result)

    def test_v1_cache_answers_before_and_after_migration(self):
        before = self.run_vena("callers", "f", "--cache", self.cache)
        self.assertIn("web.ts:3", before)
        search = ("search", "f", "--cache", self.cache, "--json")
        found = json.loads(self.run_vena(*search))["results"]
        self.assertEqual([(hit["path"], hit["bodySpan"]) for hit in found], [("web.ts", [17, 37])])
        added = ("signature_end", "implementation", "exposure")
        with connect(self.cache) as db:
            for path, raw in db.execute("SELECT path, facts FROM graph_files").fetchall():
                facts = json.loads(raw)
                facts["declarations"] = [{k: v for k, v in d.items() if k not in added} for d in facts["declarations"]]
                facts["sites"] = [{k: v for k, v in s.items() if not k.startswith("line_")} for s in facts["sites"]]
                db.execute("UPDATE graph_files SET facts=? WHERE path=?", (json.dumps(facts, separators=(",", ":")), path))
        self.damage("UPDATE graph_meta SET format='vena-graph-v1'",
                    "UPDATE graph_files SET extractor=replace(extractor, 'extractor12', 'extractor11')",
                    "UPDATE graph_symbols SET declaration=json_remove(declaration, '$.signature_end', '$.implementation', '$.exposure')"
                    " WHERE kind='function'",
                    *("DROP TABLE graph_" + t for t in ("streams", "preparation", "coverage", "seals")))
        self.assertEqual(self.run_vena("callers", "f", "--cache", self.cache), before)
        # Search needs the facts of its own format and never repairs a cache.
        for mode in ("--strict", "--snapshot-only"):
            answer = json.loads(self.run_vena(*search, mode, status=4))
            self.assertEqual((answer["error"], answer["results"]), ({"code": "INDEX_UNAVAILABLE"}, []))
        self.assertEqual(self.check(3), self.result)
        self.assertEqual(json.loads(self.run_vena(*search))["results"], found)

    def test_changed_facts_stop_the_refresh(self):
        with connect(self.cache) as db:
            raw, = db.execute("SELECT facts FROM graph_files WHERE path='web.ts'").fetchone()
            facts = json.loads(raw)
            # Still well formed, so only the seal can reject it.
            facts["declarations"][0]["exposure"] = "local"
            db.execute("UPDATE graph_files SET facts=? WHERE path='web.ts'",
                       (json.dumps(facts, ensure_ascii=False, separators=(",", ":")),))
        path = next(self.cache.glob("*.db"))
        original = path.read_bytes()
        self.refresh(status=1)
        self.assertEqual(original, path.read_bytes())
        self.refresh("--full")
        self.assertEqual(image(self.cache), self.result)

    def test_foreign_metadata_stops_the_refresh(self):
        path = next(self.cache.glob("*.db"))
        original = path.read_bytes()
        for sql in ("UPDATE graph_meta SET format='vena-graph-v0'", "UPDATE graph_meta SET root='/other'",
                    "INSERT INTO graph_meta SELECT * FROM graph_meta"):
            with self.subTest(sql):
                path.write_bytes(original)
                self.damage(sql)
                damaged = path.read_bytes()
                self.refresh(status=1)
                self.assertEqual(path.read_bytes(), damaged)
                self.assertNotIn("u.ts", self.run_vena("callers", "f", "--cache", self.cache, status=1))

    def test_facts_stay_with_their_file(self):
        with connect(self.cache) as db:
            facts = dict(db.execute("SELECT path, facts FROM graph_files"))
            seals = dict(db.execute("SELECT path, digest FROM graph_seals"))
            for path, other in (("web.ts", "u.ts"), ("u.ts", "web.ts")):
                db.execute("UPDATE graph_files SET facts=? WHERE path=?", (facts[other], path))
                db.execute("UPDATE graph_seals SET digest=? WHERE path=?", (seals[other], path))
        self.refresh(status=1)


class CoverageTest(GraphCase):
    def setUp(self):
        super().setUp()
        self.write("lib.ts", "export function f() {}\nexport function over(x: string): void;\n"
                   "export function over(x: any) {}\n")
        self.write("m.ts", "export function m() {}\n")
        self.write("m.tsx", "export function m() {}\n")
        self.write("self.ts", 'import { s } from "./self";\nexport function s() {}\n')
        self.write("use.ts", 'import { f } from "./lib";\nimport { over } from "./lib";\n'
                   'import { m } from "./m";\nimport type { T } from "./lib";\n'
                   "function g(p: any) {\n f();\n g();\n nope();\n over();\n m();\n T();\n p();\n}\n")
        self.write("go/x.go", "package p\nfunc d() { d() }\n")
        self.write("go/y.go", "package p\nfunc d() {}\n")
        self.result = self.check(7)
        self.ids = {}
        for key, path, name, _, _ in self.result["symbols"]:
            self.ids.setdefault((path, name), []).append(key)

    def test_gap_counts(self):
        # Incoming, outgoing and shared gaps, each in GAPS order.
        none = (0, 0, 0, 0, 0)
        expected = {
            ("lib.ts", ""): ((0, 0, 0, 0, 3), none, none),
            ("lib.ts", "f"): ((0, 0, 0, 0, 1), none, none),
            ("lib.ts", "over"): ((0, 0, 0, 1, 1), none, none),
            ("m.ts", ""): ((0, 1, 0, 0, 2), none, none),
            ("m.tsx", ""): ((0, 1, 0, 0, 2), none, none),
            ("m.ts", "m"): (none, none, none),
            ("m.tsx", "m"): (none, none, none),
            ("self.ts", ""): ((0, 0, 0, 0, 1), (0, 0, 0, 0, 2), (0, 0, 0, 0, 1)),
            ("self.ts", "s"): ((0, 0, 0, 0, 1), none, none),
            ("use.ts", ""): (none, (0, 0, 0, 0, 8), none),
            ("use.ts", "g"): (none, (1, 1, 1, 2, 0), none),
            ("go/x.go", ""): (none, none, none),
            ("go/y.go", ""): (none, none, none),
            ("go/x.go", "d"): ((0, 1, 0, 0, 0), (0, 1, 0, 0, 0), (0, 1, 0, 0, 0)),
            ("go/y.go", "d"): ((0, 1, 0, 0, 0), none, none),
        }
        self.assertEqual(set(self.ids), set(expected))
        summaries = {endpoint: summary for _, endpoint, summary, _ in self.result["coverage"]}
        self.assertEqual(len(summaries), len(self.result["symbols"]))
        for symbol, keys in self.ids.items():
            for key in keys:
                summary = json.loads(summaries[key])
                actual = tuple(tuple(summary[side][gap] for gap in GAPS) for side in ("incoming", "outgoing", "shared"))
                self.assertEqual(actual, expected[symbol], symbol)
                self.assertTrue(summary["partial"])

    def test_stream_rows(self):
        def rows(tag, endpoint):
            return [(r["path"], r["relation"], r["start"], r["peer"]) for r in streams(self.result)
                    if r["tag"] == tag and r["key" if tag == "probe" else "endpoint"] == endpoint]

        source = (self.root / "use.ts").read_text()
        key = lambda path, name="": self.ids[path, name][0]
        use, g, lib, f = key("use.ts"), key("use.ts", "g"), key("lib.ts"), key("lib.ts", "f")
        at = {name: source.index(f" {name}();") + 1 for name in ("f", "g", "nope", "over", "m", "T", "p")}
        named = {name: source.index("{ " + name) + 2 for name in ("f", "over", "m", "T")}
        self.assertEqual(rows("incoming", f), [("use.ts", "call", at["f"], g)])
        self.assertEqual(rows("incoming", g), [("use.ts", "call", at["g"], g)])
        self.assertEqual(rows("outgoing", g), [("use.ts", "call", at["f"], f), ("use.ts", "call", at["g"], g)])
        self.assertEqual(rows("reference-in", f), [("use.ts", "import", named["f"], use)])
        self.assertEqual(rows("reference-in", lib), [("use.ts", "module", named[n], use) for n in ("f", "over", "T")])
        self.assertEqual(rows("reference-out", use), [
            ("use.ts", "import", named["f"], f), ("use.ts", "module", named["f"], lib),
            ("use.ts", "module", named["over"], lib), ("use.ts", "module", named["T"], lib)])
        for over in self.ids["lib.ts", "over"]:
            self.assertEqual(rows("alternative", over), [
                ("use.ts", "import", named["over"], use), ("use.ts", "call", at["over"], g)])
        unresolved = [("use.ts", "import", named["m"], use), ("use.ts", "module", named["m"], use),
                      ("use.ts", "call", at["m"], g)]
        encode = lambda *parts: json.dumps(parts, separators=(",", ":"))
        self.assertEqual(rows("alternative", key("m.ts")), unresolved)
        self.assertEqual(rows("alternative", key("m.tsx")), unresolved)
        self.assertEqual(rows("probe", encode("module", "m.ts")), unresolved)
        self.assertEqual(rows("probe", encode("module", "lib.ts")), [
            ("use.ts", "import", named["over"], use), ("use.ts", "call", at["over"], g)])
        self.assertEqual(rows("probe", encode("value", encode("use.ts", "", "nope"))),
                         [("use.ts", "call", at["nope"], g)])
        self.assertEqual(rows("probe", encode("value", encode("lib.ts", "", "over"))), [
            ("use.ts", "import", named["over"], use), ("use.ts", "call", at["over"], g)])


class AdapterTest(GraphCase):
    def test_lines_inside_owners(self):
        self.write("a.go", "package p\nfunc F() {\n\tG()\r\n\tG(`a\nb`)\n}\nfunc G() { F() }; func H() { F() }\n")
        self.write("a.ts", "function g() {\n f();\n f(); /* a\n b */\n f(`a\nb`);\n}\nfunction f() { g(); }\n"
                   "const p = () => g(), q = 1;\n")
        self.write("type.ts", "function h() {\n  g<`a${\n    Q\n  }b`>();\n}\nfunction g() {}\n")
        self.refresh()
        self.assertEqual(self.lines("a.go"), [("G", "\tG()\r\n"), ("G", None), ("F", None), ("F", None)])
        self.assertEqual(self.lines("a.ts"), [
            ("f", " f();\n"), ("f", None), ("f", None), ("g", "function f() { g(); }\n"), ("g", None)])
        self.assertEqual(self.lines("type.ts"), [("g", None)])

    def test_lines_at_owner_bounds(self):
        # The last use of each file and whether its owner holds the whole line.
        cases = (
            ("const h = () => 1, p = () => { g();\n};\n", False),
            ("const p = () => {\n g(); }, h = () => 1;\n", False),
            ("const p = () => {\n g(); }; // note\n", False),
            ("function f() {\n const x = 1; g();\n}\n", True),
            ("function f() { g(); }\r\n", True),
            ("\tfunction f() { g(); } \t\n", True),
            ("package p\nfunc F() { g() } // note\n", False),
            ("package p\nfunc F() {\n\tx := 1; g(x)\n}\n", True),
            ("package p\n/* note */ func F() { g() }\n", False),
            ("package p\nfunc F() { g() }\n", True),
            ("package p\nfunc F() { g() }", True),
            ("function f() { g(); }", True))
        # Each file has its own folder, so two Go files are not one package.
        paths = [f"{i}/a.{'go' if text.startswith('package') else 'ts'}" for i, (text, _) in enumerate(cases)]
        for path, (text, _) in zip(paths, cases):
            self.write(path, text)
        self.refresh()
        for path, (text, inside) in zip(paths, cases):
            with self.subTest(text):
                line = next(line for line in text.splitlines(keepends=True) if "g(" in line)
                self.assertEqual(self.lines(path), [("g", line if inside else None)])

    def test_line_numbers_and_import_lines(self):
        self.write("a.ts", 'import { f } from "./b";\nimport { e } from "./b";\nimport {\n  g } from "./b"; import { h } from "./b";\n')
        self.write("a.go", "package p\n\nfunc F() {\n\tF()\n}\n")
        self.refresh()
        facts = self.facts()
        numbers = {path: [(s["spelling"], s["line"]) for s in facts[path]["sites"]] for path in facts}
        self.assertEqual(numbers, {"a.ts": [("f", 1), ("e", 2), ("g", 4), ("h", 4)], "a.go": [("F", 4)]})
        self.assertEqual(self.lines("a.ts"), [("f", 'import { f } from "./b";\n'), ("e", 'import { e } from "./b";\n'), ("g", None), ("h", None)])
        self.assertEqual([d["line"] for d in facts["a.go"]["declarations"]], [3])

    def test_many_uses_of_one_line_are_scanned_once(self):
        self.write("a.ts", "function f() { " + "g(); " * 8000 + "/*" + "x" * 1000000 + "*/ }\n")
        self.refresh()
        self.assertEqual(sum(line is not None for _, line in self.lines("a.ts")), 8000)
        # This refresh only checks the stored facts, in about 0.1 s. A scan per use takes about 7 s.
        self.refresh(timeout=2)

    def test_duplicate_import_keeps_module_probes(self):
        self.write("lib.ts", "export function f() {}\n")
        self.write("dup.ts", 'import { f } from "./lib";\nimport { f } from "./lib";\n')
        self.refresh()
        probes = {json.loads(row["key"])[0] for row in streams(image(self.cache))
                  if row["tag"] == "probe" and row["relation"] == "import"}
        self.assertEqual(probes, {"module"})

    def test_constrained_file_explains_its_calls(self):
        self.write("a.go", "//go:build linux\n\npackage p\nfunc F() { F() }\n")
        self.refresh()
        with connect(self.cache) as db:
            self.assertEqual(list(db.execute("SELECT relation, reason FROM graph_decisions")), [("call", "build")])

    def test_module_lines(self):
        safe = ("f();\n", "f(); // c\n", "const x = f();\n", "wrap(() => f());\n", "if (true) { f(); }\n",
                "export const x = f();\n", "export default f();\n", "namespace N { export const x = f(); }\n",
                "module M { export const x = f(); }\n")
        shared = ("const x = f(), sib = () => 1;\n", "export const sib = () => 1, x = f();\n", "const big = () => {\n  return 2;\n}, y = f();\n",
                  "namespace N { f(); function inner() {} }\n", "if (true) { f(); function inner() {} }\n",
                  "f(); class C {}\n", "{ class C {} f(); }\n", "f(); 1;\n",
                  "const z = f(`${\nf()}`);\n", "const x = f(), sib = () => {\n return 1;\n};\n",
                  "const o = { m() { return 1 }, x: f() };\n", "namespace N { function h(): void; f(); }\n",
                  "{ namespace N {} f(); }\n", "{ module M {} f(); }\n",
                  "namespace N { import h = M.x; f(); }\n", "declare module 'm' { import h from 'h'; f(); }\n",
                  "declare module 'm' { export { h }; f(); }\n")
        for i, text in enumerate(safe + shared):
            self.write(f"m{i}.ts", text)
        self.refresh()
        for i, text in enumerate(safe + shared):
            with self.subTest(text):
                published = {line for name, line in self.lines(f"m{i}.ts") if name == "f"}
                self.assertEqual(published, {text if text in safe else None})

    def test_exposure(self):
        self.write("clause.ts", "function listed() {}\nexport function direct() {}\nexport { listed };\n")
        self.write("default.tsx", "const App = () => 1;\nexport default App;\n")
        self.write("assign.ts", "function f() {}\nexport = f;\n")
        self.write("alias.ts", "function f() { return 1; }\nfunction g() {}\nnamespace f { export const x = 2; }\n"
                   "export import h = f;\n")
        self.write("nested.ts", "function f() { return 1; }\nnamespace f { export const x = 2; }\n"
                   "export namespace N { export import g = f; }\n")
        # Without an export list every declaration of an ambient module is exported.
        self.write("ambient.d.ts", "declare function f(): void;\nexport declare function g(): void;\n")
        self.write("style.d.css.ts", "declare function f(): void;\nexport declare function g(): void;\n")
        self.write("umd.d.ts", "declare function f(): void;\nexport as namespace Foo;\n")
        self.write("a.d.tsx", "function f() {}\n")
        self.write("gen.d.x/plain.ts", "function f() {}\n")
        self.write("import.ts", "function f() {}\nimport h = N.x;\n")
        self.write("inline.ts", "function f() {}\nexport default function d() {}\n")
        self.write("other.ts", 'function f() {}\nexport { x } from "./clause";\nexport * from "./clause";\nexport {};\n')
        self.refresh()
        self.assertEqual(self.exposures("clause.ts"), {"listed": "unknown", "direct": "export"})
        self.assertEqual(self.exposures("default.tsx"), {"App": "unknown"})
        self.assertEqual(self.exposures("assign.ts"), {"f": "unknown"})
        self.assertEqual(self.exposures("alias.ts"), {"f": "unknown", "g": "unknown"})
        self.assertEqual(self.exposures("nested.ts"), {"f": "unknown"})
        self.assertEqual(self.exposures("ambient.d.ts"), {"f": "unknown", "g": "export"})
        self.assertEqual(self.exposures("style.d.css.ts"), {"f": "unknown", "g": "export"})
        self.assertEqual(self.exposures("umd.d.ts"), {"f": "unknown"})
        self.assertEqual(self.exposures("a.d.tsx"), {"f": "local"})
        self.assertEqual(self.exposures("gen.d.x/plain.ts"), {"f": "local"})
        self.assertEqual(self.exposures("import.ts"), {"f": "local"})
        self.assertEqual(self.exposures("inline.ts"), {"f": "local", "d": "default"})
        self.assertEqual(self.exposures("other.ts"), {"f": "local"})

    def test_prototype_signature_is_its_whole_node(self):
        # Without a semicolon, TypeScript nodes take in the comments up to the next line feed. Go nodes never do.
        cases = (
            ("ts", "function g(): void // tail\n", 0, 26),
            ("ts", "declare function g(): void /* c */\n", 8, 34),
            ("ts", "declare function g(): void /* c */;\n", 8, 35),
            ("ts", "function g(): void /* a\n b */\n", 0, 29),
            ("tsx", "function g(): void /* a\n b */ // c\n", 0, 34),
            ("ts", "function g(): void /* a */\n/* next */\n", 0, 26),
            ("ts", "function g(): void; // tail\n", 0, 19),
            ("ts", "declare function g(): void; /* c */\n", 8, 27),
            ("ts", "function g(): void\n// next\n", 0, 18),
            ("ts", "declare function g(): void\n/* next */\n", 8, 26),
            ("go", "package p\nfunc G() // tail\n", 10, 18),
            ("go", "package p\nfunc H() int /* c */\n", 10, 22))
        for i, (suffix, text, _, _) in enumerate(cases):
            self.write(f"{i}.{suffix}", text)
        self.refresh()
        facts = self.facts()
        for i, (suffix, text, start, end) in enumerate(cases):
            with self.subTest(text):
                decl, = facts[f"{i}.{suffix}"]["declarations"]
                self.assertEqual((decl["extent"], decl["signature_end"], decl["end"], decl["body"]), (start, end, end, 0))

    def test_header_scan_is_linear(self):
        # A scan that restarts per comment needs close to a minute here.
        comments = "/**/" * 64000
        self.write("f.go", "package p\nfunc F()" + comments + "{}")
        self.write("web.ts", "function f()" + comments + "{}\nconst g = () =>" + comments + "1")
        self.write("nested.ts", "const n = " + "x => " * 8000 + "1;\n")
        self.refresh(timeout=10)
        ends = {(path, d["name"]): d["signature_end"] - d["extent"]
                for path, facts in self.facts().items() for d in facts["declarations"]}
        self.assertEqual(ends, {("f.go", "F"): 8, ("web.ts", "f"): 12, ("web.ts", "g"): 9, ("nested.ts", "n"): 8})


class LimitTest(GraphCase):
    def test_overflow_keeps_the_index_usable(self):
        # The hex symbol ID of this name pushes one decision over 1 MiB.
        name = "F" + "x" * 400000
        self.write("a.go", f"package p\nfunc small() {{}}\nfunc user() {{ small() }}\nfunc {name}() {{}}\nfunc big() {{ {name}() }}\n")
        result = self.check(1)
        counts = json.loads(result["preparation"][0][1])
        self.assertGreater(counts["largest"], 1048576)
        self.assertEqual((counts["decisions"], counts["entries"], result["streams"]), (2, 0, []))
        self.assertIn("a.go:3", self.run_vena("callers", "small", "--cache", self.cache))
        self.assertEqual(self.check(0), result)
        self.write("a.go", "package p\nfunc small() {}\nfunc user() { small() }\n")
        self.assertEqual(len(self.check(1)["streams"]), 2)

    def test_long_paths_keep_their_streams(self):
        # Every symbol ID holds its hex path twice, so rows that repeat IDs
        # would need over 64 MiB of text for an image well inside the limits.
        folder = "/".join(letter * 200 for letter in "abcd")
        (self.root / folder).mkdir(parents=True)
        calls = 4500
        self.write(f"{folder}/a.ts", "function f() {}\nfunction g() {\n" + "f();\n" * calls + "}\n")
        self.refresh()
        result = image(self.cache)
        counts = json.loads(result["preparation"][0][1])
        self.assertEqual((counts["decisions"], counts["entries"]), (calls, 2 * calls))
        self.assertLess(counts["bytes"], 33554432)
        self.assertEqual(len(result["streams"]), 2 * calls)
        # A row does not grow with the path or the symbol names.
        self.assertLess(max(len(row[-1]) for row in result["streams"]), 256)


class UppercaseTest(unittest.TestCase):
    @unittest.skipUnless(unicodedata.unidata_version == "15.0.0", "needs Python with Unicode 15.0.0 data")
    def test_table_matches_generator(self):
        subprocess.run([sys.executable, repository / "native/uppercase.py", "--check"], check=True, timeout=30)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
