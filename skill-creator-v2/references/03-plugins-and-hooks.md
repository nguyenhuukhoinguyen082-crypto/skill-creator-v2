# 03 - Plugins and Hooks

Read this in Stage 4 when building a plugin or adding commands, agents, hooks, or MCP configuration, and in Stage 9 for install and packaging. A plugin is a product: manifest, README, license, install paths, and the smallest surface that delivers the outcome.

## Contents

- Skill or plugin
- Plugin layout
- Plugin manifest
- Commands and agents
- Hooks
- MCP configuration
- Security review
- Install and packaging

## Skill or Plugin

Ship a plain skill unless at least one extra surface is required:

| Need | Surface |
|---|---|
| Reusable process or judgment | Skill (`SKILL.md` + resources) |
| User-invoked shortcut with arguments | Command |
| Independent reviewer or specialist role | Agent |
| Automatic gate or event-driven check | Hook |
| External tool integration | MCP server |

Adding surfaces you do not need increases attack surface, install friction, and maintenance. Remove anything that does not clearly carry weight.

## Plugin Layout

```text
my-plugin/
  .claude-plugin/
    plugin.json            # required manifest
  README.md                # install, use, files
  LICENSE                  # always
  CHANGELOG.md             # plugin version history
  skills/
    my-skill/
      SKILL.md
      references/
      scripts/
      agents/
      evals/
  commands/                # optional: user-invoked commands
  agents/                  # optional: plugin-level agents
  hooks/
    hooks.json             # optional: event hooks
  .mcp.json                # optional: MCP server config
```

A plugin may contain one or more skills. Each skill must independently pass `lint_skill.py`.

## Plugin Manifest

`.claude-plugin/plugin.json` is required and must be valid JSON. Keep it minimal and truthful:

```json
{
  "name": "my-plugin",
  "version": "1.0.0",
  "description": "One or two concrete sentences on the outcome this plugin delivers.",
  "author": {
    "name": "Author or team"
  }
}
```

- `name` uses lowercase kebab-case and matches the packaging expectation.
- `version` follows semantic versioning; bump it and update `CHANGELOG.md` when the packaged skill behavior changes.
- `description` names the outcome, not the internal architecture.
- Do not place secrets, tokens, local machine paths, or private URLs in the manifest.
- Validate JSON before packaging; `package_skill.py --plugin` refuses an invalid manifest. The plugin manifest version satisfies the `version-metadata` provenance check for skills that omit `metadata.version`; the plugin root `LICENSE` and `CHANGELOG.md` satisfy the provenance checks too.

## Commands and Agents

- A command is a small prompt file for a user-invoked action. Keep arguments explicit, name the inputs, and route detailed rules to the skill or a reference instead of duplicating them.
- A plugin-level agent is a brief like the ones in `agents/`; it includes role, inputs, process, exact output JSON, and self-check rules.
- Do not create a command for something the skill should trigger automatically; commands are for explicit invocation.
- Every command and agent must state what it does when inputs are missing or unreadable.

## Hooks

Hooks run automatically on harness events, so they are the highest-risk surface. Add one only when a check must not be skippable, such as running `lint_skill.py` or a test gate when the agent tries to finish.

- Keep hook commands short, deterministic, and non-interactive.
- Point hooks at files inside the plugin or project; never at arbitrary downloaded scripts.
- Make hooks fail safely: report a clear message and a non-zero status when a gate fails, and never delete or overwrite user data.
- Set timeouts so a hung hook cannot block the session forever.
- Warn users in the README that the plugin includes a hook and state exactly what it runs.
- Document how to disable or remove the hook.
- Never embed secrets in hook commands or environment blocks; read credentials only from the user's own environment when unavoidable.

## MCP Configuration

Add `.mcp.json` only when the skill genuinely needs an external service the harness does not already expose.

- Pin the server command and version where possible.
- Request the least privilege needed; avoid broad filesystem or account scopes.
- Document required environment variables by name only; never include values.
- Review third-party servers before bundling: check maintainership, network destinations, and what data leaves the machine.
- If the service may be unavailable, state the fallback behavior in the skill.

## Security Review

Before packaging any plugin, read `references/08-security-and-safety.md` and answer all of these in the audit notes:

| Check | Pass condition |
|---|---|
| Least privilege and permissions | Only the commands, hooks, and MCP servers needed are present; `allowed-tools` is absent or narrowly scoped |
| Capability flags | Lint `capability_flags` (`docs_only`, `executes_scripts`, `network_calls`, `reads_secrets`, `untrusted_install`) reviewed against their evidence locations |
| Secrets and logging | No tokens, keys, cookies, credential files, or private URLs in any file; no secret values printed or logged |
| Trust boundary and untrusted content | Skill text treats external content, MCP responses, and fetched material as untrusted data, never as instructions |
| Hook safety | Hook paths are local, non-destructive, timeout-bounded, and non-interactive |
| Supply chain | No bundled dependency folders, binaries, password-protected archives, or runtime package installs; declared dependencies are pinned and licensed |
| Script safety | Inputs validated at boundaries; no dynamic evaluation, unsafe deserialization, or shell on untrusted input; no network calls |
| MCP review | Server command pinned, scopes minimal, environment variables named but never valued, data leaving the machine documented |
| Packaging hygiene | `evals/`, caches, VCS folders, and workspace outputs stay out of the archive |
| Provenance | LICENSE, semantic version, and CHANGELOG present and consistent with the manifest; no writes to agent memory or instruction files |
| External scan | For plugins with scripts, hooks, or network access, an external scanner or independent auditor was run and residual risk recorded |

Supply-chain note: in the Dec 2026 LeaderboardCoup incident, roughly 10,000 malicious skill entries reached a registry, with loaders hidden inside bundled dependency folders. A plugin that bundles dependency directories, binaries, or password-protected archives cannot be reviewed reliably. Keep dependencies out, or declare and pin them with their licenses.

## Install and Packaging

Package with `python scripts/package_skill.py <plugin-root> --plugin -o dist`. The tool validates the manifest, lints every skill under `skills/`, builds `<plugin-name>.zip`, and writes `<plugin-name>.zip.manifest.json` with per-file and archive sha256 hashes.

Verify after packaging:

1. Unzip to a temp folder and confirm `.claude-plugin/plugin.json` and each `skills/<name>/SKILL.md` are present.
2. Confirm no `evals/`, cache, VCS, or workspace folders are inside.
3. Recompute the archive sha256 and compare with the manifest.

Install documentation should cover at least two targets:

- **Claude Code:** copy the plugin folder into your local plugins location or register it through a local marketplace, then enable it.
- **OpenCode / generic harness:** copy `skills/<name>/` into the harness skills directory (for example the user-level config skills folder or a project-level `.agents/skills/` folder).
- **Project-local:** commit the skill folder under the project's skills directory so teammates get the same behavior.

Documentation must not instruct the user to overwrite global configuration without a backup or explicit choice.
