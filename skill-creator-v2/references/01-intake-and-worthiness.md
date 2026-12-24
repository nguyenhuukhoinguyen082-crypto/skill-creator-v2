# 01 - Intake and Worthiness

Read this in Stage 1, before designing anything. The goal is to decide whether a skill should exist and what failure it must prevent.

## Contents

- Intake card
- Worthiness test
- Prior-art and dedup check
- Scope and modes
- Kill criteria
- Handoff to Stage 2
- Common mistakes

## Intake Card

Fill these eight fields in at most 15 lines. If a field is unknown and low-impact, write an explicit `ASSUMPTION:` with its risk; if high-impact, ask one tight question.

| Field | Question to answer |
|---|---|
| Goal | One sentence: who uses this, on what input, to produce what output |
| Trigger | Concrete situations, user phrasings, and file types where the skill applies |
| Near-miss | Similar requests that must NOT activate the skill |
| Inputs | Files, data, or context the skill needs before it can work |
| Output | Deliverable shape, format, and required sections |
| Failure to prevent | What a capable agent gets wrong today without the skill |
| Constraints | Tools allowed, platforms, tone, safety boundaries, things not to touch |
| Success check | The command, rubric, or assertion that proves the result is good |

## Worthiness Test

Answer in order. Stop at the first "yes".

1. **Is this a one-off task?** If the work happens once, or every request is materially different, do not build a skill. Do the task directly.
2. **Is the rule deterministic and fully checkable?** If a script, linter, or template can enforce it, ship the tool (or a one-rule skill wrapping it), not a prose manual.
3. **Does the agent already do it reliably?** Run the baseline first (Stage 2). If the no-skill arm already succeeds, the skill adds cost without value. Record that finding and stop, or narrow the skill to the edge cases that actually fail.
4. **Is the value in repeatable judgment?** Then a skill is justified: the decisions recur, the quality bar must hold across runs, and the guidance cannot be reduced to a single rule.
5. **Is the scope small enough to route?** If the intake card needs more than one sentence for the goal, split into a router skill with focused sub-skills or references.

## Prior-Art and Dedup Check

Before greenlighting, look for an existing skill, plugin, or tool that already does this job. Check the harness skill catalog or installed skills directory, the project repo, and the team's shared skills. Record what you checked in one line.

- **Exact match, maintained:** do not rebuild. Improve the existing skill (Improve mode) or use it as is.
- **Close match, unmaintained:** fork or improve it, and name the gap in the intake card. Credit the original when you reuse wording or structure.
- **A script or tool already exists:** wrap or call it; do not describe in prose what the tool already does.
- **Nothing close:** continue and write "no prior art found in <places checked>" in the design brief.

Duplicate skills compete for the same requests, which hurts trigger reliability, and they multiply maintenance and security review cost. Modern evaluators also run semantic dedup against the catalog before publication, so a near-duplicate is likely to be rejected or ignored.

## Scope and Modes

- Prefer the smallest artifact that solves the problem: rule < script < skill < plugin.
- A skill with one deterministic helper belongs in `scripts/`; do not describe in prose what a script can check.
- A plugin is justified when the deliverable also needs commands, agents, hooks, or MCP servers. Otherwise ship a skill.
- Pick a pipeline mode from `SKILL.md` (Lab, Fast, Audit, Improve, Plugin, Package-only) and write it down in Stage 0.
- Bound the work: name what is explicitly out of scope so later stages do not drift.

## Kill Criteria

Stop building, or recommend not building, when any is true:

- The baseline shows the no-skill agent already meets the success check on the target prompts.
- Every failing case has a different root cause and no shared guidance, script, or checklist would prevent more than one of them.
- The task needs live credentials, destructive actions, or private data that cannot be handled safely inside the skill's trust boundary.
- The artifact would duplicate an existing, maintained skill or tool in the harness.
- The maintenance cost exceeds the reuse: more than one full-time equivalent of documentation for a task performed twice a month.

When stopping, return the intake card, the baseline evidence, and the smallest alternative you recommend.

## Handoff to Stage 2

Before leaving Stage 1, write the **failure hypothesis** in one line per expected failure:

```text
Hypothesis 1: Without the skill, the agent will <observable wrong behavior> on <prompt type>, because <reason>.
```

Each hypothesis becomes an assertion in Stage 6. A hypothesis that cannot become an assertion is not ready.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Starting the draft because the request sounded like a skill | Run the worthiness test and baseline first |
| Vague trigger ("when writing content") | Name concrete user phrasings, inputs, and artifacts |
| Listing only triggers, never near-misses | Add two or three near-misses for the description |
| Skipping constraints to move faster | Constraints are safety boundaries; capture them before building |
| Building without checking prior art | Search the harness catalog, repo, and shared skills; record what you checked |
| One giant skill for several unrelated jobs | Split into a router and focused references or sub-skills |
