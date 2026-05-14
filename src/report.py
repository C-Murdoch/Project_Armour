"""Project Armour -- HTML report generator.

Renders an audit result (the dict returned by V1.run_foundation_pipeline)
into a self-contained, single-file HTML report. Suitable for a compliance
officer, financial analyst, or recruiter to inspect without any tooling.

Per-claim ledger shows:
  - claim text and assigned verdict (colour-coded)
  - source anchor sentence that supports or contradicts the claim
  - scope flags and explanation
  - checks run (for fail/fabrication cases)

Summary header shows overall score, accuracy, fabrication rate, and
per-verdict counts.

No external CDN dependencies. No JS frameworks. No network calls.
Output is fully deterministic: identical input produces identical HTML.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

try:
    from importlib.metadata import version as _pkg_ver
    _VERSION = _pkg_ver("project-armour")
except Exception:
    _VERSION = "0.4"

# ---------------------------------------------------------------------------
# Colour palette per verdict
# ---------------------------------------------------------------------------

VERDICT_STYLE: dict[str, tuple[str, str, str]] = {
    #                        label                     fg          bg
    "pass":                 ("Pass",                 "#0a6b2e", "#e6f4ec"),
    "derived_pass":         ("Derived (math OK)",   "#0a4d8a", "#e6eef8"),
    "minor_drift":          ("Minor drift",         "#7a5c00", "#fdf5dd"),
    "inference_unanchored": ("Inference (no anchor)","#6b3fa0", "#f2edfb"),
    "inference_unverified": ("Inference (unverified)","#6b3fa0", "#f2edfb"),
    "fail":                 ("Fail",                "#9b1c1c", "#fde8e8"),
    "fabrication":          ("Fabrication",         "#5a0000", "#f7d5d5"),
}

ORIGIN_LABEL: dict[str, str] = {
    "restatement": "Restatement",
    "derived":     "Derived",
    "inference":   "Inference",
    "fabrication": "Fabrication",
}

VERDICT_ORDER = [
    "pass", "derived_pass", "minor_drift",
    "inference_unanchored", "inference_unverified",
    "fail", "fabrication",
]

# ---------------------------------------------------------------------------
# Static CSS
# ---------------------------------------------------------------------------

_CSS = """
:root {
  --fg:      #1a1a1a;
  --muted:   #555;
  --subtle:  #888;
  --line:    #dde1e6;
  --bg:      #f4f6f9;
  --white:   #ffffff;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
  color: var(--fg);
  background: var(--bg);
  font-size: 14px;
  line-height: 1.55;
}
.wrap { max-width: 1000px; margin: 0 auto; padding: 0 24px 80px; }

/* ---- header banner ---- */
.header-banner {
  background: #0e1117;
  margin: 0 -24px 28px;
  padding: 22px 32px 20px;
  border-bottom: 3px solid #2563eb;
}
.brand {
  font-size: 10px;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: #7a8a9a;
  margin-bottom: 6px;
}
.header-title {
  font-size: 20px;
  font-weight: 700;
  color: #ffffff;
  margin-bottom: 10px;
}
.header-meta {
  font-size: 12px;
  color: #99aabb;
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}
.header-meta span { white-space: nowrap; }
.header-meta code {
  background: rgba(255,255,255,.1);
  padding: 1px 6px;
  border-radius: 3px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
}

