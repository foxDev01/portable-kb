#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""webui_kb_setup.py — настройка Open WebUI: knowledge-базы справочников
и модель-карточка «Qwen Coder + Docs».

Базы:
  - Python 3.15 (официальная документация)
  - C++ (cppreference, офлайн)
  - MDN Web Docs (JavaScript/HTML/CSS/API)
  - SQL (PostgreSQL/SQLite + наш конспект MS SQL/T-SQL)

Функции:
  embedding  — эмбеддинги WebUI локальной bge-m3 через Ollama;
  knowledge  — создание/ретрив knowledge-баз и заливка бинов (идемпотентно);
  model      — создание/обновление карточки модели с базами знаний;
  all        — всё вместе.

Права: администратор (single-user режим администрирует по умолчанию).
Бины смотрим в index/webdocs-build/<python|cpp|mdn|sql>/.
Истина о связях берётся напрямую из index/webui/webui.db.
"""

import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8081"
BUILD_DIR = ROOT / "index" / "webdocs-build"
LOG = ROOT / "index" / "_kb_setup.log"
WEBUI_DB = ROOT / "index" / "webui" / "webui.db"

OLLAMA_URL = "http://127.0.0.1:11434"

PY_KB_NAME = "Python 3.15 — официальная документация"
CPP_KB_NAME = "C++ — cppreference (офлайн)"
MDN_KB_NAME = "MDN Web Docs — JavaScript/HTML/CSS/API"
SQL_KB_NAME = "SQL — PostgreSQL/SQLite/T-SQL (MS SQL конспект)"
LIB_KB_NAME = "Библиотеки Python — FastAPI/Django/pandas/pytest"
RUST_KB_NAME = "Rust 1.99 — официальный справочник (rust-docs)"

KB_NAMES = (PY_KB_NAME, CPP_KB_NAME, MDN_KB_NAME, SQL_KB_NAME, LIB_KB_NAME, RUST_KB_NAME)
GROUP_TO_KB = {
    "python": PY_KB_NAME,
    "cpp": CPP_KB_NAME,
    "mdn": MDN_KB_NAME,
    "sql": SQL_KB_NAME,
    "pylib": LIB_KB_NAME,
    "rust": RUST_KB_NAME,
}

MODEL_ID = "qwen2.5-coder-docs"
MODEL_NAME = "Qwen Coder + Docs"
BASE_MODEL = "qwen2.5-coder:7b"

_kb_ids = {}
_results = []


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    _results.append(line)
    print(line, flush=True)


def save_token() -> str:
    req = urllib.request.Request(
        BASE + "/api/v1/auths/signin",
        data=json.dumps({"email": "", "password": ""}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["token"]


TOKEN = save_token()


def api(method: str, path: str, data=None, timeout=1800):
    body = None
    headers = {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}
    if data is not None:
        body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            txt = resp.read().decode("utf-8")
            return json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from e


def upload_file_async(path: Path) -> str:
    """POST /api/v1/files/ с фоновой предобработкой (не блокирует HTTP)."""
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n".encode()
        + b"Content-Disposition: form-data; name=\"file\"; filename=\""
        + path.name.encode("utf-8")
        + b"\"\r\n"
        + b"Content-Type: text/plain\r\n\r\n"
        + path.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    req = urllib.request.Request(
        BASE + "/api/v1/files/?process_in_background=true",
        data=body,
        method="POST",
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        pdata = json.loads(resp.read().decode("utf-8"))
    return pdata["id"]


def wait_file_completed(fid: str, label: str, timeout_s: int = 5400) -> None:
    t0 = time.time()
    last = ""
    while True:
        info = api("GET", f"/api/v1/files/{fid}", timeout=120)
        status = ((info.get("data") or {}).get("status")) or ((info.get("meta") or {}).get("status"))
        if status != last:
            log(f"{label}: status={status} ({time.time()-t0:.0f}s)")
            last = status
        if status == "completed":
            log(f"{label}: предобработка завершена ({time.time()-t0:.0f}s)")
            return
        if status == "failed":
            raise RuntimeError(f"{label}: processing failed")
        if time.time() - t0 > timeout_s:
            raise RuntimeError(f"{label}: wait timeout after {timeout_s}s")
        time.sleep(10)


def list_files_by_name() -> dict[str, list[str]]:
    result = {}
    page = 1
    while True:
        page_data = api("GET", f"/api/v1/files/?page={page}", timeout=60)
        items = page_data.get("items", []) if isinstance(page_data, dict) else page_data
        if not items:
            break
        for item in items:
            result.setdefault(item.get("filename", "?"), []).append(item.get("id"))
        if isinstance(page_data, dict) and page < (page_data.get("total", 0) // 50) + 1:
            page += 1
            continue
        break
    return result


def db_linked_names(kb_id: str) -> set[str]:
    out = set()
    if not WEBUI_DB.exists():
        return out
    con = sqlite3.connect(f"file:{WEBUI_DB}?mode=ro", uri=True, timeout=10)
    try:
        for (name,) in con.execute(
            "SELECT f.filename FROM knowledge_file kf JOIN file f ON f.id = kf.file_id "
            "WHERE kf.knowledge_id = ?", (kb_id,)
        ):
            out.add(name)
    finally:
        con.close()
    return out


def db_linked_names_all() -> set[str]:
    out = set()
    if not WEBUI_DB.exists():
        return out
    con = sqlite3.connect(f"file:{WEBUI_DB}?mode=ro", uri=True, timeout=10)
    try:
        for (name,) in con.execute(
            "SELECT DISTINCT f.filename FROM knowledge_file kf JOIN file f ON f.id = kf.file_id"
        ):
            out.add(name)
    finally:
        con.close()
    return out


BIN_NAMES = {f.name for f in BUILD_DIR.glob("*/*_bin_*.txt")} | {"retest_bin.txt"}


def cleanup_pass() -> int:
    """Удаляет только файловые записи-зомби: бины, нигде не привязанные."""
    linked = db_linked_names_all()
    files = list_files_by_name()
    removed = 0
    for name, ids in files.items():
        if name not in BIN_NAMES or name in linked:
            continue
        for fid in ids:
            try:
                api("DELETE", f"/api/v1/files/{fid}", timeout=120)
                removed += 1
            except RuntimeError as e:
                log(f"cleanup {name}/{fid}: {e}")
    log(f"cleanup removed {removed} stale file records")
    return removed


def phase_embedding() -> None:
    cur = api("GET", "/api/v1/retrieval/embedding")
    log(f"current embedding: engine={cur['RAG_EMBEDDING_ENGINE']!r} model={cur['RAG_EMBEDDING_MODEL']!r}")
    if cur["RAG_EMBEDDING_ENGINE"] == "ollama" and cur["RAG_EMBEDDING_MODEL"] == "bge-m3:latest":
        log("embedding already set to bge-m3 via ollama, skip")
        return
    resp = api(
        "POST",
        "/api/v1/retrieval/embedding/update",
        {
            "RAG_EMBEDDING_ENGINE": "ollama",
            "RAG_EMBEDDING_MODEL": "bge-m3:latest",
            "RAG_EMBEDDING_BATCH_SIZE": 128,
            "ENABLE_ASYNC_EMBEDDING": True,
            "RAG_EMBEDDING_CONCURRENT_REQUESTS": 4,
            "ollama_config": {"url": OLLAMA_URL, "key": ""},
        },
    )
    log(f"embedding update: {json.dumps(resp, ensure_ascii=False)[:120]}")


def phase_chunking() -> None:
    cfg = api("GET", "/api/v1/retrieval/config")
    if cfg.get("CHUNK_SIZE") in (4096, 4096.0):
        log("chunk size already 4096, skip")
        return
    resp = api("POST", "/api/v1/retrieval/config/update", {"CHUNK_SIZE": 4096, "CHUNK_OVERLAP": 200})
    log(f"chunk config update: {json.dumps(resp, ensure_ascii=False)[:120]}")


def phase_knowledge() -> None:
    existing = api("GET", "/api/v1/knowledge/")
    names = {item["name"]: item["id"] for item in existing.get("items", [])}

    for name in KB_NAMES:
        kb = names.get(name)
        if kb:
            _kb_ids[name] = kb
            log(f"knowledge exists: {name} -> {kb}")
        else:
            resp = api("POST", "/api/v1/knowledge/create", {"name": name, "description": "Офлайн-документация для ответов по коду"})
            _kb_ids[name] = resp["id"]
            log(f"knowledge created: {name} -> {resp['id']}")

    for group in ("python", "cpp", "mdn", "sql", "pylib", "rust"):
        files = sorted((BUILD_DIR / group).glob("*_bin_*.txt"))
        if not files:
            continue
        kb = _kb_ids[GROUP_TO_KB[group]]
        already = db_linked_names(kb)
        todo = [f for f in files if f.name not in already]
        if not todo:
            log(f"{group}: все бины уже загружены, skip")
            continue
        t0 = time.time()
        ids = []
        for f in todo:
            fid = upload_file_async(f)
            log(f"uploaded {f.name} -> {fid}")
            wait_file_completed(fid, f.name)
            ids.append({"file_id": fid})
        resp = api("POST", f"/api/v1/knowledge/{kb}/files/batch/add", ids, timeout=7200)
        log(f"{group}: batch/add done in {time.time()-t0:.0f}s (files linked now: {len(resp.get('files', []))})")


def phase_model() -> None:
    models_all = api("GET", "/api/v1/models/all")
    ids = {m["id"] for m in models_all} if isinstance(models_all, list) else set()
    if not _kb_ids:
        existing = api("GET", "/api/v1/knowledge/")
        for item in existing.get("items", []):
            if item["name"] in KB_NAMES:
                _kb_ids[item["name"]] = item["id"]
    kb_list = [v for v in _kb_ids.values() if v]
    if not kb_list:
        raise RuntimeError("no knowledge bases found — run 'knowledge' phase first")
    form = {
        "id": MODEL_ID,
        "base_model_id": BASE_MODEL,
        "name": MODEL_NAME,
        "meta": {
            "description": "Кодовые ответы (Python, C++, JavaScript/HTML/CSS, SQL: PostgreSQL/SQLite/T-SQL, Rust) с опорой на офлайн-документацию в контексте.",
            "knowledge": kb_list,
        },
        "params": {},
        "is_active": True,
    }
    if MODEL_ID in ids:
        api("POST", "/api/v1/models/model/update", form)
        log(f"model updated with {len(kb_list)} knowledge bases")
    else:
        resp = api("POST", "/api/v1/models/create", form)
        log(f"model created: {resp.get('id', MODEL_ID)} with {len(kb_list)} knowledge bases")


def main() -> None:
    phase = sys.argv[1] if len(sys.argv) > 1 else "all"
    if phase in ("all", "embedding"):
        phase_embedding()
        phase_chunking()
    if phase in ("all", "knowledge"):
        cleanup_pass()
        phase_knowledge()
    if phase in ("all", "model"):
        phase_model()
    LOG.write_text("\n".join(_results) + "\n", encoding="utf-8")
    log("DONE")


if __name__ == "__main__":
    main()
