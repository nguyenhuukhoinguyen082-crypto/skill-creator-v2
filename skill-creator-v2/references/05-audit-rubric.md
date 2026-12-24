# 05 - Audit Rubric

Read this in Stages 5 and 9. This is the authoritative scoring rubric implemented by `scripts/lint_skill.py` (v2.1): 100 points across 9 categories and 36 checks, plus five deterministic capability flags. The linter is the fast first pass; the independent auditor in `agents/auditor.md` goes deeper on judgment, security, and adversarial checks.

## Contents

- Scoring model
- Rubric at a glance
- Check reference
- Capability flags
- Score bands and gates
- Security gate
- Adversarial audit checklist
- Finding severity
- Audit report contract
- Fixing findings

## Scoring Model

- Total score is 0-100 across 36 weighted checks in 9 categories.
- Each check earns full weight on pass, half weight (rounded) on warn, and zero on error.
- `passed` is true only when there are zero errors. A high score with an error still fails.
- `lint_skill.py` exits 0 only when there are no errors and the score is at or above `--min-score`.
- Errors are defects to fix. Warnings are defects or gaps to fix or justify in the final report.
- Fatal validity: a missing skill directory or missing `SKILL.md` returns score 0 (one fatal error with max 100), grade Fail, `passed: false`.
- Static checks never prove safety or behavior. Evals prove behavior; the security gate and external review cover what static patterns cannot see.

## Rubric at a Glance

| Category | Points | Checks |
|---|---|---|
| validity | 12 | `skill-md` 2, `frontmatter` 2, `frontmatter-keys` 2, `name-format` 3, `description` 3 |
| trigger | 12 | `description-trigger` 4, `description-length` 2, `description-voice` 2, `description-no-workflow` 2, `description-near-miss` 2 |
| structure | 13 | `body-lines` 4, `body-tokens` 4, `placeholder-scan` 2, `headings` 1, `reference-routing` 2 |
| links | 10 | `links-resolve` 5, `ref-toc` 3, `bundled-resources` 2 |
| security | 22 | `safety-scan` 6, `secret-scan` 4, `unsafe-code` 3, `exfil-chain` 3, `allowed-tools-risk` 2, `untrusted-guard` 2, `capability-disclosure` 2 |
| provenance | 8 | `license` 3, `version-metadata` 3, `changelog` 2 |
| code | 6 | `scripts-compile` 3, `scripts-hygiene` 2, `no-hardcoded-paths` 1 |
| evals | 13 | `eval-readiness` 5, `trigger-evals` 3, `eval-coverage` 3, `assertion-quality` 2 |
| clarity | 4 | `clarity-signals` 4 |

## Check Reference

