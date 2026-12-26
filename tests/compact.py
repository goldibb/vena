"""Read a compact index as plain rows, for tests. Python standard library only.

caller_rows returns the callers tables with paths in place of file numbers,
which depend on the history of an index. graph_rows returns the tables of the graph with public IDs, paths and texts in
place of numbers and codes. reseal repairs what follows from the facts of a
file, so that a test can alter facts and still pass the seals.
"""
import hashlib
import json
import struct

ROLES = ["call", "import", "jsx"]
RELATIONS = ["call", "import", "jsx", "module"]
VISIBILITIES = ["local", "export", "go"]
EXPOSURES = ["local", "export", "default", "unknown"]
GAPS = ["", "parameter", "scope", "prototype"]
OUTCOMES = ["bound", "missing", "ambiguous", "excluded", "unsupported"]
REASONS = ["", "module", "export", "declaration", "type", "specifier", "scope",
           "parameter", "build", "prototype", "duplicate-import"]
TAGS = ["alternative", "incoming", "outgoing", "probe", "reference-in", "reference-out"]
COUNTS = ["missing", "ambiguous", "excluded", "unsupported", "other_roles"]

FUNCTION, DUPLICATE = 1, 64  # Flags of graph_symbols.
COPIES = 256


def check_caller_proofs(db):
    """Check all filter bits and both digests independently, before normalizing file numbers."""
    def field(text):
        data = text.encode("utf-8")
        return struct.pack(">Q", len(data)) + data

    files = db.execute("SELECT file_id, path, digest, pkg, proof FROM vena_files").fetchall()
    facts = {row[0]: ([], hashlib.sha256()) for row in files}
    for tag, table in enumerate(("vena_defs", "vena_calls")):
        for file_id, number, name, *other in db.execute(f"SELECT * FROM {table} NOT INDEXED ORDER BY rowid"):
            names, rows = facts[file_id]
            names.append(name)
            rows.update(struct.pack(">BQ", tag, number))
            rows.update(field(name))
            for text in other:
                rows.update(field(text))
    for file_id, path, digest, pkg, proof in files:
        names, rows = facts[file_id]
        size = min(8192, 1 << (max(32, len(names) * 2) - 1).bit_length())
        bits = bytearray(size)
        for name in set(names):
            h = hashlib.sha256(name.encode("utf-8")).digest()
            for low, high in zip(h[:3], h[3:6]):
                bit = (low + 256 * high) % (8 * size)
                bits[bit // 8] |= 1 << (bit % 8)
        prefix = bits + rows.digest()
        header = struct.pack(">Q", file_id) + field(path) + field(digest) + field(pkg)
        if proof != prefix + hashlib.sha256(header + prefix).digest():
            raise AssertionError(f"wrong callers proof for {path}")


def caller_rows(db):
    """Sorted rows per table. A number without a file becomes a path of its own, so that damage stays visible."""
    files = db.execute("SELECT file_id, path, display, digest, pkg FROM vena_files").fetchall()
    paths = {row[0]: row[1] for row in files}
    out = {"files": sorted((row[1:] for row in files), key=repr)}
    for name in ("defs", "calls"):
        rows = db.execute("SELECT * FROM vena_" + name)
        out[name] = sorted(((paths.get(row[0], "no file %d" % row[0]), *row[1:]) for row in rows), key=repr)
    return out


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def symbol_key(path, pkg, name):
    """The public ID without the suffix of a duplicate, see symbol_key in graph.blood."""
    lang = "go" if path.endswith(".go") else "tsx" if path.endswith(".tsx") else "ts"
    parent = path.rpartition("/")[0]  # The root Go scope is the empty string.
    out = b""
    fields = ["symbol-v1", lang, parent if pkg else path, pkg, path, "function" if name else "module", name, ""]
    for i, field in enumerate(fields):
        if i == 5:
            out += struct.pack(">I", 0)
        out += struct.pack(">I", len(field.encode())) + field.encode()
    return out.hex()


def search_key(name, path, start, function=True):
    return bytes([function]) + name.encode() + b"\0" + path.encode() + b"\0" + struct.pack(">I", start)


def hash64(text):
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big", signed=True)


def _symbols(db):
    """All symbols by number: (public ID, path, name, start, declaration or None, copies)."""
    found = {}
    for row in db.execute(
            "SELECT s.sym_id, f.path, f.pkg, s.flags, s.name, s.start_byte, s.end_byte, s.line_no, s.extent_start, s.extent_end, "
            "s.body_start, s.body_end, s.sig_end, s.impl_start FROM graph_symbols s JOIN graph_files f ON f.file_id = s.file_id ORDER BY s.sym_id"):
        sym, path, pkg, flags, name, start, stop, line, extent, end, body, body_end, signature, implementation = row
        decl = None
        if flags & FUNCTION:
            decl = {"name": name, "visibility": VISIBILITIES[flags >> 2 & 3], "start": start, "stop": stop, "line": line,
                    "extent": extent, "end": end, "body": body, "body_end": body_end, "signature_end": signature,
                    "implementation": implementation, "exposure": EXPOSURES[flags >> 4 & 3]}
        key = symbol_key(path, pkg, name) + ("@%d" % start if flags & DUPLICATE else "")
        found[sym] = (key, path, name, start, decl, flags // COPIES + 1)
    return found


def _sites(db, symbols):
    """All uses by number: (site ID, path, owner ID, facts, copies)."""
    found = {}
    for row in db.execute(
            "SELECT u.site_id, f.path, u.owner_sym, u.role_flags, u.start_byte, u.end_byte, u.line_no, u.line_start, u.line_end, u.gap, "
            "u.spec_span, u.imported_span, u.spelling, u.spec, u.imported FROM graph_sites u JOIN graph_files f ON f.file_id = u.file_id ORDER BY u.site_id"):
        site, path, owner, flags, start, stop, line, line_start, line_end, gap, spec_span, imported_span, spelling, spec, imported = row
        owner_id, _, owner_name, owner_start, _, _ = symbols[owner]
        role = ROLES[flags & 3]
        facts = {"spelling": spelling, "role": role, "start": start, "stop": stop, "line": line, "owner": owner_name,
                 "owner_start": owner_start, "gap": GAPS[gap], "callback": bool(flags & 4), "type_only": bool(flags & 8),
                 "line_start": line_start, "line_end": line_end, "spec": spec, "imported": imported,
                 "spec_start": spec_span >> 32, "spec_end": spec_span & 0xffffffff,
                 "imported_start": imported_span >> 32, "imported_end": imported_span & 0xffffffff}
        # Field order of the struct UseSite, which the seal covers.
        order = ["spelling", "role", "start", "stop", "line", "owner", "owner_start", "gap", "callback", "line_start", "line_end",
                 "spec", "imported", "type_only", "spec_start", "spec_end", "imported_start", "imported_end"]
        found[site] = ("%s:%d:%d:%s" % (path, start, stop, role), path, owner_id, {k: facts[k] for k in order}, flags // COPIES + 1)
    return found


def graph_rows(db):
    """Lists of dicts per table. Lookups name each probe of a file once."""
    files = {row[0]: row[1:] for row in db.execute("SELECT file_id, path, digest, extractor, pkg, conditional FROM graph_files ORDER BY file_id")}
    symbols = _symbols(db)
    sites = _sites(db, symbols)
    out = {"files": [], "symbols": [], "sites": [], "decisions": [], "edges": [], "lookups": [], "coverage": [], "streams": []}
    for path, digest, extractor, pkg, conditional in files.values():
        declarations = [s[4] for s in symbols.values() if s[1] == path and s[4] for _ in range(s[5])]
        uses = [u[3] for u in sites.values() if u[1] == path for _ in range(u[4])]
        facts = {"pkg": pkg, "conditional": bool(conditional), "declarations": declarations, "sites": uses}
        out["files"].append({"path": path, "digest": digest, "extractor": extractor, "facts": facts})
    for key, path, name, _, decl, _ in symbols.values():
        out["symbols"].append({"id": key, "path": path, "name": name, "kind": "function" if decl else "module", "declaration": decl})
    for key, path, owner, facts, _ in sites.values():
        out["sites"].append({"id": key, "path": path, "owner": owner, "evidence": facts})
    for file, site, relation, outcome, reason, binding, alternatives in db.execute(
            "SELECT file_id, site_id, relation, outcome, reason, binding_site, alternatives FROM graph_decisions ORDER BY rowid"):
        numbers = [int(n) for n in alternatives.split(",") if n]
        # The alternatives of a module are files.
        names = [files[n][0] if REASONS[reason] == "module" else symbols[n][0] for n in numbers]
        out["decisions"].append({"site": sites[site][0], "path": files[file][0], "relation": RELATIONS[relation], "outcome": OUTCOMES[outcome],
                                 "reason": REASONS[reason], "alternatives": names, "binding": sites[binding][0] if binding else ""})
    for site, relation, source, target in db.execute("SELECT site_id, relation, source_sym, target_sym FROM graph_edges ORDER BY rowid"):
        out["edges"].append({"site": sites[site][0], "relation": RELATIONS[relation], "source": symbols[source][0], "target": symbols[target][0]})
    for file, probe in db.execute("SELECT file_id, probe FROM graph_deps ORDER BY rowid"):
        out["lookups"].append({"path": files[file][0], "kind": "module" if probe[0] == "m" else "value", "probe": probe[2:]})
    for sym, gaps in db.execute("SELECT sym_id, gaps FROM graph_coverage ORDER BY sym_id"):
        n = json.loads(gaps)
        summary = {side: dict(zip(COUNTS, n[at:at + 5])) for side, at in (("incoming", 0), ("outgoing", 5), ("shared", 10))}
        out["coverage"].append({"endpoint": symbols[sym][0], "summary": summary})
    for file, endpoint, tag, peer, key, order in db.execute(
            "SELECT file_id, endpoint_sym, tag, peer_sym, probe_key, site_ord FROM graph_streams ORDER BY tag, endpoint_sym, probe_key, site_ord"):
        start, stop = struct.unpack(">II", order[-10:-2])
        out["streams"].append({"tag": TAGS[tag], "endpoint": symbols[endpoint][0] if endpoint else "", "key": key, "path": files[file][0],
                               "start": start, "stop": stop, "role": ROLES[order[-2]], "relation": RELATIONS[order[-1]], "peer": symbols[peer][0]})
    return out


def reseal(db, path):
    """Make the seals, counts, sort keys, ID hashes and duplicate flags of one file fit its facts again."""
    file, extractor, pkg, conditional = db.execute("SELECT file_id, extractor, pkg, conditional FROM graph_files WHERE path = ?", (path,)).fetchone()
    starts = {}
    for name, start in db.execute("SELECT name, start_byte FROM graph_symbols WHERE file_id = ? AND flags & 1", (file,)):
        starts.setdefault(name, set()).add(start)
    for sym, flags, name, start in db.execute("SELECT sym_id, flags, name, start_byte FROM graph_symbols WHERE file_id = ?", (file,)).fetchall():
        twice = bool(flags & FUNCTION) and len(starts[name]) > 1
        key = symbol_key(path, pkg, name) + ("@%d" % start if twice else "")
        db.execute("UPDATE graph_symbols SET flags = ?, id_hash = ?, search_ord = ? WHERE sym_id = ?",
                   (flags & ~DUPLICATE | (DUPLICATE if twice else 0), hash64(key), search_key(name, path, start, bool(flags & FUNCTION)), sym))
    symbols = _symbols(db)
    declared = [(s[5], s[4]) for s in symbols.values() if s[1] == path and s[4]]
    used = [(u[4], u[3]) for u in _sites(db, symbols).values() if u[1] == path]

    def seal(about, facts):
        text = "%s:%d:%s%d:%s" % (extractor, len(path.encode()), path, len(about.encode()), about)
        return hashlib.sha256((text + "".join("%d%s" % (n, compact(fact)) for n, fact in facts)).encode()).hexdigest()
    db.execute("UPDATE graph_files SET decl_seal = ?, site_seal = ?, decl_count = ?, site_count = ? WHERE file_id = ?",
               (seal("declarations:%s:%s" % (str(bool(conditional)).lower(), pkg), declared), seal("sites", used), len(declared), len(used), file))
    keys = b"".join(len(key).to_bytes(8, "big") + bytes(key) for key, in db.execute("SELECT search_ord FROM graph_symbols ORDER BY sym_id"))
    db.execute("UPDATE graph_meta SET sort_digest = ?", (hashlib.sha256(keys).hexdigest(),))
