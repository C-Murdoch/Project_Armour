"""
Project Armour — Transcript Ingestion & Normalization (ingest.py)
=================================================================
Accepts earnings call transcripts in PDF, TXT, or HTML format.
Produces normalized plain text ready for the V1.py audit pipeline.

Supported inputs
----------------
    .pdf   — SEC EDGAR exhibit PDFs, IR page PDFs
    .txt   — Plain text transcripts (Seeking Alpha, copy-paste)
    .html / .htm — SEC EDGAR HTML filings, IR HTML pages

What it does
------------
    1. Extracts raw text from the source format
    2. Detects and removes running headers/footers (PDF: per-page heuristic)
    3. Strips page numbers
    4. Normalizes Unicode (smart quotes, em dashes, non-breaking spaces)
    5. Normalizes whitespace (collapses blank lines, strips trailing spaces)
    6. Preserves speaker labels (OPERATOR:, John Smith, CFO:, etc.)
    7. Detects transcript structure: Prepared Remarks / Q&A boundary
    8. Optionally strips legal boilerplate (forward-looking statement disclaimers)
    9. Emits clean .txt and optional metadata .json

Usage
-----
    python ingest.py --input transcript.pdf --output clean.txt
    python ingest.py --input transcript.html --output clean.txt --strip-boilerplate
    python ingest.py --input transcript.txt --output clean.txt --meta meta.json

Author: Project Armour / Murdoch Capital
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


# ─── Unicode / Encoding Normalization ────────────────────────────────────────

UNICODE_REPLACEMENTS: list[tuple[str, str]] = [
    ("\u2019", "'"),   # right single quotation mark / apostrophe
    ("\u2018", "'"),   # left single quotation mark
    ("\u201c", '"'),   # left double quotation mark
    ("\u201d", '"'),   # right double quotation mark
    ("\u2014", " - "), # em dash
    ("\u2013", "-"),   # en dash
    ("\u00a0", " "),   # non-breaking space
    ("\u2022", "*"),   # bullet
    ("\u00b7", "*"),   # middle dot
    ("\u2026", "..."), # ellipsis
    ("\u00ae", "(R)"), # registered trademark
    ("\u2122", "(TM)"), # trademark
    ("\ufffd", ""),    # replacement character (encoding errors)
]

def normalize_unicode(text: str) -> str:
    """Replace curly quotes and special chars with ASCII equivalents."""
    for old, new in UNICODE_REPLACEMENTS:
        text = text.replace(old, new)
    # Final pass: decompose remaining non-ASCII where possible
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", errors="ignore").decode("ascii")
    return text


# ─── Page Number Detection ────────────────────────────────────────────────────

# Patterns that indicate a standalone page number line
_PAGE_NUMBER_PATTERNS = [
    re.compile(r"^\s*-?\s*\d{1,4}\s*-?\s*$"),              # "1", "- 1 -", " 2 "
    re.compile(r"^\s*page\s+\d+\s*(of\s+\d+)?\s*$", re.I), # "Page 1", "Page 1 of 10"
    re.compile(r"^\s*\d+\s*/\s*\d+\s*$"),                   # "1/10"
]

def is_page_number_line(line: str) -> bool:
    return any(p.match(line) for p in _PAGE_NUMBER_PATTERNS)


# ─── Running Header/Footer Detection (PDF) ────────────────────────────────────

def detect_running_text(pages: list[str], n_lines: int = 2, min_frequency: float = 0.5) -> set[str]:
    """
    Find lines that appear on at least `min_frequency` fraction of pages.
    Checks the first and last `n_lines` of each page — these are where
    headers and footers live. Returns a set of lines to strip globally.
    """
    if len(pages) < 3:
        return set()

    candidate_lines: list[str] = []
    for page_text in pages:
        lines = page_text.splitlines()
        top = lines[:n_lines]
        bottom = lines[-n_lines:] if len(lines) > n_lines else []
        candidate_lines.extend(top + bottom)

    counts = Counter(line.strip() for line in candidate_lines if line.strip())
    threshold = len(pages) * min_frequency

    running = set()
    for line, count in counts.items():
        if count >= threshold and len(line) < 120:  # don't strip long content lines
            running.add(line)
    return running


# ─── Boilerplate Detection ────────────────────────────────────────────────────

_BOILERPLATE_PHRASES = [
    "forward-looking statements",
    "forward looking statements",
    "this transcript may not be reproduced",
    "this communication contains forward",
    "safe harbor",
    "sec filings",
    "reconciliation of non-gaap",
    "copyright",
    "all rights reserved",
    "verbatim transcript",
    "this document is a transcript",
    "seeking alpha transcripts",
    "prepared for informational purposes",
]

def is_boilerplate_paragraph(para: str) -> bool:
    """Returns True if a paragraph is likely a legal/copyright boilerplate block."""
    lower = para.lower()
    hits = sum(1 for phrase in _BOILERPLATE_PHRASES if phrase in lower)
    return hits >= 2  # needs at least 2 hits to avoid false positives


# ─── Speaker Label Detection ──────────────────────────────────────────────────

# Matches common speaker label patterns in earnings call transcripts:
#   "OPERATOR:"
#   "JOHN SMITH:"
#   "John Smith, Chief Financial Officer:"
#   "Q - John Smith:"   (some transcript formats prefix with Q - or A -)
_SPEAKER_PATTERN = re.compile(
    r"^(?:Q\s*[-–]\s*|A\s*[-–]\s*)?"  # optional Q - / A - prefix
    r"(?:[A-Z][a-zA-Z\-']+(?:\s+[A-Z][a-zA-Z\-']+){0,4})"  # name (1-5 words)
    r"(?:,\s*[^:]{0,60})?"            # optional title/company
    r"\s*:(?!\s*//)",                  # colon (not URL)
    re.MULTILINE,
)

def preserve_speaker_labels(text: str) -> str:
    """
    Ensure speaker labels are on their own line for clean downstream parsing.
    Doesn't alter the label content — just ensures consistent line breaks.
    """
    # If a speaker label is mid-sentence, break before it
    text = re.sub(
        r"([a-z,;])\s+(" + _SPEAKER_PATTERN.pattern + r")",
        r"\1\n\n\2",
        text,
        flags=re.MULTILINE,
    )
    return text


# ─── Structure Detection ──────────────────────────────────────────────────────

_PREPARED_REMARKS_MARKERS = re.compile(
    r"\b(prepared\s+remarks?|opening\s+remarks?|presentation|company\s+speakers?)\b",
    re.IGNORECASE,
)
_QA_MARKERS = re.compile(
    r"\b(question[s]?\s+and\s+answer[s]?|q\s*[&and]+\s*a|q&a\s+session|analyst\s+q&a"
    r"|now\s+open\s+(?:the\s+)?(?:line|floor)\s+(?:for|to)\s+questions?)\b",
    re.IGNORECASE,
)

def detect_structure(text: str) -> dict[str, Any]:
    """
    Detect whether the transcript has distinct Prepared Remarks and Q&A sections.
    Returns marker positions and section labels.
    """
    remarks_match = _PREPARED_REMARKS_MARKERS.search(text)
    qa_match = _QA_MARKERS.search(text)

    sections: list[dict[str, Any]] = []
    if remarks_match:
        sections.append({"label": "prepared_remarks", "char_offset": remarks_match.start()})
    if qa_match:
        sections.append({"label": "qa", "char_offset": qa_match.start()})

    sections.sort(key=lambda s: s["char_offset"])
    return {
        "has_prepared_remarks": bool(remarks_match),
        "has_qa": bool(qa_match),
        "sections": sections,
    }


# ─── Format-specific Extractors ───────────────────────────────────────────────

def extract_from_pdf(path: Path) -> tuple[str, dict[str, Any]]:
    """
    Extract text from a PDF using pdfplumber.
    Detects and removes running headers/footers and page numbers.
    Returns (raw_text, metadata).
    """
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("pdfplumber is required for PDF ingestion: pip install pdfplumber")

    page_texts: list[str] = []
    meta: dict[str, Any] = {}

    with pdfplumber.open(path) as pdf:
        meta["page_count"] = len(pdf.pages)
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=2, y_tolerance=2)
            if text:
                page_texts.append(text)

    running = detect_running_text(page_texts)
    meta["running_text_stripped"] = sorted(running)

    cleaned_pages: list[str] = []
    for page_text in page_texts:
        lines = page_text.splitlines()
        kept: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped in running:
                continue
            if is_page_number_line(stripped):
                continue
            kept.append(line)
        cleaned_pages.append("\n".join(kept))

    return "\n\n".join(cleaned_pages), meta


def extract_from_html(path: Path) -> tuple[str, dict[str, Any]]:
    """
    Extract text from HTML using BeautifulSoup.
    Removes scripts, styles, navigation, and other non-content elements.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError("beautifulsoup4 is required for HTML ingestion: pip install beautifulsoup4")

    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")

    # Remove noise elements
    for tag in soup(["script", "style", "nav", "header", "footer",
                     "aside", "noscript", "meta", "link", "button"]):
        tag.decompose()

    # Try to find the main content block first
    main = (
        soup.find("div", class_=re.compile(r"transcript|content|article|body", re.I))
        or soup.find("article")
        or soup.find("main")
        or soup.find("body")
        or soup
    )

    text = main.get_text(separator="\n")
    meta: dict[str, Any] = {"source_format": "html"}
    return text, meta


