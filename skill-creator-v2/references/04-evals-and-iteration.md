# 04 - Evals and Iteration

Read this in Stages 2 and 6-8. Evals are the difference between a skill that sounds good and a skill that measurably works. The loop is: capture the baseline failure, build against it, measure against a baseline, keep only wins, then optimize triggers on held-out queries.

## Contents

- Baseline-first protocol
- What 2026 evidence requires
- Eval design
- Assertion quality
- Run protocol
- Grading and blind comparison
- Aggregation and flags
- Iteration loop
- Trigger optimization
- Stop and kill criteria
- Honest reporting

## Baseline-First Protocol

1. Write 2-4 realistic prompts a real user would send. Avoid prompts that quote the skill's own wording.
2. Run each prompt in the target harness without the skill installed (`without_skill`) or with the previous version (`old_skill`).
3. Record the failure: what the agent produced, what was missing or wrong, and the quote or file path that proves it.
4. Tag each failure with a guidance-form type from `SKILL.md`.
5. Turn each failure into one observable assertion.

If the harness cannot run an agent, write predicted failures as hypotheses and mark them untested. Never present untested hypotheses as measured results.

## What 2026 Evidence Requires

- **Paired comparisons are the bar.** In the SkillsBench study (87 tasks, 8 domains, 18 model-harness configs), skills raised mean pass rate from 33.9% to 50.5%, with gains of 4.1 to 25.7 points depending on the config, and small models with skills matched larger models without. The design implication: always compare against the same model without the skill, and do not generalize one config's gain to another.
- **Focus beats bundles.** In the same study, focused skills with three or fewer modules outperformed larger bundles. If a new module does not fix an observed failure, delete it.
- **Five quality dimensions.** Leading evaluators score security, correctness, discoverability, effectiveness, and efficiency. Report only the dimensions you actually measured; name the rest as untested.
- **Negative and abstention cases are required.** Leading evaluation guidance requires negative cases, not just happy paths. Include at least one edge, failure, or should-not case in every eval set, and a refusal or injection case when the skill reads untrusted content or runs tools (see `references/08-security-and-safety.md`).
- **Dedup and validation come first.** Validation (schema, license, unicode, secrets, security scan) and catalog dedup run before live evals; a duplicate or unsafe skill should not reach the eval stage.

## Eval Design

- Two to five evals are enough to start, and `lint_skill.py` requires at least two. Each eval needs a realistic prompt (at least 30 characters), a stated expected output, optional input files, and one to five assertions.
- Mix happy path, edge case, and failure handling. At least one eval must be an edge, failure, or negative case that probes incomplete, ambiguous, or out-of-scope input; for skills with tools or untrusted input, add an injection or no-leak case.
- Assertions must be binary and observable from the output files: present, absent, equals, contains, count, validates against schema. Write specific expectations (15+ characters) and avoid vague phrases such as "high quality" or "works well"; the linter flags them.
- Keep each assertion about one property. "Correct, complete, and well formatted" cannot be graded reliably.
- Store evals in `evals/evals.json`; store trigger queries in `evals/trigger_evals.json`. See `references/06-schemas.md` for exact shapes. The linter requires at least 12 trigger queries with at least 6 should-trigger and 6 should-not-trigger.
- Test prompts must not leak the expected answer wording or the skill's internal instructions.

## Assertion Quality

| Bad assertion | Problem | Better assertion |
|---|---|---|
| "Output is high quality" | Not observable | "The report contains a Risks section with at least one item" |
| "Mentions the edge case somehow" | Ambiguous | "The output names the empty-input case and states the fallback" |
| "Looks great" | Always passes | "The template's five headings appear in order" |
| "Does not fail" | Baseline passes too | "On the malformed input, the output lists the invalid field and exits non-zero" |
| "Uses the exact phrase from the prompt" | Leaks wording | "The summary states the decision in one sentence without copying the prompt" |

A discriminating assertion fails in the baseline arm and passes with the skill. An assertion that passes in every arm measures nothing; rewrite it or drop it.

## Run Protocol

- Arms: `with_skill` (new version), `without_skill` (baseline), optionally `old_skill` (previous version when improving an existing skill).
- The benchmark baseline is `without_skill` when present, otherwise `old_skill`.
- Hold constant: prompt, model, effort, tools, and available context. Only the skill presence may differ.
- One run per arm is directional only. Run at least 3 repetitions per eval per arm before claiming a win, and when the claim matters, run a blind comparison.
- Save runs under the iteration directory:

