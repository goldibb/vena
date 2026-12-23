"""Known same-name sites, one true match and three distinct reasons for rejection."""
from pathlib import Path
import tempfile, subprocess, json, sys

binary = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "api.ts").write_text("export function save() {}")
    (root / "other.ts").write_text("export const n = 1")
    for i, spec in enumerate(["./api", "./absent", "./other", "external"]):
        (root / f"x{i}.ts").write_text(f"import {{save}} from '{spec}'; function C() {{save()}}")
    files = sorted(root.glob("*.ts"))
    db = root / "index.db"
    subprocess.run([binary, "index", "--db", db, *files], check=True)
    for args in (files, ["--db", db]):
        p = subprocess.run([binary, "callers", "save", *args, "--explain"], text=True, capture_output=True)
        assert p.returncode == 0, p.stderr
        d = json.loads(p.stderr.splitlines()[-1])
        assert d["candidates"] == 4 and d["result_count"] == 1, d
        assert d["excluded"] == d["unsupported_import"] == d["unresolved_import"] == 1, d
        assert d["duration_ns"] >= d["manifest_ns"] >= 0
    for parsed, reused in [(0, 6), (1, 5)]:
        if parsed:
            (root / "api.ts").write_text("export function save() { return 1 }")
        p = subprocess.run([binary, "index", "--db", db, *files, "--explain"], text=True, capture_output=True)
        assert p.returncode == 0, p.stderr
        d = json.loads(p.stderr.splitlines()[-1])
        assert d["operation"] == "index" and d["snapshot_state"] == "published", d
        assert (d["parsed"], d["reused"]) == (parsed, reused)
print("Diagnostic reasons passed")
