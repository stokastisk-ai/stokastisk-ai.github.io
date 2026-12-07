#!/usr/bin/env python3.13
"""Build the Stokastisk AI documentation: a native Quarto website.

Inputs: website/ (hand-written .qmd), data/ (capability matrix, evidence records, preserved URLs) and the SDK source at the
immutable commit in SOURCE.lock.json. The SDK is only read (ast and file copy); nothing from stokastisk, vLLM or CUDA is imported.
Everything generated is written into a temporary staging directory; the finished site is copied to _site/.

    python3.13 scripts/build_site.py [--sdk-repo ../Project-Stokastisk]
    python3.13 scripts/check_site.py
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_model import build_model, load_notes  # noqa: E402
import gen_api_details  # noqa: E402
import gen_pages  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://stokastisk-ai.github.io/"
SDK_URL = "https://github.com/stokastisk-ai/stokastisk"


def run(*cmd: str, **kw) -> str:
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw).stdout.strip()


def fetch_sdk(repo: str | None, rev: str, out: Path) -> None:
    out.mkdir(parents=True)
    if repo and Path(repo).is_dir():
        data = subprocess.run(["git", "-C", repo, "archive", rev], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(out)], input=data, check=True)
        return
    run("git", "init", "-q", str(out))
    run("git", "-C", str(out), "fetch", "-q", "--depth", "1", repo or SDK_URL, rev)
    run("git", "-C", str(out), "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
    if run("git", "-C", str(out), "rev-parse", "HEAD") != rev:
        sys.exit("fetched revision differs from SOURCE.lock.json")


def front_matter(text: str) -> tuple[dict, str]:
    import yaml
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    return (yaml.safe_load(m.group(1)) or {}, text[m.end():]) if m else ({}, text)


def markdown_copy(page: Path) -> str:
    meta, body = front_matter(page.read_text(encoding="utf-8"))
    body = re.sub(r"\{\{< include (\S+) >\}\}", lambda m: (page.parent / m.group(1)).read_text(encoding="utf-8"), body)
    body = re.sub(r"```\{=html\}\n.*?\n```\n", "", body, flags=re.S)          # inline charts; the table beside them carries the data
    return f"# {meta.get('title', page.stem)}\n\n{body.strip()}\n"


def agent_files(site_src: Path, out: Path) -> None:
    """Markdown twin of every page, llms.txt and llms-full.txt (published by the previous site, kept)."""
    pages = sorted(p for p in site_src.rglob("*.qmd") if p.name != "404.qmd" and not p.name.startswith("_"))
    full, index = [], {}
    for p in pages:
        rel = p.relative_to(site_src).with_suffix("")
        text = markdown_copy(p)
        (out / f"{rel}.md").parent.mkdir(parents=True, exist_ok=True)
        (out / f"{rel}.md").write_text(text, encoding="utf-8")
        meta, _ = front_matter(p.read_text(encoding="utf-8"))
        section = rel.parts[0] if len(rel.parts) > 1 else "site"
        index.setdefault(section, []).append(f"- [{meta.get('title', rel.name)}]({BASE}{rel.as_posix()}.html): {meta.get('description', '')}")
        full.append(f"<!-- {BASE}{rel.as_posix()}.html -->\n\n{text}")
    head = ("# Stokastisk AI\n\n> Stokastisk: Python 3.13 SDK around a bundled vLLM 0.25.1 for Kaggle's dual Tesla T4 (SM75, CUDA 13.0). "
            "Enigma: its Firebase-based console. Current recommended wheel: 0.1.0 build 7; its Kaggle evidence comes from the runtime equivalent 0.1.0-7rc1.\n")
    (out / "llms.txt").write_text(head + "".join(f"\n## {s}\n\n" + "\n".join(v) + "\n" for s, v in sorted(index.items())), encoding="utf-8")
    (out / "llms-full.txt").write_text(head + "\n" + "\n---\n\n".join(full), encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n\nLlms-txt: {BASE}llms.txt\nLlms-txt: {BASE}llms-full.txt\n")
    shutil.copy2(site_src / "skill.md", out / "skill.md")


def legacy_redirects(out: Path) -> int:
    """The site once lived under /stokastisk-docs/. GitHub Pages cannot send 301s: one tiny redirect page per page.
    /stokastisk/ belongs to the SDK repository's own Pages site (package index) and is never generated here."""
    if (out / "stokastisk").exists():
        sys.exit("refusing: /stokastisk/ belongs to the SDK repository (package index)")
    n = 0
    for p in sorted(out.rglob("*.html")):
        rel = p.relative_to(out).as_posix()
        if rel.startswith(("site_libs/", "stokastisk-docs/")) or rel == "404.html":
            continue
        target = BASE + ("" if rel == "index.html" else rel)
        dst = out / "stokastisk-docs" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved: Stokastisk documentation</title>'
                       f'<link rel="canonical" href="{target}"><meta http-equiv="refresh" content="0; url={target}">'
                       f'<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
                       f'<body><p>This page moved to <a href="{html.escape(target)}">{html.escape(target)}</a>.</p></body></html>\n')
        n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sdk-repo", help="local SDK checkout (git archive of the locked commit) instead of a clone")
    args = ap.parse_args()
    lock = json.loads((ROOT / "SOURCE.lock.json").read_text())
    rev = lock["sdk"]["commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", rev):
        sys.exit("SOURCE.lock.json sdk.commit must be a full commit SHA")
    quarto = shutil.which("quarto") or str(Path.home() / f".local/opt/quarto-{lock['quarto']['version']}/bin/quarto")
    got = run(quarto, "--version")
    if got != lock["quarto"]["version"]:
        sys.exit(f"Quarto {lock['quarto']['version']} required, found {got}")
    with tempfile.TemporaryDirectory(prefix="stokastisk-docs-") as tmp:
        sdk, site = Path(tmp) / "sdk", Path(tmp) / "site"
        fetch_sdk(args.sdk_repo, rev, sdk)
        shutil.copytree(ROOT / "website", site, ignore=shutil.ignore_patterns("_site", ".quarto", "__pycache__"))
        gen_api_details.generate(sdk, site, rev)
        gen_pages.generate(ROOT, sdk, site, rev, build_model(sdk / "sdk" / "stokastisk"), load_notes(site / "api-notes.yml"))
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        (site / "data" / "evidence").mkdir(parents=True)                       # so Quarto sees the linked files
        shutil.copytree(ROOT / "data" / "evidence", site / "data" / "evidence", dirs_exist_ok=True)
        shutil.copy2(ROOT / "data" / "capabilities.json", site / "data" / "capabilities.json")
        subprocess.run([quarto, "render", str(site)], check=True, env=env)
        out = site / "_site"
        shutil.copytree(ROOT / "data" / "evidence", out / "data" / "evidence", dirs_exist_ok=True)
        shutil.copy2(ROOT / "data" / "capabilities.json", out / "data" / "capabilities.json")
        agent_files(site, out)
        shutil.copy2(site / "assets" / "og-image.png", out / "og-image.png")
        print(f"legacy redirect pages: {legacy_redirects(out)}")
        shutil.rmtree(ROOT / "_site", ignore_errors=True)
        shutil.copytree(out, ROOT / "_site")
    print(f"site ready: {ROOT / '_site'} (SDK {rev[:12]})")


if __name__ == "__main__":
    main()
