"""Project Armour - unified CLI.

Subcommands
-----------
armour demo      Zero-API-key demo audit on bundled example files.
armour audit     Verify an LLM output against a source. Optional HTML report.
armour generate  Run the LLM panel against a transcript (requires API keys).
armour batch     Run the full panel + audit pipeline across a dataset directory.
armour serve     Start the HTTP API.
armour report    Render an existing audit JSON to a standalone HTML report.

Examples
--------
  armour demo
  armour audit --source transcript.txt --output summary.txt --report out.html
  armour generate --transcript transcript.txt --ticker GPC --models gpt4o claude
  armour batch --dataset transcripts/dataset/ --models gpt4o claude opus47
  armour serve --port 8080
  armour report run_output/GPC_gpt4o_summary_audit.json out.html
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make src/ importable when run as a plain script (`python src/cli.py ...`)
sys.path.insert(0, str(Path(__file__).resolve().parent))


# ─── demo ───────────────────────────────────────────────────────────────────

def _cmd_demo(args: argparse.Namespace) -> int:
    import importlib.resources
    from V1 import run_foundation_pipeline
    from report import write_report

    # Locate bundled demo files. Works for both editable and wheel installs because
    # importlib.resources.files("armour") resolves to src/ (editable) or the installed
    # armour/ directory (wheel), and examples/* is declared as package data.
    pkg = importlib.resources.files("armour")
    src_res = pkg / "examples" / "demo_source.txt"
    out_res = pkg / "examples" / "demo_output.txt"

    src_text = src_res.read_text(encoding="utf-8")
    out_text = out_res.read_text(encoding="utf-8")

    result = run_foundation_pipeline(src_text, out_text, weight_profile="compliance")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "audit.json"
    html_path = out_dir / "audit.html"

    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    write_report(
        result, html_path,
        title="Project Armour - Demo Audit",
        source_label="examples/demo_source.txt",
        output_label="examples/demo_output.txt",
    )

    meta = result["meta"]
    vc = meta["verdict_counts"]
    overall = meta["domain_scores"]["overall"]["score_pct"]

    _VERDICT_LABELS = {
        "pass":                  "pass              (claim restates source)",
        "derived_pass":          "derived_pass      (arithmetic check passed)",
        "minor_drift":           "minor_drift       (small wording/rounding gap)",
        "inference_unanchored":  "inference_unanchored  (no source anchor found)",
        "inference_unverified":  "inference_unverified  (basis not verifiable)",
        "fail":                  "fail              (conflicts with source)",
        "fabrication":           "fabrication       (assertion absent from source)",
    }

    print("Project Armour - zero-key demo")
    print("=" * 46)
    print(f"  Source  : examples/demo_source.txt")
    print(f"  Output  : examples/demo_output.txt")
    print(f"  Claims  : {meta['n_claims']}")
    print()
    print("  Verdict breakdown:")
    for key, label in _VERDICT_LABELS.items():
        n = vc.get(key, 0)
        if n:
            print(f"    {label:<44}  {n}")
    print()
    print(f"  Overall score (compliance profile) : {overall}%")
    print()
    print(f"  JSON  -> {json_path}")
    print(f"  HTML  -> {html_path}")
    print()
    print("  Open the HTML report for the per-claim source-trace ledger.")
    return 0


# ─── audit ──────────────────────────────────────────────────────────────────

def _cmd_audit(args: argparse.Namespace) -> int:
    from V1 import export_claims_csv, run_foundation_pipeline
    from report import write_report

    src = Path(args.source).read_text(encoding="utf-8")
    out = Path(args.output).read_text(encoding="utf-8")
    result = run_foundation_pipeline(src, out, weight_profile=args.profile)

    if args.save:
        Path(args.save).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"  audit JSON -> {args.save}")
    if args.csv:
        export_claims_csv(result, Path(args.csv))
        print(f"  claims CSV -> {args.csv}")
    if args.report:
        write_report(
            result, Path(args.report),
            title=Path(args.output).stem,
            source_label=args.source, output_label=args.output,
        )
        print(f"  HTML report -> {args.report}")

    meta = result["meta"]
    overall = meta["domain_scores"]["overall"]["score_pct"]
    print(f"\n  overall: {overall}%   "
          f"({meta['n_claims']} claims, "
          f"{meta['verdict_counts'].get('pass', 0)} pass, "
          f"{meta['verdict_counts'].get('fabrication', 0)} fabrications)")
    return 0


# ─── generate ───────────────────────────────────────────────────────────────

def _cmd_generate(args: argparse.Namespace) -> int:
    from llm_panel import MODELS, generate_panel_outputs

    transcript = Path(args.transcript).read_text(encoding="utf-8")
    if args.models:
        for k in list(MODELS):
            if k not in args.models:
                MODELS.pop(k)
    out_dir = Path(args.output)
    res = generate_panel_outputs(transcript, args.ticker.upper(), out_dir, dry_run=args.dry_run)
    (out_dir / f"{args.ticker.upper()}_panel_results.json").write_text(
        json.dumps(res, indent=2), encoding="utf-8"
    )
    return 0


# ─── batch ──────────────────────────────────────────────────────────────────

def _cmd_batch(args: argparse.Namespace) -> int:
    from batch_runner import run_batch
    from llm_panel import MODELS  # validate model keys
    for k in args.models:
        if k not in MODELS:
            print(f"unknown model: {k}", file=sys.stderr)
            return 2
    run_batch(
        dataset_dir=Path(args.dataset),
        output_dir=Path(args.output),
        model_keys=args.models,
        openai_concurrency=args.openai_concurrency,
        anthropic_concurrency=args.anthropic_concurrency,
        audit_workers=args.audit_workers,
        dry_run=args.dry_run,
    )
    return 0


# ─── serve ──────────────────────────────────────────────────────────────────

def _cmd_serve(args: argparse.Namespace) -> int:
    from api import serve
    serve(host=args.host, port=args.port)
    return 0


# ─── report ─────────────────────────────────────────────────────────────────

def _cmd_report(args: argparse.Namespace) -> int:
    from report import write_report
    data = json.loads(Path(args.audit_json).read_text(encoding="utf-8"))
    out = Path(args.html or Path(args.audit_json).with_suffix(".html"))
    write_report(data, out, title=Path(args.audit_json).stem)
    print(f"HTML report -> {out}")
    return 0


# ─── parser ─────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="armour",
        description="Project Armour - deterministic verification for AI-generated financial analysis.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    # demo
    d = sub.add_parser(
        "demo",
        help="Run a zero-API-key demo audit on the bundled example files.",
    )
    d.add_argument(
        "--output-dir", default="demo_output",
        help="Directory to write demo outputs (default: demo_output).",
    )
    d.set_defaults(func=_cmd_demo)

    # audit
    a = sub.add_parser("audit", help="Verify an LLM output against a source.")
    a.add_argument("--source", required=True)
    a.add_argument("--output", required=True)
    a.add_argument("--profile", choices=["compliance", "balanced", "research"], default="compliance")
    a.add_argument("--save", help="Write full audit JSON.")
    a.add_argument("--csv", help="Write per-claim CSV.")
    a.add_argument("--report", help="Write standalone HTML report.")
    a.set_defaults(func=_cmd_audit)

    # generate
    g = sub.add_parser("generate", help="Run the LLM panel against a transcript.")
    g.add_argument("--transcript", required=True)
    g.add_argument("--ticker", required=True)
    g.add_argument("--output", default="results")
    g.add_argument("--models", nargs="+")
    g.add_argument("--dry-run", action="store_true")
    g.set_defaults(func=_cmd_generate)

    # batch
    b = sub.add_parser("batch", help="Run panel + audit across a dataset directory.")
    b.add_argument("--dataset", required=True)
    b.add_argument("--output", default="batch_results")
    b.add_argument("--models", nargs="+", default=["claude", "gpt4o"])
    b.add_argument("--openai-concurrency", type=int, default=4)
    b.add_argument("--anthropic-concurrency", type=int, default=4)
    b.add_argument("--audit-workers", type=int, default=4)
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=_cmd_batch)

    # serve
    s = sub.add_parser("serve", help="Start the HTTP API.")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8080)
    s.set_defaults(func=_cmd_serve)

    # report
    r = sub.add_parser("report", help="Render an audit JSON as HTML.")
    r.add_argument("audit_json")
    r.add_argument("html", nargs="?")
    r.set_defaults(func=_cmd_report)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
