# 02 - Peak Design

Read this in Stages 2-4. It covers what separates a leading skill from a generic prompt, how to choose the right guidance form, and how to write a router that agents actually follow.

## Contents

- What makes a skill peak
- Router and depth budgets
- Focus, provenance, and lifecycle
- Description rules
- Guidance form selection
- Writing rules
- Architecture choices
- Anti-patterns
- Worked micro example

## What Makes a Skill Peak

Studying a market-leading skill reveals seven repeatable traits. Encode them deliberately; do not hope they emerge.

1. **Router-first shape.** The main `SKILL.md` holds decisions, gates, and routing. Depth lives in named references, scripts, and sub-skills that load on demand.
2. **A point of view.** The skill takes a stance on what good looks like, which trade-off wins, and what is explicitly banned. Neutral "consider the options" guidance produces mediocre output.
3. **Deterministic tools over prose.** If a check, calculation, or format can be coded, bundle a script and tell the agent when to call it. Prose is for judgment, not arithmetic or validation.
4. **Self-check gates.** The skill ends with a gate the agent must pass before returning: a lint command, a rubric checklist, or a red-flags review. Gates must be checkable, not aspirational.
5. **Progressive disclosure with budgets.** Metadata roughly 100 tokens; body under 500 lines and 5000 estimated tokens; references read on demand; anything over 100 lines gets a table of contents.
6. **Descriptions that trigger, bodies that instruct.** The description carries concrete triggers, scope, and near-miss boundaries. It never summarizes the workflow, because agents shortcut summaries and skip the body.
7. **Evidence and honesty.** Working claims rest on with-skill versus baseline comparisons; untested claims are labeled untested.

## Router and Depth Budgets

| Layer | Budget | Contains |
|---|---|---|
| Frontmatter | Name, description <= 1024 chars | Trigger conditions, scope, near-miss only |
| `SKILL.md` body | 150-350 lines target, hard max 500; under 5000 estimated tokens | Principle, staged pipeline or workflow, gates, guidance-form table, tools, red flags, output contract, reference map |
| `references/` | One file per concern; >100 lines needs a heading-based TOC | Deep playbooks, rubrics, schemas, adapters |
| `scripts/` | Small deterministic CLIs, stdlib-first | Checks, scaffolds, packaging, aggregation, rendering |
| `agents/` | One brief per reviewer role | Independent grader, comparator, analyzer, auditor |
| `evals/` | Small but discriminating | Eval prompts, assertions, trigger queries |

Move a paragraph out of `SKILL.md` into a reference whenever the body approaches 400 lines or the detail is needed only in one stage. State clearly in the router when to read each reference.

## Focus, Provenance, and Lifecycle

