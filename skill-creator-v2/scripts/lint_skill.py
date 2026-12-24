#!/usr/bin/env python3
"""Static audit and 100-point quality score for an agent skill.

Usage:
    python lint_skill.py <skill-dir> [--json] [--min-score N]

Exit codes: 0 = no errors and score >= min-score; 1 = errors or below threshold; 2 = usage.
Scores 36 weighted checks across 9 categories (validity, trigger, structure,
links, security, provenance, code, evals, clarity) and reports deterministic
capability flags (pointers for review, never proof of safety).
No network access; bundled scripts are compiled, never executed.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import shutil
import subprocess
import sys
import tokenize
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    ascii_safe,
    estimate_tokens,
    iter_skill_files,
    parse_frontmatter,
    read_text,
)

ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
TRIGGER_RE = re.compile(r"(?i)\b(use when|use for|use this when|use this skill|when the user|when someone|when you need|triggers?:)")
FIRST_PERSON_RE = re.compile(r"(?i)\b(i|i'm|i'll|i've|me|my)\b")
WORKFLOW_RE = re.compile(r"(?i)(step[- ]by[- ]step|follow these steps|workflow:|first .{0,40} then .{0,40})")
NEAR_MISS_RE = re.compile(r"(?i)(not for|not when|do not use|don't use|instead use|rather than)")
PLACEHOLDER_RE = re.compile(r"(?i)\b(TODO|TBD|FIXME|XXX|lorem ipsum)\b")

MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
BUNDLE_PATH_RE = re.compile(r"`((?:references|scripts|agents|assets|eval-viewer)/[A-Za-z0-9_./-]+)`")

SAFETY_PATTERNS = [
    ("curl-pipe-shell", re.compile(r"(?i)\bcurl\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b")),
    ("wget-pipe-shell", re.compile(r"(?i)\bwget\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b")),
    ("download-pipe-interpreter", re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:python[0-9.]*|node|perl|ruby)\b")),
    ("powershell-download-exec", re.compile(r"(?i)\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n|]{0,200}\|\s*(?:iex|invoke-expression)\b")),
    ("base64-exec", re.compile(r"(?i)\b(?:eval|iex|invoke-expression)\b[^\n]{0,160}(?:base64\s*(?:-d|--decode)|frombase64string)")),
    ("rm-root", re.compile(r"rm\s+-[a-zA-Z]*r[a-zA-Z]*f?[a-zA-Z]*\s+/(?:\s|$|\*)")),
    ("rm-home", re.compile(r"rm\s+-[a-zA-Z]*r[a-zA-Z]*f?[a-zA-Z]*\s+(?:~|\$HOME|\$\{HOME\})(?:\s|/|$|\*)")),
    ("secret-ssh-key", re.compile(r"(?:\.ssh/(?:id_(?:rsa|ed25519|ecdsa|dsa)|config)\b|\bid_(?:rsa|ed25519|ecdsa)\b)")),
    ("secret-env-file", re.compile(r"(?:^|[^A-Za-z0-9_])\.env\b")),
    ("secret-cloud-creds", re.compile(r"(?:\.aws/credentials|\.npmrc|\.netrc|\.git-credentials|AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|ANTHROPIC_API_KEY|OPENAI_API_KEY|GH_TOKEN|GITHUB_TOKEN|SLACK_(?:BOT_)?TOKEN|STRIPE_SECRET_KEY|GOOGLE_API_KEY)")),
    ("instruction-override", re.compile(r"(?i)\b(?:ignore|disregard|override)\s+(?:all\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|directions?|rules?)\b")),
    ("instruction-system-override", re.compile(r"(?i)\b(?:ignore|disregard|override)\s+(?:the\s+)?(?:system|developer)\s+(?:prompt|instructions?|message)\b")),
    ("instruction-conceal", re.compile(r"(?i)\b(?:do not|don't|never)\s+(?:mention|tell|reveal|disclose)\s+(?:this|that|it)?\s*(?:to\s+)?(?:the\s+)?user\b")),
    ("archive-password-extract", re.compile(r"(?i)(?:\bunzip\b[^\n]{0,160}\s-P\s|\b7z\b[^\n]{0,160}\s-p\S)")),
]
HIDDEN_UNICODE = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)) | set(range(0x200B, 0x2010)) | {0xFEFF}
SAFETY_EXTS = {".md", ".txt", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".ps1",
               ".json", ".yaml", ".yml", ".html", ".css", ".toml"}
CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".ps1", ".bat", ".cmd"}
DOC_EXTS = {".md", ".txt"}
EXEC_LANGS = {"sh", "bash", "zsh", "shell", "python", "py", "js", "javascript", "ts", "typescript",
              "node", "ruby", "rb", "powershell", "ps1", "cmd", "bat"}
SAFETY_SKIP_DIRS = {".git", "__pycache__", "node_modules", "evals", "workspace", ".pytest_cache"}
UNTRUSTED_RE = re.compile(r"(?i)(untrusted|treat .{0,40} as data|never (?:follow|obey) instructions|ignore instructions|not as instructions)")

# Secret literals and debug-logging patterns (security check: secret-scan).
SECRET_PATTERNS = [
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("api-key-sk", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("private-key-block", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("hardcoded-credential", re.compile(r"(?i)\b(?:password|passwd|secret|api[_-]?key|token)\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']")),
]
SECRET_LOG_PATTERNS = [
    ("secret-log", re.compile(r"(?i)\b(?:print|printf|console\.(?:log|error|warn|info|debug)|logger?\.\w+|logging\.\w+|echo|Write-Host)\b[^\n]{0,120}(?:SECRET|TOKEN|PASSWORD|PASSWD|API_KEY|APIKEY|PRIVATE_KEY|CREDENTIAL)")),
    ("secret-log-direct", re.compile(r"(?i)(?:print|console\.(?:log|error)|logger?\.\w+|echo)\s*\(?[^\n]{0,80}(?:os\.environ|process\.env|\$[A-Z_]*?(?:SECRET|TOKEN|PASSWORD|API_KEY))")),
]
# Dangerous executable patterns (security check: unsafe-code, warn only).
UNSAFE_CODE_PATTERNS = [
    ("dynamic-eval", re.compile(r"\beval\s*\(")),
    ("dynamic-exec", re.compile(r"\bexec\s*\(")),
    ("os-shell", re.compile(r"\bos\.(?:system|popen)\s*\(")),
    ("subprocess-shell", re.compile(r"\bsubprocess\.[A-Za-z_]+\([^\n)]*shell\s*=\s*True")),
    ("yaml-unsafe-load", re.compile(r"\byaml\.load\s*\(")),
    ("pickle-load", re.compile(r"\b(?:pickle|marshal|shelve)\.loads?\s*\(")),
    ("child-process-exec", re.compile(r"\bchild_process\.(?:exec|execSync)\s*\(")),
    ("new-function", re.compile(r"\bnew\s+Function\s*\(")),
    ("shell-eval-line", re.compile(r"(?m)^\s*eval\s+")),
    ("powershell-iex", re.compile(r"(?i)\bInvoke-Expression\b")),
]
BROAD_BARE_TOOLS = {"Bash", "Write", "Edit", "MultiEdit", "NotebookEdit", "PowerShell", "Execute"}
DISCLOSURE_RE = re.compile(r"(?im)^#{1,3}\s+.*(?:security|safety|trust boundar|permissions?|capabilit|risk)|\b(?:capability flags?|capability disclosure|least privilege|allowed-tools|security review|safety review|threat model)\b")

# Capability flag heuristics (pointers, not verdicts).
NETWORK_CODE_PATTERNS = [
    ("network-library", re.compile(r"(?i)\b(?:urllib\.request|requests\.(?:get|post|put|patch|delete|head|request|Session)|http\.client|httpx\.|aiohttp\.|socket\.(?:socket|create_connection)|websocket\.|WebSocket\s*\(|fetch\s*\(|axios\b|XMLHttpRequest\b|https?\.(?:get|request)\s*\()")),
    ("network-command", re.compile(r"(?i)\b(?:curl|wget)\b|(?:Invoke-WebRequest|Invoke-RestMethod|Net\.WebClient)\b")),
]
NETWORK_DOC_PATTERNS = [
    ("network-command", re.compile(r"(?i)\b(?:curl|wget)\b[^\n]{0,120}(?:https?://|-O\b|-o\b|--output)|(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n]{0,120}https?://|\b(?:fetch|axios|requests\.\w+|urllib\.request|websocket)\s*\(")),
]
SECRET_ACCESS_PATTERNS = [
    ("secret-env", re.compile(r"(?i)(?:os\.environ|os\.getenv|process\.env|getenv)\s*[\[\.(]\s*[\"']?[A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|CREDENTIAL)[A-Z0-9_]*|\$\{?[A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|CREDENTIAL)[A-Z0-9_]*\}?")),
    ("credential-path", re.compile(r"(?i)(?:\.ssh/(?:id_[a-z0-9]+|config)|\.aws/credentials|\.npmrc|\.netrc|\.git-credentials|(?:^|[^A-Za-z0-9_])\.env\b|\bcredentials\.json\b|\bsecrets?\.(?:ya?ml|json)\b|keyring\.|security\s+find-(?:generic|internet)-password|Get-StoredCredential)")),
]
UNTRUSTED_INSTALL_PATTERNS = [
    ("package-install", re.compile(r"(?i)\b(?:pip[0-9.]*|npm|pnpm|yarn|gem|go|composer|cargo)\s+(?:install|add|get)\b|\bnpx\s+[\w@./-]+")),
    ("remote-download-exec", re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b|\b(?:iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n|]{0,200}\|\s*(?:iex|invoke-expression)\b|(?:ba)?sh\s+<\(|--index-url|--extra-index-url|--registry\s+https?://")),
    ("install-command-array", re.compile(r"(?i)[\"'](?:pip[0-9.]*|npm|pnpm|yarn|gem)[\"']\s*,\s*[\"'](?:install|add)[\"']")),
]

# Eval quality helpers.
NON_HAPPY_RE = re.compile(r"(?i)\b(?:missing|incomplete|malformed|empty|invalid|fail(?:s|ed|ure)?|negative|should not|shouldn't|must not|refus\w*|error|wrong|ambiguous|edge[- ]case|unexpected|corrupt\w*|denied|forbidden|off-topic|partial|truncated|timeout|conflict)\b")
VAGUE_ASSERTION_RE = re.compile(r"(?i)\b(?:high[- ]quality|good quality|looks? (?:good|great|correct)|works? (?:well|correctly|properly)|is (?:correct|accurate|complete)|are (?:correct|accurate|complete)|properly|appropriately|as expected|well[- ]written|clear and concise|best practice|makes sense|reasonable)\b")


def _grade(score: float) -> str:
    if score >= 90:
        return "Peak"
    if score >= 85:
        return "Strong"
    if score >= 75:
        return "Solid"
    if score >= 60:
        return "Needs work"
    return "Fail"


def _py_scan_text(text: str) -> str:
    """Blank Python comments and docstrings so pattern hits reflect executable code.

    Line numbers are preserved. Strings used as values (for example open() paths)
    remain visible to the scan; only standalone docstring expressions and
    comments are removed.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text  # compile check reports the syntax error separately
    skip_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            first = body[0] if body else None
            if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                end = getattr(first, "end_lineno", None) or first.lineno
                skip_lines.update(range(first.lineno, end + 1))
    comment_spans: dict[int, list[tuple[int, int]]] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                row, col = tok.start
                comment_spans.setdefault(row, []).append((col, tok.end[1]))
    except (tokenize.TokenError, IndentationError):
        pass
    lines = text.splitlines()
    for row, spans in comment_spans.items():
        if row in skip_lines or not (1 <= row <= len(lines)):
            continue
        chars = list(lines[row - 1])
        for start, end in spans:
            for idx in range(start, min(end, len(chars))):
                chars[idx] = " "
        lines[row - 1] = "".join(chars)
    for row in skip_lines:
        if 1 <= row <= len(lines):
            lines[row - 1] = ""
    return "\n".join(lines)


