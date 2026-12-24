# 07 - Harness Adapters

Read this in Stage 0 and whenever the harness differs from the reference environment. The skill itself is harness-neutral; this file maps the pipeline onto real capabilities and says what to do when a capability is missing.

## Contents

- Capability probe
- Capability line and fallbacks
- Claude Code adapter
- OpenCode adapter
- Codex and generic CLI adapter
- Frontmatter portability and permissions
- Trigger testing recipes
- Subagent-free fallback
- Windows notes
- Honest limits

## Capability Probe

Check only what is needed, and record the result before starting Stage 1:

| Capability | How to check | Needed for |
|---|---|---|
| Subagents | Does the harness expose a subagent or task tool? | Independent grader, comparator, auditor; repeated runs in parallel |
| Shell | Can commands run non-interactively? | Lint, scaffold, package, aggregate, render |
| Python | `python --version` (or `py --version`, `python3 --version`) | All bundled scripts (standard library only) |
| Node | `node --version` | Only JS syntax checks in lint |
| File writes | Can the agent write inside the project? | Building the skill and saving run outputs |
| Network | Is outbound network allowed? | Not required by any bundled script |
| Non-interactive CLI | Does the harness have a headless command? | Trigger tests and baselines without subagents |

Run only the checks that exist on the platform; never assume a POSIX shell on Windows.

## Capability Line and Fallbacks

Record a line like this in the working notes and final report:

```text
capabilities: subagents=yes shell=yes python=3.11 file-writes=yes network=no cli=yes; mode=lab
```

| Missing | Fallback |
|---|---|
| Subagents | Run arms sequentially, grade in a separate fresh pass with arm labels hidden, label results directional |
| Shell | Write files directly and report that lint/package could not run; do not claim verified |
| Python | Do not invent script output; hand-check links and frontmatter, mark tooling untested |
| Node | Python lint still runs; JS files are not syntax-checked; say so |
| Headless CLI | Trigger tests are manual or heuristic; label them directional |
| Network | Nothing changes; the pipeline is offline by design |

## Claude Code Adapter

- **Skills location:** user-level skills folder (for example the Claude configuration skills directory), project-level `.claude/skills/<name>/`, or inside a plugin at `skills/<name>/`.
- **Plugins:** `.claude-plugin/plugin.json` with optional `commands/`, `agents/`, `hooks/hooks.json`, and `.mcp.json`. Local testing can use a local marketplace entry or a copied plugin folder.
- **Subagents:** use the harness task/agent tool for the independent grader, comparator, analyzer, and auditor. Give each fresh context and only the files listed in its brief.
- **Permissions:** `allowed-tools` pre-approves the listed tools for that invocation. Claude Code accepts a space- or comma-separated string or a YAML list; the spec defines it as an experimental space-separated string, so prefer the space-separated form or omit the field. Project-level skills can grant themselves broad tool access; keep grants narrow and never use bare shell or wildcard entries.
- **Portability:** only the six spec fields survive upload to claude.ai and the API; harness-only keys (for example `disable-model-invocation`) lower portability and trigger a lint warning. Add them only when the target harness needs them and label them as harness-only.
- **Headless runs:** if the `claude` CLI is installed and already authenticated, `claude -p "<prompt>"` can run a non-interactive arm or trigger probe. Do not assume it is installed; check first and never embed credentials.
- **Hooks:** the harness runs hook commands on events; keep them local, short, and reversible, and say in the README that the plugin contains a hook.

## OpenCode Adapter

- **Skills location:** user-level config skills folder (for example `~/.config/opencode/skills/<name>/`) or a project-level skills folder; a plugin folder can carry `skills/<name>/` plus a manifest.
- **Frontmatter:** OpenCode accepts the portable fields (`license`, `compatibility`) without interpreting them. Harness-specific keys such as `disable-model-invocation` or `opencode` options are not portable; document them as optional and keep a portable fallback.
- **Subagents:** use the available subagent tool when present; otherwise use separate headless sessions so the grader never sees the arm label.
- **Headless runs:** `opencode run` accepts a message and optional model and file inputs; use it for baseline and with-skill arms and for trigger probes when available. Confirm flags with `opencode run --help` before relying on them.
- **Windows:** prefer forward-slash paths or quoted Windows paths; invoke `python`, not `python3`; ensure scripts print ASCII status text.

