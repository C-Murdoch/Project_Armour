"""Project Armour — HTML report generator.

Renders an audit result (the dict returned by `V1.run_foundation_pipeline`)
into a self-contained HTML "receipt" that a compliance officer or PM can
read without any tooling. Each claim shows:

  - the claim text
  - the verdict (color-coded)
  - the source anchor sentence it was matched against (if any)
  - any scope flags raised during verification

No external assets, no JS dependencies — single static HTML file.
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VERDICT_STYLE = {
    "pass":                  ("Pass",                 "#0a7a36", "#e6f7ec"),
    "derived_pass":          ("Derived (math OK)",    "#0a5fa8", "#e6f0fa"),
    "minor_drift":           ("Minor drift",          "#8a6d00", "#fff8d6"),
    "inference_unanchored":  ("Inference (no anchor)","#7a4ea0", "#f1eafa"),
    "inference_unverified":  ("Inference (unverified)","#7a4ea0", "#f1eafa"),
    "fail":                  ("Fail",                 "#a02020", "#fbe6e6"),
    "fabrication":           ("Fabrication",          "#5a0000", "#f7caca"),
}

ORIGIN_LABEL = {
    "restatement":  "Restatement",
    "derived":      "Derived",
    "inference":    "Inference",
    "fabrication":  "Fabrication",
}

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Armour Audit — {title}</title>
<style>
:root {{
  --fg: #1a1a1a; --muted: #6b6b6b; --line: #e1e1e1; --bg: #fafafa;
}}
* {{ box-sizing: border-box; }}
body {{
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: var(--fg); background: #fff; margin: 0; padding: 0;
  font-size: 14px; line-height: 1.5;
}}
.wrap {{ max-width: 1100px; margin: 0 auto; padding: 32px 24px 96px; }}
header {{ border-bottom: 1px solid var(--line); padding-bottom: 18px; margin-bottom: 24px; }}
h1 {{ font-size: 22px; margin: 0 0 4px 0; font-weight: 600; }}
.sub {{ color: var(--muted); font-size: 13px; }}
.scorebar {{
  display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px;
  margin: 20px 0 28px;
}}
.score {{
  background: var(--bg); border: 1px solid var(--line); border-radius: 6px;
  padding: 12px 14px;
}}
.score .label {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
.score .val {{ font-size: 22px; font-weight: 600; margin-top: 2px; }}
.score.overall {{ background: #1a1a1a; color: #fff; border-color: #1a1a1a; }}
.score.overall .label {{ color: #aaa; }}

.dist {{ margin: 12px 0 28px; }}
.dist .row {{ display: flex; align-items: center; gap: 10px; padding: 4px 0; font-size: 13px; }}
.dist .swatch {{ width: 14px; height: 14px; border-radius: 3px; border: 1px solid rgba(0,0,0,.1); }}
.dist .name {{ width: 200px; }}
.dist .count {{ width: 60px; text-align: right; color: var(--muted); }}
.dist .bar {{ flex: 1; height: 10px; background: #f0f0f0; border-radius: 5px; overflow: hidden; }}
.dist .bar > div {{ height: 100%; }}

h2 {{ font-size: 15px; font-weight: 600; margin: 32px 0 12px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}

.claim {{
  border: 1px solid var(--line); border-left-width: 4px;
  border-radius: 4px; padding: 12px 14px; margin-bottom: 10px;
  background: #fff;
}}
.claim .head {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
.claim .id {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--muted); font-size: 12px; }}
.claim .verdict {{
  font-size: 11px; padding: 2px 8px; border-radius: 10px; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.04em;
}}
.claim .meta {{ font-size: 11px; color: var(--muted); }}
.claim .text {{ margin: 8px 0 6px; }}
.claim .anchor {{
  font-size: 12px; color: #444; background: var(--bg); padding: 8px 10px;
  border-radius: 4px; border-left: 3px solid #d0d0d0; margin-top: 6px;
}}
.claim .anchor .label {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; }}
.claim .flags {{ margin-top: 6px; }}
.claim .flag {{
  display: inline-block; font-size: 11px; padding: 1px 6px; margin-right: 4px;
  background: #fbe6e6; color: #a02020; border-radius: 3px;
}}
.claim .expl {{ font-size: 12px; color: var(--muted); margin-top: 4px; font-style: italic; }}

footer {{ margin-top: 56px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted); font-size: 11px; }}
</style>
</head>
<body><div class="wrap">

<header>
  <h1>Armour Audit Report</h1>
  <div class="sub">{subline}</div>
</header>

<div class="scorebar">
  <div class="score overall"><div class="label">Overall</div><div class="val">{overall}%</div></div>
  <div class="score"><div class="label">Document Reading</div><div class="val">{reading}%</div></div>
  <div class="score"><div class="label">Math</div><div class="val">{math}%</div></div>
  <div class="score"><div class="label">Scope</div><div class="val">{scope}%</div></div>
  <div class="score"><div class="label">Reasoning</div><div class="val">{reasoning}%</div></div>
</div>

<h2>Verdict distribution ({n_claims} claims)</h2>
<div class="dist">
{dist_rows}
</div>

<h2>Claims</h2>
{claims_html}

<footer>
  Profile: <b>{profile}</b> &middot; Generated {generated} &middot;
  Project Armour {version} &middot; deterministic verification, no LLM in audit loop.
</footer>

</div></body></html>
"""