/* ---- summary chips ---- */
.summary-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 24px;
}
.chip {
  display: inline-flex;
  align-items: center;
  padding: 6px 13px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  border: 1px solid transparent;
  white-space: nowrap;
}
.chip-total { background: var(--white); border-color: var(--line); color: var(--fg); }
.chip-acc   { background: #e6f4ec; color: #0a6b2e; border-color: #b6dfc5; }
.chip-fab   { background: #f7d5d5; color: #5a0000; border-color: #e8b0b0; }
.chip-fail  { background: #fde8e8; color: #9b1c1c; border-color: #e8c0c0; }
.chip-inf   { background: #f2edfb; color: #6b3fa0; border-color: #d0c0e8; }

/* ---- domain score tiles ---- */
.scorebar {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
  margin: 0 0 32px;
}
.score {
  background: var(--white);
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 12px 14px;
}
.score .slabel {
  font-size: 10px;
  color: var(--subtle);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.score .sval {
  font-size: 24px;
  font-weight: 700;
  margin-top: 3px;
  color: var(--fg);
}
.score.overall { background: #0e1117; border-color: #0e1117; }
.score.overall .slabel { color: #7a8a9a; }
.score.overall .sval   { color: #ffffff; }

/* ---- section headings ---- */
h2 {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--subtle);
  margin: 0 0 12px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}

/* ---- verdict distribution ---- */
.dist { margin-bottom: 32px; }
.dist-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 5px 0;
  font-size: 13px;
}
.dist-swatch {
  width: 12px;
  height: 12px;
  border-radius: 2px;
  flex-shrink: 0;
}
.dist-name { width: 190px; color: var(--fg); }
.dist-count {
  width: 28px;
  text-align: right;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.dist-bar {
  flex: 1;
  height: 8px;
  background: var(--line);
  border-radius: 4px;
  overflow: hidden;
}
.dist-bar-fill { height: 100%; border-radius: 4px; }
.dist-pct {
  width: 44px;
  text-align: right;
  color: var(--subtle);
  font-size: 12px;
}

/* ---- filter bar ---- */
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
}
.filter-btn {
  padding: 5px 14px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: var(--white);
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}
.filter-btn:hover { border-color: #999; color: var(--fg); }
.filter-btn.active { background: #0e1117; border-color: #0e1117; color: #ffffff; }

/* ---- claim cards ---- */
.claim {
  background: var(--white);
  border: 1px solid var(--line);
  border-left: 4px solid #ccc;
  border-radius: 6px;
  padding: 14px 16px;
  margin-bottom: 8px;
}
.claim[data-verdict="fail"]        { background: #fffafa; }
.claim[data-verdict="fabrication"] { background: #fff8f8; }
.claim-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 7px;
}
.claim-num {
  font-size: 11px;
  color: var(--subtle);
  font-family: ui-monospace, monospace;
  min-width: 26px;
}
.verdict-chip {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  padding: 2px 9px;
  border-radius: 12px;
}
.claim-id {
  font-size: 11px;
  color: var(--subtle);
  font-family: ui-monospace, monospace;
}
.claim-meta {
  font-size: 11px;
  color: var(--subtle);
  margin-left: auto;
}
.claim-text {
  font-size: 14px;
  color: var(--fg);
  margin-bottom: 8px;
  line-height: 1.5;
}
.anchor-block {
  background: var(--bg);
  border-left: 3px solid var(--line);
  border-radius: 0 4px 4px 0;
  padding: 8px 12px;
  margin-bottom: 6px;
}
.anchor-label {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--subtle);
  margin-bottom: 3px;
}
.anchor-text { font-size: 13px; color: #333; }
.no-anchor {
  font-size: 12px;
  color: var(--subtle);
  font-style: italic;
  margin-bottom: 6px;
}
.scope-flags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 6px;
}
.scope-flag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 3px;
  background: #fde8e8;
  color: #9b1c1c;
  font-family: ui-monospace, monospace;
}
.expl {
  font-size: 12px;
  color: var(--muted);
  font-style: italic;
  margin-bottom: 4px;
}
.checks-run {
  font-size: 11px;
  color: var(--subtle);
}

/* ---- footer ---- */
footer {
  margin-top: 64px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  font-size: 11px;
  color: var(--subtle);
}
"""

# ---------------------------------------------------------------------------
# Static JS (ES5 -- no framework, no arrow functions, no template literals)
# ---------------------------------------------------------------------------

_JS = """
(function(){
  var PASS_GROUP=['pass','derived_pass','minor_drift'];
  var INF_GROUP=['inference_unanchored','inference_unverified'];
  function applyFilter(v){
    document.querySelectorAll('.claim').forEach(function(el){
      var verdict=el.getAttribute('data-verdict');
      var show=v==='all'
        ||(v==='pass'&&PASS_GROUP.indexOf(verdict)>=0)
        ||(v==='inference'&&INF_GROUP.indexOf(verdict)>=0)
        ||verdict===v;
      el.style.display=show?'':'none';
    });
    document.querySelectorAll('.filter-btn').forEach(function(btn){
      btn.classList.toggle('active',btn.getAttribute('data-filter')===v);
    });
  }
  document.querySelectorAll('.filter-btn').forEach(function(btn){
    btn.addEventListener('click',function(){
      applyFilter(btn.getAttribute('data-filter'));
    });
  });
})();
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _esc(s: str | None) -> str:
    return html.escape(s or "")


def _pct_str(v: Any) -> str:
    """Return 'X.X%' for a numeric score, or '--' for missing."""
    if isinstance(v, (int, float)):
        return f"{v:.1f}%"
    return "--"


def _verdict_chip(verdict: str) -> str:
    label, fg, bg = VERDICT_STYLE.get(verdict, (verdict, "#444", "#eee"))
    return (
        f'<span class="verdict-chip" '
        f'style="background:{bg};color:{fg}">{_esc(label)}</span>'
    )


def _border_colour(verdict: str) -> str:
    return VERDICT_STYLE.get(verdict, ("", "#bbb", ""))[1]


def _dist_row(verdict: str, count: int, total: int) -> str:
    label, fg, bg = VERDICT_STYLE.get(verdict, (verdict, "#888", "#eee"))
    pct = 100.0 * count / total if total else 0.0
    return (
        f'<div class="dist-row">'
        f'<div class="dist-swatch" style="background:{bg};outline:1px solid {fg}40"></div>'
        f'<div class="dist-name">{_esc(label)}</div>'
        f'<div class="dist-count">{count}</div>'
        f'<div class="dist-bar">'
        f'<div class="dist-bar-fill" style="width:{pct:.1f}%;background:{fg}"></div>'
        f'</div>'
        f'<div class="dist-pct">{pct:.1f}%</div>'
        f'</div>'
    )


# ---------------------------------------------------------------------------
# Main render function
# ---------------------------------------------------------------------------

def render_report(
    audit_result: dict[str, Any],
    *,
    title: str = "Audit",
    source_label: str | None = None,
    output_label: str | None = None,
    model_label: str | None = None,
    version: str = _VERSION,
) -> str:
    meta = audit_result.get("meta", {})
    scores = meta.get("domain_scores", {})
    profile = _esc(scores.get("profile", "compliance"))

    overall_raw  = scores.get("overall", {}).get("score_pct")
    reading_raw  = scores.get("document_reading", {}).get("score_pct")
    math_raw     = scores.get("math", {}).get("score_pct")
    scope_raw    = scores.get("scope", {}).get("score_pct")
    reasoning_raw = scores.get("reasoning", {}).get("score_pct")

    claims = audit_result.get("claims", [])
    n = len(claims)

    counts: dict[str, int] = {}
    for c in claims:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1

    pass_n = counts.get("pass", 0) + counts.get("derived_pass", 0) + counts.get("minor_drift", 0)
    inf_n  = counts.get("inference_unanchored", 0) + counts.get("inference_unverified", 0)
    fail_n = counts.get("fail", 0)
    fab_n  = counts.get("fabrication", 0)
    acc_pct = 100.0 * pass_n / n if n else 0.0
    fab_pct = 100.0 * fab_n / n if n else 0.0

    # ---- header banner -------------------------------------------------------
    meta_items = []
    if model_label:
        meta_items.append(f"Model: <code>{_esc(model_label)}</code>")
    if source_label:
        meta_items.append(f"Source: <code>{_esc(source_label)}</code>")
    if output_label:
        meta_items.append(f"Output: <code>{_esc(output_label)}</code>")
    meta_items.append(f"Profile: <code>{profile}</code>")
    header_meta_html = "".join(f"<span>{m}</span>" for m in meta_items)

    header_html = (
        f'<div class="header-banner">'
        f'<div class="brand">Project Armour &middot; Deterministic AI Audit</div>'
        f'<div class="header-title">{_esc(title)}</div>'
        f'<div class="header-meta">{header_meta_html}</div>'
        f'</div>'
    )

    # ---- summary chips -------------------------------------------------------
    chips = (
        f'<div class="summary-row">'
        f'<span class="chip chip-total">{n} claims audited</span>'
        f'<span class="chip chip-acc">Accuracy {acc_pct:.1f}%</span>'
        f'<span class="chip chip-fab">Fabrications {fab_n} ({fab_pct:.1f}%)</span>'
        f'<span class="chip chip-fail">Fails {fail_n}</span>'
        f'<span class="chip chip-inf">Inferences {inf_n}</span>'
        f'</div>'
    )

    # ---- domain score bar ----------------------------------------------------
    scorebar_html = (
        f'<div class="scorebar">'
        f'<div class="score overall">'
        f'<div class="slabel">Overall</div>'
        f'<div class="sval">{_pct_str(overall_raw)}</div></div>'
        f'<div class="score">'
        f'<div class="slabel">Document Reading</div>'
        f'<div class="sval">{_pct_str(reading_raw)}</div></div>'
        f'<div class="score">'
        f'<div class="slabel">Math</div>'
        f'<div class="sval">{_pct_str(math_raw)}</div></div>'
        f'<div class="score">'
        f'<div class="slabel">Scope</div>'
        f'<div class="sval">{_pct_str(scope_raw)}</div></div>'
        f'<div class="score">'
        f'<div class="slabel">Reasoning</div>'
        f'<div class="sval">{_pct_str(reasoning_raw)}</div></div>'
        f'</div>'
    )

    # ---- verdict distribution ------------------------------------------------
    dist_rows = "\n".join(
        _dist_row(v, counts.get(v, 0), n)
        for v in VERDICT_ORDER
        if counts.get(v, 0) > 0
    ) or '<div class="dist-row"><div class="dist-name">No claims extracted.</div></div>'

    dist_html = f'<h2>Verdict distribution</h2>\n<div class="dist">\n{dist_rows}\n</div>'

    # ---- filter bar ----------------------------------------------------------
    filter_counts = {
        "all":         n,
        "pass":        pass_n,
        "inference":   inf_n,
        "fail":        fail_n,
        "fabrication": fab_n,
    }
    filter_labels = {
        "all":         "All",
        "pass":        "Pass",
        "inference":   "Inference",
        "fail":        "Fail",
        "fabrication": "Fabrication",
    }
    filter_btns = "".join(
        f'<button class="filter-btn{" active" if k == "all" else ""}" '
        f'data-filter="{k}">{v} ({filter_counts[k]})</button>'
        for k, v in filter_labels.items()
        if k == "all" or filter_counts[k] > 0
    )
    filter_bar_html = f'<div class="filter-bar">{filter_btns}</div>'

    # ---- claim cards ---------------------------------------------------------
    claim_blocks = []
    for i, c in enumerate(claims, start=1):
        verdict  = c.get("verdict", "")
        border   = _border_colour(verdict)
        origin   = c.get("claim_origin", "")
        ctype    = c.get("claim_type", "")
        checks   = c.get("checks_run") or []
        flags    = c.get("scope_flags") or []
        expl     = c.get("explanation") or ""
        anchor   = c.get("source_anchor")

        # anchor block
        if anchor:
            anchor_html = (
                f'<div class="anchor-block">'
                f'<div class="anchor-label">Source anchor</div>'
                f'<div class="anchor-text">{_esc(anchor)}</div>'
                f'</div>'
            )
        elif verdict in ("fail", "fabrication"):
            anchor_html = '<div class="no-anchor">No source anchor found.</div>'
        else:
            anchor_html = ""

        # scope flags
        flags_html = ""
        if flags:
            flag_chips = "".join(
                f'<span class="scope-flag">{_esc(f)}</span>' for f in flags
            )
            flags_html = f'<div class="scope-flags">{flag_chips}</div>'

        # explanation
        expl_html = f'<div class="expl">{_esc(expl)}</div>' if expl else ""

        # checks run (shown for fail/fabrication to aid audit trail)
        checks_html = ""
        if checks and verdict in ("fail", "fabrication", "minor_drift"):
            checks_html = (
                f'<div class="checks-run">Checks run: {_esc(", ".join(checks))}</div>'
            )

        claim_blocks.append(
            f'<div class="claim" data-verdict="{_esc(verdict)}" '
            f'style="border-left-color:{border}">'
            f'<div class="claim-head">'
            f'<span class="claim-num">#{i}</span>'
            f'{_verdict_chip(verdict)}'
            f'<span class="claim-id">{_esc(c.get("claim_id", ""))}</span>'
            f'<span class="claim-meta">{_esc(ctype)}'
            f'{"&middot;" + _esc(ORIGIN_LABEL.get(origin, origin)) if ctype and origin else _esc(ORIGIN_LABEL.get(origin, origin))}'
            f'</span>'
            f'</div>'
            f'<div class="claim-text">{_esc(c.get("claim_text", ""))}</div>'
            f'{anchor_html}'
            f'{flags_html}'
            f'{expl_html}'
            f'{checks_html}'
            f'</div>'
        )
    claims_html = "\n".join(claim_blocks) or "<p>No claims extracted.</p>"

    # ---- footer --------------------------------------------------------------
    footer_html = (
        f'<footer>'
        f'Profile: <b>{profile}</b>'
        f' &middot; Project Armour v{_esc(version)}'
        f' &middot; Deterministic audit, no LLM in the loop.'
        f'</footer>'
    )

    # ---- assemble ------------------------------------------------------------
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Armour Audit -- {_esc(title)}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="wrap">

{header_html}

{chips}

{scorebar_html}

{dist_html}

<h2>Claim ledger ({n} claims)</h2>
{filter_bar_html}
{claims_html}

{footer_html}

</div>
<script>{_JS}</script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# File writer
# ---------------------------------------------------------------------------

def write_report(audit_result: dict[str, Any], output_path: Path, **kwargs) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_report(audit_result, **kwargs), encoding="utf-8")
    return output_path


__all__ = ["render_report", "write_report"]


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python report.py <audit.json> [out.html]")
        sys.exit(1)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".html")
    data = json.loads(src.read_text(encoding="utf-8"))
    write_report(data, out, title=src.stem)
    print(f"Report written: {out}")
