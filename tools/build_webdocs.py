#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""build_webdocs.py — превращает офлайн-документацию (HTML) в компактные
текстовые файлы для загрузки в Open WebUI Knowledge.

Из Python-документации берутся tutorial/reference/library/howto/faq/builtins
(без changelog и генераторов индексов), из cppreference — всё, кроме
experimental-страниц. Страницы объединяются по разделам в файлы ~4 МБ.

Результат: index/webdocs-build/python/*.txt и index/webdocs-build/cpp/*.txt
"""

from __future__ import annotations

import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index" / "webdocs-build"

MAX_FILE_BYTES = 12_000_000  # крупные бины: меньше файлов и накладных расходов

SKIP = {"script", "style", "head", "svg", "noscript", "iframe", "nav", "header", "footer"}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip_depth += 1
        if tag == "title" and not self.title:
            self._in_title = True
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd", "option"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title" and self._in_title:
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
    ex._in_title = False  # type: ignore[attr-defined]
    try:
        ex.feed(raw)
    except Exception:
        pass
    text = "".join(ex.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), ex.title


SKIP_PY_FILES = {
    "404.html", "search.html", "download.html", "about.html", "bugs.html",
    "copyright.html", "license.html", "py-modindex.html", "improve-page.html",
    "improve-page-nojs.html", "_rediraffe_redirected.json", "contents.html",
}
SKIP_PY_DIRS = {"whatsnew", "_static", "_images", "_downloads", "_sources", "c-api", "deprecations", "using", "installing", "distributing", "extending"}
SKIP_CPP_DIRS = {"experimental", "rm."}
SKIP_CPP_FILES = {"index.html", "index2.html"}


def build_python(src: Path, out_dir: Path) -> None:
    groups: dict[str, list[Path]] = {}
    for page in src.rglob("*.html"):
        parts = page.relative_to(src).parts
        if len(parts) == 1 and parts[0] in SKIP_PY_FILES:
            continue
        if parts[0] in SKIP_PY_DIRS:
            continue
        if page.name.startswith("genindex"):
            continue
        if len(parts) == 1:
            key = "root"
        elif parts[0] == "library" and len(parts) == 2:
            mod = page.stem.split(".")[0].split("-")[0]
            key = f"library_{mod}"
        elif parts[0] == "howto":
            key = "howto"
        else:
            key = parts[0]
        groups.setdefault(key, []).append(page)

    _pack(groups, out_dir, prefix="python")


def build_cpp(src: Path, out_dir: Path) -> None:
    groups: dict[str, list[Path]] = {}
    for page in src.rglob("*.html"):
        rel = page.relative_to(src)
        parts = rel.parts  # en/cpp/<dir>/<page> — src уже reference
        if any(d in SKIP_CPP_DIRS for d in parts):
            continue
        if page.name in SKIP_CPP_FILES:
            continue
        # группа по второму уровню: en/cpp/container/... -> cpp_container
        key = "_".join(parts[:-1]) if len(parts) > 1 else "top"
        groups.setdefault(key, []).append(page)

    _pack(groups, out_dir, prefix="cpp")


def _pack(groups: dict[str, list[Path]], out_dir: Path, prefix: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    total_chars = 0
    bins = 0
    buf: list[str] = []
    size = 0

    def flush():
        nonlocal buf, size, bins
        if not buf:
            return
        bins += 1
        out_file = out_dir / f"{prefix}_bin_{bins:02d}.txt"
        out_file.write_text("\n\n".join(buf), encoding="utf-8")
        buf, size = [], 0

    for name in sorted(groups):
        for page in sorted(groups[name]):
            text, _title = extract(page)
            if not text:
                continue
            block = f"### {name} / {page.stem}\n{text}"
            if size + len(block) > MAX_FILE_BYTES and buf:
                flush()
            buf.append(block)
            size += len(block)
            total_chars += len(block)
    flush()
    print(f"{prefix}: groups={len(groups)} chars={total_chars} -> files={len(list(out_dir.glob(prefix + '_bin_*.txt')))}")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    build_python(ROOT / "data" / "Справочники" / "Python 3.15", OUT / "python")
    build_cpp(ROOT / "data" / "Справочники" / "C++ cppreference", OUT / "cpp")


if __name__ == "__main__":
    main()
