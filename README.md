<img src="assets/icon.svg" width="64" height="64" alt="">

# Vena

Vena is a proposed offline code intelligence engine for AI agents, written in Blood. Its first question is practical. If I change this function, which callers should I read, why, and does that answer still describe my checkout?

**Five probes work.** One native Blood CLI finds syntax candidates in one Go package and explicitly supplied TypeScript/TSX modules. Use a fresh in-memory scan or a [persistent bsqlite snapshot](docs/INDEX_PROBE.md). A [stdio MCP server](docs/MCP.md) exposes vena_callers. The [concurrency probe](docs/CONCURRENCY_PROBE.md) isolates worktrees by checkout directory and publishes snapshots atomically. Automatic discovery and performance comparisons remain future work.

With Blood 0.0.19 and Clang on Apple Silicon, from the checkout root:

```sh
sh native/prepare.sh
blood pkg fetch
blood test --engine native
blood check && blood lint && blood build -o vena
sh tests/callers.sh
sh tests/web.sh
sh tests/paths.sh
sh tests/prepare.sh
sh tests/index.sh  # requires sqlite3 for independent checks
python3 tests/mcp.py ./vena
python3 tests/regressions.py ./vena
python3 tests/publish.py
python3 tests/worktree.py ./vena
python3 tests/concurrency.py ./vena
./vena callers CreateProject fixtures/go/*.go
./vena callers createProject fixtures/web/*.ts fixtures/web/*.tsx
./vena callers ProjectForm fixtures/web/*.tsx

# Supply the complete file set on every refresh. Omitted paths are removed.
db="$(mktemp -d)/index.db"
./vena index --db "$db" fixtures/go/*.go fixtures/web/*.ts fixtures/web/*.tsx
./vena callers createProject --db "$db"
```

Preparation fetches pinned sources once. See [dependencies](native/README.md) and [Go findings](docs/GO_PROBE.md) and [TypeScript/TSX findings](docs/WEB_PROBE.md).

- [Vision](docs/VISION.md) · [Roadmap and staffing](ROADMAP.md) · [48-hour experiment](docs/PROOF_OF_CONCEPT.md)
- [Research and licenses](docs/RESEARCH.md) · [Competitors](docs/COMPETITORS.md) · [Risks](docs/TECHNICAL_RISKS.md)
- [Architecture](docs/ARCHITECTURE.md) · [Data model](docs/DATA_MODEL.md) · [Parser](docs/decisions/0001-core.md) · [Storage](docs/decisions/0002-storage.md) · [Evidence](docs/decisions/0003-evidence.md) · [Independent reviews](docs/REVIEW.md)
- [CLI](docs/CLI.md) · [MCP](docs/MCP.md) · [Testing](docs/TESTING.md)
- [Contributors](CONTRIBUTING.md) · [Agents](AGENTS.md)

Open-source release intended. License selection is pending.
