# skill-creator-v2

A skill for building, auditing, evaluating, and packaging peak agent skills and plugins - with a security review built in. Works in Claude Code, OpenCode, Codex, and generic skill harnesses.

## Install

Copy the `skill-creator-v2/` folder into your harness skills directory:

- Claude Code project: `.claude/skills/skill-creator-v2/` (or your user-level Claude skills folder)
- OpenCode: `~/.config/opencode/skills/skill-creator-v2/`
- Portable convention: `.agents/skills/skill-creator-v2/`

Then ask things like "audit my skill against the rubric", "create a skill for ...", or "security-check this skill".

## What's inside

- `SKILL.md` - the router: a 10-stage pipeline covering intake, prior art, peak design, build, static audit and security review, evals, trigger optimization, and packaging.
- `references/` - 8 playbooks: intake and worthiness, peak design, plugins and hooks, evals and iteration, the 36-check audit rubric, schemas, harness adapters, and security and safety.
- `scripts/` - 5 deterministic, stdlib-only tools: `scaffold_skill.py`, `lint_skill.py`, `package_skill.py`, `aggregate_benchmark.py`, `render_report.py`.
- `agents/` - 4 independent reviewer briefs: grader, comparator, analyzer, auditor.
- `evals/` - 4 evals and 14 trigger queries (7 trigger / 7 near-miss).

## Quick check

```powershell
python skill-creator-v2/scripts/lint_skill.py skill-creator-v2 --min-score 90
```

Requires Python 3.9+ (standard library only; PyYAML optional and only improves frontmatter parsing). No network access is used.

## License

MIT - see `LICENSE`.