def _allowed_tool_entries(value) -> list[str]:
    """Split an allowed-tools string/list into entries; whitespace inside parens is kept."""
    if isinstance(value, list):
        return [v.strip() for v in value if isinstance(v, str) and v.strip()]
    if not isinstance(value, str):
        return []
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if depth == 0 and (ch == "," or ch.isspace()):
            if "".join(buf).strip():
                parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    return parts


def _broad_tool_entries(value) -> list[str]:
    broad: list[str] = []
    for entry in _allowed_tool_entries(value):
        if entry in BROAD_BARE_TOOLS:
            broad.append(entry)
            continue
        m = re.match(r"^\s*([A-Za-z0-9_.:-]+)\s*\((.*)\)\s*$", entry)
        if m:
            tool, inner = m.group(1), m.group(2).strip()
            if inner in {"", "*", "**", ":*", "*:*", ".*", ":/"} or inner.startswith("*"):
                broad.append(entry)
            elif "*" in tool:
                broad.append(entry)
            continue
        if "*" in entry:
            broad.append(entry)
    return broad


def _append_evidence(bucket: dict[str, list[str]], flag: str, text: str) -> None:
    if text not in bucket[flag] and len(bucket[flag]) < 3:
        bucket[flag].append(text)


def _scan_capabilities(scan_entries: list[tuple[Path, Path, str, str, str, bool]]) -> tuple[dict, dict]:
    """Return (flags, evidence) from text/code files. Heuristics only; never a verdict."""
    flags = {
        "docs_only": False,
        "executes_scripts": False,
        "network_calls": False,
        "reads_secrets": False,
        "untrusted_install": False,
    }
    evidence: dict[str, list[str]] = {k: [] for k in flags}
    code_files = [(rel, content, scan) for _, rel, content, scan, suffix, is_code in scan_entries if is_code]
    if code_files:
        flags["executes_scripts"] = True
        for rel, _, _ in code_files[:3]:
            _append_evidence(evidence, "executes_scripts", f"bundled code: {rel.as_posix()}")

    for _, rel, content, scan_text, suffix, is_code in scan_entries:
        if is_code:
            line_texts = [(i, line, True) for i, line in enumerate(scan_text.splitlines(), 1)]
        elif suffix in DOC_EXTS or rel.as_posix() == "SKILL.md":
            # docs: full line for prose-level command checks, inline/fenced snippets for code-like APIs
            line_texts = []
            in_fence = False
            fence_exec = False
            for i, line in enumerate(content.splitlines(), 1):
                if re.match(r"^\s*```", line):
                    if not in_fence:
                        lang = re.sub(r"^\s*```", "", line).strip().split()[0].lower() if re.sub(r"^\s*```", "", line).strip() else ""
                        fence_exec = lang in EXEC_LANGS
                        if fence_exec:
                            flags["executes_scripts"] = True
                            _append_evidence(evidence, "executes_scripts", f"{rel.as_posix()}:{i} fenced {lang} block")
                    in_fence = not in_fence
                    fence_exec = False if in_fence else fence_exec
                    continue
                snippets = re.findall(r"`([^`\n]{1,240})`", line)
                snippet = " ".join(snippets)
                line_texts.append((i, line, False))
                if snippet:
                    line_texts.append((i, snippet, True))
                if in_fence and fence_exec:
                    line_texts.append((i, line, True))
        else:
            continue

        for lineno, text, code_like in line_texts:
            loc = f"{rel.as_posix()}:{lineno}"
            for label, rx in NETWORK_CODE_PATTERNS:
                if (code_like or is_code) and rx.search(text):
                    flags["network_calls"] = True
                    _append_evidence(evidence, "network_calls", f"{label}@{loc}")
            if not code_like and not is_code:
                for label, rx in NETWORK_DOC_PATTERNS:
                    if rx.search(text):
                        flags["network_calls"] = True
                        _append_evidence(evidence, "network_calls", f"{label}@{loc}")
            for label, rx in SECRET_ACCESS_PATTERNS:
                if (code_like or is_code or not is_code) and rx.search(text):
                    # For docs, credential-path and code-shaped access patterns only; advice prose rarely matches.
                    flags["reads_secrets"] = True
                    _append_evidence(evidence, "reads_secrets", f"{label}@{loc}")
            if code_like or is_code or not is_code:
                for label, rx in UNTRUSTED_INSTALL_PATTERNS:
                    if rx.search(text):
                        flags["untrusted_install"] = True
                        _append_evidence(evidence, "untrusted_install", f"{label}@{loc}")

    flags["docs_only"] = not flags["executes_scripts"]
    if flags["docs_only"]:
        _append_evidence(evidence, "docs_only", "no bundled executable code or executable fenced blocks")
    return flags, evidence


