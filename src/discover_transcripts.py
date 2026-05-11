"""Project Armour — Automated Transcript Discovery from SEC EDGAR.

Finds downloadable transcript-like artifacts from SEC filings, downloads them,
normalizes text via ingest.py, and keeps strong transcript candidates.

Pipeline:
1) Resolve ticker -> CIK
2) Pull recent filings from SEC submissions JSON
3) Inspect filing directory index for likely transcript exhibits
4) Download candidate files (.htm/.html/.txt/.pdf)
5) Normalize with ingest.ingest(...)
6) Apply quality gate and save clean transcript .txt files
7) Write manifest JSON for traceability

Usage:
    python discover_transcripts.py --tickers MSFT TSLA NVDA

Recommended environment variable:
    SEC_USER_AGENT="ProjectArmour research@yourdomain.com"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from ingest import ingest

# Resolve project root (one level up from src/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"

DOWNLOADABLE_EXTENSIONS = {".htm", ".html", ".txt", ".pdf"}
TRANSCRIPT_HINTS = [
    "transcript",
    "conference",
    "earnings",
    "call",
    "prepared",
    "remarks",
    "operator",
    "qa",
    "qanda",
    "q&a",
]

SPEAKER_LINE_PATTERN = re.compile(r"(?m)^[A-Z][A-Za-z0-9 .,'&()/\-]{1,80}:")
NUMBER_TOKEN_PATTERN = re.compile(r"\b\$?\d+(?:,\d{3})*(?:\.\d+)?%?\b")


def build_headers(user_agent: str | None) -> dict[str, str]:
    ua = user_agent or os.environ.get("SEC_USER_AGENT")
    if not ua:
        ua = "ProjectArmour/1.0 research@example.com"
    return {
        "User-Agent": ua,
        "Accept-Encoding": "gzip, deflate",
    }


def sec_get_json(session: requests.Session, url: str) -> dict[str, Any]:
    response = session.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def fetch_submissions(session: requests.Session, cik: int) -> dict[str, Any]:
    """Fetch SEC submissions with fallback URL patterns for robustness."""
    candidates = [
        f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
        f"https://data.sec.gov/submissions/CIK{cik}.json",
    ]
    last_error: Exception | None = None
    for url in candidates:
        try:
            return sec_get_json(session, url)
        except requests.RequestException as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise RuntimeError("Unable to fetch submissions for unknown reasons")


def load_ticker_to_cik(session: requests.Session) -> dict[str, int]:
    data = sec_get_json(session, SEC_TICKER_MAP_URL)
    mapping: dict[str, int] = {}
    for _, row in data.items():
        ticker = str(row.get("ticker", "")).upper().strip()
        cik = int(row.get("cik_str", 0))
        if ticker and cik:
            mapping[ticker] = cik
    return mapping


def recent_filings(submissions: dict[str, Any], forms: set[str], max_count: int) -> list[dict[str, str]]:
    recent = submissions.get("filings", {}).get("recent", {})
    out: list[dict[str, str]] = []

    form_list = recent.get("form", [])
    accession_list = recent.get("accessionNumber", [])
    filing_date_list = recent.get("filingDate", [])
    primary_doc_list = recent.get("primaryDocument", [])
    items_list = recent.get("items", [])

    for i, form in enumerate(form_list):
        if form not in forms:
            continue

        # For 8-K/8-KA, prioritize earnings-related filings (Item 2.02).
        items = str(items_list[i]) if i < len(items_list) else ""
        if form.startswith("8-K") and "2.02" not in items:
            continue

        out.append(
            {
                "form": form,
                "accession": accession_list[i],
                "filing_date": filing_date_list[i],
                "primary_document": primary_doc_list[i],
                "items": items,
            }
        )
        if len(out) >= max_count:
            break
    return out


def candidate_score(filename: str, primary_document: str) -> int:
    name = filename.lower()
    score = 0

    ext = Path(name).suffix
    if ext in DOWNLOADABLE_EXTENSIONS:
        score += 1

    if any(h in name for h in TRANSCRIPT_HINTS):
        score += 5

    if re.search(r"ex[-_ ]?99", name):
        score += 3

    if name == primary_document.lower():
        score += 1

    if any(x in name for x in ["xbrl", "schema", "cal", "def", "lab", "pre", ".xml"]):
        score -= 5

    return score


def filing_candidate_files(
    session: requests.Session,
    cik: int,
    accession: str,
    primary_document: str,
    max_candidates: int,
) -> list[str]:
    accession_nodash = accession.replace("-", "")
    cik_nolead = str(cik)
    index_url = f"{SEC_ARCHIVES_BASE}/{cik_nolead}/{accession_nodash}/index.json"

    try:
        index_json = sec_get_json(session, index_url)
    except requests.RequestException:
        return []

    item_names = []
    for item in index_json.get("directory", {}).get("item", []):
        name = item.get("name", "")
        if name:
            item_names.append(name)

    scored = []
    for name in item_names:
        score = candidate_score(name, primary_document)
        ext = Path(name.lower()).suffix
        if ext not in DOWNLOADABLE_EXTENSIONS:
            continue
        if score <= 0:
            continue
        scored.append((score, name))

    scored.sort(key=lambda t: t[0], reverse=True)
    selected = [name for _, name in scored[:max_candidates]]
    if selected:
        return selected

    # Fallback: if no scored candidates, still try a small set of likely docs.
    fallback: list[str] = []
    for name in item_names:
        ext = Path(name.lower()).suffix
        if ext not in DOWNLOADABLE_EXTENSIONS:
            continue
        if any(x in name.lower() for x in ["xbrl", "schema", "cal", "def", "lab", "pre", ".xml"]):
            continue
        fallback.append(name)

    fallback.sort()
    return fallback[: min(max_candidates, 3)]


def safe_filename(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def download_file(session: requests.Session, url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    response = session.get(url, timeout=60)
    response.raise_for_status()
    dest.write_bytes(response.content)


def quality_gate(clean_text: str, meta: dict[str, Any], min_words: int) -> tuple[bool, str]:
    words = meta.get("word_count_clean", 0)
    if words < min_words:
        return False, f"too_short:{words}"

    speaker_lines = len(SPEAKER_LINE_PATTERN.findall(clean_text))
    if speaker_lines < 3:
        return False, f"speaker_lines_low:{speaker_lines}"

    numeric_tokens = len(NUMBER_TOKEN_PATTERN.findall(clean_text))
    if numeric_tokens < 10:
        return False, f"numeric_tokens_low:{numeric_tokens}"

    structure = meta.get("structure", {})
    has_structure = bool(structure.get("has_prepared_remarks") or structure.get("has_qa"))
    if not has_structure and "operator" not in clean_text.lower():
        return False, "structure_missing"

    return True, "accepted"


def process_ticker(
    session: requests.Session,
    ticker: str,
    cik: int,
    forms: set[str],
    raw_dir: Path,
    clean_dir: Path,
    max_filings: int,
    max_candidates_per_filing: int,
    min_words: int,
    strip_boilerplate: bool,
) -> list[dict[str, Any]]:
    manifest_rows: list[dict[str, Any]] = []

    submissions = fetch_submissions(session, cik)
    filings = recent_filings(submissions, forms=forms, max_count=max_filings)

    saw_any_candidate = False

    for filing in filings:
        accession = filing["accession"]
        accession_nodash = accession.replace("-", "")
        filing_date = filing["filing_date"]
        primary_doc = filing["primary_document"]

        candidates = filing_candidate_files(
            session,
            cik=cik,
            accession=accession,
            primary_document=primary_doc,
            max_candidates=max_candidates_per_filing,
        )

        for filename in candidates:
            saw_any_candidate = True
            source_url = f"{SEC_ARCHIVES_BASE}/{cik}/{accession_nodash}/{filename}"
            raw_name = safe_filename(f"{ticker}_{filing_date}_{accession}_{filename}")
            raw_path = raw_dir / ticker / raw_name

            row: dict[str, Any] = {
                "ticker": ticker,
                "cik": cik,
                "form": filing["form"],
                "items": filing.get("items", ""),
                "filing_date": filing_date,
                "accession": accession,
                "source_url": source_url,
                "raw_path": str(raw_path),
                "status": "download_failed",
            }

            try:
                download_file(session, source_url, raw_path)
                time.sleep(0.15)
            except requests.RequestException as exc:
                row["error"] = str(exc)
                manifest_rows.append(row)
                continue

            try:
                clean_text, meta = ingest(raw_path, strip_boilerplate=strip_boilerplate)
            except Exception as exc:  # noqa: BLE001
                row["status"] = "ingest_failed"
                row["error"] = str(exc)
                manifest_rows.append(row)
                continue

            accepted, reason = quality_gate(clean_text, meta, min_words=min_words)
            row["quality_reason"] = reason
            row["word_count_clean"] = meta.get("word_count_clean", 0)
            row["has_prepared_remarks"] = meta.get("structure", {}).get("has_prepared_remarks", False)
            row["has_qa"] = meta.get("structure", {}).get("has_qa", False)

            if not accepted:
                row["status"] = "rejected"
                manifest_rows.append(row)
                continue

            clean_name = safe_filename(f"{ticker}_{filing_date}_{accession}_{Path(filename).stem}.txt")
            clean_path = clean_dir / ticker / clean_name
            clean_path.parent.mkdir(parents=True, exist_ok=True)
            clean_path.write_text(clean_text, encoding="utf-8")

            row["status"] = "accepted"
            row["clean_path"] = str(clean_path)
            manifest_rows.append(row)

    if filings and not saw_any_candidate:
        manifest_rows.append(
            {
                "ticker": ticker,
                "cik": cik,
                "status": "no_candidate_files",
                "error": "No likely downloadable transcript files found in selected filings",
            }
        )
    if not filings:
        manifest_rows.append(
            {
                "ticker": ticker,
                "cik": cik,
                "status": "no_target_filings",
                "error": "No filings matched form/items filter in recent submissions",
            }
        )

    return manifest_rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    accepted = sum(1 for r in rows if r.get("status") == "accepted")
    rejected = sum(1 for r in rows if r.get("status") == "rejected")
    ingest_failed = sum(1 for r in rows if r.get("status") == "ingest_failed")
    download_failed = sum(1 for r in rows if r.get("status") == "download_failed")
    no_target_filings = sum(1 for r in rows if r.get("status") == "no_target_filings")
    no_candidate_files = sum(1 for r in rows if r.get("status") == "no_candidate_files")
    sec_request_failed = sum(1 for r in rows if r.get("status") == "sec_request_failed")
    ticker_not_found = sum(1 for r in rows if r.get("status") == "ticker_not_found")
    return {
        "total_candidates": len(rows),
        "accepted": accepted,
        "rejected": rejected,
        "ingest_failed": ingest_failed,
        "download_failed": download_failed,
        "no_target_filings": no_target_filings,
        "no_candidate_files": no_candidate_files,
        "sec_request_failed": sec_request_failed,
        "ticker_not_found": ticker_not_found,
    }


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")

    parser = argparse.ArgumentParser(description="Automate transcript discovery from SEC EDGAR")
    parser.add_argument("--tickers", nargs="+", required=True, help="Ticker symbols, e.g. MSFT TSLA NVDA")
    parser.add_argument("--forms", nargs="+", default=["8-K", "8-K/A", "6-K"], help="SEC forms to scan")
    parser.add_argument("--max-filings-per-ticker", type=int, default=20, help="Max recent filings per ticker")
    parser.add_argument("--max-candidates-per-filing", type=int, default=8, help="Max files to download per filing")
    parser.add_argument("--raw-dir", default=str(PROJECT_ROOT / "data" / "transcripts_raw"), help="Raw download directory")
    parser.add_argument("--clean-dir", default=str(PROJECT_ROOT / "data" / "transcripts_clean"), help="Accepted clean transcript directory")
    parser.add_argument("--manifest", default=str(PROJECT_ROOT / "data" / "manifests" / "transcript_manifest.json"), help="Manifest output JSON path")
    parser.add_argument("--min-words", type=int, default=1200, help="Minimum cleaned word count")
    parser.add_argument("--strip-boilerplate", action="store_true", help="Strip legal boilerplate during ingestion")
    parser.add_argument("--sec-user-agent", help="SEC-compliant user agent string")
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update(build_headers(args.sec_user_agent))

    ticker_to_cik = load_ticker_to_cik(session)

    all_rows: list[dict[str, Any]] = []
    requested = [t.upper() for t in args.tickers]
    forms = {f.strip() for f in args.forms}

    for ticker in requested:
        cik = ticker_to_cik.get(ticker)
        if not cik:
            all_rows.append(
                {
                    "ticker": ticker,
                    "status": "ticker_not_found",
                    "error": "Ticker not found in SEC ticker map",
                }
            )
            continue

        print(f"Processing {ticker} (CIK {cik})...")
        try:
            rows = process_ticker(
                session=session,
                ticker=ticker,
                cik=cik,
                forms=forms,
                raw_dir=Path(args.raw_dir),
                clean_dir=Path(args.clean_dir),
                max_filings=args.max_filings_per_ticker,
                max_candidates_per_filing=args.max_candidates_per_filing,
                min_words=args.min_words,
                strip_boilerplate=args.strip_boilerplate,
            )
            all_rows.extend(rows)
        except requests.RequestException as exc:
            all_rows.append(
                {
                    "ticker": ticker,
                    "status": "sec_request_failed",
                    "error": str(exc),
                }
            )

    report = {
        "requested_tickers": requested,
        "forms": sorted(forms),
        "summary": summarize(all_rows),
        "rows": all_rows,
    }

    manifest_path = Path(args.manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\nDone.")
    print(f"Manifest: {manifest_path}")
    print(
        "Summary: "
        f"accepted={report['summary']['accepted']} "
        f"rejected={report['summary']['rejected']} "
        f"ingest_failed={report['summary']['ingest_failed']} "
        f"download_failed={report['summary']['download_failed']} "
        f"no_target_filings={report['summary']['no_target_filings']} "
        f"no_candidate_files={report['summary']['no_candidate_files']} "
        f"sec_request_failed={report['summary']['sec_request_failed']}"
    )


if __name__ == "__main__":
    main()