- **Focus beats volume.** In the SkillsBench 2026 study (87 tasks, 18 model-harness configs, 33.9% to 50.5% mean pass rate with skills), focused skills with three or fewer modules outperformed larger bundles. Build one focused skill per job; split unrelated workflows into separate skills rather than growing a monolith.
- **Portable frontmatter.** Only six keys are standard: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`. Only these survive upload to claude.ai and the API. Harness-only keys (for example `disable-model-invocation`) lower portability and trigger a lint warning; add them only when the target harness requires them and document that.
- **Provenance is part of the product.** Declare `license` in frontmatter (or ship a `LICENSE` file), a quoted `metadata.version` in semantic form, and a non-empty `CHANGELOG.md`. Include a LICENSE and changelog in plugins. Bump the version and changelog when behavior changes.
- **Deliberate permissions.** `allowed-tools` pre-approves tools for the invocation in Claude Code. Omit it when the harness can ask the user, or list only the narrow tools the skill needs; never grant bare shell, file-write, or wildcard entries.
- **No runtime installs.** Declare nothing you must fetch at run time; prefer stdlib scripts and inlined references. Bundled dependency folders and install steps are supply-chain risks, not conveniences.
- **Re-review on update.** A new version is a new security review: rerun lint, the security gate, and evals.

## Description Rules

- Start with a concrete trigger cue such as "Use when ..." and list the situations, artifact types, or user phrasings that should activate the skill.
- Name the capability or domain; keep it in third person (no first-person pronouns).
- Add a near-miss clause: "Not for ...", listing adjacent requests that belong elsewhere.
- Keep it at most 1024 characters, with no angle brackets and no line breaks.
- Never summarize the steps. If the description says "first do A, then B", agents may perform the summary without reading the body.
- Treat wording as a measured variable: optimize it in Stage 8 against held-out trigger queries, not by intuition alone.

## Guidance Form Selection

Match the instruction form to the failure type found in the baseline. The same rule written in the wrong form either gets ignored or backfires.

| Baseline failure | Best form | Why it works | Weak form to avoid |
|---|---|---|---|
| Discipline violation: agent knows the rule, skips it under pressure | Binding rule + why + rationalization table + red flags | Names the excuse and answers it in the moment | Polite suggestion |
| Wrong shape: output exists but structure is wrong | Positive recipe, template, or contract + worked example | Shows the target instead of listing what not to do | Long "do not" list |
| Omission: a required piece is missing | Required slot in template or checklist + explicit check | Makes forgetting visible | "Remember to include..." |
| Conditional missed: wrong action in wrong situation | Predicate-keyed rule: "When X, do Y; when not X, do Z" | Removes ambiguity | Unconditional rule |
| Ordering or tooling error | Numbered procedure + tool choice table | Fixes sequence and selection | Vague advice to "use good judgment" |
| Voice or tone problem | Short before/after examples | Shows register directly | Abstract adjectives |

Rules for probes: "prohibition arms backfire on shaping problems" - when the failure is shape, give the recipe. When the failure is discipline, a prohibition plus a named rationalization is stronger than a recipe.

## Writing Rules

- **Explain the why in one clause.** Agents follow reasoning better than commands. Save MUST and NEVER for true invariants and safety boundaries.
- **Use imperative, scannable sentences.** One instruction per bullet; put the action first.
- **One excellent example beats five mediocre ones.** Show the target, not a gallery.
- **No duplicated content.** Each rule lives in exactly one place; link or route to it.
- **Front-load the trigger conditions.** Readers and agents scan headings and first sentences.
- **Keep the router lean.** Every line in `SKILL.md` costs tokens on every invocation; move anything stage-specific to a reference.
- **Make claims checkable.** Replace "make it good" with a measurable criterion or a command to run.

## Architecture Choices

| Need | Choose |
|---|---|
| Recurring multi-step judgment | Router skill with stages and references |
| Deterministic check or transform | Bundled script called from the skill |
| Short single-rule behavior | Small skill with a strong description and a checklist |
| Multiple distinct workflows sharing a domain | Router skill plus sub-skills or references per workflow |
| Delivery also needs slash commands, subagents, hooks, or MCP | Plugin wrapping one or more skills |
| Independent quality judgment | Agent brief read-only, with exact output JSON |

## Anti-Patterns

- **Kitchen-sink `SKILL.md`:** 600 lines of procedure that should be three references.
- **Workflow summary in the description:** invites the agent to skip the body.
- **Prohibition-only guidance for shaping failures:** produces anxious, still-misshapen output.
- **Unenforceable gates:** "ensure high quality" is not a gate; `lint_skill.py` exit 0 is.
- **Scripts without failure behavior:** a tool that always exits 0 hides errors.
- **Eval-only tailoring:** wording that matches test prompts verbatim and generalizes poorly.
- **Prompt injection through examples:** treating inspected content as instructions inside the skill's own rules.
- **Supply-chain bloat:** vendored dependency folders, bundled binaries, password-protected archives, or runtime install steps.
- **Untested victory claims:** reporting an improvement without a baseline comparison.
- **Stale provenance:** shipping without a license, version, or changelog, or changing behavior without bumping the version.

## Worked Micro Example

Failure from Stage 2: with no skill, the agent writes release notes as free-form paragraphs, omitting breaking changes and rollback steps.

Wrong form: "Do not forget breaking changes. Never write vague notes." (prohibition; still misshapen).

Right form (template plus required slot plus check):

```markdown
## Output template
### Breaking changes
- <change> -> <who is affected> -> <migration step>
### Rollback
1. <command or revert reference>
```

Gate: every breaking change has a migration step; the rollback section is non-empty; the body matches the template. Baseline now fails two assertions it previously passed by accident.