def _esc(s: str | None) -> str:
    return html.escape(s or "")


def _verdict_chip(verdict: str) -> str:
    label, fg, bg = VERDICT_STYLE.get(verdict, (verdict, "#444", "#eee"))
    return f'<span class="verdict" style="background:{bg};color:{fg}">{_esc(label)}</span>'


def _border_color(verdict: str) -> str:
    return VERDICT_STYLE.get(verdict, ("", "#999", ""))[1]


def _dist_row(verdict: str, count: int, total: int) -> str:
    label, fg, bg = VERDICT_STYLE.get(verdict, (verdict, "#444", "#eee"))
    pct = 100 * count / total if total else 0
    return (
        f'<div class="row">'
        f'<div class="swatch" style="background:{bg};border-color:{fg}"></div>'
        f'<div class="name">{_esc(label)}</div>'
        f'<div class="count">{count}</div>'
        f'<div class="bar"><div style="width:{pct:.1f}%;background:{fg}"></div></div>'
        f'<div class="count">{pct:.1f}%</div>'
        f'</div>'
    )


def render_report(
    audit_result: dict[str, Any],
    *,
    title: str = "Audit",
    source_label: str | None = None,
    output_label: str | None = None,
    model_label: str | None = None,
    version: str = "0.1",
) -> str:
    meta = audit_result.get("meta", {})
    scores = meta.get("domain_scores", {})

    def _pct(domain: str) -> str:
        v = scores.get(domain, {}).get("score_pct")
        return f"{v:.1f}" if isinstance(v, (int, float)) else "—"

    claims = audit_result.get("claims", [])
    n = len(claims)

    # Verdict distribution
    counts: dict[str, int] = {}
    for c in claims:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
    # Stable order: most-positive first
    order = ["pass", "derived_pass", "minor_drift",
             "inference_unanchored", "inference_unverified",
             "fail", "fabrication"]
    dist_rows = "\n".join(
        _dist_row(v, counts.get(v, 0), n)
        for v in order if counts.get(v, 0) > 0
    ) or '<div class="row"><div class="name">No claims extracted.</div></div>'

    # Claim cards
    claim_blocks = []
    for c in claims:
        verdict = c.get("verdict", "")
        border = _border_color(verdict)
        anchor_block = ""
        if c.get("source_anchor"):
            anchor_block = (
                f'<div class="anchor">'
                f'<div class="label">Source anchor</div>'
                f'{_esc(c["source_anchor"])}</div>'
            )
        flags_block = ""
        flags = c.get("scope_flags") or []
        if flags:
            flags_html = "".join(f'<span class="flag">{_esc(f)}</span>' for f in flags)
            flags_block = f'<div class="flags">{flags_html}</div>'
        expl = c.get("explanation") or ""
        expl_block = f'<div class="expl">{_esc(expl)}</div>' if expl else ""
        origin = c.get("claim_origin", "")
        ctype = c.get("claim_type", "")

        claim_blocks.append(
            f'<div class="claim" style="border-left-color:{border}">'
            f'<div class="head">'
            f'<span class="id">{_esc(c.get("claim_id",""))}</span>'
            f'{_verdict_chip(verdict)}'
            f'<span class="meta">type: {_esc(ctype)} &middot; origin: {_esc(ORIGIN_LABEL.get(origin, origin))}</span>'
            f'</div>'
            f'<div class="text">{_esc(c.get("claim_text",""))}</div>'
            f'{anchor_block}{flags_block}{expl_block}'
            f'</div>'
        )
    claims_html = "\n".join(claim_blocks) or "<p>No claims extracted.</p>"

    subline_parts = []
    if model_label:    subline_parts.append(f"Model: <b>{_esc(model_label)}</b>")
    if source_label:   subline_parts.append(f"Source: <code>{_esc(source_label)}</code>")
    if output_label:   subline_parts.append(f"Output: <code>{_esc(output_label)}</code>")
    subline = " &nbsp;|&nbsp; ".join(subline_parts) or "Deterministic verification of AI-generated text."

    return _TEMPLATE.format(
        title=_esc(title),
        subline=subline,
        overall=_pct("overall"),
        reading=_pct("document_reading"),
        math=_pct("math"),
        scope=_pct("scope"),
        reasoning=_pct("reasoning"),
        n_claims=n,
        dist_rows=dist_rows,
        claims_html=claims_html,
        profile=_esc(scores.get("profile", "—")),
        generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        version=_esc(version),
    )


def write_report(audit_result: dict[str, Any], output_path: Path, **kwargs) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_report(audit_result, **kwargs), encoding="utf-8")
    return output_path


__all__ = ["render_report", "write_report"]


if __name__ == "__main__":
    # Quick smoke test against an existing audit JSON
    import sys
    if len(sys.argv) < 2:
        print("Usage: python report.py <audit.json> [out.html]")
        sys.exit(1)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".html")
    data = json.loads(src.read_text(encoding="utf-8"))
    write_report(data, out, title=src.stem)
    print(f"Report written: {out}")
