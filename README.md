# stokastisk-ai.github.io

Source of <https://stokastisk-ai.github.io/>: the documentation of Stokastisk (GPU inference SDK), Enigma (console) and their Firebase infrastructure. Native [Quarto](https://quarto.org) 1.11.9.

```bash
python3.13 -m pip install --user -r requirements-docs.txt
python3.13 scripts/build_site.py                 # or --sdk-repo ../Project-Stokastisk
python3.13 scripts/check_site.py --external
python3.13 -m http.server -d _site -b 127.0.0.1 8000
```

## Publishing and rollback

Pages source: GitHub Actions workflow `docs` (`build_type: workflow`, branch `main`; recorded 2026-12-05). Merging to `main` publishes.
Rollback: revert the merge on `main` (or re-run the `docs` workflow of commit `426dc82`, the last Great Docs site).
