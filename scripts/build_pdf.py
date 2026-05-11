"""Render WHITEPAPER.md (and EXEC_SUMMARY.md if present) to PDF."""
from __future__ import annotations

import sys
from pathlib import Path

import markdown
from xhtml2pdf import pisa

ROOT = Path(__file__).resolve().parents[1]

CSS = """
@page { size: A4; margin: 22mm 18mm 20mm 18mm; }
body { font-family: "Helvetica", "Arial", sans-serif; font-size: 10pt; line-height: 1.45; color: #111; }
h1 { font-size: 22pt; margin-top: 0; }
h2 { font-size: 15pt; margin-top: 18pt; border-bottom: 1pt solid #999; padding-bottom: 2pt; }
h3 { font-size: 12pt; margin-top: 12pt; }
h4 { font-size: 11pt; margin-top: 10pt; }
p, li { font-size: 10pt; }
code { font-family: "Consolas", "Courier New", monospace; font-size: 9pt; background: #f3f3f3; padding: 1px 3px; }
pre { background: #f3f3f3; padding: 8px; font-size: 8.5pt; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; font-size: 9pt; }
th, td { border: 0.5pt solid #888; padding: 4px 6px; text-align: left; }
th { background: #eee; }
hr { border: none; border-top: 0.5pt solid #999; margin: 14pt 0; }
blockquote { border-left: 3pt solid #ccc; margin: 6pt 0; padding-left: 8pt; color: #444; }
"""


def md_to_pdf(md_path: Path, pdf_path: Path) -> None:
    text = md_path.read_text(encoding="utf-8")
    html_body = markdown.markdown(
        text,
        extensions=["tables", "fenced_code", "sane_lists", "toc"],
    )
    html = f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{html_body}</body></html>"
    with pdf_path.open("wb") as fh:
        result = pisa.CreatePDF(src=html, dest=fh, encoding="utf-8")
    if result.err:
        raise SystemExit(f"PDF render failed: {result.err}")
    print(f"  wrote {pdf_path.relative_to(ROOT)}  ({pdf_path.stat().st_size/1024:.1f} KB)")


def main() -> int:
    targets = [
        (ROOT / "WHITEPAPER.md", ROOT / "Project_Armour_Whitepaper.pdf"),
        (ROOT / "EXEC_SUMMARY.md", ROOT / "Project_Armour_ExecSummary.pdf"),
    ]
    for src, dst in targets:
        if src.exists():
            md_to_pdf(src, dst)
        else:
            print(f"  skip (missing): {src.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
