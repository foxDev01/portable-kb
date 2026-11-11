#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_rust_bins.py — бины для knowledge-базы Rust из официального
компонента rust-docs 1.99 (Apache/MIT, static.rust-lang.org).

Скоуп: std + core + alloc + book + reference + rust-by-example.

По умолчанию отбрасывается мусор, который тянет за собой rust-docs:
  * core/arch — ~32 000 авто-сгенерированных страниц SIMD-интринсиков
    (нужны только тем, кто пишет intrinsics; занимают 84% корпуса);
  * переводы rust-by-example (es/ja/ko/zh) и устаревшие издания книги
    (first/second/2018-edition);
  * навигационная обвязка mdbook («Keyboard shortcuts», выбор темы),
    которая раньше попадала в начало каждой страницы.

Результат: index/webdocs-build/rust/rust_bin_XX.txt

Примеры:
    python tools/build_rust_bins.py                     # обычная сборка
    python tools/build_rust_bins.py --keep-arch         # вернуть core/arch
    python tools/build_rust_bins.py --out index/tmp     # в другую папку
"""
from __future__ import annotations

import argparse
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index" / "webdocs-build" / "rust"
MAX_FILE_BYTES = 12_000_000

SCOPES = ("std", "core", "alloc", "book", "reference", "rust-by-example")

static_root = ROOT / "index" / "rust-docs-1.99.1-x86_64-pc-windows-msvc" / "rust-docs" / "share" / "doc" / "rust" / "html"

SKIP = {"script", "style", "head", "svg", "noscript", "iframe", "nav"}
# мусорные страницы rustdoc: browser-исходники, нестабильный трэкинг, каталоги ссылок
SKIP_PAT = re.compile(
    r"/src/|type\.impl|trait\.impl|search\.index|static\.files|all\.html|/screenshot"
)
# подпапки-переводы и устаревшие издания: внутрь не заходим
SKIP_SUBDIRS = {
    "rust-by-example": ("es", "ja", "ko", "zh"),
    "book": ("first-edition", "second-edition", "2018-edition"),
}
# тела rustdoc/mdbook: всё, что вне <main>, — меню, поиск, выбор темы, подвал
MAIN_RE = re.compile(r"<main\b[^>]*>(.*?)</main>", re.S | re.I)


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
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd", "option", "pre"):
            self.parts.append("\n" if tag != "pre" else "\n```rust\n")
        if tag == "pre":
            self.parts.append("\n```rust\n")
        if tag in ("code", "pre"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in ("code", "pre"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip_depth:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    m = MAIN_RE.search(raw)
    if m:
        raw = m.group(1)
    ex = TextExtractor()
    try:
        ex.feed(raw)
    except Exception:
        pass
    text = "".join(ex.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def iter_pages(scope: str, base: Path, keep_arch: bool):
    """Страницы скоупа с учётом пропусков."""
    skip_dirs = set(SKIP_SUBDIRS.get(scope, ()))
    for page in sorted(base.rglob("*.html")):
        rel = page.relative_to(base).as_posix()
        parts = rel.split("/")
        if parts[0] in skip_dirs:
            continue
        if scope == "core" and not keep_arch and parts[0] == "arch":
            continue
        if SKIP_PAT.search("/" + rel):
            continue
        yield rel, page


def main() -> None:
    ap = argparse.ArgumentParser(description="Сборка бинов документации Rust")
    ap.add_argument("--out", default=str(OUT), help="папка для rust_bin_XX.txt")
    ap.add_argument("--keep-arch", action="store_true", help="не выбрасывать core/arch")
    ap.add_argument("--keep-translations", action="store_true", help="не выбрасывать переводы и старые издания")
    ap.add_argument("--max-bytes", type=int, default=MAX_FILE_BYTES)
    args = ap.parse_args()

    out_dir = Path(args.out)
    keep_arch = args.keep_arch
    if args.keep_translations:
        SKIP_SUBDIRS.clear()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    blocks: list[str] = []
    stats = {}
    for scope in SCOPES:
        base = static_root / scope
        if not base.is_dir():
            print(f"skip missing: {scope}")
            continue
        n = 0
        chars = 0
        for rel, page in iter_pages(scope, base, keep_arch):
            try:
                raw = page.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            text = html_to_text(raw)
            if len(text) < 120:
                continue
            blocks.append(f"### {scope} / {rel[:-5]}\n{text}")
            n += 1
            chars += len(text)
        stats[scope] = (n, chars / 1e6)

    bins = 0
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size, bins
        if not buf:
            return
        bins += 1
        (out_dir / f"rust_bin_{bins:02d}.txt").write_text("\n\n".join(buf), encoding="utf-8")
        buf, size = [], 0

    for block in blocks:
        if size + len(block) > args.max_bytes and buf:
            flush()
        buf.append(block)
        size += len(block)
    flush()

    for name, (count, mb) in stats.items():
        print(f"{name}: {count} pages, {mb:.1f} MB text")
    total = sum(len(b) for b in blocks)
    print(f"rust: blocks={len(blocks)} chars={total} -> bins={bins}")
    print(f"out: {out_dir}")


if __name__ == "__main__":
    main()