## Codex and Generic CLI Adapter

- **Skills location:** follow the harness documentation; a common portable convention is a project-level skills folder under the repo (for example `.agents/skills/<name>/`) or the harness user configuration directory. Verify before writing, and never overwrite global config without a backup.
- **Subagents:** use the harness's equivalent role delegation if it exists. Otherwise follow the subagent-free fallback.
- **Headless runs:** any harness with a one-shot prompt command can serve as an arm runner; pass the same prompt, model, and effort across arms.
- **Generic rule:** if a behavior cannot be observed in the harness, report it as untested instead of extrapolating from another harness.

## Frontmatter Portability and Permissions

| Field | Spec status | Claude Code | OpenCode | Generic harness |
|---|---|---|---|---|
| `name`, `description` | Required | Read | Read | Read |
| `license`, `compatibility` | Optional, portable | Accepted | Accepted, not interpreted | May be ignored |
| `metadata` | Optional map of strings | Accepted | Read as labels | May be ignored |
| `allowed-tools` | Experimental, space-separated string | Pre-approves listed tools per invocation; also accepts comma string or YAML list | Treated as harness-specific | May be ignored or rejected |
| Other keys (for example `disable-model-invocation`) | Not in spec | Harness-only behavior | Harness-only | Ignored or invalid |

Rules: keep only the six spec keys in shipped skills; treat harness-only keys as optional add-ons documented in the README; never rely on `allowed-tools` for safety, because it broadens what runs without asking. The linter warns on unknown keys and on overbroad tool grants.

## Trigger Testing Recipes

The goal is to observe whether the skill activates for a query, not to ask the model if it would use the skill.

1. **Isolated session probe (preferred):** start a clean headless session with only the skill under test installed, send the query, and inspect the transcript for a skill read or skill-tool activation. Repeat 3 times per query.
2. **With/without contrast:** run the same queries in a clean session with no skills installed as a sanity check for baseline activation.
3. **Fresh interactive sessions:** when no headless mode exists, open a fresh session per query, paste the query verbatim, and record whether the skill was invoked. This is slow and directional; say so.
4. **Heuristic pre-check (never reported as measured):** compare each query against the description's named triggers and near-misses to forecast errors before spending runs.

Record results as a list of query results with activation counts, split into train and holdout sets before any wording change. Accept a description change only when holdout activation accuracy improves.

## Subagent-Free Fallback

- Run all configs one at a time in the same session, but never show the skill text to the grading pass.
- Strip arm labels from output folders before grading; rename them to neutral names, grade, then map back.
- Use a fresh read-only pass for grading, and a second pass for auditing.
- Mark every result as directional unless repeated runs are done.
- The deterministic tools (lint, aggregate, package, render) behave identically with or without subagents.

## Windows Notes

- Call Python as `python` (or `py -3`) and quote paths containing spaces.
- Use `pathlib` semantics; the bundled scripts already handle Windows paths and CRLF.
- CLI output is ASCII so the default console code page never fails.
- Avoid POSIX-only shell idioms in instructions and hooks; no background processes or signals are required by this skill.
- When running tests, use the same interpreter that runs the scripts (`sys.executable` in Python test code).

## Honest Limits

- Trigger probes measure the harness and model as much as the description; results on one model do not transfer automatically.
- A single activation attempt is anecdotal; report run counts.
- Without subagents, independence is weaker; label grader and comparator results directional.
- Bundled scripts make no network calls and require no credentials; anything that needs the network is out of scope for the tools.
- Static lint and capability flags do not simulate harness permission prompts and do not prove safety; review the flags and run the security gate by hand.