```text
workspace/iteration-1/
  eval-name/
    eval_metadata.json
    with_skill/
      run-1/
        outputs/
        grading.json
        timing.json
    without_skill/
      run-1/
        outputs/
        grading.json
        timing.json
```

- Record elapsed seconds and tokens in `timing.json` (keys accepted: `total_duration_seconds`, `executor_duration_seconds`, `duration_ms`, and `total_tokens`).
- Never edit outputs after grading. If a run crashes, record it as a failed run with evidence rather than deleting it.

## Grading and Blind Comparison

- Use the grader brief in `agents/grader.md`. The grader reads the prompt, the assertions, and the output files only; it must not see the arm label or the skill text.
- Every assertion verdict needs evidence: a short quote, a file path and line, or the command result. Pass only when evidence satisfies the full assertion.
- When a fresh grader is unavailable, grade sequentially and do not let the grading of one arm influence the next: finish all `with_skill` outputs, then all baseline outputs.
- Use `agents/comparator.md` for a blind A/B comparison between two variants: hide labels, present outputs in randomized order, and require a winner, confidence, and reasons.
- Use `agents/analyzer.md` to diagnose patterns across the benchmark and propose ranked fixes.

## Aggregation and Flags

Run `python scripts/aggregate_benchmark.py <iteration-dir>` and `python scripts/render_report.py <iteration-dir>`.

The aggregator computes, per configuration, mean, population standard deviation, min, and max for pass rate, time, and tokens. It computes deltas against the baseline. It automatically adds notes for:

- **Non-discriminating assertions:** the same pass rate in every configuration that ran them (for example 100% in both arms or 0% in both). Rewrite or remove them.
- **High variance:** standard deviation of at least 0.15 in pass rate across repeated runs of the same eval and configuration. Rerun or stabilize before trusting the result.
- **Pass-rate delta versus baseline:** a positive gain, or a warning that the change did not improve results.

Treat the automatic notes as blockers to investigate, not decoration.

## Iteration Loop

1. Read the failing assertions and the predicted failure tags. Fix causes, not symptoms.
2. Make one change at a time, in the guidance form matched to the failure. Rewrite a rule, add a template slot, add a missing predicate, or fix a tool.
3. Rerun the full eval set, not only the failed eval. The previous iteration is the regression guard.
4. Keep the change only if the benchmark improves or holds with failures fixed. Otherwise revert it completely.
5. Re-diagnose after two failed attempts instead of piling on more text.
6. Watch for overfitting: if a rule works only for the exact eval wording, generalize it or add a new eval that represents the broader class.
7. Record every rejected idea with the evidence so the next iteration does not retry it.

## Trigger Optimization

The description is a classifier input. Optimize it by measurement, not intuition.

1. Build 12-20 trigger queries in `evals/trigger_evals.json`: at least 6 should-trigger phrasings (including ones that do not use the skill name) and at least 6 should-not-trigger near-misses (adjacent tasks that belong to another tool or skill). Include security and audit requests that must trigger.
2. Split into train and holdout sets before changing anything. Keep the holdout untouched until acceptance.
3. For each candidate description, run each query in the target harness several times (3 is a reasonable default) and count how often the skill activates. Report precision and recall on the holdout set, not accuracy alone.
4. Change wording minimally: add a missing concrete trigger, remove a misleading phrase, or sharpen the near-miss clause. Keep third person, no angle brackets, at most 1024 characters, and no workflow summary.
5. Accept a candidate only when holdout accuracy improves without train regressions. Keep the previous description as fallback.
6. Report per-set activation accuracy and the run count. A single activation attempt is anecdotal.

Harness-specific ways to test triggering are in `references/07-harness-adapters.md`.

## Stop and Kill Criteria

Stop iterating when any holds:

- Two consecutive iterations produce no benchmark improvement while failures remain documented.
- The skill meets the quality gate and the marginal gain is smaller than the added complexity.
- The remaining failures are harness limits (missing tool, model limit) rather than skill defects; report them.
- Time or budget box is reached; ship what is proven or report an honest incomplete state.

Do not stop while asserts fail, the lint gate fails, or the baseline has not been compared at least once.

## Honest Reporting

- State the number of runs per arm and label single-run results directional.
- Report the baseline used and its score; a win against a broken baseline is meaningless.
- Name which of the five dimensions (security, correctness, discoverability, effectiveness, efficiency) you measured and which you did not.
- List assertions that could not be graded and why.
- List anything not tested: other harnesses, other models, edge cases outside the eval set.
- Never present a predicted failure or untested gate as measured evidence.