def extract_from_txt(path: Path) -> tuple[str, dict[str, Any]]:
    """Read plain text file. Handles common encodings."""
    for encoding in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            text = path.read_text(encoding=encoding)
            return text, {"source_format": "txt", "encoding_used": encoding}
        except UnicodeDecodeError:
            continue
    # Last resort: replace errors
    text = path.read_text(encoding="utf-8", errors="replace")
    return text, {"source_format": "txt", "encoding_used": "utf-8 (lossy)"}


# ─── Text Cleaning Pipeline ───────────────────────────────────────────────────

def clean_text(
    raw: str,
    strip_boilerplate: bool = False,
) -> tuple[str, dict[str, Any]]:
    """
    Apply the full normalization pipeline to raw extracted text.
    Returns (clean_text, cleaning_metadata).
    """
    meta: dict[str, Any] = {}

    # 1. Unicode normalization
    text = normalize_unicode(raw)

    # 2. Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 3. Strip page numbers (line-by-line)
    lines = text.splitlines()
    stripped_page_nums = 0
    kept_lines: list[str] = []
    for line in lines:
        if is_page_number_line(line):
            stripped_page_nums += 1
        else:
            kept_lines.append(line)
    text = "\n".join(kept_lines)
    meta["page_number_lines_stripped"] = stripped_page_nums

    # 4. Collapse runs of 3+ blank lines to 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    # 5. Strip trailing whitespace on each line
    text = "\n".join(line.rstrip() for line in text.splitlines())

    # 6. Optionally strip boilerplate paragraphs
    if strip_boilerplate:
        paragraphs = text.split("\n\n")
        kept_paras: list[str] = []
        stripped_bp = 0
        for para in paragraphs:
            if is_boilerplate_paragraph(para):
                stripped_bp += 1
            else:
                kept_paras.append(para)
        text = "\n\n".join(kept_paras)
        meta["boilerplate_paragraphs_stripped"] = stripped_bp

    # 7. Preserve speaker label formatting
    text = preserve_speaker_labels(text)

    # 8. Final whitespace normalization
    text = text.strip()

    return text, meta


