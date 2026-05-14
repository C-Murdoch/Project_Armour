"""Tests for the evaluation reproducibility scripts.

No API keys, no network calls, no LLM inference required.
Tests read only from committed batch_results_v2/ audit artefacts.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "batch_results_v2"
EVAL_DIR = ROOT / "evaluation"


def _run(script: Path, extra: list[str] | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(script)] + (extra or [])
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )


class TestReproduceV04:
    def test_exits_zero(self):
        proc = _run(EVAL_DIR / "reproduce_v04.py")
        assert proc.returncode == 0, proc.stderr

    def test_pass_message_in_stdout(self):
        proc = _run(EVAL_DIR / "reproduce_v04.py")
        assert "PASS" in proc.stdout, (
            "Expected PASS confirmation in stdout.\nGot:\n" + proc.stdout
        )

    def test_writes_headline_csv(self):
        _run(EVAL_DIR / "reproduce_v04.py")
        assert (EVAL_DIR / "outputs" / "headline_model_summary.csv").exists()

    def test_writes_headline_md(self):
        _run(EVAL_DIR / "reproduce_v04.py")
        assert (EVAL_DIR / "outputs" / "headline_model_summary.md").exists()

    def test_writes_full_panel_csv(self):
        _run(EVAL_DIR / "reproduce_v04.py")
        assert (EVAL_DIR / "outputs" / "full_panel_claims.csv").exists()

    def test_headline_md_mentions_all_models(self):
        _run(EVAL_DIR / "reproduce_v04.py")
        md = (EVAL_DIR / "outputs" / "headline_model_summary.md").read_text(encoding="utf-8")
        for label in ("GPT-5.5 Pro", "OpenAI o3", "Claude Opus 4.7", "Claude Sonnet 4.6"):
            assert label in md, f"Expected '{label}' in headline_model_summary.md"

    def test_no_verify_flag_skips_check(self):
        proc = _run(EVAL_DIR / "reproduce_v04.py", ["--no-verify"])
        assert proc.returncode == 0, proc.stderr
        assert "PASS" not in proc.stdout


class TestBootstrapCI:
    def test_exits_zero_small_boot(self):
        proc = _run(EVAL_DIR / "bootstrap_ci.py", ["--n-boot", "50", "--no-verify"])
        assert proc.returncode == 0, proc.stderr

    def test_writes_ci_csv(self):
        _run(EVAL_DIR / "bootstrap_ci.py", ["--n-boot", "50", "--no-verify"])
        assert (EVAL_DIR / "outputs" / "bootstrap_confidence_intervals.csv").exists()

    def test_writes_balanced_subset_csv(self):
        _run(EVAL_DIR / "bootstrap_ci.py", ["--n-boot", "50", "--no-verify"])
        assert (EVAL_DIR / "outputs" / "balanced_subset_summary.csv").exists()

    def test_full_boot_matches_stored(self):
        """Full 5,000-draw bootstrap must reproduce stored whitepaper_stats_ci.json exactly."""
        proc = _run(EVAL_DIR / "bootstrap_ci.py")
        assert proc.returncode == 0, proc.stderr
        assert "PASS" in proc.stdout, (
            "Expected PASS confirmation in stdout.\nGot:\n" + proc.stdout
        )

    def test_matched_subset_has_13_tickers(self):
        proc = _run(EVAL_DIR / "bootstrap_ci.py", ["--n-boot", "50", "--no-verify"])
        assert proc.returncode == 0, proc.stderr
        assert "13 tickers" in proc.stdout, (
            "Expected '13 tickers' in stdout.\nGot:\n" + proc.stdout
        )
