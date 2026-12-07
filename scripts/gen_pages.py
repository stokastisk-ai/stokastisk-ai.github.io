"""Pages generated from the pinned SDK source and from data/: API reference, feature matrix, module index, changelog,
licence, capability matrix and the benchmark page."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import yaml

from gen_api_details import clean_doc, render_entry

SDK_URL = "https://github.com/stokastisk-ai/stokastisk"
GUIDE_LINKS = {
    "getting-started.md": "installation.qmd", "configuration.md": "configuration.qmd", "engine.md": "engine.qmd",
    "structured-output.md": "structured-output.qmd", "server.md": "openai-server.qmd", "multi-gpu.md": "parallelism.qmd",
    "diagnostics.md": "diagnostics-compatibility.qmd", "errors.md": "errors-troubleshooting.qmd",
    "troubleshooting.md": "errors-troubleshooting.qmd", "feature-matrix.md": "feature-matrix.qmd",
    "advanced.md": "telemetry-benchmarking.qmd", "api-reference.md": "module-index.qmd",
}
STATES = ("PASS", "FAIL", "BLOCKED", "NOT_TESTED", "EXPERIMENTAL", "HISTORICAL")


def page(path: Path, title: str, description: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntitle: {json.dumps(title)}\ndescription: {json.dumps(description)}\n---\n\n{body.strip()}\n", encoding="utf-8")


def rewrite_links(text: str, rev: str, guide: bool) -> str:
    def repl(m: re.Match) -> str:
        label, target = m.group(1), m.group(2)
        base, _, frag = target.partition("#")
        if re.match(r"^(https?:|mailto:|#)", target):
            return m.group(0)
        name = base.rsplit("/", 1)[-1]
        if guide and name in GUIDE_LINKS:
            return f"[{label}]({GUIDE_LINKS[name]}{'#' + frag if frag else ''})"
        rel = re.sub(r"^(\.\./|\./)+", "", base)
        if guide and rel in ("KAGGLE_ACCEPTANCE.md", "docs/KAGGLE_ACCEPTANCE.md"):
            return f"[{label}](kaggle-examples.qmd)"
        if guide and rel in ("PRODUCTION_READINESS.md", "docs/PRODUCTION_READINESS.md"):
            return f"[{label}](production-limitations.qmd)"
        return f"[{label}]({SDK_URL}/blob/{rev}/{rel}{'#' + frag if frag else ''})"
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl, text)


# ------------------------------------------------------------------ API reference (published /reference/<name>.html URLs)
def exports(pkg: Path) -> dict[str, str]:
    """'stokastisk.X' re-exported by a package __init__ -> defining dotted name."""
    import ast
    out = {}
    for init in pkg.rglob("__init__.py"):
        mod = ".".join(("stokastisk",) + init.parent.relative_to(pkg).parts)
        for n in ast.parse(init.read_text(encoding="utf-8")).body:
            if isinstance(n, ast.ImportFrom):
                base = n.module or ""
                if n.level:
                    parts = mod.split(".")[: len(mod.split(".")) - (n.level - 1)]
                    base = ".".join(parts + ([base] if base else []))
                for a in n.names:
                    out[f"{mod}.{a.asname or a.name}"] = f"{base}.{a.name}"
    return out


def resolve(name: str, model: dict, alias: dict, pkg: Path) -> tuple[str, str] | None:
    """-> ('object', key) or ('module', dotted)."""
    key = name if name.startswith("stokastisk.") else f"stokastisk.{name}"
    for _ in range(6):
        if key in model and model[key]["kind"] != "module":
            return "object", key
        rel = pkg.joinpath(*key.split(".")[1:])
        if rel.with_suffix(".py").is_file() or (rel / "__init__.py").is_file():
            return "module", key
        if key in alias:
            key = alias[key]
            continue
        head, _, tail = key.rpartition(".")            # method of a re-exported class
        if head in alias:
            key = f"{alias[head]}.{tail}"
            continue
        return None
    return None


def reference(root: Path, sdk: Path, site: Path, rev: str, model: dict, notes: dict) -> None:
    pkg = sdk / "sdk" / "stokastisk"
    alias = exports(pkg)
    names = [m.group(1) for line in (root / "data/preserved-urls.txt").read_text().split()
             if (m := re.fullmatch(r"/reference/(.+)\.html", line))]
    missing = []
    for name in names:
        hit = resolve(name, model, alias, pkg)
        if hit is None:
            missing.append(name)
            continue
        kind, key = hit
        if kind == "object":
            e = model[key]
            body = render_entry(key, e, notes.get(key), rev, 2)
            for mk, me in model.items():
                if mk.startswith(key + ".") and me["kind"] in ("method", "property"):
                    body += render_entry(mk, me, notes.get(mk), rev, 3)
            desc = f"API reference for {name}, a Stokastisk {e['kind']} in {e['module']}: signature, parameters and source link."
        else:
            doc = clean_doc(model.get(key, {}).get("doc", ""))
            members = [k for k, e in model.items() if e["kind"] in ("class", "function", "const") and (e["module"] == key or e["module"].startswith(key + "."))]
            body = [doc, ""]
            for k in members:
                body += render_entry(k, model[k], notes.get(k), rev, 2)
                for mk, me in model.items():
                    if mk.startswith(k + ".") and me["kind"] in ("method", "property"):
                        body += render_entry(mk, me, notes.get(mk), rev, 3)
            desc = f"API reference for the {key} module of the Stokastisk SDK: public classes, functions and constants."
        # related links produced for the API detail pages live one directory over
        text = re.sub(r"\]\((api-[a-z-]+)\.qmd#", r"](../user-guide/\1.qmd#", "\n".join(body))
        page(site / "reference" / f"{name}.qmd", name, desc, text)
    if missing:
        raise SystemExit(f"published reference pages that no longer resolve: {missing}")
    groups = yaml.safe_load((root / "data/reference-groups.yml").read_text())
    out = ["Generated from the pinned SDK source by static analysis. Narrative detail: [API map](../user-guide/api-map.qmd).", ""]
    listed = set()
    for g in groups:
        out += [f"## {g['title']}", "", g.get("desc", ""), ""]
        for c in g["contents"]:
            for n in [x for x in names if x == c or x.startswith(c + ".")]:
                if n not in listed:
                    listed.add(n)
                    out.append(f"- [`{n}`]({n}.qmd)")
        out.append("")
    rest = [n for n in names if n not in listed]
    if rest:
        out += ["## Other", ""] + [f"- [`{n}`]({n}.qmd)" for n in rest]
    page(site / "reference" / "index.qmd", "API reference", "Index of the Stokastisk Python SDK API reference.", "\n".join(out))


# ------------------------------------------------------------------ evidence
def matrix(root: Path, site: Path) -> None:
    data = json.loads((root / "data/capabilities.json").read_text())
    out = []
    for group in dict.fromkeys(r["group"] for r in data["capabilities"]):
        out += [f"### {group}", "", "| Capability | Artifact | State | Evidence | Note |", "|---|---|---|---|---|"]
        for r in (x for x in data["capabilities"] if x["group"] == group):
            if r["state"] not in STATES:
                raise SystemExit(f"unknown state {r['state']}")
            ev = data["evidence"][r["evidence"]] if r["evidence"] else None
            if r["state"] not in ("NOT_TESTED",) and not ev:
                raise SystemExit(f"{r['capability']}: {r['state']} needs evidence")
            link = f"[{ev['date']}]({ev['page'].replace('.html', '.qmd')})" if ev else "none"
            out.append(f"| {r['capability']} | {r['artifact']} | [{r['state']}]{{.state}} | {link} | {r['note']} |")
        out.append("")
    (site / "evidence" / "_matrix.md").write_text("\n".join(out), encoding="utf-8")


def bar_chart(title: str, unit: str, rows: list[tuple[str, float]], fmt: str) -> str:
    """One measure, one hue, values labelled at the bar end; the table on the page is the accessible twin."""
    top = max(v for _, v in rows)
    parts = [f'<figure class="viz-root"><figcaption>{html.escape(title)} ({html.escape(unit)})</figcaption>',
             f'<svg viewBox="0 0 360 {len(rows) * 34 + 8}" role="img" aria-label="{html.escape(title)}: ' +
             html.escape(", ".join(f"{n} {fmt.format(v)} {unit}" for n, v in rows)) + '">']
    for i, (n, v) in enumerate(rows):
        y, w = 8 + i * 34, 190 * v / top
        parts.append(f'<g><title>{html.escape(n)}: {fmt.format(v)} {html.escape(unit)}</title><text x="0" y="{y + 15}">{html.escape(n)}</text>'
                     f'<path d="M110 {y}h{w - 4:.1f}q4 0 4 4v12q0 4 -4 4h-{w - 4:.1f}z" style="fill:var(--series-1)"/>'
                     f'<text x="{118 + w:.1f}" y="{y + 15}">{fmt.format(v)}</text></g>')
    parts.append(f'<line x1="110" y1="2" x2="110" y2="{len(rows) * 34 + 4}"/></svg></figure>')
    return "```{=html}\n" + "".join(parts) + "\n```\n"


def benchmarks(root: Path, site: Path) -> None:
    d = json.loads((root / "data/evidence/candidate-7rc1-2026-12-04.json").read_text())
    modes = [("TP1", "TP=1 / PP=1", 1), ("TP2", "TP=2 / PP=1", 2), ("PP2", "TP=1 / PP=2", 2)]
    m = d["modes"]
    seq = {k: m[k]["benchmark"]["sequential"] for k, _, _ in modes}
    con = {k: m[k]["benchmark"]["concurrent"]["aggregate_output_tokens_per_s"] for k, _, _ in modes}
    if any(m[k]["benchmark"]["recomputed"]["mismatches"] for k, _, _ in modes):
        raise SystemExit("evidence record has benchmark recomputation mismatches")
    row = lambda label, f: f"| {label} | " + " | ".join(f(k, g) for k, _, g in modes) + " |"
    table = ["| Metric | " + " | ".join(t for _, t, _ in modes) + " |", "|---|" + "---:|" * 3,
             row("Cold start, s (one sample)", lambda k, g: f"{m[k]['cold_start_s']:.1f}"),
             row("TTFT p50, ms", lambda k, g: f"{seq[k]['ttft_s']['p50'] * 1000:.1f}"),
             row("End-to-end p50, ms", lambda k, g: f"{seq[k]['e2e_s']['p50'] * 1000:.1f}"),
             row("Server inter-token latency, mean ms", lambda k, g: f"{m[k]['benchmark']['server_itl_mean_s'] * 1000:.2f}"),
             row("Output tokens/s per request, p50", lambda k, g: f"{seq[k]['output_tokens_per_s']['p50']:.1f}"),
             row("4 concurrent requests, aggregate tokens/s", lambda k, g: f"{con[k]:.1f}"),
             row("Aggregate tokens/s per GPU used", lambda k, g: f"{con[k] / g:.1f}"),
             row("Weights loaded per GPU, GiB", lambda k, g: f"{m[k]['server_log_memory']['model_loading_gib'][0]:.2f}"),
             row("KV-cache memory available, GiB", lambda k, g: f"{m[k]['server_log_memory']['available_kv_cache_gib'][0]:.2f}")]
    kernels = ["| Kernel case | dtype | shared bytes (limit 65,536) | max abs error | result |", "|---|---|---:|---:|---|"]
    for c in d["kernel_check"]["cases"]:
        kernels.append(f"| {c['case']} | {c['dtype']} | {max(k['shared_bytes'] for k in c['kernels']):,} | {c['max_abs_error']:.1e} | {c['status']} |")
    cfg = m["TP1"]["benchmark"]["config"]
    body = f"""
