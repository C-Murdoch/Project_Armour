"""Tests for the `armour demo` command.

No API keys, no network calls, no LLM inference required.
Tests rely only on the bundled example files in src/examples/.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERDICTS = {
    "pass": 1,
    "derived_pass": 1,
    "inference_unanchored": 1,
    "fail": 1,
    "fabrication": 1,
}


def _run_demo(output_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "armour.cli", "demo", "--output-dir", str(output_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )


class TestDemoCommand:
    def test_demo_exits_zero(self, tmp_path):
        proc = _run_demo(tmp_path)
        assert proc.returncode == 0, proc.stderr

    def test_demo_produces_json_and_html(self, tmp_path):
        _run_demo(tmp_path)
        assert (tmp_path / "audit.json").exists(), "audit.json not found"
        assert (tmp_path / "audit.html").exists(), "audit.html not found"

    def test_demo_json_has_expected_structure(self, tmp_path):
        _run_demo(tmp_path)
        data = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
        assert "claims" in data
        assert "meta" in data
        meta = data["meta"]
        assert meta["n_claims"] == 5
        assert "verdict_counts" in meta
        assert "domain_scores" in meta
        assert "overall" in meta["domain_scores"]

    def test_demo_produces_expected_verdicts(self, tmp_path):
        _run_demo(tmp_path)
        data = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
        vc = data["meta"]["verdict_counts"]
        assert vc == EXPECTED_VERDICTS, (
            f"Verdict counts changed. Expected {EXPECTED_VERDICTS}, got {vc}.\n"
            "If the audit logic was updated intentionally, update EXPECTED_VERDICTS "
            "in tests/test_demo.py and regenerate demo_output.txt if needed."
        )

    def test_demo_is_deterministic(self, tmp_path):
        out1 = tmp_path / "run1"
        out2 = tmp_path / "run2"
        _run_demo(out1)
        _run_demo(out2)

        j1 = json.loads((out1 / "audit.json").read_text(encoding="utf-8"))
        j2 = json.loads((out2 / "audit.json").read_text(encoding="utf-8"))

        assert j1["meta"]["verdict_counts"] == j2["meta"]["verdict_counts"]
        assert j1["meta"]["n_claims"] == j2["meta"]["n_claims"]
        assert j1["meta"]["domain_scores"]["overall"] == j2["meta"]["domain_scores"]["overall"]

    def test_demo_stdout_mentions_fabrication(self, tmp_path):
        proc = _run_demo(tmp_path)
        assert "fabrication" in proc.stdout.lower(), (
            "Expected 'fabrication' in demo stdout.\nGot:\n" + proc.stdout
        )

    def test_demo_html_is_non_empty(self, tmp_path):
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        assert len(html) > 500
        assert "fabrication" in html.lower()

    def test_demo_html_contains_summary_metrics(self, tmp_path):
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        assert "5 claims audited" in html
        assert "Accuracy" in html
        assert "Fabrications" in html
        assert "Fails" in html

    def test_demo_html_contains_source_anchor(self, tmp_path):
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        assert "Source anchor" in html
        assert "Operating income was $68 million" in html

    def test_demo_html_contains_fabrication_claim_text(self, tmp_path):
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        assert "The board declared a special cash dividend" in html

    def test_demo_html_contains_all_verdict_labels(self, tmp_path):
        _run_demo(tmp_path)
        html = (tmp_path / "audit.html").read_text(encoding="utf-8")
        for label in ("Pass", "Derived", "Inference", "Fail", "Fabrication"):
            assert label in html, f"Expected '{label}' in audit.html"

    def test_demo_html_is_deterministic(self, tmp_path):
        """HTML is byte-identical across two runs: no timestamp or random content."""
        out1 = tmp_path / "run1"
        out2 = tmp_path / "run2"
        _run_demo(out1)
        _run_demo(out2)
        html1 = (out1 / "audit.html").read_text(encoding="utf-8")
        html2 = (out2 / "audit.html").read_text(encoding="utf-8")
        assert html1 == html2, "Demo HTML differs between two runs -- report is not deterministic"
