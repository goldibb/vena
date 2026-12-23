# Independent design review · 2026-12-23

Both reviewers received the same design tree `b2d2d6792e45887d8d38ec6cbbbfe79b181ebf95` and brief independently. Static review only. The revisions below are the maintainer proposal after review. Neither reviewer has approved this revised version.

| Reviewer | Verdict on initial plan | Estimate for two implementers |
|---|---|---|
| Gemini 4 Neon | Conditional stop before coding. Reduce dual FFI risk, address process isolation and language coverage | 4–6 working days for full PoC, 12–18 weeks for MVP with toolchain reserve |
| GPT-6.3 Astra | Conditional go for feasibility only. Demand integrated linking, invalidation tests and an agent exercising edges | 48–80 person-hours for PoC, 3–5 weeks for Go, 9–15 weeks for MVP excluding compiler repair |

## Disposition

- Both challenged the 48-hour scope, the search-only demo and numeric-only JSON-RPC claim. Split decision from completion, test callers across a rename, correct the ID contract.
- Adopt Neon's bsqlite-first experiment, pending provenance. Retain Astra's combined-binary gate with the chosen storage engine. Keep all four languages in the full experiment. The official grammar mirror reduces the generation risk.
- Keep parsing outside MCP. Add crash and sanitizer checks, memory and WAL gates, explicit Go and TS cases and real-file recall checks. Re-extract on rule or grammar changes.
- Retain strict hashing for dependency answers despite I/O risk. Timestamp shortcuts can miss edits. Make snapshot-only use explicit. Revisit after measurements.
- License selection, resource ceilings and acceptable recall are proposed decisions. Validate actual dependency closure before integration. No runtime or performance claims follow from review.
