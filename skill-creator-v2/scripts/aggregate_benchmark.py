#!/usr/bin/env python3
"""Aggregate eval runs into benchmark.json + benchmark.md with variance and discrimination checks.

Usage:
    python aggregate_benchmark.py <iteration-dir> [--out DIR] [--skill-name NAME]

Expected layout (run folder optional):
    <iteration-dir>/<eval-name>/<config>/{grading.json,timing.json}
    <iteration-dir>/<eval-name>/<config>/run-<N>/{grading.json,timing.json}
Configs are folder names such as with_skill, without_skill, old_skill.
Baseline for the delta is without_skill when present, else old_skill.
Outputs: benchmark.json and benchmark.md in the iteration dir (or --out).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

CONFIG_ORDER = {"with_skill": 0, "without_skill": 1, "old_skill": 2}
SKIP_PARTS = {"outputs", ".git", "__pycache__", "node_modules"}


def _stats(values: list[float]) -> dict:
    vals = [float(v) for v in values]
    if not vals:
        return {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0}
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / len(vals)  # population stddev
    return {
        "mean": round(mean, 4),
        "stddev": round(math.sqrt(var), 4),
        "min": round(min(vals), 4),
        "max": round(max(vals), 4),
    }


def _run_number(name: str, fallback: int) -> int:
    m = re.search(r"(\d+)$", name)
    return int(m.group(1)) if m else fallback


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def _timing(run_dir: Path, config_dir: Path):
    for d in (run_dir, config_dir):
        t = _load_json(d / "timing.json")
        if isinstance(t, dict):
            secs = None
            for key in ("total_duration_seconds", "executor_duration_seconds"):
                if isinstance(t.get(key), (int, float)):
                    secs = float(t[key])
                    break
            if secs is None and isinstance(t.get("duration_ms"), (int, float)):
                secs = float(t["duration_ms"]) / 1000.0
            toks = t.get("total_tokens") if isinstance(t.get("total_tokens"), (int, float)) else 0
            return round(secs, 3) if secs is not None else 0.0, float(toks or 0)
    return 0.0, 0.0


def _discover(iteration_dir: Path):
    entries = []
    for grading_path in sorted(iteration_dir.rglob("grading.json")):
        rel = grading_path.parent.relative_to(iteration_dir).parts
        if any(p in SKIP_PARTS for p in rel):
            continue
        if len(rel) == 2:
            eval_name, config, run_name, run_dir, config_dir = rel[0], rel[1], "run-1", grading_path.parent, grading_path.parent
        elif len(rel) >= 3:
            eval_name, config, run_name = rel[0], rel[1], rel[2]
            run_dir = iteration_dir.joinpath(eval_name, config, run_name)
            config_dir = iteration_dir.joinpath(eval_name, config)
        else:
            continue
        entries.append((eval_name, config, run_name, grading_path, run_dir, config_dir))
    return entries


def aggregate(iteration_dir, out_dir=None, skill_name: str | None = None) -> dict:
    """Read grading.json runs, write benchmark.json + benchmark.md, return the benchmark dict."""
    it = Path(iteration_dir).resolve()
    if not it.is_dir():
        raise ValueError(f"iteration directory not found: {it}")
    entries = _discover(it)
    if not entries:
        raise ValueError(f"no grading.json files found under {it} (expected <eval>/<config>/[run-N/]grading.json)")

    entries.sort(key=lambda e: (e[0], CONFIG_ORDER.get(e[1], 9), e[1], _run_number(e[2], 0), str(e[3])))
    eval_ids: dict[str, int] = {}
    used_runs: dict[tuple[str, str], set] = {}
    runs = []
    for eval_name, config, run_name, grading_path, run_dir, config_dir in entries:
        grading = _load_json(grading_path)
        if not isinstance(grading, dict):
            continue
        evals = grading.get("expectations") or grading.get("assertions") or []
        expectations = []
        for item in evals:
            if isinstance(item, dict):
                expectations.append({"text": str(item.get("text", item.get("expectation", ""))),
                                     "passed": bool(item.get("passed", False)),
                                     "evidence": str(item.get("evidence", ""))})
            elif isinstance(item, str):
                expectations.append({"text": item, "passed": False, "evidence": "ungraded string expectation"})
        total = len(expectations)
        passed = sum(1 for e in expectations if e["passed"])
        summary = grading.get("summary") if isinstance(grading.get("summary"), dict) else {}
        if isinstance(summary.get("total"), int):
            total = summary["total"]
        if isinstance(summary.get("passed"), int):
            passed = summary["passed"]
        rate = summary.get("pass_rate") if isinstance(summary.get("pass_rate"), (int, float)) else (passed / total if total else 0.0)
        secs, toks = _timing(run_dir, config_dir)
        run_no = _run_number(run_name, 0)
        seen = used_runs.setdefault((eval_name, config), set())
        while run_no in seen:
            run_no += 1
        seen.add(run_no)
        eval_id = eval_ids.setdefault(eval_name, len(eval_ids))
        runs.append({
            "eval_id": eval_id,
            "eval_name": eval_name,
            "configuration": config,
            "run_number": run_no,
            "result": {
                "pass_rate": round(float(rate), 4),
                "passed": int(passed),
                "failed": max(int(total) - int(passed), 0),
                "total": int(total),
                "time_seconds": secs,
                "tokens": toks,
            },
            "expectations": expectations,
        })

    if not runs:
        raise ValueError("grading.json files were found but none could be parsed")

    configs = sorted({r["configuration"] for r in runs}, key=lambda c: (CONFIG_ORDER.get(c, 9), c))
    eval_names = sorted({r["eval_name"] for r in runs})
    baseline = "without_skill" if "without_skill" in configs else ("old_skill" if "old_skill" in configs else None)

    run_summary: dict = {}
    for cfg in configs:
        cfg_runs = [r for r in runs if r["configuration"] == cfg]
        run_summary[cfg] = {
            "runs": len(cfg_runs),
            "pass_rate": _stats([r["result"]["pass_rate"] for r in cfg_runs]),
            "time_seconds": _stats([r["result"]["time_seconds"] for r in cfg_runs]),
            "tokens": _stats([r["result"]["tokens"] for r in cfg_runs]),
        }
    delta = {}
    if baseline and "with_skill" in run_summary:
        w = run_summary["with_skill"]
        b = run_summary[baseline]
        delta = {
            "baseline": baseline,
            "pass_rate": round(w["pass_rate"]["mean"] - b["pass_rate"]["mean"], 4),
            "time_seconds": round(w["time_seconds"]["mean"] - b["time_seconds"]["mean"], 3),
            "tokens": round(w["tokens"]["mean"] - b["tokens"]["mean"], 1),
        }
    if delta:
        run_summary["delta"] = delta

    notes: list[str] = []
    # Non-discriminating assertions: identical pass rate in every configuration that ran them.
    assertion_map: dict[str, dict[str, list[bool]]] = {}
    for r in runs:
        for e in r["expectations"]:
            text = e["text"].strip()
            if not text:
                continue
            assertion_map.setdefault(text, {}).setdefault(r["configuration"], []).append(bool(e["passed"]))
    for text, per_cfg in assertion_map.items():
        if len(per_cfg) < 2:
            continue
        rates = [sum(v) / len(v) for v in per_cfg.values() if v]
        if len(rates) < 2 or (max(rates) - min(rates)) > 1e-9:
            continue
        if max(rates) >= 0.999:
            notes.append(f'Non-discriminating assertion: "{text}" passes 100% in every configuration - rewrite it so the baseline can fail or drop it.')
        elif max(rates) <= 0.001:
            notes.append(f'Non-discriminating assertion: "{text}" never passes in any configuration - likely broken or unreachable.')
        else:
            notes.append(f'Non-discriminating assertion: "{text}" has the same pass rate ({rates[0]:.2f}) in every configuration.')

    # High variance across repeated runs of the same eval + config.
    for ev in eval_names:
        for cfg in configs:
            rates = [r["result"]["pass_rate"] for r in runs if r["eval_name"] == ev and r["configuration"] == cfg]
            if len(rates) >= 2:
                sd = _stats(rates)["stddev"]
                if sd >= 0.15:
                    notes.append(f"High variance: {ev} / {cfg} pass rate stddev {sd:.2f} across {len(rates)} runs - rerun or stabilize before trusting this result.")
    if delta:
        if delta["pass_rate"] > 0:
            notes.append(f"Pass-rate gain vs {baseline}: +{delta['pass_rate']:.2f} (with_skill {run_summary['with_skill']['pass_rate']['mean']:.2f} vs {run_summary[baseline]['pass_rate']['mean']:.2f}).")
        else:
            notes.append(f"No pass-rate gain vs {baseline} (delta {delta['pass_rate']:+.2f}); revise or revert the skill change.")
    if not notes:
        notes.append("No automatic red flags: no non-discriminating assertions or high-variance evals detected.")

    benchmark = {
        "metadata": {
            "skill_name": skill_name or it.name,
            "iteration": it.name,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "baseline": baseline,
            "configs": configs,
            "evals": eval_names,
            "runs": len(runs),
            "scoring": "pass_rate",
            "source": str(it),
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": notes,
    }

    destination = Path(out_dir).resolve() if out_dir else it
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "benchmark.json").write_text(json.dumps(benchmark, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    (destination / "benchmark.md").write_text(_markdown(benchmark), encoding="utf-8")
    return benchmark


def _fmt_cell(stat: dict, kind: str = "num") -> str:
    if kind == "rate":
        return f"{stat['mean']:.3f} ± {stat['stddev']:.3f}"
    if kind == "int":
        return f"{stat['mean']:.0f} ± {stat['stddev']:.1f}"
    return f"{stat['mean']:.2f} ± {stat['stddev']:.2f}"


def _markdown(bench: dict) -> str:
    meta = bench["metadata"]
    summary = bench["run_summary"]
    lines = [
        f"# Benchmark — {meta['iteration']}",
        "",
        f"- Skill: {meta['skill_name']}",
        f"- Runs: {meta['runs']}",
        f"- Baseline: {meta['baseline'] or 'none'}",
        f"- Configurations: {', '.join(meta['configs'])}",
        f"- Generated: {meta['timestamp']}",
        "",
        "## Summary",
        "",
        "| Configuration | Pass rate (mean ± stddev) | Time s (mean ± stddev) | Tokens (mean ± stddev) | Runs |",
        "|---|---|---|---|---|",
    ]
    for cfg in meta["configs"]:
        s = summary[cfg]
        lines.append(f"| {cfg} | {_fmt_cell(s['pass_rate'], 'rate')} | {_fmt_cell(s['time_seconds'])} | {_fmt_cell(s['tokens'], 'int')} | {s['runs']} |")
    if "delta" in summary and summary["delta"]:
        d = summary["delta"]
        lines.append(f"| delta ({d['baseline']} -> with_skill) | {d['pass_rate']:+.4f} | {d['time_seconds']:+.2f} | {d['tokens']:+.1f} | - |")
    lines += ["", "## Per-eval pass rate (mean)", "", "| Eval | " + " | ".join(meta["configs"]) + " |", "|---|" + "---|" * len(meta["configs"])]
    for ev in meta["evals"]:
        cells = []
        for cfg in meta["configs"]:
            rates = [r["result"]["pass_rate"] for r in bench["runs"] if r["eval_name"] == ev and r["configuration"] == cfg]
            cells.append(f"{sum(rates) / len(rates):.3f}" if rates else "-")
        lines.append(f"| {ev} | " + " | ".join(cells) + " |")
    lines += ["", "## Notes", ""]
    lines += [f"- {n}" for n in bench["notes"]]
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate eval runs into benchmark.json and benchmark.md.")
    parser.add_argument("iteration_dir", help="iteration folder containing <eval>/<config>/[run-N/]grading.json")
    parser.add_argument("--out", default=None, help="output directory (default: the iteration folder)")
    parser.add_argument("--skill-name", default=None, help="skill name to record in metadata (default: iteration folder name)")
    args = parser.parse_args(argv)
    try:
        bench = aggregate(args.iteration_dir, out_dir=args.out, skill_name=args.skill_name)
    except (ValueError, OSError) as exc:
        print(f"[error] {exc}")
        return 1
    dest = Path(args.out).resolve() if args.out else Path(args.iteration_dir).resolve()
    print(f"[ok] {len(bench['runs'])} runs across {len(bench['metadata']['configs'])} config(s)")
    print(f"[ok] wrote {dest / 'benchmark.json'}")
    print(f"[ok] wrote {dest / 'benchmark.md'}")
    if bench["run_summary"].get("delta"):
        d = bench["run_summary"]["delta"]
        print(f"[ok] delta pass_rate {d['pass_rate']:+.4f} vs {d['baseline']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
