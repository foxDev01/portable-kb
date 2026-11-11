#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fastapi_fetch.py — скачивает документацию FastAPI (docs/en/docs/*.md)
из репозитория fastapi/fastapi через raw.githubusercontent.com
в E:/AI_SSD/data/Справочники/FastAPI/<относительный путь>.

github.com недоступен в этой сети, но api.github.com и raw.githubusercontent — да.
"""
from __future__ import annotations

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREE = ROOT / "tools" / "_fapi-tree.json"
DEST = ROOT / "data" / "Справочники" / "FastAPI"
RAW = "https://raw.githubusercontent.com/fastapi/fastapi/master/"
THREADS = 16
RETRIES = 3


def targets() -> list[str]:
    data = json.loads(TREE.read_text(encoding="utf-8"))
    out = []
    for item in data["tree"]:
        if item.get("type") != "blob":
            continue
        p = item["path"]
        if p.endswith(".md") and (p.startswith("docs/en/docs/") or p in ("README.md", "docs/en/mkdocs.yml")):
            out.append(p)
    return out


def fetch(path: str) -> str:
    dest = DEST / path[len("docs/en/docs/"):] if path.startswith("docs/en/docs/") else DEST / path
    if dest.exists() and dest.stat().st_size > 0:
        return "skip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = RAW + path
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ai-ssd-fastapi/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                dest.write_bytes(resp.read())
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
    errors = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        fut = {pool.submit(fetch, p): p for p in paths}
        for i, f in enumerate(as_completed(fut), 1):
            r = f.result()
            if r == "ok":
                ok += 1
            elif r == "skip":
                skipped += 1
            else:
                errors.append(r)
            if i % 100 == 0:
                print(f"[{i}/{len(paths)}] ok={ok} skip={skipped} err={len(errors)} ({time.time()-t0:.0f}s)", flush=True)
    print(f"DONE ok={ok} skip={skipped} err={len(errors)} in {time.time()-t0:.0f}s", flush=True)
    for e in errors[:5]:
        print(e, flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