::: {{.callout-warning}}
## Measured on the equivalent of build 7
These results were produced by `0.1.0-7rc1`, which differs from the published build 7 only in the build tag and file manifest. Attempt `{d['attempt']}`; evidence archive SHA-256 `{d['archive']['sha256']}` ({d['archive']['manifest_listed']} files, manifest verified). The raw archive is not published; the [redacted record](../data/evidence/candidate-7rc1-2026-12-04.json) is.
:::

Platform: Kaggle, Python 3.13, 2 × Tesla T4 (SM75), CUDA 13.0, PyTorch {d['kernel_check']['torch']}, Triton {d['kernel_check']['triton']}. Model: `google/gemma-3-1b-it`, BF16 checkpoint executed in **FP32**, `TRITON_ATTN`.

## Benchmark

{chr(10).join(table)}

{bar_chart('Aggregate throughput, 4 concurrent requests', 'output tokens/s', [(t, con[k]) for k, t, _ in modes], '{:.1f}')}
{bar_chart('Aggregate throughput per GPU used', 'output tokens/s per GPU', [(t, con[k] / g) for k, t, g in modes], '{:.1f}')}
{bar_chart('Time to first token, p50 (lower is better)', 'ms', [(t, seq[k]['ttft_s']['p50'] * 1000) for k, t, _ in modes], '{:.1f}')}

