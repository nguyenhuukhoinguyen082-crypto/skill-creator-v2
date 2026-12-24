# Changelog

Notable changes to skill-creator-v2. Versions use semantic versioning.

## 2.1.0 - 2026-12-24

### Added

- `references/08-security-and-safety.md`: threat model, OWASP Agentic Skills Top 10 mapping, capability flags, least privilege, safe script rules, secret and logging hygiene, supply chain and provenance, untrusted external content, identity/persistence protection, prompt-injection safety evals, author and pre-install checklists, scanner limits.
- Lint checks: `secret-scan`, `unsafe-code`, `exfil-chain`, `allowed-tools-risk`, `capability-disclosure`, `license`, `version-metadata`, `changelog`, `eval-coverage`, `assertion-quality`.
- Lint JSON output: `capability_flags` and `capability_evidence` for `docs_only`, `executes_scripts`, `network_calls`, `reads_secrets`, `untrusted_install`.
- Stage 1 prior-art and dedup check; Stage 3 trust boundary; Stage 5 static audit and security review; six-part Output Contract with Security.
- Scaffold emits `license: MIT`, quoted `metadata.version`, `CHANGELOG.md`, 12 trigger queries (6/6), and a plugin `LICENSE`.

### Changed

- Rubric expanded from 26 checks / 8 categories to 36 checks / 9 categories; still 100 points.
- `frontmatter-keys` validates the types and limits of all six spec fields.
- Trigger minimum raised to 12 queries (6 should-trigger, 6 should-not-trigger); eval set needs edge, failure, or negative coverage; vague assertions are flagged.
- References 01-07 and the auditor brief updated for prior art, focused scope, provenance, 2026 eval rigor, the new rubric and schemas, and harness permission semantics.

## 2.0.0 - 2026-12-22

- First complete release: 10-stage pipeline, 26-check 100-point rubric, stdlib-only tools, eval lab, and plugin packaging.
