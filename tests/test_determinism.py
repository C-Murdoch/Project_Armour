"""Determinism tests: identical input always produces identical output.

No API keys, no network calls, no LLM inference required.

These tests go beyond the smoke tests by comparing full structured output
across two independent pipeline runs, not just selected fields.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "evaluation"
EVAL_OUTPUTS = EVAL_DIR / "outputs"


def _subprocess(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )


def _run_demo(output_dir: Path) -> subprocess.CompletedProcess:
    return _subprocess(
        [sys.executable, "-m", "armour.cli", "demo",
         "--output-dir", str(output_dir)]
    )


def _run_reproduce() -> subprocess.CompletedProcess:
    return _subprocess(
        [sys.executable, str(EVAL_DIR / "reproduce_v04.py")]
    )


def _run_bootstrap(*extra: str) -> subprocess.CompletedProcess:
    return _subprocess(
        [sys.executable, str(EVAL_DIR / "bootstrap_ci.py"), *extra]
    )


# ---------------------------------------------------------------------------
# Demo JSON determinism
# ---------------------------------------------------------------------------

class TestDemoHTMLDeterminism:
    def test_demo_html_identical_across_two_runs(self, tmp_path):
        """HTML report is byte-identical across two runs.

        The old report.py called datetime.now() which broke this. The current
        renderer has no timestamp, no random IDs, and no machine-specific output,
        so the HTML must be byte-identical given the same input.
        """
        out1 = tmp_path / "run1"
        out2 = tmp_path / "run2"
        p1 = _run_demo(out1)
        p2 = _run_demo(out2)
        assert p1.returncode == 0, p1.stderr
        assert p2.returncode == 0, p2.stderr
        html1 = (out1 / "audit.html").read_text(encoding="utf-8")
        html2 = (out2 / "audit.html").read_text(encoding="utf-8")
        assert html1 == html2, (
            "Demo HTML differs between two runs -- report.py has non-deterministic output"
        )

    def test_demo_html_has_no_timestamp(self, tmp_path):
        """HTML must not contain a generated-at timestamp."""
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        import re
        # Match patterns like "2026-05-14 17:56 UTC" or "Generated 2026"
        timestamp_pattern = re.compile(
            r"Generated \d{4}|\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC"
        )
        assert not timestamp_pattern.search(html), (
            "HTML contains a timestamp, which breaks determinism"
        )


class TestDemoJSONDeterminism:
    def test_full_json_identical_across_two_runs(self, tmp_path):
        """Full audit JSON (claims + meta + source_facts) is identical across runs."""
        out1 = tmp_path / "run1"
        out2 = tmp_path / "run2"
        p1 = _run_demo(out1)
        p2 = _run_demo(out2)
        assert p1.returncode == 0, p1.stderr
        assert p2.returncode == 0, p2.stderr

        j1 = json.loads((out1 / "audit.json").read_text(encoding="utf-8"))
        j2 = json.loads((out2 / "audit.json").read_text(encoding="utf-8"))
        assert j1 == j2, "Demo JSON differs between two runs — pipeline is not deterministic"

    def test_claim_verdicts_stable(self, tmp_path):
        """Per-claim verdict list is identical across two runs."""
        out1 = tmp_path / "a"
        out2 = tmp_path / "b"
        _run_demo(out1)
        _run_demo(out2)
        v1 = [c["verdict"] for c in json.loads((out1 / "audit.json").read_text())["claims"]]
        v2 = [c["verdict"] for c in json.loads((out2 / "audit.json").read_text())["claims"]]
        assert v1 == v2

    def test_overall_score_stable(self, tmp_path):
        """Overall compliance score is identical across two runs."""
        out1 = tmp_path / "s1"
        out2 = tmp_path / "s2"
        _run_demo(out1)
        _run_demo(out2)
        s1 = json.loads((out1 / "audit.json").read_text())["meta"]["domain_scores"]["overall"]["score_pct"]
        s2 = json.loads((out2 / "audit.json").read_text())["meta"]["domain_scores"]["overall"]["score_pct"]
        assert s1 == s2


# ---------------------------------------------------------------------------
# reproduce_v04.py output determinism
# ---------------------------------------------------------------------------

class TestReproduceV04Determinism:
    def test_headline_csv_identical_across_two_runs(self):
        """headline_model_summary.csv is byte-for-byte identical across two runs."""
        _run_reproduce()
        csv1 = (EVAL_OUTPUTS / "headline_model_summary.csv").read_text(encoding="utf-8")
        _run_reproduce()
        csv2 = (EVAL_OUTPUTS / "headline_model_summary.csv").read_text(encoding="utf-8")
        assert csv1 == csv2, "headline_model_summary.csv content differs between runs"

    def test_headline_md_identical_across_two_runs(self):
        """headline_model_summary.md is byte-for-byte identical across two runs."""
        _run_reproduce()
        md1 = (EVAL_OUTPUTS / "headline_model_summary.md").read_text(encoding="utf-8")
        _run_reproduce()
        md2 = (EVAL_OUTPUTS / "headline_model_summary.md").read_text(encoding="utf-8")
        assert md1 == md2, "headline_model_summary.md content differs between runs"

    def test_full_panel_csv_row_count_stable(self):
        """full_panel_claims.csv has the same number of rows across runs."""
        _run_reproduce()
        rows1 = (EVAL_OUTPUTS / "full_panel_claims.csv").read_text(encoding="utf-8").splitlines()
        _run_reproduce()
        rows2 = (EVAL_OUTPUTS / "full_panel_claims.csv").read_text(encoding="utf-8").splitlines()
        assert len(rows1) == len(rows2)
        assert rows1[0] == rows2[0], "CSV header changed between runs"


# ---------------------------------------------------------------------------
# bootstrap_ci.py output determinism
# ---------------------------------------------------------------------------

class TestBootstrapDeterminism:
    def test_ci_lines_identical_same_seed(self):
        """Same seed and draw count produces identical CI output lines."""
        p1 = _run_bootstrap("--n-boot", "200", "--seed", "99")
        p2 = _run_bootstrap("--n-boot", "200", "--seed", "99")
        assert p1.returncode == 0, p1.stderr
        assert p2.returncode == 0, p2.stderr

        def ci_lines(stdout: str) -> list[str]:
            return [l.strip() for l in stdout.splitlines() if "[" in l and "%" in l]

        lines1 = ci_lines(p1.stdout)
        lines2 = ci_lines(p2.stdout)
        assert lines1, "No CI lines found in bootstrap output"
        assert lines1 == lines2, "Bootstrap CI output differs between two runs with the same seed"

    def test_different_seeds_produce_different_cis(self):
        """Different seeds produce different CI bounds (sanity check on RNG isolation)."""
        p1 = _run_bootstrap("--n-boot", "500", "--seed", "111")
        p2 = _run_bootstrap("--n-boot", "500", "--seed", "222")

        def ci_lines(stdout: str) -> list[str]:
            return [l.strip() for l in stdout.splitlines() if "[" in l and "%" in l]

        lines1 = ci_lines(p1.stdout)
        lines2 = ci_lines(p2.stdout)
        assert lines1 != lines2, "Different seeds produced identical CIs — RNG may not be seeded per-call"

    def test_draws_flag_alias_works(self):
        """--draws N is accepted as an alias for --n-boot N."""
        proc = _run_bootstrap("--draws", "50")
        assert proc.returncode == 0, proc.stderr
        assert "Cells loaded" in proc.stdout
