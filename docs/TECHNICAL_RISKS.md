# Risk register

Priority reflects potential harm and uncertainty before experimentation.

| Priority and owner | Signal | Response and release consequence |
|---|---|---|
| Critical · integration | Compiler crash, nondeterministic build, mismatched store | Pin release and isolate minimal case. Block on reproducibility, bring language decisions to owner |
| Critical · grammar | Wrong spans, missing scanner, dangling C view | ABI check, handle ownership tests and sanitizer run for shim. Disable affected adapter on failure |
| Critical · data | Partial publication, stale edge or cross-root read | Transaction, lookup invalidation, rebuild oracle and process fault tests. Block release |
| Critical · interface | Private text reaches another root or provider | Fixed roots, secret exclusions, synthetic remote sessions only, no telemetry. Block release |
| High · resolution | Syntax mistaken for semantic certainty | Label evidence, keep unresolved sites, audit hand-labeled recall and false positives |
| High · integration | Source or transitive terms unclear | Exclude until provenance is complete. Separate reference and shipping inventory |
| High · data | Large monorepo exhausts memory, disk or WAL | Stream one tree, bound buffers and traversal, cap text, close readers. Report partial coverage. Measure after MVP |
| High · query | Budget misread as actual token usage | Expose unit, bytes and omissions. Defer tokenizer integrations |
| High · product | No task benefit beyond existing tools | Require real edit walkthrough before expansion. Drop low-value features |
| Medium · interface | Client protocol drift | Version negotiation and recorded compatibility matrix. Keep CLI independent |