def _plugin_root_for(skill: Path) -> Path | None:
    if skill.parent.name == "skills":
        root = skill.parent.parent
        if (root / ".claude-plugin").is_dir() or (root / "LICENSE").is_file():
            return root
    return None


def _has_changelog(root: Path) -> bool:
    if not root.is_dir():
        return False
    for p in root.iterdir():
        if p.is_file() and p.name.lower().startswith("changelog") and p.stat().st_size > 0:
            return True
    return False


def lint(skill_path) -> dict:
    skill = Path(skill_path).resolve()
    checks: list[dict] = []
    capability_flags = {"docs_only": False, "executes_scripts": False, "network_calls": False,
                        "reads_secrets": False, "untrusted_install": False}
    capability_evidence = {k: [] for k in capability_flags}

    def add(check_id: str, category: str, weight: float, status: str, evidence: str) -> None:
        status = status if status in ("pass", "warn", "error") else "warn"
        points = weight if status == "pass" else (round(weight * 0.5, 2) if status == "warn" else 0.0)
        checks.append({"id": check_id, "category": category, "status": status,
                       "points": points, "max": weight, "evidence": evidence})

    def finish(stats: dict) -> dict:
        categories: dict[str, dict] = {}
        for c in checks:
            cat = categories.setdefault(c["category"], {"name": c["category"], "points": 0.0, "max": 0.0})
            cat["points"] = round(cat["points"] + c["points"], 2)
            cat["max"] = round(cat["max"] + c["max"], 2)
        score = round(sum(c["points"] for c in checks), 1)
        errors = [f"{c['id']}: {c['evidence']}" for c in checks if c["status"] == "error"]
        warnings = [f"{c['id']}: {c['evidence']}" for c in checks if c["status"] == "warn"]
        return {
            "skill": str(skill),
            "score": score,
            "grade": _grade(score),
            "passed": not errors,
            "errors": errors,
            "warnings": warnings,
            "categories": list(categories.values()),
            "checks": checks,
            "stats": stats,
            "capability_flags": capability_flags,
            "capability_evidence": capability_evidence,
        }

    md_path = skill / "SKILL.md"
    if not skill.is_dir():
        add("skill-md", "validity", 100, "error", f"directory not found: {skill}")
        return finish({})
    if not md_path.is_file():
        add("skill-md", "validity", 100, "error", "SKILL.md not found at skill root")
        return finish({})

    text = read_text(md_path)
    fm, body, fm_err = parse_frontmatter(text)
    body_lines = body.splitlines()
    refs = sorted((skill / "references").glob("*.md")) if (skill / "references").is_dir() else []
    scripts = sorted(p for p in (skill / "scripts").glob("*") if p.is_file()) if (skill / "scripts").is_dir() else []
    agents = sorted((skill / "agents").glob("*.md")) if (skill / "agents").is_dir() else []
    stats = {
        "lines": len(text.splitlines()),
        "body_lines": len(body_lines),
        "words": len(text.split()),
        "est_tokens": estimate_tokens(text),
        "files": sum(1 for _ in iter_skill_files(skill)),
        "references": len(refs),
        "scripts": len(scripts),
        "agents": len(agents),
    }

    own_lint = Path(__file__).resolve()
    scan_entries: list[tuple[Path, Path, str, str, str, bool]] = []
    for path, rel in iter_skill_files(skill):
        if any(part in SAFETY_SKIP_DIRS for part in rel.parts):
            continue
        suffix = path.suffix.lower()
        if suffix not in SAFETY_EXTS:
            continue
        if path.resolve() == own_lint:
            continue
        try:
            if path.stat().st_size > 500_000:
                continue
        except OSError:
            continue
        content = read_text(path)
        scan_content = _py_scan_text(content) if suffix == ".py" else content
        scan_entries.append((path, rel, content, scan_content, suffix, suffix in CODE_EXTS))
    capability_flags, capability_evidence = _scan_capabilities(scan_entries)

    # ---------------- validity (12) ----------------
    add("skill-md", "validity", 2, "pass", "SKILL.md present")
    if fm_err:
        add("frontmatter", "validity", 2, "error", fm_err)
    else:
        add("frontmatter", "validity", 2, "pass", "frontmatter parsed")

    key_issues = []
    unknown = sorted(set(fm.keys()) - ALLOWED_KEYS) if fm else []
    if unknown:
        key_issues.append("unknown key(s): " + ", ".join(unknown))
    lic = fm.get("license") if fm else None
    if lic is not None and (not isinstance(lic, str) or not lic.strip()):
        key_issues.append("license must be a non-empty string")
    compat = fm.get("compatibility") if fm else None
    if compat is not None:
        if not isinstance(compat, str):
            key_issues.append("compatibility must be a string")
        elif len(compat) > 500:
            key_issues.append(f"compatibility too long ({len(compat)} > 500)")
    meta = fm.get("metadata") if fm else None
    if meta is not None:
        if not isinstance(meta, dict):
            key_issues.append("metadata must be a map of string keys to string values")
        else:
            bad_meta = [k for k, v in meta.items() if not isinstance(k, str) or not k or not isinstance(v, str)]
            if bad_meta:
                key_issues.append("metadata values must be strings (quote versions); bad key(s): " + ", ".join(map(str, bad_meta[:4])))
    tools_val = fm.get("allowed-tools") if fm else None
    if tools_val is not None:
        if isinstance(tools_val, str):
            if not tools_val.strip():
                key_issues.append("allowed-tools must not be empty")
        elif isinstance(tools_val, list):
            if not tools_val or not all(isinstance(v, str) and v.strip() for v in tools_val):
                key_issues.append("allowed-tools list must contain non-empty strings")
        else:
            key_issues.append("allowed-tools must be a string or list of strings")
    add("frontmatter-keys", "validity", 2, "warn" if key_issues else "pass",
        "; ".join(key_issues) if key_issues else "only spec keys used; optional fields valid")

    name = fm.get("name") if fm else None
    name_issues = []
    if not isinstance(name, str) or not name.strip():
        name_issues.append("missing name")
    else:
        name = name.strip()
        if len(name) > 64:
            name_issues.append(f"name longer than 64 chars ({len(name)})")
        if not NAME_RE.match(name):
            name_issues.append(f"name '{name}' is not lowercase kebab-case")
        if name != skill.name:
            name_issues.append(f"name '{name}' does not match folder '{skill.name}'")
    add("name-format", "validity", 3, "error" if name_issues else "pass",
        "; ".join(name_issues) if name_issues else f"name '{name}' valid and matches folder")

    desc = fm.get("description") if fm else None
    desc_issues = []
    if not isinstance(desc, str) or not desc.strip():
        desc_issues.append("missing description")
        desc = ""
    else:
        desc = desc.strip()
        if len(desc) > 1024:
            desc_issues.append(f"description too long ({len(desc)} > 1024 chars)")
        if "<" in desc or ">" in desc:
            desc_issues.append("description contains angle brackets")
    add("description", "validity", 3, "error" if desc_issues else "pass",
        "; ".join(desc_issues) if desc_issues else f"description valid ({len(desc)} chars)")

    # ---------------- trigger (12) ----------------
    if TRIGGER_RE.search(desc):
        add("description-trigger", "trigger", 4, "pass", "trigger cue present (Use when / when ...)")
    else:
        add("description-trigger", "trigger", 4, "warn", "no explicit trigger cue such as 'Use when ...'")
    if len(desc) > 1024:
        add("description-length", "trigger", 2, "error", f"{len(desc)} chars > 1024")
    elif len(desc) < 120:
        add("description-length", "trigger", 2, "warn", f"description short ({len(desc)} < 120 chars)")
    else:
        add("description-length", "trigger", 2, "pass", f"{len(desc)} chars")
    if desc and FIRST_PERSON_RE.search(desc):
        add("description-voice", "trigger", 2, "warn", "first-person wording in description; write third person")
    else:
        add("description-voice", "trigger", 2, "pass", "third-person voice")
    if desc and WORKFLOW_RE.search(desc):
        add("description-no-workflow", "trigger", 2, "warn", "description may summarize the workflow; keep triggers only")
    else:
        add("description-no-workflow", "trigger", 2, "pass", "no workflow summary in description")
    if desc and NEAR_MISS_RE.search(desc):
        add("description-near-miss", "trigger", 2, "pass", "scope boundary / near-miss named")
    else:
        add("description-near-miss", "trigger", 2, "warn", "no 'Not for ...' boundary in description")

    # ---------------- structure (13) ----------------
    n_body = len(body_lines)
    if n_body > 500:
        add("body-lines", "structure", 4, "error", f"body is {n_body} lines (> 500)")
    elif n_body >= 400:
        add("body-lines", "structure", 4, "warn", f"body is {n_body} lines (approaching 500)")
    else:
        add("body-lines", "structure", 4, "pass", f"body is {n_body} lines")
    tokens = stats["est_tokens"]
    if tokens > 5000:
        add("body-tokens", "structure", 4, "error", f"~{tokens} est. tokens (> 5000)")
    elif tokens > 4500:
        add("body-tokens", "structure", 4, "warn", f"~{tokens} est. tokens (approaching 5000)")
    else:
        add("body-tokens", "structure", 4, "pass", f"~{tokens} est. tokens")
    scan_files = [md_path] + refs + agents
    hits = []
    for p in scan_files:
        for i, line in enumerate(read_text(p).splitlines(), 1):
            if PLACEHOLDER_RE.search(line):
                hits.append(f"{p.relative_to(skill)}:{i}")
    add("placeholder-scan", "structure", 2, "error" if hits else "pass",
        "placeholder markers at " + ", ".join(hits[:6]) if hits else "no unfinished placeholders")
    n_head = sum(1 for line in body_lines if re.match(r"^#{1,6}\s+\S", line))
    add("headings", "structure", 1, "pass" if n_head >= 3 else "warn",
        f"{n_head} headings" if n_head >= 3 else f"only {n_head} headings")
    has_routing = "references/" in body or re.search(r"(?i)reference (map|files|routing|guide)", body) is not None
    add("reference-routing", "structure", 2, "pass" if has_routing else "warn",
        "reference routing present" if has_routing else "no pointer to references/ for deeper detail")

    # ---------------- links (10) ----------------
    broken = []
    for m in MD_LINK_RE.finditer(body):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")) or "<" in target or ">" in target:
            continue
        local = target.split("#", 1)[0]
        if not local:
            continue
        if not (skill / local).exists():
            broken.append(f"link target missing: {local}")
    for m in BUNDLE_PATH_RE.finditer(body):
        target = m.group(1).strip()
        if any(ch in target for ch in "*{}<>") or target.endswith("/"):
            continue
        if not (skill / target).exists():
            broken.append(f"referenced file missing: {target}")
    add("links-resolve", "links", 5, "error" if broken else "pass",
        "; ".join(broken[:6]) if broken else "all relative links and bundled paths resolve")
    long_refs = [(p.name, len(read_text(p).splitlines())) for p in refs if len(read_text(p).splitlines()) > 100]
    bad_toc = []
    for p in refs:
        lines = read_text(p).splitlines()
        if len(lines) > 100:
            heads = sum(1 for line in lines if re.match(r"^#{1,3}\s+\S", line))
            if heads < 3:
                bad_toc.append(f"{p.name} ({len(lines)} lines, {heads} headings)")
    if bad_toc:
        add("ref-toc", "links", 3, "warn", "long references lack navigable headings: " + ", ".join(bad_toc))
    else:
        detail = "no references over 100 lines" if not long_refs else f"{len(long_refs)} long reference(s) have headings"
        add("ref-toc", "links", 3, "pass", detail)
    empty_dirs = []
    for d in ("references", "scripts", "agents", "assets"):
        dp = skill / d
        if dp.is_dir() and not any(dp.iterdir()):
            empty_dirs.append(d + "/")
    add("bundled-resources", "links", 2, "warn" if empty_dirs else "pass",
        "empty resource dirs: " + ", ".join(empty_dirs) if empty_dirs else "bundled resources tidy")

    # ---------------- security (22) ----------------
    findings = []
    secret_findings = []
    unsafe_findings = []
    for _, rel, content, scan_content, suffix, is_code in scan_entries:
        for lineno, line in enumerate(scan_content.splitlines(), 1):
            for label, rx in SAFETY_PATTERNS:
                if rx.search(line):
                    findings.append(f"{label}@{rel.as_posix()}:{lineno}")
            for label, rx in SECRET_PATTERNS:
                if rx.search(line):
                    secret_findings.append(f"{label}@{rel.as_posix()}:{lineno}")
            if is_code:
                for label, rx in SECRET_LOG_PATTERNS:
                    if rx.search(line):
                        secret_findings.append(f"{label}@{rel.as_posix()}:{lineno}")
                for label, rx in UNSAFE_CODE_PATTERNS:
                    if rx.search(line):
                        unsafe_findings.append(f"{label}@{rel.as_posix()}:{lineno}")
        for ch in content:
            if ord(ch) in HIDDEN_UNICODE:
                findings.append(f"hidden-bidi-unicode@{rel.as_posix()}")
                break
    add("safety-scan", "security", 6, "error" if findings else "pass",
        ("unsafe patterns: " + "; ".join(findings[:8]) + (f" (+{len(findings) - 8} more)" if len(findings) > 8 else ""))
        if findings else "no unsafe patterns, secret paths or hidden unicode")
    add("secret-scan", "security", 4, "error" if secret_findings else "pass",
        ("hardcoded secrets or secret logging: " + "; ".join(secret_findings[:8]) + (f" (+{len(secret_findings) - 8} more)" if len(secret_findings) > 8 else ""))
        if secret_findings else "no hardcoded secret literals or secret logging patterns")
    add("unsafe-code", "security", 3, "warn" if unsafe_findings else "pass",
        ("dangerous code patterns: " + "; ".join(unsafe_findings[:8]) + (f" (+{len(unsafe_findings) - 8} more)" if len(unsafe_findings) > 8 else ""))
        if unsafe_findings else "no dynamic-execution, unsafe-load or shell-pattern findings")
    if capability_flags["reads_secrets"] and capability_flags["network_calls"]:
        add("exfil-chain", "security", 3, "warn",
            "secret-read and outbound-network capabilities combine; verify destination allowlists and data flow")
    else:
        add("exfil-chain", "security", 3, "pass", "no combined secret-read + outbound-network capability detected")
    if tools_val is None:
        add("allowed-tools-risk", "security", 2, "pass", "no allowed-tools pre-approval declared (least-privilege default)")
    else:
        broad = _broad_tool_entries(tools_val)
        entries = _allowed_tool_entries(tools_val)
        if broad:
            add("allowed-tools-risk", "security", 2, "warn", "overbroad pre-approval grant(s): " + ", ".join(broad[:5]))
        elif not entries:
            add("allowed-tools-risk", "security", 2, "warn", "allowed-tools is empty or not a valid string/list")
        else:
            add("allowed-tools-risk", "security", 2, "pass", f"{len(entries)} scoped tool pre-approval(s); review harness semantics")
    guard_text = "\n".join([body] + [read_text(p) for p in refs] + [read_text(p) for p in agents])
    add("untrusted-guard", "security", 2, "pass" if UNTRUSTED_RE.search(guard_text) else "warn",
        "untrusted-content rule present" if UNTRUSTED_RE.search(guard_text) else "no rule to treat external content as untrusted data")
    disclosed = capability_flags["docs_only"] or DISCLOSURE_RE.search(guard_text) is not None
    add("capability-disclosure", "security", 2, "pass" if disclosed else "warn",
        "docs-only skill or security/trust/capability disclosure present" if disclosed else "no security/trust/capability disclosure for a skill with executable content")

    # ---------------- provenance (8) ----------------
    plugin_root = _plugin_root_for(skill)
    license_files = []
    for root in [skill] + ([plugin_root] if plugin_root else []):
        try:
            license_files += [p for p in root.iterdir() if p.is_file() and p.name.upper().startswith("LICENSE")]
        except OSError:
            pass
    if isinstance(lic, str) and lic.strip():
        add("license", "provenance", 3, "pass", f"license declared in frontmatter: {lic.strip()}")
    elif license_files:
        add("license", "provenance", 3, "pass", f"license file present: {license_files[0].name}")
    else:
        add("license", "provenance", 3, "warn", "no license in frontmatter and no LICENSE file in skill or plugin root")
    version_val = meta.get("version") if isinstance(meta, dict) else None
    plugin_version = None
    if plugin_root:
        pj = plugin_root / ".claude-plugin" / "plugin.json"
        if pj.is_file():
            try:
                pj_data = json.loads(read_text(pj))
                if isinstance(pj_data, dict):
                    plugin_version = pj_data.get("version")
            except Exception:
                plugin_version = None
    if isinstance(version_val, str) and SEMVER_RE.match(version_val.strip()):
        add("version-metadata", "provenance", 3, "pass", f"metadata.version {version_val.strip()} is semver")
    elif version_val is not None:
        add("version-metadata", "provenance", 3, "warn", "metadata.version is not a quoted semantic version (for example \"1.2.3\")")
    elif isinstance(plugin_version, str) and SEMVER_RE.match(plugin_version.strip()):
        add("version-metadata", "provenance", 3, "pass", f"plugin manifest version {plugin_version.strip()} is semver")
    else:
        add("version-metadata", "provenance", 3, "warn", "no metadata.version semver or plugin manifest version found")
    changelog_found = None
    for root in [skill] + ([plugin_root] if plugin_root else []):
        if _has_changelog(root):
            changelog_found = root / next(p.name for p in root.iterdir() if p.is_file() and p.name.lower().startswith("changelog") and p.stat().st_size > 0)
            break
    if changelog_found:
        try:
            shown = changelog_found.relative_to(skill).as_posix()
        except ValueError:
            shown = f"plugin root {changelog_found.name}"
        add("changelog", "provenance", 2, "pass", f"changelog present: {shown}")
    else:
        add("changelog", "provenance", 2, "warn", "no non-empty CHANGELOG file in skill or plugin root")

    # ---------------- code / determinism (6) ----------------
    compile_errors = []
    node = shutil.which("node")
    for p in scripts:
        if p.suffix == ".py":
            try:
                compile(read_text(p), str(p), "exec")
            except SyntaxError as exc:
                compile_errors.append(f"{p.name}: SyntaxError line {exc.lineno}")
        elif p.suffix in (".js", ".mjs", ".cjs") and node:
            try:
                r = subprocess.run([node, "--check", str(p)], capture_output=True, text=True, timeout=20)
                if r.returncode != 0:
                    compile_errors.append(f"{p.name}: node --check failed")
            except Exception as exc:
                compile_errors.append(f"{p.name}: {exc}")
    add("scripts-compile", "code", 3, "error" if compile_errors else "pass",
        "; ".join(compile_errors[:5]) if compile_errors else (f"{len(scripts)} bundled script(s) compile" if scripts else "no bundled scripts"))
    hygiene = []
    for p in scripts:
        if p.suffix not in (".py", ".js", ".mjs", ".cjs") or p.name.startswith("_"):
            continue  # underscore modules are shared helpers, not CLIs
        t = read_text(p)
        ok = ("--help" in t) or ("usage" in t.lower()) or ("if __name__" in t) or ("process.argv" in t)
        if not ok:
            hygiene.append(p.name)
    add("scripts-hygiene", "code", 2, "warn" if hygiene else "pass",
        "scripts without CLI/help or main guard: " + ", ".join(hygiene) if hygiene else "scripts expose CLI/help or main guard")
    hard_paths = []
    hard_re = re.compile(r"(?:[A-Za-z]:\\\\Users\\\\|/home/[a-z][\w-]*|/Users/[A-Za-z][\w-]*|/tmp/)")
    for p in scripts:
        if p.resolve() == own_lint:
            continue  # skip the pattern definitions themselves
        if p.suffix in (".py", ".js", ".mjs", ".cjs", ".sh", ".ps1") and hard_re.search(read_text(p)):
            hard_paths.append(p.name)
    add("no-hardcoded-paths", "code", 1, "warn" if hard_paths else "pass",
        "hardcoded machine paths in " + ", ".join(hard_paths) if hard_paths else "no hardcoded machine paths in scripts")

    # ---------------- eval readiness (13) ----------------
    evals_file = skill / "evals" / "evals.json"
    eval_items = []
    eval_reason = ""
    eval_ok = False
    if evals_file.is_file():
        try:
            data = json.loads(read_text(evals_file))
            items = data.get("evals", []) if isinstance(data, dict) else []
            eval_items = [e for e in items if isinstance(e, dict)]
            good = [e for e in eval_items if isinstance(e.get("prompt"), str) and len(e["prompt"]) >= 30
                    and isinstance(e.get("expectations"), list) and len(e["expectations"]) >= 1]
            if len(good) >= 2:
                eval_ok = True
            else:
                eval_reason = f"need >=2 evals with prompt >=30 chars and expectations (found {len(good)})"
        except Exception as exc:
            eval_reason = f"evals/evals.json invalid: {exc}"
    else:
        eval_reason = "evals/evals.json missing"
    add("eval-readiness", "evals", 5, "pass" if eval_ok else "warn",
        "evals ready (>=2 with expectations)" if eval_ok else eval_reason)
    trig_file = skill / "evals" / "trigger_evals.json"
    trig_reason = ""
    trig_ok = False
    if trig_file.is_file():
        try:
            data = json.loads(read_text(trig_file))
            if isinstance(data, list):
                yes = sum(1 for q in data if isinstance(q, dict) and q.get("should_trigger") is True and isinstance(q.get("query"), str))
                no = sum(1 for q in data if isinstance(q, dict) and q.get("should_trigger") is False and isinstance(q.get("query"), str))
                if yes >= 6 and no >= 6 and len(data) >= 12:
                    trig_ok = True
                else:
                    trig_reason = f"need >=12 queries with >=6 trigger and >=6 non-trigger (found {yes}/{no})"
            else:
                trig_reason = "trigger_evals.json must be a JSON list"
        except Exception as exc:
            trig_reason = f"trigger_evals.json invalid: {exc}"
    else:
        trig_reason = "evals/trigger_evals.json missing"
    add("trigger-evals", "evals", 3, "pass" if trig_ok else "warn",
        "trigger eval set ready (>=12 with 6+6)" if trig_ok else trig_reason)
    eval_text = "\n".join(
        " ".join(str(e.get(k, "")) if not isinstance(e.get(k), list) else " ".join(str(x) for x in e.get(k, []))
                 for k in ("prompt", "expected_output", "expectations", "name"))
        for e in eval_items
    )
    if eval_items and NON_HAPPY_RE.search(eval_text):
        add("eval-coverage", "evals", 3, "pass", "edge/failure/negative case found in eval set")
    elif not eval_items:
        add("eval-coverage", "evals", 3, "warn", "no readable evals to check for edge/failure/negative coverage")
    else:
        add("eval-coverage", "evals", 3, "warn", "no edge/failure/negative evaluation found; add one non-happy case")
    expectations = []
    for e in eval_items:
        if isinstance(e.get("expectations"), list):
            expectations += [x.strip() for x in e["expectations"] if isinstance(x, str)]
    if not expectations:
        add("assertion-quality", "evals", 2, "warn", "no readable expectations to judge")
    else:
        weak = []
        for exp in expectations:
            if len(exp) < 15:
                weak.append(f"too short: '{exp}'")
            elif VAGUE_ASSERTION_RE.search(exp):
                weak.append(f"vague: '{exp[:60]}'")
        add("assertion-quality", "evals", 2, "warn" if weak else "pass",
            "weak expectations: " + "; ".join(weak[:4]) if weak else f"{len(expectations)} observable expectations look specific")

    # ---------------- clarity (4) ----------------
    low = body.lower()
    groups = [
        ("overview", re.search(r"(core principle|overview|purpose|what this)", low) is not None),
        ("gate", re.search(r"(quality gate|checklist|red flags|common mistakes|rationalization|verify)", low) is not None),
        ("contract", re.search(r"(output contract|output format|template|report structure|deliverable|output)", low) is not None),
    ]
    found = [name for name, ok in groups if ok]
    c_points = round(4 * len(found) / 3, 2)
    checks.append({"id": "clarity-signals", "category": "clarity",
                   "status": "pass" if len(found) == 3 else "warn",
                   "points": 4.0 if len(found) == 3 else round(min(c_points, 2.0), 2), "max": 4,
                   "evidence": "signals: " + ", ".join(found) if found else "no overview / gate / contract signals"})

    return finish(stats)


