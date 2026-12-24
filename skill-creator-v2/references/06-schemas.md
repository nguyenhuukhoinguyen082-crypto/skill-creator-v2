# 06 - Schemas and Contracts

Read this in Stages 6-9. Every tool and agent in this skill consumes or emits one of these JSON shapes. Keep key names exact so the tools compose without glue code.

## Contents

- Eval definitions
- Trigger queries
- Run workspace layout
- Grading and timing
- Benchmark output
- Lint JSON
- Package sidecar manifest
- Audit report
- Comparator and analyzer outputs
- Validation rules

## Eval Definitions

`evals/evals.json`:

```json
{
  "skill_name": "release-notes",
  "evals": [
    {
      "id": 1,
      "prompt": "Write release notes for these commits; the repo tags are v1.4.0 and v1.5.0.",
      "expected_output": "Markdown release notes following the template with breaking changes and rollback steps.",
      "files": ["inputs/commits.txt"],
      "expectations": [
        "The output contains a Breaking changes section",
        "Every breaking change names the affected users and a migration step"
      ]
    }
  ]
}
```

- `evals` needs at least 2 entries for `lint_skill.py` eval readiness, and at least one must be an edge, failure, or negative case.
- `prompt` must be at least 30 characters and must not leak the expected answer wording.
- `expectations` are plain strings (15+ characters, no vague wording) describing binary, observable checks.
- `files` is optional; list input files relative to the eval folder.

## Trigger Queries

`evals/trigger_evals.json`:

```json
[
  {"query": "Turn these commits into our standard release notes", "should_trigger": true},
  {"query": "Summarize this pull request in two sentences", "should_trigger": false}
]
```

- A flat JSON list; each item has a string `query` and boolean `should_trigger`.
- Minimum for lint: 12 total, at least 6 true and 6 false. Recommended: 12-20 total with concrete near-misses and at least one security or audit request that must trigger.

## Run Workspace Layout

```text
workspace/iteration-1/
  eval-name/
    eval_metadata.json
    with_skill/
      run-1/
        outputs/            # files the agent produced
        grading.json
        timing.json
    without_skill/
      run-1/
        outputs/
        grading.json
        timing.json
    old_skill/              # optional baseline when improving a skill
      run-1/
        outputs/
        grading.json
        timing.json
```

- Config folder names: `with_skill`, `without_skill`, `old_skill`. Other names are allowed but are not used for the delta.
- `run-N` folders are optional. A single run may keep `grading.json`, `timing.json`, and `outputs/` directly under the config folder; repeated runs need `run-1`, `run-2`, and so on.
- Keep run folders complete. Never delete a failed run; grade it as failed with evidence.

`eval_metadata.json` (optional, used by the report renderer):

```json
{
  "eval_id": 0,
  "eval_name": "release-notes",
  "prompt": "Write release notes for these commits; the repo tags are v1.4.0 and v1.5.0.",
  "assertions": [
    "The output contains a Breaking changes section",
    "Every breaking change names the affected users and a migration step"
  ]
}
```

## Grading and Timing

`grading.json`:

```json
{
  "expectations": [
    {
      "text": "The output contains a Breaking changes section",
      "passed": true,
      "evidence": "output.md line 12: '## Breaking changes'"
    },
    {
      "text": "Every breaking change names the affected users and a migration step",
      "passed": false,
      "evidence": "output.md lines 14-16 list two breaking changes; neither names migration steps"
    }
  ],
  "summary": {
    "passed": 1,
    "failed": 1,
    "total": 2,
    "pass_rate": 0.5
  }
}
```

- `expectations[].passed` is boolean; `text` and `evidence` are strings. Pass only with concrete evidence.
- `pass_rate` is `passed / total` rounded to 4 decimals (0.0 when total is 0).

`timing.json`:

```json
{
  "total_duration_seconds": 42.5,
  "total_tokens": 18200
}
```

- Accepted duration keys, checked in order: `total_duration_seconds`, `executor_duration_seconds`, `duration_ms` (converted to seconds by dividing by 1000).
- `total_tokens` is a number; missing timing values aggregate as 0.

## Benchmark Output

`aggregate_benchmark.py` writes `benchmark.json`:

