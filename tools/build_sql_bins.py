#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_sql_bins.py — бины для knowledge-базы по базам данных.

Источники:
  data/Справочники/PostgreSQL 18.6/        (HTML, PostgreSQL License)
  data/Справочники/SQLite 3.54/            (HTML, public domain)
  data/Справочники/MS SQL T-SQL шпаргалка.md (наш конспект T-SQL)

Результат: index/webdocs-build/sql/sql_bin_XX.txt
"""
from __future__ import annotations

import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index" / "webdocs-build" / "sql"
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
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd", "dl", "dd"):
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


def extract(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    ex = TextExtractor()
    try:
        ex.feed(raw)
    except Exception:
        pass
    text = "".join(ex.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def pack(blocks: list[str], out_dir: Path, prefix: str) -> int:
    bins = 0
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size, bins
        if not buf:
            return
        bins += 1
        (out_dir / f"{prefix}_bin_{bins:02d}.txt").write_text("\n\n".join(buf), encoding="utf-8")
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

    blocks: list[str] = []

    # PostgreSQL
    pg = ROOT / "data" / "Справочники" / "PostgreSQL 18.6"
    n_pg = 0
    for page in sorted(pg.rglob("*.html")):
        rel = page.relative_to(pg).as_posix()
        if rel.startswith(("media/", "default.css", "html.css", "custom.css")):
            continue
        text = extract(page)
        if len(text) < 200:
            continue
        n_pg += 1
        blocks.append(f"### postgres / {rel[:-5]}\n{text}")
    print(f"postgres: {n_pg} pages")

    # SQLite
    sq = ROOT / "data" / "Справочники" / "SQLite 3.54"
    n_sq = 0
    for page in sorted(sq.rglob("*.html")):
        rel = page.relative_to(sq).as_posix()
        text = extract(page)
        if len(text) < 200:
            continue
        n_sq += 1
        blocks.append(f"### sqlite / {rel[:-5]}\n{text}")
    print(f"sqlite: {n_sq} pages")

    # T-SQL cheatsheet (наш конспект)
    ts = ROOT / "data" / "Справочники" / "MS SQL T-SQL шпаргалка.md"
    tsql = ts.read_text(encoding="utf-8", errors="replace") if ts.exists() else ""
    if tsql:
        blocks.insert(0, "### mssql / t-sql шпаргалка\n" + tsql)

    bins = pack(blocks, OUT, "sql")
    total = sum(len(b) for b in blocks)
    print(f"sql: blocks={len(blocks)} chars={total} -> bins={bins}")


if __name__ == "__main__":
    main()
