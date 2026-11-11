#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mdn_fetch.py — офлайн-сборка MDN Web Docs (JS/HTML/CSS/Web API и т.д.).

github.com заблокирован в этой сети, но api.github.com и
raw.githubusercontent.com доступны. Скрипт:
1. читает tools/_mdn-tree.json (дерево репозитория mdn/content);
2. параллельно скачивает нужные файлы через raw.githubusercontent.com
   в E:/AI_SSD/data/Справочники/MDN Web/<относительный путь>;
3. пишет список скачанных файлов + аффикс для статистики.

Запуск:  runtime\python\python.exe tools\mdn_fetch.py [кол-во потоков]
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREE = ROOT / "tools" / "_mdn-tree.json"
DEST = ROOT / "data" / "Справочники" / "MDN Web"
RAW = "https://raw.githubusercontent.com/mdn/content/main/"
THREADS = int(sys.argv[1]) if len(sys.argv) > 1 else 16
RETRIES = 3
MANIFEST =DEST / "_manifest.json"


def targets() -> list[str]:
    data = json.loads(TREE.read_text(encoding="utf-8"))
    out = []
    for item in data["tree"]:
        if item.get("type") != "blob":
            continue
        p = item["path"]
        if p.endswith(".md") and p.startswith(("files/en-us/web/", "files/en-us/glossary/")):
            out.append(p)
    return out


def fetch(path: str) -> str:
    """Скачивает файл, возвращает 'ok'|'skip'|'ERROR: ...'."""
    dest = DEST / path
    if dest.exists() and dest.stat().st_size > 0:
        return "skip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = RAW + path
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ai-ssd-mdn/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            dest.write_bytes(data)
            return "ok"
        except Exception as e:  # noqa: BLE001
            if attempt >= RETRIES:
                return f"ERROR: {path}: {e!r}"
            time.sleep(0.5 * attempt)
    return "ERROR: unreachable"


def main() -> int:
    paths = targets()
    print(f"target files: {len(paths)}", flush=True)
    ok = skipped = 0
    errors: list[str] = []
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futures = {pool.submit(fetch, p): p for p in paths}
        for i, fut in enumerate(as_completed(futures), 1):
            result = fut.result()
            if result == "ok":
                ok += 1
            elif result == "skip":
                skipped += 1
            else:
                errors.append(result)
            if i % 500 == 0:
                print(f"[{i}/{len(paths)}] ok={ok} skip={skipped} err={len(errors)} "
                      f"({time.time()-t0:.0f}s)", flush=True)

    MANIFEST.write_text(json.dumps(
        {"ok": ok, "skipped": skipped, "errors": errors, "total": len(paths)},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE: ok={ok} skip={skipped} errors={len(errors)} in {time.time()-t0:.0f}s", flush=True)
    for e in errors[:10]:
        print(e, flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
