"""Shared helpers for skill-creator-v2 tools. Python 3.9+ stdlib only."""
from __future__ import annotations

import math
import re
from pathlib import Path

RESOURCE_DIRS = ("references", "scripts", "agents", "assets")
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", "dist", "workspace"}


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~1.33 tokens per whitespace word)."""
    return int(math.ceil(len(text.split()) * 1.33))


def split_frontmatter(text: str):
    """Return (frontmatter_text, body) or (None, original_text)."""
    m = re.match(r"^\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)$", text, re.DOTALL)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        inner = value[1:-1]
        if value[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    return value


def parse_yaml_like(fm_text: str) -> dict:
    """Minimal YAML subset parser used when PyYAML is not installed.

    Supports `key: scalar`, quoted scalars, `>` / `|` block scalars, and one
    level of nested maps/lists (stored as dict/list).
    """
    lines = fm_text.splitlines()
    data: dict = {}
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#") or raw[:1] in " \t":
            i += 1
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", raw)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        i += 1
        if val in (">", "|", ">-", "|-", ">+", "|+"):
            block = []
            while i < len(lines) and (not lines[i].strip() or lines[i][:1] in " \t"):
                block.append(lines[i].strip())
                i += 1
            sep = " " if val.startswith(">") else "\n"
            data[key] = sep.join(x for x in block).strip()
            continue
        if val == "":
            nested: dict = {}
            items: list = []
            while i < len(lines) and (not lines[i].strip() or lines[i][:1] in " \t" or lines[i].lstrip().startswith("- ")):
                s = lines[i].strip()
                i += 1
                if not s:
                    continue
                if s.startswith("- "):
                    items.append(_unquote(s[2:]))
                    continue
                nm = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(.*)$", s)
                if nm:
                    nested[nm.group(1)] = _unquote(nm.group(2))
            data[key] = nested if nested else (items if items else "")
            continue
        if " #" in val and not val.startswith(("'", '"')):
            val = val.split(" #", 1)[0].strip()
        data[key] = _unquote(val)
    return data


def parse_frontmatter(text: str, prefer_yaml: bool = True):
    """Return (frontmatter_dict, body, error_or_None)."""
    fm_text, body = split_frontmatter(text)
    if fm_text is None:
        return {}, text, "missing YAML frontmatter (file must start with a --- block)"
    if prefer_yaml:
        try:
            import yaml  # type: ignore
        except Exception:
            yaml = None
        if yaml is not None:
            try:
                loaded = yaml.safe_load(fm_text)
            except Exception as exc:  # malformed YAML is a real error
                return {}, body, f"invalid YAML frontmatter: {exc}"
            if not isinstance(loaded, dict):
                return {}, body, "frontmatter is not a YAML mapping"
            return loaded, body, None
    return parse_yaml_like(fm_text), body, None


def iter_skill_files(skill_dir: Path):
    """Yield files under skill_dir, skipping VCS/cache/workspace dirs."""
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        yield path, rel


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def ascii_safe(value) -> str:
    return str(value).encode("ascii", "replace").decode("ascii")
