#!/usr/bin/env python3
"""Render a self-contained, offline, XSS-safe HTML review report for an eval iteration.

Usage:
    python render_report.py <iteration-dir> [-o report.html]

Reads benchmark.json (runs aggregate_benchmark automatically when missing) and
the eval run folders under the iteration directory. Every dynamic value is
HTML-escaped. No JavaScript, no external assets, no network access.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CSS = """
:root{--paper:#f6f4ef;--ink:#17151c;--muted:#5d5966;--line:#d9d4c9;--card:#fffdf9;--pass:#0d6b4f;--fail:#a3241c;--accent:#b8431f}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:1080px;margin:0 auto;padding:40px 24px 80px}
header{border-bottom:3px solid var(--ink);padding-bottom:20px;margin-bottom:28px}
h1{font:700 40px/1.05 Georgia,"Times New Roman",serif;margin:0 0 8px;letter-spacing:-.02em}
h2{font:700 26px/1.2 Georgia,"Times New Roman",serif;margin:40px 0 12px}
h3{font:650 18px/1.3 ui-sans-serif,system-ui,sans-serif;margin:22px 0 8px}
h4{font:650 14px/1.3 ui-sans-serif,system-ui,sans-serif;margin:16px 0 6px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
p{margin:8px 0}
.meta{color:var(--muted);font-size:14px}
table{border-collapse:collapse;width:100%;background:var(--card);font-size:14px;margin:12px 0 20px}
th,td{border:1px solid var(--line);padding:9px 11px;text-align:left;vertical-align:top}
th{background:#ece8de;font-weight:650}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.prompt{background:var(--card);border-left:4px solid var(--accent);padding:12px 16px;margin:10px 0 18px;white-space:pre-wrap}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
pre{background:#191720;color:#f3efe6;padding:12px 14px;border-radius:8px;overflow-x:auto;font:13px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;white-space:pre-wrap;word-break:break-word;margin:8px 0}
.tag{display:inline-block;font-size:12px;font-weight:650;padding:2px 8px;border-radius:999px;border:1px solid var(--line);margin-right:6px}
.pass{color:var(--pass);border-color:var(--pass)}
.fail{color:var(--fail);border-color:var(--fail)}
ul{margin:8px 0;padding-left:22px}
li{margin:4px 0}
details{margin:6px 0}
summary{cursor:pointer;font-weight:600}
footer{margin-top:48px;padding-top:16px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
@media (max-width:640px){h1{font-size:30px}main{padding:24px 14px 64px}}
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def _config_runs(eval_dir: Path, config: str):
    cfg_dir = eval_dir / config
    if not cfg_dir.is_dir():
        return []
    run_dirs = []
    if (cfg_dir / "grading.json").is_file():
        run_dirs.append(cfg_dir)
    run_dirs += sorted(p for p in cfg_dir.glob("run-*") if p.is_dir())
    return run_dirs


def _outputs(run_dir: Path, limit_files: int = 4, limit_chars: int = 1800):
    out_dir = run_dir / "outputs"
    if not out_dir.is_dir():
        return []
    previews = []
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file() or p.name in ("metrics.json",):
            continue
        try:
            raw = p.read_bytes()
        except OSError:
            continue
        text = raw[:200_000].decode("utf-8", errors="replace")
        previews.append((p.relative_to(out_dir).as_posix(), text[:limit_chars], len(raw)))
        if len(previews) >= limit_files:
            break
    return previews


def _render_run(run_dir: Path) -> str:
    grading = _load(run_dir / "grading.json") or {}
    timing = _load(run_dir / "timing.json") or {}
    exps = grading.get("expectations") or []
    rows = []
    for e in exps:
        ok = bool(e.get("passed")) if isinstance(e, dict) else False
        cls = "pass" if ok else "fail"
        label = "PASS" if ok else "FAIL"
        text = e.get("text", "") if isinstance(e, dict) else str(e)
        evidence = e.get("evidence", "") if isinstance(e, dict) else ""
        rows.append(f'<li><span class="tag {cls}">{label}</span>{esc(text)} &mdash; <em>{esc(evidence)}</em></li>')
    t_bits = []
    if isinstance(timing.get("total_tokens"), (int, float)):
        t_bits.append(f"{int(timing['total_tokens'])} tokens")
    secs = timing.get("total_duration_seconds")
    if isinstance(secs, (int, float)):
        t_bits.append(f"{secs:.1f}s")
    previews = _outputs(run_dir)
    preview_html = "".join(
        f"<details open><summary>{esc(name)} <span class='meta'>({size} bytes)</span></summary><pre>{esc(text)}</pre></details>"
        for name, text, size in previews
    ) or "<p class='meta'>No output files.</p>"
    return (
        f"<div class='card'><h4>{esc(run_dir.name)} <span class='meta'>{esc(' · '.join(t_bits))}</span></h4>"
        f"<ul>{''.join(rows) or '<li class=meta>No assertions recorded.</li>'}</ul>"
        f"{preview_html}</div>"
    )


def render(iteration_dir, out_file=None) -> Path:
    """Write a static HTML report for an iteration directory and return its path."""
    it = Path(iteration_dir).resolve()
    if not it.is_dir():
        raise ValueError(f"iteration directory not found: {it}")
    bench_path = it / "benchmark.json"
    if not bench_path.is_file():
        import aggregate_benchmark
        aggregate_benchmark.aggregate(it)
    bench = _load(bench_path)
    if not isinstance(bench, dict):
        raise ValueError(f"benchmark.json missing or invalid in {it}")
    meta = bench.get("metadata", {})
    summary = bench.get("run_summary", {})
    configs = meta.get("configs") or sorted({r.get("configuration", "") for r in bench.get("runs", [])})
    evals = meta.get("evals") or sorted({r.get("eval_name", "") for r in bench.get("runs", [])})

    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>Eval report &mdash; {esc(meta.get('iteration', it.name))}</title>",
        f"<style>{CSS}</style></head><body><main>",
        "<header>",
        f"<h1>Eval report &mdash; {esc(meta.get('iteration', it.name))}</h1>",
        f"<p class='meta'>Skill: {esc(meta.get('skill_name', it.name))} &middot; Runs: {esc(meta.get('runs', len(bench.get('runs', []))))} "
        f"&middot; Baseline: {esc(meta.get('baseline') or 'none')} &middot; Generated: {esc(meta.get('timestamp', ''))}</p>",
        "</header>",
    ]

    # Summary table
    parts.append("<h2>Benchmark summary</h2>")
    parts.append("<table><thead><tr><th>Configuration</th><th>Pass rate (mean &plusmn; sd)</th><th>Time s</th><th>Tokens</th><th>Runs</th></tr></thead><tbody>")
    for cfg in configs:
        s = summary.get(cfg)
        if not isinstance(s, dict):
            continue
        pr = s.get("pass_rate", {})
        tm = s.get("time_seconds", {})
        tk = s.get("tokens", {})
        parts.append(
            f"<tr><td>{esc(cfg)}</td><td class='num'>{float(pr.get('mean', 0) or 0):.3f} &plusmn; {float(pr.get('stddev', 0) or 0):.3f}</td>"
            f"<td class='num'>{float(tm.get('mean', 0) or 0):.2f} &plusmn; {float(tm.get('stddev', 0) or 0):.2f}</td>"
            f"<td class='num'>{float(tk.get('mean', 0) or 0):.0f} &plusmn; {float(tk.get('stddev', 0) or 0):.1f}</td>"
            f"<td class='num'>{esc(s.get('runs', 0))}</td></tr>"
        )
    delta = summary.get("delta")
    if isinstance(delta, dict):
        parts.append(
            f"<tr><td><strong>delta ({esc(delta.get('baseline', 'baseline'))} &rarr; with_skill)</strong></td>"
            f"<td class='num'>{float(delta.get('pass_rate', 0)):+.4f}</td><td class='num'>{float(delta.get('time_seconds', 0)):+.2f}</td>"
            f"<td class='num'>{float(delta.get('tokens', 0)):+.1f}</td><td class='num'>&mdash;</td></tr>"
        )
    parts.append("</tbody></table>")

    notes = bench.get("notes") or []
    if notes:
        parts.append("<h3>Automatic notes</h3><ul>" + "".join(f"<li>{esc(n)}</li>" for n in notes) + "</ul>")

    # Per-eval sections
    parts.append("<h2>Eval outputs</h2>")
    for ev in evals:
        eval_dir = it / ev
        emeta = _load(eval_dir / "eval_metadata.json") if eval_dir.is_dir() else None
        prompt = emeta.get("prompt") if isinstance(emeta, dict) else None
        if prompt is None:
            for r in bench.get("runs", []):
                if r.get("eval_name") == ev:
                    prompt = f"(prompt not recorded; {r.get('result', {}).get('total', 0)} assertions, {r.get('result', {}).get('passed', 0)} passed)"
                    break
        parts.append(f"<h2>{esc(ev)}</h2>")
        if prompt:
            parts.append(f"<h4>Prompt</h4><div class='prompt'>{esc(prompt)}</div>")
        for cfg in configs:
            runs = _config_runs(eval_dir, cfg)
            if not runs:
                continue
            parts.append(f"<h3>{esc(cfg)}</h3>")
            if len(runs) == 1:
                parts.append(_render_run(runs[0]))
            else:
                parts.append("<div class='grid'>" + "".join(_render_run(r) for r in runs) + "</div>")

    parts.append("<footer>Generated offline by skill-creator-v2 render_report.py. All dynamic content is HTML-escaped; no scripts, no external requests.</footer>")
    parts.append("</main></body></html>")
    document = "\n".join(parts)

    output = Path(out_file).resolve() if out_file else it / "report.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Render a self-contained static HTML review report for an eval iteration.")
    parser.add_argument("iteration_dir", help="iteration folder with benchmark.json and eval runs")
    parser.add_argument("-o", "--out", default=None, help="output HTML file (default: <iteration-dir>/report.html)")
    args = parser.parse_args(argv)
    try:
        out = render(args.iteration_dir, args.out)
    except (ValueError, OSError) as exc:
        print(f"[error] {exc}")
        return 1
    print(f"[ok] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