```json
{
  "metadata": {
    "skill_name": "release-notes",
    "iteration": "iteration-1",
    "timestamp": "2026-12-22T10:00:00Z",
    "baseline": "without_skill",
    "configs": ["with_skill", "without_skill"],
    "evals": ["release-notes"],
    "runs": 6,
    "scoring": "pass_rate",
    "source": "absolute path to iteration dir"
  },
  "runs": [
    {
      "eval_id": 0,
      "eval_name": "release-notes",
      "configuration": "with_skill",
      "run_number": 1,
      "result": {
        "pass_rate": 1.0,
        "passed": 2,
        "failed": 0,
        "total": 2,
        "time_seconds": 42.5,
        "tokens": 18200.0
      },
      "expectations": [
        {"text": "The output contains a Breaking changes section", "passed": true, "evidence": "output.md line 12"}
      ]
    }
  ],
  "run_summary": {
    "with_skill": {
      "runs": 3,
      "pass_rate": {"mean": 1.0, "stddev": 0.0, "min": 1.0, "max": 1.0},
      "time_seconds": {"mean": 42.5, "stddev": 1.2, "min": 41.0, "max": 44.0},
      "tokens": {"mean": 18200.0, "stddev": 300.0, "min": 17900.0, "max": 18500.0}
    },
    "without_skill": {
      "runs": 3,
      "pass_rate": {"mean": 0.3333, "stddev": 0.0, "min": 0.3333, "max": 0.3333},
      "time_seconds": {"mean": 38.0, "stddev": 1.0, "min": 37.0, "max": 39.0},
      "tokens": {"mean": 15100.0, "stddev": 200.0, "min": 14900.0, "max": 15300.0}
    },
    "delta": {
      "baseline": "without_skill",
      "pass_rate": 0.6667,
      "time_seconds": 4.5,
      "tokens": 3100.0
    }
  },
  "notes": [
    "Non-discriminating assertion: \"...\" passes 100% in every configuration - rewrite it or drop it.",
    "High variance: release-notes / with_skill pass rate stddev 0.47 across 3 runs - rerun or stabilize before trusting this result."
  ]
}
```

- Baseline selection: `without_skill` if present, else `old_skill`, else no delta.
- Stats are computed across all runs of a configuration pooling all evals. Standard deviation is population stddev (`sqrt(mean((x - mean)^2))`), rounded to 4 decimals.
- Notes: an assertion is non-discriminating when it has at least 2 configurations and identical pass rates; variance is high when a per-eval per-config pass-rate stddev is 0.15 or higher.
- `benchmark.md` carries the same summary in Markdown for human reading.
- `metadata.skill_name` defaults to the iteration folder name unless `--skill-name` is passed.

## Lint JSON

`lint_skill.py <skill-dir> --json` prints:

```json
{
  "skill": "absolute path",
  "score": 96.5,
  "grade": "Peak",
  "passed": true,
  "errors": [],
  "warnings": ["description-near-miss: no 'Not for ...' boundary in description"],
  "categories": [
    {"name": "validity", "points": 12.0, "max": 12.0},
    {"name": "security", "points": 22.0, "max": 22.0},
    {"name": "provenance", "points": 8.0, "max": 8.0}
  ],
  "checks": [
    {"id": "name-format", "category": "validity", "status": "pass", "points": 3.0, "max": 3, "evidence": "name 'demo-skill' valid and matches folder"}
  ],
  "stats": {
    "lines": 120,
    "body_lines": 112,
    "words": 890,
    "est_tokens": 1184,
    "files": 9,
    "references": 1,
    "scripts": 0,
    "agents": 0
  },
  "capability_flags": {
    "docs_only": true,
    "executes_scripts": false,
    "network_calls": false,
    "reads_secrets": false,
    "untrusted_install": false
  },
  "capability_evidence": {
    "docs_only": ["no bundled executable code or executable fenced blocks"],
    "executes_scripts": [],
    "network_calls": [],
    "reads_secrets": [],
    "untrusted_install": []
  }
}
```

- `status` is `pass`, `warn`, or `error`; pass earns full weight, warn half, error zero.
- Categories (9, 36 checks): `validity` (12), `trigger` (12), `structure` (13), `links` (10), `security` (22), `provenance` (8), `code` (6), `evals` (13), `clarity` (4).
- Grade bands: Peak (90+), Strong (85+), Solid (75+), Needs work (60+), Fail (below 60).
- `capability_flags` and `capability_evidence` are deterministic heuristics: review pointers, never proof of safety. Each evidence list holds up to 3 location strings such as `bundled code: scripts/tool.py` or `network-library@scripts/tool.py:14`.
- A missing skill directory or `SKILL.md` returns a single `skill-md` error with max 100 and score 0.
- Exit codes: 0 no errors and score at or above `--min-score`; 1 otherwise; 2 usage.

