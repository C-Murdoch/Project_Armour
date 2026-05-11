"""Project Armour — Earnings press-release harvester.

Pulls the most recent 8-K Item 2.02 (Results of Operations) filing per ticker,
downloads the EX-99.1 press release exhibit, normalises it via ingest(), and
writes it into transcripts/dataset/ with the canonical filename pattern that
batch_runner expects: <TICKER>_<YYYY-MM-DD>_earnings_release.txt

Usage:
    python harvest_press_releases.py --tickers XOM CVX PFE ...

Designed to be quieter and faster than discover_transcripts.py (no full transcript
quality gate), and to write directly to the dataset directory.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest import ingest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

SEC_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"

# Likely press-release filenames in 8-K filings.
EX_99_PATTERN = re.compile(r"ex[-_]?99[-_.]?\d*", re.IGNORECASE)


def headers() -> dict[str, str]:
    ua = os.environ.get("SEC_USER_AGENT", "ProjectArmour/1.0 research@example.com")
    return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}


def get_json(session: requests.Session, url: str) -> dict:
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return r.json()


def ticker_to_cik(session: requests.Session) -> dict[str, int]:
    data = get_json(session, SEC_TICKER_MAP_URL)
    out: dict[str, int] = {}
    for _, row in data.items():
        t = str(row.get("ticker", "")).upper().strip()
        cik = int(row.get("cik_str", 0))
        if t and cik:
            out[t] = cik
    return out


def latest_earnings_8k(session: requests.Session, cik: int) -> dict | None:
    """Find most recent 8-K with Item 2.02 (Results of Operations)."""
    subs = get_json(session, SEC_SUBMISSIONS_URL.format(cik=cik))
    recent = subs.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    items = recent.get("items", [])
    accs = recent.get("accessionNumber", [])
    dates = recent.get("filingDate", [])
    primaries = recent.get("primaryDocument", [])
    for i, form in enumerate(forms):
        if not form.startswith("8-K"):
            continue
        if "2.02" not in (items[i] if i < len(items) else ""):
            continue
        return {
            "accession": accs[i],
            "filing_date": dates[i],
            "primary": primaries[i],
        }
    return None


def find_press_release_exhibit(session: requests.Session, cik: int, accession: str) -> str | None:
    """Pick the best EX-99.1-style HTML exhibit from the filing index."""
    accession_nodash = accession.replace("-", "")
    idx_url = f"{SEC_ARCHIVES_BASE}/{cik}/{accession_nodash}/index.json"
    try:
        idx = get_json(session, idx_url)
    except requests.RequestException:
        return None
    items = idx.get("directory", {}).get("item", [])
    candidates = []
    for it in items:
        name = it.get("name", "")
        low = name.lower()
        if not low.endswith((".htm", ".html", ".txt")):
            continue
        score = 0
        if EX_99_PATTERN.search(low):
            score += 10
        if any(w in low for w in ("press", "release", "earnings", "results")):
            score += 5
        if low.endswith((".htm", ".html")):
            score += 1
        if any(x in low for x in ("xbrl", "schema", "_cal", "_def", "_lab", "_pre")):
            score -= 20
        if score > 0:
            candidates.append((score, name))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][1]


def harvest_one(session: requests.Session, ticker: str, cik: int, dataset_dir: Path) -> dict:
    row = {"ticker": ticker, "cik": cik, "status": "unknown"}
    filing = latest_earnings_8k(session, cik)
    if not filing:
        row["status"] = "no_earnings_8k"
        return row
    accession = filing["accession"]
    accession_nodash = accession.replace("-", "")
    exhibit = find_press_release_exhibit(session, cik, accession)
    if not exhibit:
        row["status"] = "no_press_release_exhibit"
        return row
    url = f"{SEC_ARCHIVES_BASE}/{cik}/{accession_nodash}/{exhibit}"
    raw_dir = PROJECT_ROOT / "data" / "transcripts_raw" / ticker
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{ticker}_{filing['filing_date']}_{exhibit}"
    try:
        resp = session.get(url, timeout=60)
        resp.raise_for_status()
        raw_path.write_bytes(resp.content)
        time.sleep(0.15)
    except requests.RequestException as e:
        row["status"] = "download_failed"
        row["error"] = str(e)
        return row
    try:
        clean_text, meta = ingest(raw_path, strip_boilerplate=False)
    except Exception as e:
        row["status"] = "ingest_failed"
        row["error"] = str(e)
        return row
    if meta.get("word_count_clean", 0) < 400:
        row["status"] = f"too_short:{meta.get('word_count_clean', 0)}"
        return row
    out_path = dataset_dir / f"{ticker}_{filing['filing_date']}_earnings_release.txt"
    out_path.write_text(clean_text, encoding="utf-8")
    row["status"] = "accepted"
    row["path"] = str(out_path)
    row["words"] = meta.get("word_count_clean", 0)
    row["url"] = url
    return row


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tickers", nargs="+", required=True)
    p.add_argument("--dataset-dir", default=str(PROJECT_ROOT / "transcripts" / "dataset"))
    args = p.parse_args()

    dataset_dir = Path(args.dataset_dir)
    dataset_dir.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update(headers())
    print(f"Harvesting {len(args.tickers)} tickers → {dataset_dir}")
    cik_map = ticker_to_cik(session)

    results = []
    for t in [t.upper() for t in args.tickers]:
        cik = cik_map.get(t)
        if not cik:
            print(f"  {t:<6} ✗ ticker not found in SEC map")
            results.append({"ticker": t, "status": "ticker_not_found"})
            continue
        row = harvest_one(session, t, cik, dataset_dir)
        marker = "✓" if row["status"] == "accepted" else "✗"
        extra = (
            f"({row.get('words', 0)} words)" if row["status"] == "accepted"
            else f"[{row['status']}]"
        )
        print(f"  {t:<6} {marker} {extra}")
        results.append(row)

    accepted = sum(1 for r in results if r["status"] == "accepted")
    print(f"\nDone: {accepted}/{len(args.tickers)} accepted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