## Definition and limitations

{len(cfg['prompts'])} fixed prompts, {cfg['rounds']} sequential rounds after {cfg['warmup_requests']} warm-up requests, `max_tokens` {cfg['max_tokens']}, temperature {cfg['temperature']:g}, then **one** wave of {cfg['concurrency']} concurrent requests. One session, in the order TP=1, TP=2, PP=2. No confidence intervals; short prompts; cold start is a single sample. **Nothing here generalises to other models.**

## Reading the numbers

Measured: PP=2 had the highest throughput (about 9 % sequential and 6 % concurrent over TP=1). TP=1 gave about twice PP=2's throughput per GPU and left the second GPU unused. TP=2 was slowest, about 1.8 × TP=1's inter-token latency. NCCL used shared memory over host PCIe. Software power capping appeared at times in TP=1 and PP=2.

Hypotheses, not isolated by an experiment: TP=2 communicates in every layer, which for a 1B model probably costs more than halving the layer saves; PP=2 communicates only at the stage boundary, and its small advantage may come from spreading heat and power or from executor differences.

Allocated GPU memory is close to the configured 0.65 limit because the KV cache is reserved up front; it is not the model size (about 3.86 GiB of weights on one GPU). BF16 → FP32 is an exact widening; it says nothing about FP16, which this engine refuses for Gemma 3. TP=2 with PP=2 needs 4 GPUs.

