"""Project Armour — LLM Panel Integration.

Calls the active LLM provider panel with locked prompts.
Current panel: OpenAI GPT-4o and Anthropic Claude 3.5 Sonnet.
Produces summary and analysis for a given transcript.

Usage:
    python llm_panel.py --transcript earnings_call.txt --ticker GPC --output results/

Environment variables required:
    OPENAI_API_KEY
    ANTHROPIC_API_KEY
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from V1 import generate_analysis_request, generate_summary_request

# Per-call hard timeout (seconds). Reasoning models can be slow; this caps stalls.
DEFAULT_CALL_TIMEOUT = float(os.environ.get("ARMOUR_CALL_TIMEOUT", "300"))
# Retry policy for transient API errors (rate limits, timeouts, connection drops)
MAX_RETRIES = int(os.environ.get("ARMOUR_MAX_RETRIES", "4"))
BASE_BACKOFF = float(os.environ.get("ARMOUR_BASE_BACKOFF", "2.0"))

# Resolve project root (one level up from src/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# ─── LLM Provider Configuration ─────────────────────────────────────────────

MODELS = {
    "gpt55": {
        "label": "GPT-5.5 Pro",
        "provider": "openai",
        "model_id": "gpt-5.5-pro-2026-04-23",
    },
    "opus47": {
        "label": "Claude Opus 4.7",
        "provider": "anthropic",
        "model_id": "claude-opus-4-7",
    },
    "o3": {
        "label": "OpenAI o3",
        "provider": "openai",
        "model_id": "o3",
    },
    "claude": {
        "label": "Claude Sonnet 4.6",
        "provider": "anthropic",
        "model_id": "claude-sonnet-4-6",
    },
    "gpt4o": {
        "label": "GPT-4o",
        "provider": "openai",
        "model_id": "gpt-4o",
    },
}


# ─── API Clients (cached at module level; safe to share across threads) ─────

@lru_cache(maxsize=1)
def _openai_client():
    from openai import OpenAI

    return OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=DEFAULT_CALL_TIMEOUT)


@lru_cache(maxsize=1)
def _anthropic_client():
    import anthropic

    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=DEFAULT_CALL_TIMEOUT)


def _is_transient_error(exc: BaseException) -> bool:
    """True for rate-limit / timeout / connection errors worth retrying."""
    name = type(exc).__name__
    transient = {
        "RateLimitError",
        "APITimeoutError",
        "APIConnectionError",
        "APIError",
        "InternalServerError",
        "ServiceUnavailableError",
        "OverloadedError",
        "Timeout",
        "ReadTimeout",
        "ConnectionError",
    }
    return name in transient


def _with_retries(fn, *args, **kwargs):
    """Run fn with exponential backoff on transient errors."""
    last: BaseException | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — providers raise many types
            last = exc
            if attempt >= MAX_RETRIES or not _is_transient_error(exc):
                raise
            sleep_s = BASE_BACKOFF * (2 ** attempt) + random.uniform(0, 1.0)
            print(f"    ⟳ transient error ({type(exc).__name__}); retry {attempt + 1}/{MAX_RETRIES} in {sleep_s:.1f}s")
            time.sleep(sleep_s)
    assert last is not None
    raise last



# ─── LLM Call Wrappers ──────────────────────────────────────────────────────

def _call_openai_raw(model_id: str, prompt: str, temperature: float = 0.0) -> str:
    """Single OpenAI API call. Routes to correct endpoint per model type."""
    client = _openai_client()
    is_reasoning = model_id.startswith(("o1", "o3", "o4"))
    is_responses_api = model_id.startswith("gpt-5")

    if is_responses_api:
        # GPT-5.5 Pro uses the Responses API
        response = client.responses.create(
            model=model_id,
            input=prompt,
        )
        # Extract text from output blocks (skip reasoning items with content=None)
        for item in response.output:
            if hasattr(item, "content") and item.content is not None:
                for block in item.content:
                    if hasattr(block, "text"):
                        return block.text.strip()
        raise ValueError(f"No text output in GPT-5.5 response: {response}")
    else:
        # Standard chat/completions for GPT-4o and reasoning models
        kwargs = {
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
        }
        if not is_reasoning:
            kwargs["temperature"] = temperature
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content.strip()


def _call_anthropic_raw(model_id: str, prompt: str, temperature: float = 0.0) -> str:
    """Single Anthropic API call. Extended-thinking models (opus-4.7+) don't support temperature."""
    client = _anthropic_client()
    is_thinking_model = "opus-4-7" in model_id or "opus-5" in model_id
    kwargs = {
        "model": model_id,
        "max_tokens": 16000 if is_thinking_model else 2048,
        "messages": [{"role": "user", "content": prompt}],
    }
    if not is_thinking_model:
        kwargs["temperature"] = temperature
    response = client.messages.create(**kwargs)
    # Handle thinking models which may return thinking blocks + text blocks
    for block in response.content:
        if hasattr(block, "text"):
            return block.text.strip()
    return response.content[0].text.strip()




def call_openai(model_id: str, prompt: str, temperature: float = 0.0) -> str:
    """Public OpenAI call with retry + backoff."""
    return _with_retries(_call_openai_raw, model_id, prompt, temperature)