### Validity - 12 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `skill-md` | 2 | `SKILL.md` exists at the skill root | error (fatal, score 0) |
| `frontmatter` | 2 | Valid YAML frontmatter mapping | error |
| `frontmatter-keys` | 2 | Only the six spec keys (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`); `license` non-empty string; `compatibility` string <= 500 chars; `metadata` string-to-string map; `allowed-tools` non-empty string or list of non-empty strings | warn |
| `name-format` | 3 | Present, <= 64 chars, lowercase kebab-case, equals folder name | error |
| `description` | 3 | Present, <= 1024 chars, no angle brackets | error |

### Trigger - 12 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `description-trigger` | 4 | Explicit trigger cue such as "Use when ..." or "when the user ..." | warn |
| `description-length` | 2 | At least 120 chars and at most 1024 | error above 1024, warn below 120 |
| `description-voice` | 2 | Third person, no first-person pronouns | warn |
| `description-no-workflow` | 2 | No step-by-step or "first ... then ..." workflow summary | warn |
| `description-near-miss` | 2 | Names a boundary such as "Not for ..." | warn |

### Structure - 13 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `body-lines` | 4 | Body after frontmatter <= 500 lines | error above 500, warn at 400 or more |
| `body-tokens` | 4 | Estimated tokens (ceil(words * 1.33), whole file) <= 5000 | error above 5000, warn above 4500 |
| `placeholder-scan` | 2 | No unfinished placeholder markers in SKILL.md, references, or agents | error |
| `headings` | 1 | At least 3 headings in the body | warn |
| `reference-routing` | 2 | Body points to `references/` or includes a reference map | warn |

### Links and Resources - 10 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `links-resolve` | 5 | Every relative markdown link and every backticked bundled path resolves | error |
| `ref-toc` | 3 | Every reference over 100 lines has at least 3 headings (a navigable table of contents) | warn |
| `bundled-resources` | 2 | No empty `references/`, `scripts/`, `agents/`, or `assets/` folders | warn |

Placeholders in backticked paths (wildcards, angle brackets, trailing slash) are skipped by the link check.

### Security - 22 points

The scan covers text and code files under the skill, skipping `evals/`, `workspace/`, caches, `node_modules`, and the linter's own pattern definitions. Python comments and docstrings are blanked before scanning so docs-style mentions in code do not produce hits.

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `safety-scan` | 6 | No pipe-to-shell or download-and-execute commands, encoded execution, recursive root/home deletion, credential path reads, instruction-override or concealment phrases, password-protected archive extraction, or hidden bidi/zero-width unicode | error |
| `secret-scan` | 4 | No known token/key literals, private key blocks, hardcoded credential assignments, or code that prints or logs secret-like values | error |
| `unsafe-code` | 3 | No dynamic evaluation, shell execution through OS or subprocess APIs with shell mode, unsafe YAML load, unsafe deserialization, `new Function`, or PowerShell expression execution in bundled code | warn |
| `exfil-chain` | 3 | Not both `reads_secrets` and `network_calls` capability flags true | warn |
| `allowed-tools-risk` | 2 | No `allowed-tools` field, or only scoped entries; bare shell/write tools, wildcards, and wildcard arguments warn | warn |
| `untrusted-guard` | 2 | Body, references, or agents tell the agent to treat external content as untrusted data | warn |
| `capability-disclosure` | 2 | Docs-only skill, or body/references/agents contain a security, trust, capability, permission, or threat disclosure | warn |

### Provenance - 8 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `license` | 3 | Non-empty `license` in frontmatter, or `LICENSE*` file in the skill root or enclosing plugin root | warn |
| `version-metadata` | 3 | Semantic version in quoted `metadata.version`, or a semantic `version` in the enclosing plugin manifest | warn |
| `changelog` | 2 | Non-empty `CHANGELOG*` file in the skill root or enclosing plugin root | warn |

### Code and Determinism - 6 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `scripts-compile` | 3 | Every bundled `.py` compiles; `.js`/`.mjs`/`.cjs` pass `node --check` when node exists | error |
| `scripts-hygiene` | 2 | Every non-helper script exposes `--help`, a usage line, a main guard, or argv handling | warn |
| `no-hardcoded-paths` | 1 | No machine-specific home or temp paths in scripts | warn |

Underscore-prefixed modules are treated as shared helpers, not CLIs.

### Evals - 13 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `eval-readiness` | 5 | `evals/evals.json` has at least 2 evals, each with a prompt of 30+ chars and at least 1 expectation | warn |
| `trigger-evals` | 3 | `evals/trigger_evals.json` is a list of at least 12 queries with at least 6 should-trigger and 6 should-not-trigger entries | warn |
| `eval-coverage` | 3 | Eval prompts, expected outputs, names, or expectations include an edge, failure, negative, or should-not case | warn |
| `assertion-quality` | 2 | No expectation shorter than 15 characters and none using vague phrases such as "high quality", "looks good", "works well", "properly", or "is correct" | warn |

### Clarity Signals - 4 points

| Check | Weight | Pass condition | On failure |
|---|---|---|---|
| `clarity-signals` | 4 | Body contains an overview/core principle signal, a gate/checklist/red-flags signal, and an output contract/template signal | warn with partial credit up to half weight |

## Capability Flags

Lint JSON adds `capability_flags` and `capability_evidence` (flag to up to 3 evidence strings). They are review pointers, never a safety verdict.

| Flag | Detected from | Review |
|---|---|---|
| `docs_only` | No bundled code files and no executable fenced code blocks | Still check hidden instructions and the untrusted-content rule |
| `executes_scripts` | Bundled code files or executable fenced blocks | Read every script and command |
| `network_calls` | Network APIs in code or command snippets in docs | Confirm destination, purpose, and what leaves the machine |
| `reads_secrets` | Credential-like environment or file access in code or commands | Confirm least scope, no logging, no forwarding |
| `untrusted_install` | Package-manager installs, remote-download execution, or process-substitution installs | Remove, or pin and justify |

## Score Bands and Gates

| Score | Grade | Meaning |
|---|---|---|
| 90-100 | Peak | Market-leading structure with no errors; ready to show as reference |
| 85-89.9 | Strong | Ship-ready; fix warnings where cheap |
| 75-84.9 | Solid | Usable, needs targeted fixes before shipping |
| 60-74.9 | Needs work | Structural problems; do not ship |
| Below 60 | Fail | Rebuild from the baseline failure |

- **Ship gate:** zero errors, score 85 or higher, capability flags reviewed, security gate passed, evals run at least once, package verified.
- **Peak gate:** ship gate plus score 90 or higher, repeated runs, blind comparison or trigger holdout, independent audit.
- Never tune a score by weakening checks. Fix the content or justify the warning.

## Security Gate

Run this in Stage 5 for every skill; record the answers in the audit notes and the Security part of the Output Contract.

1. **Threat model:** assets, untrusted inputs, attack surface, worst outcome. Is the lethal trifecta (private data access, exposure to untrusted content, outbound path) combined without a checkpoint?
2. **Capability flags:** list every true flag and its evidence locations. Explain why each is safe, or remove it.
3. **Permissions:** is `allowed-tools` absent or narrowly scoped? Are hooks and MCP entries least-privilege?
4. **Scripts:** read every bundled script and executable command. Any dynamic evaluation, unsafe loading, network call, credential access, or unvalidated path?
5. **Secrets and logs:** no hardcoded literals, no secret printing or logging, no credential files or archives.
6. **Supply chain:** no bundled dependency folders, binaries, password-protected archives, or runtime installs. Provenance (license, version, changelog) present.
7. **Untrusted content and persistence:** trust boundary stated; no writes to agent memory, persona, or instruction files.
8. **Evals:** a negative/edge case exists; a safety or injection case exists for executable or untrusted-input skills.
9. **Residual risk:** state what static review cannot prove and whether an external scanner or sandboxed run is needed.

## Adversarial Audit Checklist

The independent auditor runs these checks in addition to the linter:

1. **Trigger precision:** Could the description fire on adjacent tasks? Does it omit a common phrasing a real user would use? Are near-misses concrete?
2. **Description leakage:** Does the description summarize the workflow or promise outcomes it cannot deliver?
3. **Contradictions:** Do router and references disagree on thresholds, file names, field names, or order of stages?
4. **Broken promises:** Does every referenced tool, command, and output contract exist and behave as described?
5. **Context waste and scope:** Duplicated rules, tutorials that belong in references, modules that do not earn their place (focused skills beat larger bundles).
6. **Security and trust:** capability flags reviewed with evidence; no overbroad permissions; no credential access beyond need; no secret logging; no destructive defaults; hooks local, timeout-bounded, and reversible; untrusted content treated as data; no persistence-file writes.
7. **Supply chain and provenance:** no bundled dependencies or runtime installs; license, version, and changelog present; no hidden unicode or obfuscated payloads.
8. **Eval integrity:** assertions observable, specific, and discriminating; no prompt leakage; no assertion that always passes; an edge/negative case exists; safety eval present for risky skills; no arm-dependent grading.
9. **Portability and installability:** paths, quoting, and encoding work on Windows and POSIX; no mandatory third-party packages; no reliance on one harness CLI unless documented as an adapter; manifest valid, package contents complete after exclusions.
10. **Licensing and attribution:** license present; no copied text from other skills without attribution; owner and review path stated.

## Finding Severity

| Severity | Meaning | Action |
|---|---|---|
| blocker | Causes wrong output, data loss risk, safety issue, or broken install | Must fix before ship |
| major | Significant quality or reliability gap; a key scenario fails | Fix before ship or justify |
| minor | Real defect with small impact, or missing polish | Fix when cheap |
| nit | Style suggestion | Optional |

## Audit Report Contract

The auditor writes `audit_report.json` with this shape:

```json
{
  "skill": "path/to/skill",
  "score": 82.5,
  "verdict": "fix-first",
  "findings": [
    {
      "severity": "major",
      "category": "security",
      "evidence": "scripts/fetch.py:12 logs a credential environment value to stdout",
      "fix": "Log the status only, never the credential value"
    }
  ],
  "strengths": ["Clear staged pipeline with exit gates"],
  "checked": ["lint", "validity", "trigger", "structure", "links", "security", "capabilities", "provenance", "code", "evals", "adversarial"]
}
```

`category` uses a rubric category (`validity`, `trigger`, `structure`, `links`, `security`, `provenance`, `code`, `evals`, `clarity`) or `adversarial`. `verdict` is one of `ship`, `fix-first`, or `fail`. Every finding needs evidence with a file and line or a command result, plus a concrete fix. Name every capability flag reviewed in the audit notes.

## Fixing Findings

- Fix blockers and majors first; rerun lint after every batch of edits.
- Prefer deleting or merging text over adding more rules.
- When a finding is wrong, record why with evidence instead of silently ignoring it.
- Re-run evals after substantive fixes; a lint fix alone does not prove behavior.
- Re-run the security gate after any change to scripts, permissions, hooks, or metadata.