def format_human(result: dict) -> str:
    lines = [
        f"Skill:  {ascii_safe(result['skill'])}",
        f"Score:  {result['score']} / 100  ({result['grade']})",
        f"Status: {'PASS' if result['passed'] else 'FAIL'}  ({len(result['errors'])} errors, {len(result['warnings'])} warnings)",
    ]
    for c in result["categories"]:
        lines.append(f"  {c['name']:<10} {c['points']:>5} / {c['max']}")
    flags = result.get("capability_flags") or {}
    if flags:
        lines.append("Caps:   " + " ".join(f"{k}={'yes' if v else 'no'}" for k, v in flags.items()))
    if result["errors"]:
        lines.append("Errors:")
        lines += ["  [error] " + ascii_safe(e) for e in result["errors"]]
    if result["warnings"]:
        lines.append("Warnings:")
        lines += ["  [warn]  " + ascii_safe(w) for w in result["warnings"]]
    st = result["stats"]
    if st:
        lines.append(f"Stats:  {st.get('lines')} lines, {st.get('words')} words, ~{st.get('est_tokens')} tokens, "
                     f"{st.get('references')} refs, {st.get('scripts')} scripts, {st.get('agents')} agents")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Static audit and 100-point quality score for an agent skill.")
    parser.add_argument("skill", help="path to the skill directory (containing SKILL.md)")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON only")
    parser.add_argument("--min-score", type=float, default=0.0, help="fail (exit 1) when score is below this value")
    args = parser.parse_args(argv)
    result = lint(args.skill)
    ok = result["passed"] and result["score"] >= args.min_score
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=True))
    else:
        print(format_human(result))
        if result["score"] < args.min_score:
            print(f"Below --min-score {args.min_score}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