def call_anthropic(model_id: str, prompt: str, temperature: float = 0.0) -> str:
    """Public Anthropic call with retry + backoff."""
    return _with_retries(_call_anthropic_raw, model_id, prompt, temperature)


def call_model(model_key: str, prompt: str, temperature: float = 0.0) -> str:
    """Dispatch to the correct provider with retry + backoff."""
    cfg = MODELS[model_key]
    provider = cfg["provider"]
    model_id = cfg["model_id"]

    try:
        if provider == "openai":
            return call_openai(model_id, prompt, temperature)
        elif provider == "anthropic":
            return call_anthropic(model_id, prompt, temperature)
        else:
            raise ValueError(f"Unknown provider: {provider}")
    except Exception as e:
        print(f"    ✗ Error calling {cfg['label']}: {e}")
        raise


# ─── Panel Orchestration ───────────────────────────────────────────────────

def generate_panel_outputs(
    transcript: str, ticker: str, output_dir: Path, dry_run: bool = False
) -> dict[str, Any]:
    """
    Generate summary and analysis for a transcript across active models.

    Returns:
        Dict with structure:
        {
            "ticker": str,
            "summary": {
                "model_key": {
                    "model_label": str,
                    "output": str,
                },
                ...
            },
            "analysis": {
                "model_key": {
                    "model_label": str,
                    "output": str,
                },
                ...
            },
        }
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    results = {
        "ticker": ticker,
        "summary": {},
        "analysis": {},
    }

    for model_key, model_cfg in MODELS.items():
        print(f"\n--- {ticker} | {model_cfg['label']} ---")

        # Summary
        print(f"  Summary:")
        if dry_run:
            summary_output = f"[DRY RUN] Summary placeholder for {model_cfg['label']}"
        else:
            summary_prompt = generate_summary_request(transcript)
            summary_output = call_model(model_key, summary_prompt)
            time.sleep(1)  # Rate limit buffer

        results["summary"][model_key] = {
            "model_label": model_cfg["label"],
            "output": summary_output,
        }

        # Save summary
        summary_file = output_dir / f"{ticker}_{model_key}_summary.txt"
        summary_file.write_text(summary_output, encoding="utf-8")
        print(f"    ✓ Saved: {summary_file.name}")

        # Analysis
        print(f"  Analysis:")
        if dry_run:
            analysis_output = f"[DRY RUN] Analysis placeholder for {model_cfg['label']}"
        else:
            analysis_prompt = generate_analysis_request(transcript)
            analysis_output = call_model(model_key, analysis_prompt)
            time.sleep(1)

        results["analysis"][model_key] = {
            "model_label": model_cfg["label"],
            "output": analysis_output,
        }

        # Save analysis
        analysis_file = output_dir / f"{ticker}_{model_key}_analysis.txt"
        analysis_file.write_text(analysis_output, encoding="utf-8")
        print(f"    ✓ Saved: {analysis_file.name}")

    return results


# ─── CLI Entry Point ───────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Project Armour — LLM Panel (Summary & Analysis Generation)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--transcript",
        required=True,
        help="Path to earnings call transcript (plain text)",
    )
    parser.add_argument(
        "--ticker",
        required=True,
        help="Ticker symbol (e.g., GPC, KEY, PRU)",
    )
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "results"),
        help="Output directory for generated texts (default: results/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without API calls (placeholder outputs only)",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        choices=list(MODELS.keys()),
        help="Limit to specific models. E.g. --models claude gpt4o",
    )

    args = parser.parse_args()

    # Validate transcript
    transcript_path = Path(args.transcript)
    if not transcript_path.exists():
        print(f"Error: Transcript not found: {args.transcript}")
        return

    transcript = transcript_path.read_text(encoding="utf-8")

    # Check API keys (unless dry run)
    if not args.dry_run:
        required_keys = {
            "gpt55": "OPENAI_API_KEY",
            "opus47": "ANTHROPIC_API_KEY",
            "o3": "OPENAI_API_KEY",
            "gpt4o": "OPENAI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
        }
        missing = [
            required_keys[k]
            for k in MODELS
            if not os.environ.get(required_keys.get(k, ""))
        ]
        if missing:
            print(f"Error: Missing API keys: {', '.join(missing)}")
            print("Set these as environment variables or in a .env file.")
            return

    # Optionally restrict models
    if args.models:
        filtered = {k: v for k, v in MODELS.items() if k in args.models}
        MODELS.clear()
        MODELS.update(filtered)
        print(f"Running against: {[MODELS[k]['label'] for k in MODELS]}\n")

    print(f"\n{'='*60}")
    print(f"LLM PANEL — {args.ticker.upper()}")
    print(f"Transcript: {args.transcript}")
    print(f"{'='*60}")

    # Generate all outputs
    results = generate_panel_outputs(
        transcript,
        ticker=args.ticker.upper(),
        output_dir=Path(args.output),
        dry_run=args.dry_run,
    )

    # Save summary JSON
    results_file = Path(args.output) / f"{args.ticker.upper()}_panel_results.json"
    results_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\n{'='*60}")
    print(f"Panel results saved: {results_file}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
