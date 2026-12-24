#!/usr/bin/env python3
"""Validate and package a skill (.skill zip) or plugin (.zip) with a sha256 manifest.

Usage:
    python package_skill.py <skill-dir> [-o OUTDIR] [--min-score N]
    python package_skill.py <plugin-root> [-o OUTDIR] --plugin [--min-score N]

A skill is validated with lint_skill.py before packaging (refused on errors or
score below --min-score). A plugin must have .claude-plugin/plugin.json and at
least one skill under skills/; every skill is linted. Excludes evals, caches,
VCS folders, workspace output and previous packages. Writes a sidecar
`<archive>.manifest.json` with the archive sha256 and the file list.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lint_skill import lint  # noqa: E402

EXCLUDE_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", "workspace", "dist", ".idea", ".vscode"}
EXCLUDE_NAMES = {".DS_Store", "Thumbs.db"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".skill", ".zip"}
MAX_FILES = 5000
MAX_BYTES = 100 * 1024 * 1024


def _excluded(rel: Path, kind: str) -> bool:
    parts = rel.parts
    if any(p in EXCLUDE_DIRS for p in parts):
        return True
    if rel.name in EXCLUDE_NAMES or rel.suffix in EXCLUDE_SUFFIXES:
        return True
    if kind == "skill" and parts and parts[0] == "evals":
        return True
    if kind == "plugin":
        # skills/<name>/evals and root-level evals
        if parts and parts[0] == "evals":
            return True
        if len(parts) >= 3 and parts[0] == "skills" and parts[2] == "evals":
            return True
    return False


def _collect(base: Path, kind: str):
    files = []
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base)
        if _excluded(rel, kind):
            continue
        files.append((p, rel, f"{base.name}/{rel.as_posix()}"))
    return files


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def package(target_dir, out_dir=None, plugin: bool = False, min_score: float = 0.0, validate: bool = True) -> Path:
    """Package a skill or plugin; return the archive path. Raises ValueError on validation failure."""
    base = Path(target_dir).resolve()
    if not base.is_dir():
        raise ValueError(f"not a directory: {base}")
    if out_dir is None:
        out_path = Path.cwd()
    else:
        out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    if plugin:
        manifest_path = base / ".claude-plugin" / "plugin.json"
        if not manifest_path.is_file():
            raise ValueError(f"plugin manifest missing: {manifest_path}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"plugin.json is not valid JSON: {exc}")
        name = str(manifest.get("name", "")).strip()
        if not name:
            raise ValueError("plugin.json has no name")
        skills_root = base / "skills"
        skill_dirs = sorted(p for p in skills_root.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()) if skills_root.is_dir() else []
        if not skill_dirs:
            raise ValueError("plugin has no skills/<name>/SKILL.md")
        if validate:
            for sd in skill_dirs:
                res = lint(sd)
                if not res["passed"] or res["score"] < min_score:
                    raise ValueError(f"skill '{sd.name}' failed validation (score {res['score']}, errors {len(res['errors'])}): "
                                     + "; ".join(res["errors"][:3]))
        kind = "plugin"
        archive = out_path / f"{name}.zip"
    else:
        if not (base / "SKILL.md").is_file():
            raise ValueError(f"SKILL.md not found in {base}")
        name = base.name
        if validate:
            res = lint(base)
            if not res["passed"] or res["score"] < min_score:
                raise ValueError(f"skill '{name}' failed validation (score {res['score']}, errors {len(res['errors'])}): "
                                 + "; ".join(res["errors"][:3]))
        kind = "skill"
        archive = out_path / f"{name}.skill"

    files = _collect(base, kind)
    if len(files) > MAX_FILES:
        raise ValueError(f"too many files to package ({len(files)} > {MAX_FILES})")
    total = sum(p.stat().st_size for p, _, _ in files)
    if total > MAX_BYTES:
        raise ValueError(f"package too large ({total} bytes > {MAX_BYTES})")

    manifest_files = []
    for p, rel, arcname in files:
        parts = Path(arcname).parts
        if arcname.startswith(("/", "\\")) or ".." in parts or ":" in parts[0]:
            raise ValueError(f"unsafe archive path: {arcname}")
        manifest_files.append({"path": arcname, "bytes": p.stat().st_size, "sha256": _sha256(p)})

    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p, _, arcname in files:
            zf.write(p, arcname)

    sidecar = {
        "name": name,
        "kind": kind,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "archive": archive.name,
        "archive_sha256": _sha256(archive),
        "file_count": len(manifest_files),
        "files": manifest_files,
    }
    archive.with_name(archive.name + ".manifest.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    return archive


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate and package a skill (.skill) or plugin (.zip) with a sha256 manifest.")
    parser.add_argument("target", help="skill directory, or plugin root with --plugin")
    parser.add_argument("-o", "--out-dir", default=None, help="output directory (default: current directory)")
    parser.add_argument("--plugin", action="store_true", help="package a plugin root (.claude-plugin/plugin.json + skills/)")
    parser.add_argument("--min-score", type=float, default=0.0, help="minimum lint score required (default 0, errors always block)")
    args = parser.parse_args(argv)
    try:
        archive = package(args.target, out_dir=args.out_dir, plugin=args.plugin, min_score=args.min_score)
    except (ValueError, OSError) as exc:
        print(f"[error] {exc}")
        return 1
    print(f"[ok] packaged: {archive}")
    print(f"[ok] manifest: {archive.name}.manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
