"""Project Armour — Batch Runner (parallel).

Runs the full pipeline across all transcripts in a dataset directory:
1. LLM Panel: Generate summary + analysis per model (parallel, per-provider capped)
2. V1 Audit: Deterministic verification of each output (process pool)
3. Cross-model comparison: Aggregate results

Usage:
    python batch_runner.py --dataset transcripts/dataset/ --models claude gpt4o
    python batch_runner.py --dataset transcripts/dataset/ \
        --models opus47 gpt55 claude o3 gpt4o \
        --openai-concurrency 4 --anthropic-concurrency 4
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import threading
import time

# Force UTF-8 on stdout/stderr so unicode glyphs survive PowerShell/Tee-Object piping
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from llm_panel import MODELS, call_model
from V1 import (
    generate_analysis_request,
    generate_summary_request,
    run_foundation_pipeline as run_audit,
)


# ─── Concurrency primitives ─────────────────────────────────────────────────

class _ProviderGate:
    """Bounded semaphore per upstream API provider to respect rate limits."""

    def __init__(self, limits: dict[str, int]):
        self._sems = {p: threading.Semaphore(n) for p, n in limits.items()}

    def acquire(self, provider: str) -> None:
        sem = self._sems.get(provider)
        if sem is not None:
            sem.acquire()

    def release(self, provider: str) -> None:
        sem = self._sems.get(provider)
        if sem is not None:
            sem.release()


# ─── Job model ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class GenJob:
    ticker: str
    model_key: str
    task: str  # 'summary' | 'analysis'
    transcript_path: Path
    output_file: Path


def extract_ticker(filename: str) -> str:
    return filename.split('_')[0]


# ─── Generation worker ─────────────────────────────────────────────────────

def _generate_one(
    job: GenJob,
    transcript: str,
    gate: _ProviderGate,
) -> tuple[GenJob, str | None, str | None]:
    """Run a single LLM call. Returns (job, output_text, error)."""
    if job.output_file.exists():
        try:
            return job, job.output_file.read_text(encoding='utf-8'), None
        except Exception as e:
            return job, None, f"read existing failed: {e}"

    provider = MODELS[job.model_key]['provider']
    prompt = (
        generate_summary_request(transcript) if job.task == 'summary'
        else generate_analysis_request(transcript)
    )

    gate.acquire(provider)
    try:
        out = call_model(job.model_key, prompt)
    except Exception as e:
        return job, None, f"{type(e).__name__}: {e}"
    finally:
        gate.release(provider)

    try:
        job.output_file.write_text(out, encoding='utf-8')
    except Exception as e:
        return job, out, f"save failed: {e}"
    return job, out, None


# ─── Audit worker (process pool) ────────────────────────────────────────────

def _audit_one(transcript: str, output_text: str) -> dict:
    # Source parsing happens inside the worker process. Cheap relative to
    # an LLM call, and avoids pickling SourceFactStore across the boundary.
    return run_audit(transcript, output_text)


# ─── Main batch ─────────────────────────────────────────────────────────────

def run_batch(
    dataset_dir: Path,
    output_dir: Path,
    model_keys: list[str],
    openai_concurrency: int = 4,
    anthropic_concurrency: int = 4,
    audit_workers: int = 4,
    dry_run: bool = False,
) -> list[dict]:
    transcripts = sorted(dataset_dir.glob('*_earnings_release.txt'))
    if not transcripts:
        transcripts = sorted(dataset_dir.glob('*.txt'))

    print(f"\n{'='*70}")
    print(f"PROJECT ARMOUR — BATCH PIPELINE (parallel)")
    print(f"{'='*70}")
    print(f"Dataset:    {dataset_dir} ({len(transcripts)} files)")
    print(f"Models:     {[MODELS[k]['label'] for k in model_keys]}")
    print(f"Output:     {output_dir}")
    print(f"Concurrency: openai={openai_concurrency}, anthropic={anthropic_concurrency}, audit={audit_workers}")
    print(f"{'='*70}\n")

    output_dir.mkdir(parents=True, exist_ok=True)
    results_jsonl = output_dir / 'batch_results.jsonl'

    # Build job list
    jobs: list[GenJob] = []
    transcript_text: dict[Path, str] = {}
    for tp in transcripts:
        text = tp.read_text(encoding='utf-8')
        if len(text) < 1000:
            print(f"  ⚠ Skipping {tp.name} (too short: {len(text)} chars)")
            continue
        transcript_text[tp] = text
        ticker = extract_ticker(tp.name)
        ticker_dir = output_dir / ticker
        ticker_dir.mkdir(parents=True, exist_ok=True)
        for mk in model_keys:
            for task in ('summary', 'analysis'):
                jobs.append(GenJob(
                    ticker=ticker,
                    model_key=mk,
                    task=task,
                    transcript_path=tp,
                    output_file=ticker_dir / f"{ticker}_{mk}_{task}.txt",
                ))

    print(f"  Queued {len(jobs)} generation jobs.\n")

    if dry_run:
        for job in jobs:
            if not job.output_file.exists():
                job.output_file.write_text(
                    f"[DRY RUN] {job.task} for {job.ticker} by {MODELS[job.model_key]['label']}",
                    encoding='utf-8',
                )
        print("Dry run complete.")
        return []

    gate = _ProviderGate({
        'openai': openai_concurrency,
        'anthropic': anthropic_concurrency,
    })

    max_gen_workers = openai_concurrency + anthropic_concurrency + 2
    all_results: list[dict] = []
    t0 = time.time()
    completed = 0
    jsonl_lock = threading.Lock()

    with results_jsonl.open('w', encoding='utf-8') as jl, \
         ThreadPoolExecutor(max_workers=max_gen_workers) as gen_pool, \
         ProcessPoolExecutor(max_workers=audit_workers) as audit_pool:

        gen_futures = {
            gen_pool.submit(_generate_one, j, transcript_text[j.transcript_path], gate): j
            for j in jobs
        }

        # Fan out audits as gens land
        audit_futures: dict = {}
        for fut in as_completed(gen_futures):
            job, out_text, err = fut.result()
            completed += 1
            elapsed = time.time() - t0
            tag = f"[{completed}/{len(jobs)}] {job.ticker} {MODELS[job.model_key]['label']:<22} {job.task:<8}"
            if err and out_text is None:
                print(f"  ✗ {tag}  GEN FAIL ({elapsed:.0f}s) — {err}")
                continue
            if err:
                print(f"  ⚠ {tag}  saved with warning: {err}")
            chars = len(out_text) if out_text else 0
            print(f"  ✓ {tag}  gen ok ({chars} chars, t+{elapsed:.0f}s) → audit queued")

            af = audit_pool.submit(_audit_one, transcript_text[job.transcript_path], out_text)
            audit_futures[af] = job

        # Drain audits
        for fut in as_completed(audit_futures):
            job = audit_futures[fut]
            try:
                audit_result = fut.result()
            except Exception as e:
                print(f"  ✗ AUDIT FAIL {job.ticker} {job.model_key} {job.task}: {e}")
                continue

            ticker_dir = output_dir / job.ticker
            audit_path = ticker_dir / f"{job.ticker}_{job.model_key}_{job.task}_audit.json"
            audit_path.write_text(json.dumps(audit_result, indent=2), encoding='utf-8')

            claims = audit_result.get('claims', [])
            n = len(claims)
            row = {
                'ticker': job.ticker,
                'model': job.model_key,
                'model_label': MODELS[job.model_key]['label'],
                'task': job.task,
                'total_claims': n,
                'pass': sum(1 for c in claims if c['verdict'] == 'pass'),
                'derived_pass': sum(1 for c in claims if c['verdict'] == 'derived_pass'),
                'minor_drift': sum(1 for c in claims if c['verdict'] == 'minor_drift'),
                'inference_review': sum(
                    1 for c in claims
                    if c['verdict'] in ('inference_unanchored', 'inference_unverified')
                ),
                'fail': sum(1 for c in claims if c['verdict'] == 'fail'),
                'fabrication': sum(1 for c in claims if c['verdict'] == 'fabrication'),
            }
            row['ok_total'] = row['pass'] + row['derived_pass'] + row['minor_drift']
            row['bad_total'] = row['fail'] + row['fabrication']
            all_results.append(row)

            with jsonl_lock:
                jl.write(json.dumps(row) + '\n')
                jl.flush()

    (output_dir / 'batch_results.json').write_text(
        json.dumps(all_results, indent=2), encoding='utf-8'
    )
    _print_summary(all_results)
    print(f"\nTotal wall time: {time.time() - t0:.1f}s")
    return all_results


def _print_summary(all_results: list[dict]) -> None:
    print(f"\n\n{'='*70}")
    print(f"BATCH COMPLETE — AGGREGATE RESULTS")
    print(f"{'='*70}\n")
    if not all_results:
        return

    model_agg = defaultdict(lambda: {'claims': 0, 'pass': 0, 'fail': 0, 'fab': 0, 'minor': 0})
    ticker_model_agg = defaultdict(lambda: defaultdict(lambda: {'claims': 0, 'pass': 0}))

    for r in all_results:
        m = r['model_label']
        model_agg[m]['claims'] += r['total_claims']
        model_agg[m]['pass'] += r['pass']
        model_agg[m]['fail'] += r['fail']
        model_agg[m]['fab'] += r['fabrication']
        model_agg[m]['minor'] += r['minor_drift']
        ticker_model_agg[r['ticker']][m]['claims'] += r['total_claims']
        ticker_model_agg[r['ticker']][m]['pass'] += r['pass']

    print(f"{'Model':<22} {'Claims':>7} {'Pass%':>7} {'Fail%':>7} {'Fab%':>6} {'Accuracy':>9}")
    print('-' * 62)
    ranked = sorted(
        model_agg.items(),
        key=lambda x: (x[1]['pass'] + x[1]['minor']) / x[1]['claims'] if x[1]['claims'] > 0 else 0,
        reverse=True,
    )
    for model, t in ranked:
        n = t['claims']
        if n == 0:
            continue
        print(
            f"{model:<22} {n:>7} {100*t['pass']/n:>6.1f}% {100*t['fail']/n:>6.1f}% "
            f"{100*t['fab']/n:>5.1f}% {100*(t['pass']+t['minor'])/n:>8.1f}%"
        )

    print(f"\n\n{'Model':<22}", end='')
    tickers = sorted(ticker_model_agg.keys())
    for t in tickers:
        print(f" {t:>6}", end='')
    print("  (pass rate %)")
    print('-' * (22 + 7 * len(tickers) + 15))
    for model, _ in ranked:
        print(f"{model:<22}", end='')
        for t in tickers:
            data = ticker_model_agg[t].get(model, {'claims': 0, 'pass': 0})
            if data['claims'] > 0:
                print(f" {100*data['pass']/data['claims']:>5.0f}%", end='')
            else:
                print(f"     -", end='')
        print()


def main():
    parser = argparse.ArgumentParser(description="Project Armour — Batch Pipeline Runner (parallel)")
    parser.add_argument('--dataset', required=True, help='Directory containing transcript files')
    parser.add_argument('--output', default='batch_results', help='Output directory')
    parser.add_argument('--models', nargs='+', choices=list(MODELS.keys()),
                        default=['claude', 'gpt4o'], help='Models to test')
    parser.add_argument('--openai-concurrency', type=int, default=4,
                        help='Max concurrent OpenAI calls in flight')
    parser.add_argument('--anthropic-concurrency', type=int, default=4,
                        help='Max concurrent Anthropic calls in flight')
    parser.add_argument('--audit-workers', type=int, default=4,
                        help='Process workers for audit step')
    parser.add_argument('--dry-run', action='store_true', help='Skip API calls')
    args = parser.parse_args()

    run_batch(
        dataset_dir=Path(args.dataset),
        output_dir=Path(args.output),
        model_keys=args.models,
        openai_concurrency=args.openai_concurrency,
        anthropic_concurrency=args.anthropic_concurrency,
        audit_workers=args.audit_workers,
        dry_run=args.dry_run,
    )


if __name__ == '__main__':
    main()
