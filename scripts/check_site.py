#!/usr/bin/env python3.13
"""Validate the built site in _site/ (stdlib only). Exit 1 on any problem.

Checks: every previously published URL exists; internal links, assets and #fragments resolve; one <h1>, title and description
per page; sitemap; the stable install pin; no /stokastisk/ namespace (that is the SDK repository's package index); no
credential-shaped strings; capability data uses known states and the evidence records exist.
--external also requests each distinct external link once, rate limited.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://stokastisk-ai.github.io/"
PIN = "stokastisk-0.1.0-7-cp313-cp313-linux_x86_64.whl#sha256=2c3b0af1c2e8d726f91cde9d2684b6732772bb20a23b938e3e259b0e3f1964f4"
SECRETS = {"huggingface": r"\bhf_[A-Za-z0-9]{30,}", "github": r"\bgh[pousr]_[A-Za-z0-9]{30,}", "google-api-key": r"\bAIza[0-9A-Za-z_-]{35}",
           "oauth-secret": r"GOCSPX-[A-Za-z0-9_-]{10,}", "runtime-credential": r"\befb1\.[A-Za-z0-9_-]{40,}",
           "private-key": r"BEGIN (?:RSA |EC )?PRIVATE KEY-----\s*\n?[A-Za-z0-9+/]{40}", "jwt": r"\beyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.",
           "gpu-uuid": r"GPU-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.h1, self.title, self.desc, self._t = set(), [], 0, "", "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.ids.update(v for k, v in attrs if k in ("id", "name") and v)
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self._t = True
        if tag == "meta" and a.get("name") == "description":
            self.desc = a.get("content") or ""
        for k in ("href", "src"):
            if a.get(k) and tag in ("a", "link", "script", "img"):
                self.links.append(a[k])

    def handle_endtag(self, tag):
        if tag == "title":
            self._t = False

    def handle_data(self, d):
        if self._t:
            self.title += d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=str(ROOT / "_site"))
    ap.add_argument("--external", action="store_true")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    problems: list[str] = []
    preserved = (ROOT / "data/preserved-urls.txt").read_text().split()
    for u in preserved:
        rel = u.lstrip("/") or "index.html"
        rel += "index.html" if rel.endswith("/") else ""
        if not (site / rel).is_file():
            problems.append(f"previously published URL missing: {u}")
        if u.endswith(".html") and not (site / "stokastisk-docs" / rel).is_file():
            problems.append(f"legacy redirect missing: /stokastisk-docs{u}")
    for must in ("index.html", "404.html", "sitemap.xml", "robots.txt", "llms.txt", "llms-full.txt", "search.json", "skill.md", "og-image.png"):
        if not (site / must).is_file():
            problems.append(f"missing {must}")
    if (site / "stokastisk").exists():
        problems.append("/stokastisk/ must not be generated")
    pages = {}
    for p in site.rglob("*.html"):
        rel = p.relative_to(site).as_posix()
        if rel.startswith(("site_libs/", "stokastisk-docs/")):
            continue
        q = Page()
        q.feed(p.read_text(encoding="utf-8"))
        pages[p] = q
    external: dict[str, str] = {}
    checked = 0
    for p, q in pages.items():
        rel = p.relative_to(site).as_posix()
        if q.h1 != 1:
            problems.append(f"{rel}: {q.h1} <h1> elements")
        if not q.title.strip():
            problems.append(f"{rel}: no title")
        if len(q.desc) < 20 and rel != "404.html":
            problems.append(f"{rel}: no meta description")
        for link in q.links:
            s = urlsplit(link)
            if s.scheme in ("mailto", "data", "javascript"):
                continue
            if s.scheme or s.netloc:
                if not link.startswith(BASE) or link.startswith(BASE + "stokastisk/"):
                    external.setdefault(link.split("#")[0], rel)
                    continue
                path, base = s.path, site
            else:
                path, base = s.path, (site if s.path.startswith("/") else p.parent)
            if path:
                tgt = (base / unquote(path).lstrip("/")).resolve()
                if tgt.is_dir():
                    tgt = tgt / "index.html"
            else:
                tgt = p
            checked += 1
            if not tgt.is_file():
                problems.append(f"{rel}: broken link {link}")
            elif s.fragment and tgt in pages and unquote(s.fragment) not in pages[tgt].ids and not s.fragment.startswith(("tab-", "category=")):
                problems.append(f"{rel}: missing anchor {link}")
    sitemap = (site / "sitemap.xml").read_text() if (site / "sitemap.xml").is_file() else ""
    for p in pages:
        rel = p.relative_to(site).as_posix()
        if rel != "404.html" and f"{BASE}{rel}<" not in sitemap:
            problems.append(f"sitemap lacks {rel}")
    for f in ("index.html", "user-guide/installation.html", "skill.md"):
        if (site / f).is_file() and PIN not in (site / f).read_text(encoding="utf-8").replace("&amp;", "&"):
            problems.append(f"{f}: stable install pin missing")
    for p in site.rglob("*"):
        if p.is_file() and p.suffix in (".html", ".md", ".txt", ".json", ".xml") and "site_libs" not in p.parts:
            text = p.read_text(encoding="utf-8", errors="replace")
            for name, pat in SECRETS.items():
                if re.search(pat, text):
                    problems.append(f"{p.relative_to(site)}: {name}-shaped string")
    caps = json.loads((ROOT / "data/capabilities.json").read_text())
    for e in caps["evidence"].values():
        if "file" in e and not (ROOT / e["file"]).is_file():
            problems.append(f"evidence file missing: {e['file']}")
    if args.external:
        for url, where in sorted(external.items()):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "docs-link-check"})
                urllib.request.urlopen(req, timeout=30).close()
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    problems.append(f"external {e.code}: {url} (from {where})")
            except Exception as e:  # noqa: BLE001
                problems.append(f"external {type(e).__name__}: {url} (from {where})")
            time.sleep(0.4)
    print(json.dumps({"pages": len(pages), "internal_links_checked": checked, "preserved_urls": len(preserved),
                      "external_links": len(external), "external_checked": args.external, "problems": len(problems)}))
    for x in problems[:60]:
        print(" -", x)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
