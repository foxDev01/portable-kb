#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_mdn_bins.py — упаковывает скачанные MDN .md в крупные бины
для загрузки в Open WebUI knowledge (аналог build_webdocs.py).

Группы: web/api, web/css, web/html, web/javascript, glossary и прочие мелкие
области складываются в бины <= 12 МБ, порядок — по алфавиту пути.

Результат: index/webdocs-build/mdn/mdn_bin_XX.txt
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "Справочники" / "MDN Web" / "files" / "en-us"
OUT = ROOT / "index" / "webdocs-build" / "mdn"
MAX_FILE_BYTES = 12_000_000

TRASH_RE = re.compile(
    r"^- meta.*$|"
    r"^\+- status:.*$|"
    r"^\+- class:.*$",
    re.MULTILINE,
)


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def clean(text: str) -> str:
    text = TRASH_RE.sub("", text)
    return text.strip()


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)

    benches: list[tuple[str, str]] = []  # (title, content)
    for path in sorted(SRC.rglob("*.md")):
        rel = path.relative_to(SRC).as_posix()
        if rel.endswith("_groupIndex.md") or rel.endswith("_sharedPage.md"):
            continue
        text = clean(read(path))
        if len(text) < 40:  # skip stubs/redirdz
            continue
        title = rel[:-3]
        area = rel.split("/")[0] if "/" in rel else "misc"
        benches.append((f"{area} / {title}", f"### {title}\n{text}"))

    total_chars = 0
    bins = 0
    buf: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal buf, size, bins
        if not buf:
            return
        bins += 1
        (OUT / f"mdn_bin_{bins:02d}.txt").write_text("\n\n".join(buf), encoding="utf-8")
        buf, size = [], 0

    for _title, block in benches:
        if size + len(block) > MAX_FILE_BYTES and buf:
            flush()
        buf.append(block)
        size += len(block)
        total_chars += len(block)
    flush()
    print(f"mdn: pages={len(benches)} chars={total_chars} -> bins={len(list(OUT.glob('mdn_bin_*.txt')))}")


if __name__ == "__main__":
    main()