## Attention kernels on the T4

{chr(10).join(kernels)}
"""
    page(site / "evidence" / "candidate-7rc1.qmd", "Gemma 3 on candidate 7rc1: measured results",
         "Kaggle dual Tesla T4 measurements of Gemma 3 1B IT in FP32 on Stokastisk 0.1.0-7rc1, the tested equivalent of wheel build 7: kernel checks and benchmarks.", body)


def generate(root: Path, sdk: Path, site: Path, rev: str, model: dict, notes: dict) -> None:
    ug = site / "user-guide"
    for name, src, title, desc, note in (
        ("feature-matrix", "docs/guide/feature-matrix.md", "Feature matrix and verified models",
         "Which Stokastisk features and exact Hugging Face models were run on Kaggle dual Tesla T4 GPUs.", "Generated from `stokastisk.compat` at the pinned source revision."),
        ("module-index", "docs/guide/api-reference.md", "Module index",
         "Every Python module of the stokastisk package with its public classes and functions.", "Generated from source by the SDK's docs builder.")):
        body = re.sub(r"\A# .*\n+", "", (sdk / src).read_text(encoding="utf-8"))
        page(ug / f"{name}.qmd", title, desc, f"::: {{.callout-note}}\n{note}\n:::\n\n{rewrite_links(body, rev, True)}")
    log = re.sub(r"\A# .*\n+", "", (sdk / "CHANGELOG.md").read_text(encoding="utf-8"))
    page(site / "changelog.qmd", "Changelog", "Release history of the Stokastisk Python SDK.", rewrite_links(log, rev, False))
    page(site / "license.qmd", "License", "Apache-2.0 licence of the Stokastisk Python SDK.", "```text\n" + (sdk / "LICENSE").read_text(encoding="utf-8") + "\n```")
    skill = (site / "skill.md").read_text(encoding="utf-8")
    page(site / "skills.qmd", "Agent skill", "Instructions for coding agents that use the Stokastisk package.",
         "Download: [skill.md](https://stokastisk-ai.github.io/skill.md)\n\n````markdown\n" + skill + "\n````")
    reference(root, sdk, site, rev, model, notes)
    matrix(root, site)
    benchmarks(root, site)
