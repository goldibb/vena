"""Random refresh sequences must equal a fresh full rebuild of the same tree.

Usage: python3 tests/refresh_parity.py BINARY

Main sequence (--cache --discover): after every step of a random sequence of
file changes (add, edit, delete, rename, move to a subdirectory, swap two
contents, revert, no change), every vena_*/graph_* table of the incrementally
refreshed index must equal a fresh --full index of the same tree in a new
cache, and stdout must match the model's own parsed/reused/removed counts.

The --db sequence re-spells the same Go inputs (relative, ./, absolute) and
must equal a full rebuild with the same spellings, display included.

Seeds are fixed and printed on failure. Python standard library only.
"""
import concurrent.futures
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from compact import caller_rows, check_caller_proofs

BINARY = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
SEEDS = list(range(12))
STEPS = 15
DB_STEPS = 6
WORKERS = 4
EXTS = ("go", "ts", "tsx")
WEB_EXTS = ("ts", "tsx")


class ParityError(AssertionError):
    pass


def fail(where, message):
    raise ParityError("%s: %s" % (where, message))


def read_tables(db_path):
    """Every vena_*/graph_* table as sorted rows. Callers rows are compared by
    path, since a refresh gives a changed file a new number. graph_meta is compared
    without three columns: instance is random per database, and generation and
    token move with every publish."""
    uri = db_path.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        names = [row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND (name GLOB 'vena_*' OR name GLOB 'graph_*') ORDER BY name")]
        tables = {}
        check_caller_proofs(db)
        callers = caller_rows(db)
        for name in names:
            if name in ("vena_files", "vena_defs", "vena_calls"):
                rows = callers[name[5:]]
            elif name == "graph_meta":
                rows = db.execute("SELECT format, root, manifest, resolver, next_file_id, next_sym_id, next_site_id, sort_digest FROM graph_meta")
            else:
                rows = db.execute("SELECT * FROM " + name)
            tables[name] = sorted(rows, key=repr)
        return tables


def compare_tables(actual, fresh, where):
    if set(actual) != set(fresh):
        fail(where, "table set differs: incremental-only %s, fresh-only %s"
             % (sorted(set(actual) - set(fresh)), sorted(set(fresh) - set(actual))))
    for name in sorted(actual):
        a, b = actual[name], fresh[name]
        if a != b:
            # Multiset difference, so a duplicated or deleted row is visible.
            only_a = sorted((Counter(a) - Counter(b)).elements(), key=repr)[:3]
            only_b = sorted((Counter(b) - Counter(a)).elements(), key=repr)[:3]
            fail(where, "table %s differs\n  only in incremental: %s\n  only in fresh: %s"
                 % (name, only_a, only_b))


def check_db(db_path, where):
    uri = db_path.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        integrity = [row[0] for row in db.execute("pragma integrity_check")]
        if integrity != ["ok"]:
            fail(where, "integrity_check says %s" % integrity)
        foreign = list(db.execute("pragma foreign_key_check"))
        if foreign:
            fail(where, "foreign_key_check says %s" % foreign[:3])


def far_calls(db_path):
    """Calls bound to a function of another file. Relation 0 is a call."""
    uri = db_path.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        return db.execute("SELECT count(*) FROM graph_edges e JOIN graph_symbols s ON s.sym_id = e.source_sym "
                          "JOIN graph_symbols t ON t.sym_id = e.target_sym "
                          "WHERE e.relation = 0 AND s.file_id <> t.file_id").fetchone()[0]


def run_index(args, cwd, where):
    proc = subprocess.run([BINARY, *args], cwd=cwd, text=True,
                          capture_output=True, timeout=30)
    if proc.returncode != 0:
        fail(where, "index %s exited %d\nstdout: %s\nstderr: %s"
             % (args, proc.returncode, proc.stdout, proc.stderr))
    return proc.stdout


class Gen:
    """Small synthetic Go/TS/TSX sources. Function bodies hold plain calls
    such as '  w0_1(value)' and never declare a local variable, so most calls
    resolve and graph_edges gets call rows. New names are unique per seed,
    but a swap followed by a revert can put the same name into two files."""

    def __init__(self, rng, seed):
        self.rng = rng
        self.seed = seed
        self.counter = 0
        self.files = 0
        self.go_names = []   # declared Go function names

    def _name(self, prefix):
        self.counter += 1
        return "%s%d_%d" % (prefix, self.seed, self.counter)

    def go_name(self):
        return self._name("g")

    def web_name(self):
        return self._name("w")

    def new_file(self, ext, directory=""):
        self.files += 1
        base = "f%d_%d" % (self.seed, self.files)
        return "%s%s.%s" % (directory + "/" if directory else "", base, ext)

    def go_source(self, funcs):
        out = ["package p", ""]
        for name, calls in funcs:
            out.append("func %s(v int) {" % name)
            for call in calls:
                out.append("  %s(v)" % call)
            out.append("}")
            out.append("")
        return "\n".join(out)

    def go_content(self):
        funcs = []
        for _ in range(self.rng.randint(1, 3)):
            name = self.go_name()
            self.go_names.append(name)
            calls = []
            for _ in range(self.rng.randint(0, 3)):
                if self.go_names and self.rng.random() < 0.7:
                    calls.append(self.rng.choice(self.go_names))
                else:
                    calls.append(self.go_name())  # undefined target
            funcs.append((name, calls))
        return self.go_source(funcs)

    def web_source(self, imports, funcs, extra=""):
        lines = []
        for names, module in imports:
            lines.append('import { %s } from "./%s"' % (names, module))
        for name, exported, calls in funcs:
            lines.append(("export " if exported else "") + "function %s(value) {" % name)
            for call in calls:
                lines.append("  %s(value)" % call)
            lines.append("}")
        if extra:
            lines.append(extra)
        return "\n".join(lines) + "\n"

    def web_content(self, ext, disk, rel, allow_empty=False, force_calls=False):
        if allow_empty and self.rng.random() < 0.2:
            return ""
        others = [r for r in disk if r != rel and r.rsplit(".", 1)[1] in WEB_EXTS]
        imports = []
        for _ in range(self.rng.randint(0, min(2, len(others)))):
            other = self.rng.choice(others)
            # Mostly a name that the other file declares, sometimes a missing one.
            declared = re.findall(r"function (\w+)\(", disk[other])
            name = self.rng.choice(declared) if declared and self.rng.random() < 0.8 else self.web_name()
            imports.append((name, other.rsplit(".", 1)[0]))
        funcs = []
        local = []
        for index in range(self.rng.randint(1, 3)):
            name = self.web_name()
            local.append(name)
            calls = []
            if force_calls and index == 0:
                calls.append(self.rng.choice(local))
            for _ in range(self.rng.randint(0, 3)):
                roll = self.rng.random()
                if local and roll < 0.4:
                    calls.append(self.rng.choice(local))      # same-file declaration
                elif imports and roll < 0.8:
                    calls.append(self.rng.choice(imports)[0])  # imported name
                else:
                    calls.append(self.web_name())              # undefined target
            funcs.append((name, self.rng.random() < 0.8, calls))
        extra = ""
        roll = self.rng.random()
        if ext == "tsx" and roll < 0.3:
            extra = "export const %s = () => <div/>" % self.web_name()
        elif roll < 0.4:
            dup = self.web_name()
            extra = ("export function %s(value) {\n}\n"
                     "export function %s(value) {\n}" % (dup, dup))
        elif roll < 0.5:
            over = self.web_name()
            extra = ("function %s(x: number): void;\n"
                     "function %s(x: any) {\n}" % (over, over))
        return self.web_source(imports, funcs, extra)


def build_initial(gen):
    """Eight files: three Go (one call-less, one with a missing target), three
    TS (one with duplicate declarations) and two TSX (one with a component).
    Several calls resolve, so graph_edges gets call rows from the start."""
    disk = {}
    ga1, ga2, gb1, gc1, gc2, gx = (gen.go_name() for _ in range(6))
    gen.go_names.extend([ga1, ga2, gb1, gc1, gc2])
    disk[gen.new_file("go")] = gen.go_source([(ga1, [ga2]), (ga2, [])])
    disk[gen.new_file("go")] = gen.go_source([(gb1, [])])
    disk[gen.new_file("go")] = gen.go_source([(gc1, [ga1]), (gc2, [gx])])
    t2, t1, t3 = (gen.new_file("ts") for _ in range(3))
    tf, tu1, tu2, td, tu3 = (gen.web_name() for _ in range(5))
    disk[t2] = gen.web_source([], [(tf, True, [])])
    disk[t1] = gen.web_source([(tf, t2.rsplit(".", 1)[0])],
                              [(tu1, True, [tf]), (tu2, False, [tu1])])
    dup = ("export function %s(value) {\n}\n"
           "export function %s(value) {\n}" % (td, td))
    disk[t3] = gen.web_source([], [(tu3, True, [td])], dup)
    x1, x2 = (gen.new_file("tsx") for _ in range(2))
    xc, xv, xw = (gen.web_name() for _ in range(3))
    disk[x1] = gen.web_source([(tf, t2.rsplit(".", 1)[0])], [(xv, True, [tf])],
                              "export const %s = () => <div/>" % xc)
    disk[x2] = gen.web_source([(tu1, t1.rsplit(".", 1)[0])], [(xw, True, [tu1])])
    return disk


def update_history(disk, history):
    for rel in list(history):
        if rel not in disk:
            del history[rel]
    for rel, content in disk.items():
        entries = history.setdefault(rel, [])
        if not entries or entries[-1] != content:
            entries.append(content)


def sync(root, disk):
    """Make the checkout match the model: write changed files, remove files
    that left the tree (rename and move included)."""
    for rel, content in disk.items():
        path = root / rel
        if not path.exists() or path.read_text() != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in (".go", ".ts", ".tsx"):
            if path.relative_to(root).as_posix() not in disk:
                path.unlink()


def model_stdout(root, disk, indexed):
    """A file counts as parsed if its path is new or its content differs from
    the last indexed content; reused if both match; removed if it left."""
    keys = set()
    parsed = reused = 0
    for rel, content in disk.items():
        key = str(root / rel)
        keys.add(key)
        if key in indexed and indexed[key] == content:
            reused += 1
        else:
            parsed += 1
    removed = sum(1 for key in indexed if key not in keys)
    return "parsed=%d reused=%d removed=%d\n" % (parsed, reused, removed)


def check_step(seed, step, op, root, cache, base, disk, indexed):
    where = "seed %d step %d op '%s'" % (seed, step, op)
    sync(root, disk)
    out = run_index(["index", "--cache", str(cache), "--discover"], root, where)
    expected = model_stdout(root, disk, indexed)
    if out != expected:
        fail(where, "stdout %r != model %r" % (out, expected))
    cache_db = next(cache.glob("*.db"))
    fresh = Path(tempfile.mkdtemp(dir=base))
    run_index(["index", "--cache", str(fresh), "--full", "--discover"], root, where)
    fresh_db = next(fresh.glob("*.db"))
    check_db(cache_db, where)
    actual = read_tables(cache_db)
    compare_tables(actual, read_tables(fresh_db), where)
    edges = far_calls(cache_db)
    indexed.clear()
    indexed.update({str(root / rel): content for rel, content in disk.items()})
    return edges


def op_add(gen, disk, rng, history):
    ext = rng.choice(EXTS)
    rel = gen.new_file(ext)
    if ext == "go":
        disk[rel] = gen.go_content()
    else:
        disk[rel] = gen.web_content(ext, disk, rel)
    return "add %s" % rel


def op_edit(gen, disk, rng, history):
    rel = rng.choice(sorted(disk))
    ext = rel.rsplit(".", 1)[1]
    if ext == "go":
        content = gen.go_content()
    else:
        content = gen.web_content(ext, disk, rel, allow_empty=True)
    if content == disk[rel]:
        return None
    disk[rel] = content
    return "edit %s" % rel


def op_delete(gen, disk, rng, history):
    if len(disk) <= 1:
        return None
    rel = rng.choice(sorted(disk))
    del disk[rel]
    return "delete %s" % rel


def op_rename(gen, disk, rng, history):
    rel = rng.choice(sorted(disk))
    directory = rel.rsplit("/", 1)[0] if "/" in rel else ""
    ext = rel.rsplit(".", 1)[1]
    new_rel = gen.new_file(ext, directory)
    if new_rel in disk:
        return None
    disk[new_rel] = disk.pop(rel)
    return "rename %s -> %s" % (rel, new_rel)


def op_move(gen, disk, rng, history):
    candidates = [rel for rel in disk if not rel.startswith("sub/")]
    if not candidates:
        return None
    rel = rng.choice(candidates)
    ext = rel.rsplit(".", 1)[1]
    new_rel = gen.new_file(ext, "sub")
    disk[new_rel] = disk.pop(rel)
    return "move %s -> %s" % (rel, new_rel)


def op_swap(gen, disk, rng, history):
    by_ext = {}
    for rel in disk:
        by_ext.setdefault(rel.rsplit(".", 1)[1], []).append(rel)
    pairs = [(a, b) for rels in by_ext.values()
             for i, a in enumerate(rels) for b in rels[i + 1:] if disk[a] != disk[b]]
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    disk[a], disk[b] = disk[b], disk[a]
    return "swap %s <-> %s" % (a, b)


def op_revert(gen, disk, rng, history):
    candidates = []
    for rel, contents in history.items():
        if rel in disk:
            earlier = [c for c in contents[:-1] if c != disk[rel]]
            if earlier:
                candidates.append((rel, earlier))
    if not candidates:
        return None
    rel, earlier = rng.choice(candidates)
    disk[rel] = rng.choice(earlier)
    return "revert %s" % rel


def op_nochange(gen, disk, rng, history):
    return "no change"


def choose_op(gen, disk, rng, history):
    ops = [op_add, op_edit, op_delete, op_rename, op_move, op_swap, op_revert, op_nochange]
    rng.shuffle(ops)
    for op in ops:
        desc = op(gen, disk, rng, history)
        if desc is not None:
            return desc
    return "no change"


def guaranteed_empty(gen, disk, rng):
    """A TS/TSX file becomes empty (an empty .go file would not parse)."""
    candidates = [rel for rel in disk if rel.rsplit(".", 1)[1] in WEB_EXTS]
    rel = rng.choice(candidates)
    disk[rel] = ""
    return "empty %s" % rel


def guaranteed_calls(gen, disk, rng):
    """The file that was just emptied gets calls again."""
    candidates = [rel for rel in disk if disk[rel] == ""]
    if not candidates:
        candidates = [rel for rel in disk if rel.rsplit(".", 1)[1] in WEB_EXTS]
    rel = rng.choice(candidates)
    ext = rel.rsplit(".", 1)[1]
    disk[rel] = gen.web_content(ext, disk, rel, force_calls=True)
    return "calls %s" % rel


def db_edit(gen, disk, active, rng):
    if not active:
        return None
    rel = rng.choice(active)
    content = gen.go_content()
    if content == disk[rel]:
        return None
    disk[rel] = content
    return "edit %s" % rel


def db_add(gen, disk, active, rng):
    rel = gen.new_file("go")
    disk[rel] = gen.go_content()
    active.append(rel)
    return "add %s" % rel


def db_drop(gen, disk, active, rng):
    if len(active) <= 1:
        return None
    rel = rng.choice(active)
    active.remove(rel)
    return "drop %s" % rel


def db_delete(gen, disk, active, rng):
    if len(active) <= 1:
        return None
    rel = rng.choice(active)
    active.remove(rel)
    del disk[rel]
    return "delete %s" % rel


def db_none(gen, disk, active, rng):
    return "no change"


def db_op(gen, disk, active, rng):
    ops = [db_edit, db_add, db_drop, db_delete, db_none]
    rng.shuffle(ops)
    for op in ops:
        desc = op(gen, disk, active, rng)
        if desc is not None:
            return desc
    return "no change"


def db_model(gtree, disk, active, indexed):
    keys = set()
    parsed = reused = 0
    for rel in active:
        key = str(gtree / rel)
        keys.add(key)
        if key in indexed and indexed[key] == disk[rel]:
            reused += 1
        else:
            parsed += 1
    removed = sum(1 for key in indexed if key not in keys)
    return "parsed=%d reused=%d removed=%d\n" % (parsed, reused, removed)


def run_db_sequence(seed, rng, base):
    """One directory of Go files, one package. Every step re-spells the
    inputs (relative, ./, absolute); the fresh rebuild uses the same
    spellings, so vena_files.display must match."""
    gen = Gen(rng, seed)
    gtree = base / "gtree"
    gtree.mkdir()
    db = base / "manual.db"
    disk = {}
    g1, g2, g3, g4, g5, g6 = (gen.go_name() for _ in range(6))
    gen.go_names.extend([g1, g2, g3, g4, g5])
    files = [gen.new_file("go") for _ in range(4)]
    disk[files[0]] = gen.go_source([(g1, [g2]), (g2, [])])
    disk[files[1]] = gen.go_source([(g3, [g1])])
    disk[files[2]] = gen.go_source([(g4, [])])
    disk[files[3]] = gen.go_source([(g5, [g6])])  # g6 is undefined
    active = list(disk)
    indexed = {}
    for step in range(DB_STEPS):
        op = "initial db index" if step == 0 else db_op(gen, disk, active, rng)
        sync(gtree, disk)
        args = []
        for rel in active:
            if step == 0:
                spelling = rel
            elif step == 1:
                spelling = "./" + rel
            elif step == 2:
                spelling = str(gtree / rel)
            else:
                spelling = rng.choice([rel, "./" + rel, str(gtree / rel)])
            args.append(spelling)
        where = "seed %d db step %d op '%s'" % (seed, step, op)
        out = run_index(["index", "--db", str(db), *args], gtree, where)
        expected = db_model(gtree, disk, active, indexed)
        if out != expected:
            fail(where, "stdout %r != model %r" % (out, expected))
        fresh = base / ("dbfresh_%d.db" % step)
        run_index(["index", "--db", str(fresh), "--full", *args], gtree, where)
        check_db(db, where)
        compare_tables(read_tables(db), read_tables(fresh), where)
        indexed.clear()
        indexed.update({str(gtree / rel): disk[rel] for rel in active})


def run_seed(seed):
    rng = random.Random(seed)
    gen = Gen(rng, seed)
    total_calls = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "tree"
        cache = base / "cache"
        root.mkdir()
        cache.mkdir()
        disk = build_initial(gen)
        history = {}
        update_history(disk, history)
        indexed = {}
        total_calls += check_step(seed, 0, "initial index", root, cache, base, disk, indexed)
        for step in range(1, STEPS + 1):
            if step == 1:
                op = guaranteed_empty(gen, disk, rng)
            elif step == 2:
                op = guaranteed_calls(gen, disk, rng)
            elif step == 3:
                op = op_swap(gen, disk, rng, history) or choose_op(gen, disk, rng, history)
            else:
                op = choose_op(gen, disk, rng, history)
            update_history(disk, history)
            total_calls += check_step(seed, step, op, root, cache, base, disk, indexed)
        if total_calls == 0:
            fail("seed %d" % seed,
                 "no call was ever bound to another file; without such calls the run proves little")
        run_db_sequence(seed, rng, base)
    return total_calls


def main():
    if BINARY is None or not BINARY.exists():
        print("usage: python3 tests/refresh_parity.py BINARY", file=sys.stderr)
        return 2
    failures = []
    totals = []
    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(run_seed, seed): seed for seed in SEEDS}
        for future in concurrent.futures.as_completed(futures):
            seed = futures[future]
            try:
                totals.append(future.result())
                print("seed %d: ok" % seed)
            except Exception as error:
                failures.append((seed, error))
                print("seed %d: FAILED\n%s" % (seed, error))
    elapsed = time.time() - started
    if failures:
        print("%d of %d seeds failed" % (len(failures), len(SEEDS)))
        return 1
    print("all %d seeds passed: %d steps each plus the --db sequence, "
          "%d calls bound to another file, %.1fs"
          % (len(SEEDS), STEPS, sum(totals), elapsed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
