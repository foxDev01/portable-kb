#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_pylib_bins.py — бины для knowledge-базы библиотек Python:
FastAPI (md с GitHub), Django 6.0 (официальный zip), pandas 3.x (официальный zip),
pytest (pdoc-генеррация из установленного пакета).

Результат: index/webdocs-build/pylib/pylib_bin_XX.txt
"""
from __future__ import annotations

import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index" / "webdocs-build" / "pylib"
MAX_FILE_BYTES = 12_000_000

SKIP = {"script", "style", "head", "svg", "noscript", "iframe", "nav"}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd", "option"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip_depth:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    ex = TextExtractor()
    try:
        ex.feed(raw)
    except Exception:
        pass
    text = "".join(ex.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def collect_blocks() -> tuple[list[str], dict[str, tuple[int, float]]]:
    blocks: list[str] = []
    stats = {}

    # FastAPI (markdown, passthrough)
    fa = ROOT / "data" / "Справочники" / "FastAPI"
    n = 0
    chars = 0
    for page in sorted(fa.rglob("*.md")):
        rel = page.relative_to(fa).as_posix()
        if rel in ("mkdocs.yml",) or rel.endswith("mkdocs.yml") or rel == "README.md":
            continue
        try:
            text = page.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if len(text) < 80:
            continue
        blocks.append(f"### fastapi / {rel[:-3]}\n{text}")
        n += 1
        chars += len(text)
    stats["fastapi"] = (n, chars / 1e6)

    # Django (html)
    dj = ROOT / "data" / "Справочники" / "Django 6.0"
    n = 0
    chars = 0
    for page in sorted(dj.rglob("*.html")):
        rel = page.relative_to(dj).as_posix()
        if rel.startswith(("_static", "_sources", "genindex", "search", "_templates", "py-modindex")):
            continue
        try:
            raw = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = html_to_text(raw)
        if len(text) < 200:
            continue
        blocks.append(f"### django / {rel[:-5]}\n{text}")
        n += 1
        chars += len(text)
    stats["django"] = (n, chars / 1e6)

    # pandas (html)
    pd = ROOT / "data" / "Справочники" / "pandas 3.x"
    n = 0
    chars = 0
    for page in sorted(pd.rglob("*.html")):
        rel = page.relative_to(pd).as_posix()
        if rel.startswith(("_static", "_sources", "_sphinx_design_static", "genindex", "search")):
            continue
        try:
            raw = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = html_to_text(raw)
        if len(text) < 200:
            continue
        blocks.append(f"### pandas / {rel[:-5]}\n{text}")
        n += 1
        chars += len(text)
    stats["pandas"] = (n, chars / 1e6)

    # pytest (pdoc html)
    qt = ROOT / "data" / "Справочники" / "pytest"
    n = 0
    chars = 0
    for page in sorted(qt.rglob("*.html")):
        rel = page.relative_to(qt).as_posix()
        try:
            raw = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = html_to_text(raw)
        if len(text) < 200:
            continue
        blocks.append(f"### pytest / {rel[:-5]}\n{text}")
        n += 1
        chars += len(text)
    stats["pytest"] = (n, chars / 1e6)

    return blocks, stats


def pack(blocks: list[str]) -> int:
    bins = 0
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size, bins
        if not buf:
            return
        bins += 1
        (OUT / f"pylib_bin_{bins:02d}.txt").write_text("\n\n".join(buf), encoding="utf-8")
        buf, size = [], 0

    for block in blocks:
        if size + len(block) > MAX_FILE_BYTES and buf:
            flush()
        buf.append(block)
        size += len(block)
    flush()
    return bins


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    blocks, stats = collect_blocks()
    bins = pack(blocks)
    for name, (count, mb) in stats.items():
        print(f"{name}: {count} pages, {mb:.1f} MB text")
    total = sum(len(b) for b in blocks)
    print(f"pylib: blocks={len(blocks)} chars={total} -> bins={bins}")


if __name__ == "__main__":
    main()
