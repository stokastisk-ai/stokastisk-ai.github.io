# Stokastisk AI documentation site

Native Quarto website (since 2026-12). The Great Docs instructions in `.claude/skills/stokastisk-docs-maintain/SKILL.md` describe the
previous toolchain and are superseded for build, coverage and publish; its tooling limits (python3.13 + pip only; no venv, uv, Ruff,
conda; no torch, vLLM, CUDA or model downloads; never read `tokens.env`) still apply.

- Build and check: `python3.13 scripts/build_site.py [--sdk-repo ../Project-Stokastisk] && python3.13 scripts/check_site.py [--external]`
- Preview: `python3.13 -m http.server -d _site -b 127.0.0.1 8000`
- Sources: `website/` (pages), `data/` (capability matrix, evidence records, preserved URLs), SDK commit in `SOURCE.lock.json`.
- Never create a `/stokastisk/` path: it is the SDK repository's Pages site (package index).
- Every URL in `data/preserved-urls.txt` must keep resolving. Claims need an entry and evidence in `data/capabilities.json`.
- API prose for undocumented SDK objects: `website/api-notes*.yml` (never edit the SDK).
