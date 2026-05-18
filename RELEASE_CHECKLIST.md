# Release checklist — Project Armour v0.4.0

Run through this list in order before tagging.

---

## 1. Install and smoke test

```bash
pip install -e ".[dev]"
armour --help
```

Expected: help text prints, exit 0.

---

## 2. Zero-key demo

```bash
armour demo
```

Expected output:
- 5 claims
- Verdict breakdown: 1 pass, 1 derived_pass, 1 inference_unanchored, 1 fail, 1 fabrication
- `demo_output/audit.json` written
- `demo_output/audit.html` written

Open `demo_output/audit.html` in a browser and confirm the per-claim ledger renders, the filter bar is functional, and "fabrication" appears in the summary.

---

## 3. Evaluation reproduction

```bash
python evaluation/reproduce_v04.py
```

Expected last line: `  PASS  all headline numbers match stored artefact exactly`

```bash
python evaluation/bootstrap_ci.py
```

Expected last line: `  PASS  all CIs match stored artefact exactly`

---

## 4. Full test suite

```bash
pytest
```

Expected: **44 passed**, 0 failed, 0 errors.

---

## 5. CI check

Confirm the GitHub Actions badge is green:
`https://github.com/C-Murdoch/projectarmour/actions/workflows/ci.yml`

The CI runs on Python 3.10 and 3.11. Both matrix legs must be green.

---

## 6. Secret scan

Confirm no API keys or secrets are staged:

```bash
git status
git diff --cached
```

Check that:
- `.env` is NOT tracked (it is in `.gitignore`)
- `.env.example` IS tracked and contains only placeholder values (`sk-...`, `sk-ant-...`)
- No `OPENAI_API_KEY=sk-...` with real values anywhere in tracked files
- No `ANTHROPIC_API_KEY=sk-ant-...` with real values anywhere in tracked files

If in doubt:

```bash
git log --all --full-history -- .env
grep -r "sk-[a-zA-Z0-9]" --include="*.py" --include="*.md" --include="*.txt" .
```

---

## 7. API key rotation reminder

If any API keys were used during this release cycle and may have been accidentally exposed at any point, rotate them before tagging:

- OpenAI: `https://platform.openai.com/api-keys`
- Anthropic: `https://console.anthropic.com/settings/keys`

---

## 8. Version consistency check

Confirm the following all reference v0.4 or v0.4.0:

- [ ] `pyproject.toml`: `version = "0.4.0"`
- [ ] `README.md`: badges and headline section say `v0.4`
- [ ] `WHITEPAPER.md`: header says `v0.4 · May 2026`, auditor line says `v0.4`
- [ ] `distribution/landing_page.html`: footer says `v0.4`
- [ ] `distribution/release_notes_v0.4.0.md`: exists and is current

---

## 9. Tag and push

Only run this when all items above are checked:

```bash
git add -A
git commit -m "Release v0.4.0"
git tag -a v0.4.0 -m "Project Armour v0.4.0"
git push origin main
git push origin v0.4.0
```

---

## 10. GitHub release

After pushing the tag, create a GitHub release:

1. Go to `https://github.com/C-Murdoch/projectarmour/releases/new`
2. Select tag `v0.4.0`
3. Title: `Project Armour v0.4.0`
4. Body: copy from `distribution/release_notes_v0.4.0.md`
5. Attach no binaries (pure Python, users install via `pip install`)
6. Publish

---

## Post-release

- [ ] Confirm CI passes on the tagged commit
- [ ] Confirm `pip install git+https://github.com/C-Murdoch/projectarmour.git` works
- [ ] Update LinkedIn post draft if numbers or framing changed
- [ ] Share `distribution/landing_page.html` as a static page if hosting

---

## Notes

- `demo_output/` is in `.gitignore` and must not be committed
- `batch_results_v2/` is committed intentionally as evaluation evidence
- The `archive/` directory contains earlier prototype versions and is not part of the release