# ─── Main Ingestion Entry Point ───────────────────────────────────────────────

def ingest(
    input_path: Path,
    strip_boilerplate: bool = False,
) -> tuple[str, dict[str, Any]]:
    """
    Full ingestion pipeline for a transcript file.

    Args:
        input_path:       Path to PDF, TXT, or HTML transcript
        strip_boilerplate: Remove legal disclaimer / copyright paragraphs

    Returns:
        (clean_text, metadata_dict)
    """
    suffix = input_path.suffix.lower()
    extract_meta: dict[str, Any] = {}

    if suffix == ".pdf":
        raw_text, extract_meta = extract_from_pdf(input_path)
    elif suffix in (".html", ".htm"):
        raw_text, extract_meta = extract_from_html(input_path)
    elif suffix in (".txt", ".text", ".md", ""):
        raw_text, extract_meta = extract_from_txt(input_path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Supported: .pdf, .html, .htm, .txt, .md")

    clean, clean_meta = clean_text(raw_text, strip_boilerplate=strip_boilerplate)
    structure = detect_structure(clean)

    metadata: dict[str, Any] = {
        "source_file": str(input_path),
        "source_format": suffix.lstrip(".") or "txt",
        "char_count_raw": len(raw_text),
        "char_count_clean": len(clean),
        "word_count_clean": len(clean.split()),
        "structure": structure,
        **extract_meta,
        **clean_meta,
    }

    return clean, metadata


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Project Armour — Transcript Ingestion & Normalization",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--input", required=True,
        help="Path to input transcript (.pdf, .txt, .html)",
    )
    parser.add_argument(
        "--output", required=True,
        help="Path to write clean plain-text output",
    )
    parser.add_argument(
        "--meta",
        help="Optional path to write ingestion metadata as JSON",
    )
    parser.add_argument(
        "--strip-boilerplate", action="store_true",
        help="Remove legal disclaimer / copyright paragraphs",
    )
    parser.add_argument(
        "--preview", action="store_true",
        help="Print the first 2000 characters of cleaned output",
    )

    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")

    print(f"Ingesting: {input_path}")
    clean_text, metadata = ingest(
        input_path,
        strip_boilerplate=args.strip_boilerplate,
    )

    # Write clean text
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(clean_text, encoding="utf-8")
    print(f"✓ Clean text written: {output_path}")
    print(f"  Words: {metadata['word_count_clean']:,}")
    print(f"  Characters: {metadata['char_count_clean']:,}")

    # Structure summary
    structure = metadata["structure"]
    if structure["has_prepared_remarks"]:
        print(f"  Structure: Prepared Remarks detected")
    if structure["has_qa"]:
        print(f"  Structure: Q&A section detected")

    # Write metadata JSON
    if args.meta:
        meta_path = Path(args.meta)
        meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(f"✓ Metadata written: {meta_path}")

    # Preview
    if args.preview:
        print("\n" + "─" * 60)
        print("PREVIEW (first 2000 chars):")
        print("─" * 60)
        print(clean_text[:2000])


if __name__ == "__main__":
    main()