## Package Sidecar Manifest

`package_skill.py` writes `<archive>.manifest.json` next to `<name>.skill` or `<plugin-name>.zip`:

```json
{
  "name": "release-notes",
  "kind": "skill",
  "created_at": "2026-12-22T10:05:00Z",
  "archive": "release-notes.skill",
  "archive_sha256": "hex sha256 of the archive bytes",
  "file_count": 6,
  "files": [
    {"path": "release-notes/SKILL.md", "bytes": 4210, "sha256": "hex sha256 of the file bytes"}
  ]
}
```

- `kind` is `skill` or `plugin`.
- Archive paths are relative, prefixed with the top-level folder name, and never contain absolute roots or `..` segments.
- Excluded: `evals/`, `workspace/`, `dist/`, `.git/`, `__pycache__/`, `node_modules/`, `.pytest_cache/`, `.idea/`, `.vscode/`, `.DS_Store`, `Thumbs.db`, and `.pyc`, `.pyo`, `.skill`, `.zip` files.
- Limits: 5000 files and 100 MB total.

## Audit Report

`audit_report.json` emitted by `agents/auditor.md`:

```json
{
  "skill": "absolute or repo-relative path",
  "score": 88.0,
  "verdict": "fix-first",
  "findings": [
    {
      "severity": "major",
      "category": "trigger",
      "evidence": "SKILL.md line 4: description has no near-miss clause",
      "fix": "Add 'Not for ...' naming two adjacent tasks"
    }
  ],
  "strengths": ["Staged pipeline with exit gates"],
  "checked": ["lint", "validity", "trigger", "structure", "links", "security", "capabilities", "provenance", "code", "evals", "adversarial"]
}
```

- `severity`: `blocker`, `major`, `minor`, `nit`.
- `verdict`: `ship` (no blockers or majors), `fix-first` (blockers or majors exist), `fail` (fundamental rebuild needed).
- `category`: a rubric category (`validity`, `trigger`, `structure`, `links`, `security`, `provenance`, `code`, `evals`, `clarity`) or `adversarial`.

## Comparator and Analyzer Outputs

`agents/comparator.md` emits:

```json
{
  "eval_name": "release-notes",
  "winner": "tie",
  "confidence": "low",
  "criteria": [
    {"criterion": "correctness", "a": "correct", "b": "correct", "better": "tie"}
  ],
  "reasons": ["Both outputs include breaking changes; A lacks rollback steps, B omits migration detail"],
  "risks": ["Single run; results are directional"]
}
```

`agents/analyzer.md` emits:

```json
{
  "iteration": "iteration-1",
  "overall_assessment": "Skill improves assertion pass rate but one assertion never discriminates.",
  "failure_patterns": [
    {"pattern": "Missing rollback steps", "count": 2, "evals": ["release-notes"], "failure_type": "omission", "guidance_form": "required template slot"}
  ],
  "non_discriminating_assertions": ["The output is polite"],
  "variance_flags": [],
  "recommendations": [
    {"priority": 1, "issue": "Rollback step omitted", "evidence": "benchmark.json notes", "change": "Add rollback slot to template", "target_file": "SKILL.md", "guidance_form": "omission"}
  ],
  "stop_signal": "continue"
}
```

- `stop_signal`: `continue`, `plateau`, or `ship`.
- `failure_type` matches the Guidance Form table in `SKILL.md`.

## Validation Rules

- All JSON is UTF-8; keys and casing are case-sensitive.
- Lists keep insertion order; runs are sorted by eval name, then configuration order (`with_skill`, `without_skill`, `old_skill`, then others), then run number.
- Scripts write with `ensure_ascii=True` where practical so Windows consoles do not fail on encoding.
- Before consuming any file, validate types at the boundary (wrong types become defaults or clear errors, never silent corruption).
- Lint `capability_flags` are heuristics from text and code patterns; they can miss semantic attacks and can flag benign content. Always read the cited evidence before acting on a flag.
