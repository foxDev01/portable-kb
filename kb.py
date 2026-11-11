#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kb.py — портативная база знаний на SQLite FTS5.

Индексирует документы из папки data/ и ищет по ним полнотекстовым поиском.
Никаких облаков, установки и внешних сервисов: только Python + SQLite.

Примеры:
    python kb.py index
    python kb.py index --full
    python kb.py search "сроки оплаты по договору"
    python kb.py search договор -n 5
    python kb.py list
    python kb.py show "Заметки/Добро пожаловать.md"
    python kb.py stats
    python kb.py doctor
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DEFAULTS = {
    "data_dir": "data",
    "index_dir": "index",
    "db_name": "kb.sqlite",
    "extensions": [
        ".md", ".markdown", ".txt", ".html", ".htm",
        ".csv", ".json", ".docx", ".pdf",
    ],
    "chunk_chars": 900,
    "chunk_max_chars": 1500,
    "chunk_overlap_chars": 120,
    "max_file_mb": 25,
    "search_limit": 8,
    "search_per_file": 2,
}

SKIP_DIRS = {".git", ".svn", "__pycache__", "node_modules", ".obsidian", ".trash"}
SKIP_FILES = {"desktop.ini", "thumbs.db", ".ds_store"}

HEAD_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
TOKEN_RE = re.compile(r"[\w\u0400-\u04FF]+", re.UNICODE)
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")

SCHEMA_VERSION = "2"

# Упрощённый русский стеммер: срезаем самые частые окончания в 1–2 прохода.
# Полного Snowball здесь не нужно — задача лишь свести «каска/каску/каски» к одной основе.
RU_ENDINGS = sorted(
    [
        "иями", "еями", "ями", "ами", "ыми", "ими", "ого", "его", "ому", "ему",
        "ая", "яя", "ое", "ее", "ые", "ие", "ую", "юю", "ою", "ею",
        "ах", "ях", "ам", "ям", "ом", "ем", "ой", "ей", "ий", "ый", "ых", "их",
        "ов", "ев", "ия", "ью", "ть",
        "а", "я", "о", "е", "ё", "ы", "и", "у", "ю", "ь", "й",
    ],
    key=len,
    reverse=True,
)


def stem_word(word: str) -> str:
    """Грубая основа слова для поиска. Латиница и числа не трогаем."""
    low = word.lower().replace("ё", "е")
    if len(low) <= 4 or not re.search(r"[а-я]", low):
        return low
    for _ in range(2):
        for ending in RU_ENDINGS:
            if low.endswith(ending) and len(low) - len(ending) >= 3:
                low = low[: -len(ending)]
                break
        else:
            break
    return low


def stem_text(text: str) -> str:
    """Заменяет каждое слово его основой, сохраняя пробелы и пунктуацию.

    Количество токенов при этом не меняется, поэтому подсветка фрагментов
    по исходному тексту остаётся выровненной.
    """
    return WORD_RE.sub(lambda m: stem_word(m.group(0)), text)


# --------------------------------------------------------------------------
# инфраструктура
# --------------------------------------------------------------------------

class ExtractError(Exception):
    """Не удалось извлечь текст из файла."""


def setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    path = ROOT / "config.json"
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8-sig")))
        except Exception as exc:
            print(f"Внимание: не удалось прочитать config.json ({exc}), беру значения по умолчанию.")
    return cfg


def resolve(cfg: dict, key: str) -> Path:
    p = Path(cfg[key]).expanduser()
    return p.resolve() if p.is_absolute() else (ROOT / p).resolve()


def db_path(cfg: dict) -> Path:
    return resolve(cfg, "index_dir") / str(cfg["db_name"])


def connect(cfg: dict) -> sqlite3.Connection:
    path = db_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    # DELETE вместо WAL: база остаётся одним файлом и переживает «выдёргивание» SSD.
    con.execute("PRAGMA journal_mode = DELETE")
    con.execute("PRAGMA synchronous = NORMAL")
    init_schema(con)
    return con


def init_schema(con: sqlite3.Connection) -> None:
    con.execute(
        "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    row = con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    if row is None or row[0] != SCHEMA_VERSION:
        if row is not None:
            print("Схема индекса обновлена — база будет пересобрана заново.")
        con.executescript(
            """
            DROP TABLE IF EXISTS chunks_fts;
            DROP TABLE IF EXISTS chunks;
            DROP TABLE IF EXISTS files;
            """
        )
        con.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)",
            (SCHEMA_VERSION,),
        )

    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS files (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            rel_path   TEXT NOT NULL UNIQUE,
            title      TEXT NOT NULL DEFAULT '',
            ext        TEXT NOT NULL DEFAULT '',
            size       INTEGER NOT NULL DEFAULT 0,
            mtime      REAL NOT NULL DEFAULT 0,
            sha1       TEXT NOT NULL DEFAULT '',
            indexed_at TEXT NOT NULL DEFAULT '',
            chunks     INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
            ord     INTEGER NOT NULL,
            heading TEXT NOT NULL DEFAULT '',
            text    TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file_id);

        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            text,
            heading,
            title,
            text_stem,
            heading_stem,
            title_stem,
            tokenize = 'unicode61 remove_diacritics 2',
            prefix = '2 3 4'
        );
        """
    )
    con.commit()


def human_size(n: int | float) -> str:
    n = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024 or unit == "ТБ":
            return f"{n:.0f} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} ТБ"


def utc_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def die(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


# --------------------------------------------------------------------------
# извлечение текста
# --------------------------------------------------------------------------

def decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class _HTMLText(HTMLParser):
    BLOCK = {
        "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
        "section", "article", "header", "footer", "table", "blockquote", "pre",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
        else:
            self.parts.append(data)


def extract_html(path: Path) -> tuple[str, str]:
    parser = _HTMLText()
    parser.feed(decode_bytes(path.read_bytes()))
    return parser.title.strip(), "".join(parser.parts)


def extract_docx(path: Path) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise ExtractError(f"не похоже на .docx: {exc}") from exc
    xml = re.sub(r"</w:p\s*>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    return path.stem, html.unescape(text)


def extract_pdf(path: Path) -> tuple[str, str]:
    try:
        from pypdf import PdfReader  # необязательная зависимость
    except ImportError as exc:
        raise ExtractError(
            "для PDF нужен пакет pypdf: "
            "runtime\\python\\python.exe -m pip install pypdf"
        ) from exc
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise ExtractError(f"не удалось открыть PDF: {exc}") from exc
    pages = []
    for i, page in enumerate(reader.pages, 1):
        try:
            pages.append(f"[страница {i}]\n{page.extract_text() or ''}")
        except Exception:
            pages.append(f"[страница {i}]")
    title = ""
    try:
        title = (reader.metadata or {}).get("/Title") or ""
    except Exception:
        pass
    return str(title).strip() or path.stem, "\n\n".join(pages)


def extract_csv(path: Path) -> tuple[str, str]:
    text = decode_bytes(path.read_bytes())
    rows = []
    try:
        for row in csv.reader(io.StringIO(text)):
            if any(cell.strip() for cell in row):
                rows.append(" | ".join(cell.strip() for cell in row))
    except csv.Error:
        rows = text.splitlines()
    return path.stem, "\n".join(rows)


def extract_json(path: Path) -> tuple[str, str]:
    text = decode_bytes(path.read_bytes())
    try:
        data = json.loads(text)
        return path.stem, json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return path.stem, text


def extract_text(path: Path) -> tuple[str, str]:
    ext = path.suffix.lower()
    if ext in (".html", ".htm"):
        return extract_html(path)
    if ext == ".docx":
        return extract_docx(path)
    if ext == ".pdf":
        return extract_pdf(path)
    if ext == ".csv":
        return extract_csv(path)
    if ext == ".json":
        return extract_json(path)
    return path.stem, decode_bytes(path.read_bytes())


def guess_title(path: Path, text: str) -> str:
    if path.suffix.lower() in (".md", ".markdown", ".txt"):
        if text.lstrip().startswith("---"):
            fm = text.split("---", 2)
            if len(fm) >= 3:
                m = re.search(r"^title\s*:\s*(.+)$", fm[1], re.MULTILINE)
                if m:
                    return m.group(1).strip().strip("\"'")
        m = re.search(r"^\s*#\s+(.+?)\s*$", text, re.MULTILINE)
        if m:
            return m.group(1).strip()
    return path.stem


# --------------------------------------------------------------------------
# нарезка на чанки
# --------------------------------------------------------------------------

def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def to_paragraphs(text: str) -> list[tuple[str, str]]:
    """Возвращает список (заголовок, абзац)."""
    out: list[tuple[str, str]] = []
    heading = ""
    buf: list[str] = []

    def flush() -> None:
        nonlocal buf
        if buf:
            body = "\n".join(buf).strip()
            if body:
                out.append((heading, body))
            buf = []

    for line in text.split("\n"):
        m = HEAD_RE.match(line)
        if m:
            flush()
            heading = m.group(2).strip()
        elif not line.strip():
            flush()
        else:
            buf.append(line)
    flush()
    return out


def hard_split(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            window_start = start + max_chars // 2
            cut = text.rfind(" ", window_start, end)
            if cut == -1:
                cut = text.rfind("\n", window_start, end)
            if cut != -1:
                end = cut
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        start = max(end, start + 1)
        while start < len(text) and text[start].isspace():
            start += 1
    return parts


def build_chunks(paragraphs: list[tuple[str, str]], cfg: dict) -> list[tuple[str, str]]:
    target = max(200, int(cfg["chunk_chars"]))
    maximum = max(target, int(cfg["chunk_max_chars"]))
    overlap = max(0, int(cfg["chunk_overlap_chars"]))

    out: list[tuple[str, str]] = []
    cur: list[str] = []
    cur_len = 0
    cur_head = ""

    def flush(carry: bool) -> None:
        nonlocal cur, cur_len, cur_head
        if not cur:
            return
        out.append((cur_head, "\n\n".join(cur)))
        if carry and overlap:
            tail = "\n\n".join(cur)[-overlap:]
            cut = tail.find(" ")
            if 0 <= cut < len(tail) - 1:
                tail = tail[cut + 1:]
            tail = tail.strip()
            if tail:
                cur = [tail]
                cur_len = len(tail)
                return
        cur = []
        cur_len = 0

    for heading, text in paragraphs:
        text = text.strip()
        if not text:
            continue
        if heading != cur_head and cur:
            flush(carry=False)
        if heading:
            cur_head = heading
        for piece in hard_split(text, maximum):
            if cur and cur_len + len(piece) + 2 > maximum:
                flush(carry=True)
            cur.append(piece)
            cur_len += len(piece) + 2
            if cur_len >= target:
                flush(carry=True)

    flush(carry=False)
    return [(h, t) for h, t in out if t.strip()]


# --------------------------------------------------------------------------
# индексация
# --------------------------------------------------------------------------

def delete_file(con: sqlite3.Connection, file_id: int) -> None:
    ids = [r[0] for r in con.execute("SELECT id FROM chunks WHERE file_id = ?", (file_id,))]
    if ids:
        con.executemany("DELETE FROM chunks_fts WHERE rowid = ?", [(i,) for i in ids])
    con.execute("DELETE FROM files WHERE id = ?", (file_id,))


def iter_documents(data_dir: Path, extensions: set[str], max_bytes: int):
    for dirpath, dirnames, filenames in os.walk(data_dir):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(filenames):
            low = name.lower()
            if name.startswith(".") or name.startswith("~$") or low in SKIP_FILES:
                continue
            path = Path(dirpath) / name
            if path.suffix.lower() not in extensions:
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            if st.st_size > max_bytes:
                yield path, st, "too_large"
            else:
                yield path, st, "ok"


def cmd_index(args: argparse.Namespace) -> int:
    cfg = load_config()
    data_dir = resolve(cfg, "data_dir")
    if not data_dir.exists():
        die(f"Папка с документами не найдена: {data_dir}")

    con = connect(cfg)
    extensions = {e.lower() for e in cfg["extensions"]}
    max_bytes = int(float(cfg["max_file_mb"]) * 1024 * 1024)

    if args.full:
        con.execute("DELETE FROM chunks_fts")
        con.execute("DELETE FROM chunks")
        con.execute("DELETE FROM files")
        con.commit()

    existing = {
        r["rel_path"]: r
        for r in con.execute("SELECT id, rel_path, size, mtime FROM files")
    }

    found: set[str] = set()
    added = updated = skipped = removed = 0
    errors: list[tuple[str, str]] = []
    too_large: list[str] = []
    started = time.time()
    pending = 0

    for path, st, status in iter_documents(data_dir, extensions, max_bytes):
        rel = path.relative_to(data_dir).as_posix()
        found.add(rel)

        if status == "too_large":
            too_large.append(f"{rel} ({human_size(st.st_size)})")
            continue

        row = existing.get(rel)
        if row and not args.full and int(row["size"]) == st.st_size and abs(float(row["mtime"]) - st.st_mtime) < 1:
            skipped += 1
            continue

        try:
            title, raw = extract_text(path)
            text = normalize_text(raw)
            if not text:
                raise ExtractError("файл пустой или текст не извлекается")
            chunks = build_chunks(to_paragraphs(text), cfg)
            if not chunks:
                raise ExtractError("не удалось нарезать текст на фрагменты")
        except ExtractError as exc:
            errors.append((rel, str(exc)))
            print(f"  [!] {rel}: {exc}")
            continue
        except OSError as exc:
            errors.append((rel, str(exc)))
            print(f"  [!] {rel}: {exc}")
            continue

        title = (title or "").strip() or guess_title(path, text)
        sha1 = hashlib.sha1(path.read_bytes()).hexdigest()

        if row:
            delete_file(con, int(row["id"]))
            updated += 1
        else:
            added += 1

        cur = con.execute(
            "INSERT INTO files(rel_path, title, ext, size, mtime, sha1, indexed_at, chunks) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (rel, title, path.suffix.lower(), st.st_size, st.st_mtime, sha1, utc_now(), len(chunks)),
        )
        file_id = int(cur.lastrowid)
        for ord_, (heading, body) in enumerate(chunks):
            c = con.execute(
                "INSERT INTO chunks(file_id, ord, heading, text) VALUES (?, ?, ?, ?)",
                (file_id, ord_, heading, body),
            )
            con.execute(
                "INSERT INTO chunks_fts(rowid, text, heading, title, text_stem, heading_stem, title_stem) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    int(c.lastrowid),
                    body,
                    heading,
                    title,
                    stem_text(body),
                    stem_text(heading),
                    stem_text(title),
                ),
            )

        pending += 1
        if pending >= 20:
            con.commit()
            pending = 0
        if not args.quiet:
            print(f"  [+] {rel}  ({len(chunks)} фрагм.)")

    for rel, row in existing.items():
        if rel not in found:
            delete_file(con, int(row["id"]))
            removed += 1

    con.commit()

    total_docs = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    total_chunks = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    elapsed = time.time() - started

    print()
    print(f"Готово за {elapsed:.1f} с.")
    print(f"  новых: {added}, обновлено: {updated}, без изменений: {skipped}, удалено: {removed}")
    print(f"  в базе: {total_docs} документов, {total_chunks} фрагментов")
    if too_large:
        print(f"  пропущено больших файлов: {len(too_large)}")
        for item in too_large[:10]:
            print(f"    - {item}")
    if errors:
        print(f"  ошибок: {len(errors)}")
        for rel, msg in errors[:10]:
            print(f"    - {rel}: {msg}")
    print(f"  база: {db_path(cfg)}")
    return 0


# --------------------------------------------------------------------------
# поиск
# --------------------------------------------------------------------------

def fts_quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def parse_query(query: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    positive: list[tuple[str, str]] = []
    negative: list[tuple[str, str]] = []

    def take_phrase(m: re.Match) -> str:
        phrase = m.group(1).strip()
        if phrase:
            positive.append(("phrase", phrase))
        return " "

    rest = re.sub(r'"([^"]*)"', take_phrase, query)

    for m in re.finditer(r"(-?)([^\s]+)", rest):
        sign, raw = m.group(1), m.group(2)
        for token in TOKEN_RE.findall(raw):
            (negative if sign else positive).append(("term", token))
    return positive, negative


def build_match_from(
    positive: list[tuple[str, str]], negative: list[tuple[str, str]]
) -> str | None:
    if not positive:
        return None

    columns = ("text_stem", "heading_stem", "title_stem")

    def render(item: tuple[str, str]) -> str:
        kind, value = item
        if kind == "phrase":
            quoted = fts_quote(stem_text(value))
        else:
            quoted = fts_quote(stem_word(value)) + "*"
        return " OR ".join(f"{column}:{quoted}" for column in columns)

    expr = " OR ".join(f"({render(item)})" for item in positive)
    if negative:
        neg = " OR ".join(f"({render(item)})" for item in negative)
        expr = f"({expr}) NOT ({neg})"
    return expr


def build_match(query: str) -> str | None:
    return build_match_from(*parse_query(query))


def make_snippet(
    text: str, positive: list[tuple[str, str]], width: int = 280
) -> str:
    """Строит фрагмент вокруг первого совпадения и подсвечивает слова.

    Подсветка делается по основам слов, поэтому «каска» подсветит «каску».
    """
    tokens = list(WORD_RE.finditer(text))
    if not tokens:
        return ""
    stems = [stem_word(m.group(0)) for m in tokens]
    marks = [False] * len(tokens)

    term_stems = [stem_word(value) for kind, value in positive if kind == "term"]
    for i, stem in enumerate(stems):
        if any(stem.startswith(term) for term in term_stems):
            marks[i] = True

    for kind, value in positive:
        if kind != "phrase":
            continue
        seq = [stem_word(w) for w in TOKEN_RE.findall(value)]
        if not seq:
            continue
        for i in range(len(stems) - len(seq) + 1):
            if all(stems[i + j] == seq[j] for j in range(len(seq))):
                for j in range(len(seq)):
                    marks[i + j] = True

    first = next((i for i, mark in enumerate(marks) if mark), None)
    if first is None:
        start = 0
    else:
        start = max(0, tokens[first].start() - width // 2)

    end = min(len(text), start + width)
    if start > 0:
        space = text.find(" ", start)
        if space != -1 and space < end:
            start = space + 1
    if end < len(text):
        space = text.rfind(" ", start, end)
        if space > start:
            end = space

    parts: list[str] = []
    last = start
    for i, m in enumerate(tokens):
        if m.start() < start:
            continue
        if m.end() > end:
            break
        if marks[i]:
            parts.append(text[last:m.start()])
            parts.append("«" + m.group(0) + "»")
            last = m.end()
    parts.append(text[last:end])

    fragment = re.sub(r"\s+", " ", "".join(parts)).strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{fragment}{suffix}"


def cmd_search(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    query = " ".join(args.query).strip()
    if not query:
        die("Пустой запрос.")

    expr = build_match(query)
    if not expr:
        die("В запросе нет слов для поиска.")

    positive, _negative = parse_query(query)

    limit = args.limit or int(cfg["search_limit"])
    per_file = args.per_file or int(cfg["search_per_file"])

    sql = """
        SELECT c.id AS chunk_id,
               f.id AS file_id,
               f.rel_path,
               f.title,
               c.heading,
               bm25(chunks_fts, 0, 0, 0, 1.0, 2.5, 1.5) AS score,
               c.text AS body
        FROM chunks_fts
        JOIN chunks c ON c.id = chunks_fts.rowid
        JOIN files  f ON f.id = c.file_id
        WHERE chunks_fts MATCH ?
    """
    params: list[object] = [expr]
    if args.inside:
        sql += " AND f.rel_path LIKE ?"
        params.append(f"%{args.inside}%")
    sql += " ORDER BY score LIMIT ?"
    params.append(limit * 6)

    try:
        rows = con.execute(sql, params).fetchall()
    except sqlite3.OperationalError as exc:
        die(f"Ошибка поискового запроса: {exc}\nПопробуйте переформулировать (например, убрать кавычки и дефисы).")

    results = []
    seen: dict[int, int] = {}
    for row in rows:
        fid = int(row["file_id"])
        if seen.get(fid, 0) >= per_file:
            continue
        seen[fid] = seen.get(fid, 0) + 1
        results.append(row)
        if len(results) >= limit:
            break

    if args.json:
        payload = [
            {
                "path": r["rel_path"],
                "title": r["title"],
                "heading": r["heading"],
                "score": round(-float(r["score"]), 4),
                "snippet": make_snippet(r["body"], positive),
            }
            for r in results
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not results:
        print(f"Ничего не найдено по запросу: {query}")
        print("Проверьте, что документы лежат в data/ и выполнена команда: kb.py index")
        return 1

    print(f"Найдено {len(results)} фрагм. по запросу: {query}\n")
    for i, r in enumerate(results, 1):
        heading = f"  ›  {r['heading']}" if r["heading"] else ""
        print(f"{i}) {r['rel_path']}{heading}")
        snippet = make_snippet(r["body"], positive)
        print(f"   {snippet}")
        print(f"   релевантность: {-float(r['score']):.3f}\n")
    return 0


# --------------------------------------------------------------------------
# прочие команды
# --------------------------------------------------------------------------

def find_file(con: sqlite3.Connection, target: str) -> sqlite3.Row:
    target = target.replace("\\", "/").strip()
    row = con.execute("SELECT * FROM files WHERE rel_path = ?", (target,)).fetchone()
    if row:
        return row
    rows = con.execute(
        "SELECT * FROM files WHERE rel_path LIKE ? ORDER BY length(rel_path)",
        (f"%{target}%",),
    ).fetchall()
    if not rows:
        die(f"Документ не найден в индексе: {target}")
    if len(rows) > 1:
        print("Найдено несколько документов, уточните путь:")
        for r in rows[:15]:
            print(f"  {r['rel_path']}")
        raise SystemExit(2)
    return rows[0]


def cmd_list(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    limit = args.limit or 100
    rows = con.execute(
        "SELECT rel_path, title, size, chunks, indexed_at FROM files "
        "ORDER BY rel_path LIMIT ?",
        (limit,),
    ).fetchall()
    if not rows:
        print("Индекс пуст. Положите документы в data/ и выполните: kb.py index")
        return 0
    print(f"{'Документ':<60} {'Размер':>9} {'Фрагм.':>7}  Проиндексирован")
    print("-" * 96)
    for r in rows:
        path = r["rel_path"]
        if len(path) > 58:
            path = "…" + path[-57:]
        print(f"{path:<60} {human_size(r['size']):>9} {r['chunks']:>7}  {r['indexed_at']}")
    total = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    if total > len(rows):
        print(f"\nПоказано {len(rows)} из {total}. Используйте --limit, чтобы вывести больше.")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    row = find_file(con, args.target)
    chunks = con.execute(
        "SELECT heading, text FROM chunks WHERE file_id = ? ORDER BY ord",
        (int(row["id"]),),
    ).fetchall()
    print(f"# {row['title'] or row['rel_path']}")
    print(f"# {row['rel_path']}  ({human_size(row['size'])}, {row['chunks']} фрагм.)\n")
    for ch in chunks:
        if ch["heading"]:
            print(f"## {ch['heading']}\n")
        print(ch["text"])
        print()
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    row = find_file(con, args.target)
    if not args.yes:
        answer = input(f"Удалить из индекса «{row['rel_path']}»? [y/N] ").strip().lower()
        if answer not in ("y", "yes", "д", "да"):
            print("Отменено.")
            return 0
    delete_file(con, int(row["id"]))
    con.commit()
    print(f"Удалено из индекса: {row['rel_path']}")
    print("Сам файл на диске не тронут.")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    docs = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    chunks = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    size = con.execute("SELECT COALESCE(SUM(size), 0) FROM files").fetchone()[0]
    last = con.execute("SELECT MAX(indexed_at) FROM files").fetchone()[0] or "—"
    db = db_path(cfg)
    print(f"Документов:       {docs}")
    print(f"Фрагментов:       {chunks}")
    print(f"Объём исходников: {human_size(size)}")
    print(f"База:             {db} ({human_size(db.stat().st_size) if db.exists() else 'нет'})")
    print(f"Последняя индексация: {last}")
    if docs:
        print("\nПо типам:")
        for r in con.execute(
            "SELECT ext, COUNT(*) AS n, SUM(size) AS s FROM files GROUP BY ext ORDER BY n DESC"
        ):
            print(f"  {r['ext'] or '(без расширения)':<8} {r['n']:>4} шт.  {human_size(r['s'] or 0)}")
    return 0


def _memory_status() -> tuple[int | None, int | None]:
    """Возвращает (всего_байт, свободно_байт) оперативной памяти."""
    if os.name == "nt":
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        try:
            ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        except Exception:
            ok = 0
        if ok:
            return int(status.ullTotalPhys), int(status.ullAvailPhys)
        return None, None

    try:
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        return int(total), None
    except (AttributeError, ValueError, OSError):
        return None, None


def _nvidia_gpu() -> tuple[str | None, int | None]:
    """Имя видеокарты и объём видеопамяти через nvidia-smi, если он есть."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    for line in out.stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[1].isdigit():
            return parts[0], int(parts[1])
    return None, None


def detect_hardware() -> dict:
    total, avail = _memory_status()
    gpu, vram = _nvidia_gpu()
    return {
        "ram_total_gb": round(total / 1024**3, 1) if total else None,
        "ram_avail_gb": round(avail / 1024**3, 1) if avail else None,
        "cpu_logical": os.cpu_count() or 1,
        "gpu_name": gpu,
        "vram_mb": vram,
    }


def installed_model_names() -> list[str]:
    """Имена .gguf на диске — по ним видно, какие модели уже доступны."""
    names = []
    for folder in ("llm", "embed"):
        base = ROOT / "models" / folder
        if base.is_dir():
            names.extend(p.name.lower() for p in base.glob("*.gguf"))
    return names


def _pick_installed(candidates: list[tuple[str, str]], installed: list[str]) -> tuple[str, str]:
    for needle, tag in candidates:
        for name in installed:
            if needle in name:
                return needle, tag
    return candidates[0]


def plan_for(hw: dict, installed: list[str] | None = None) -> dict:
    """Подбирает профиль, контекст и модель под объём ОЗУ и видеопамять."""
    installed = installed if installed is not None else installed_model_names()
    ram = hw.get("ram_total_gb") or 0
    vram = hw.get("vram_mb") or 0

    if ram and ram < 10:
        profile = "low"
    elif ram and ram < 24:
        profile = "medium"
    else:
        profile = "high"

    if profile == "low":
        ctx = 2048 if ram >= 6 else 1024
        model_key, model_tag = _pick_installed(
            [("1.5b", "qwen2.5:1.5b"), ("1.7b", "qwen3:1.7b"), ("0.5b", "qwen2.5:0.5b")],
            installed,
        )
        threads = max(2, (hw.get("cpu_logical") or 2) // 2)
        webui_ok = False
        note = "мало ОЗУ: лучше KoboldCpp или поиск по базе, без Open WebUI"
    elif profile == "medium":
        ctx = 4096
        model_key, model_tag = _pick_installed(
            [("4b", "qwen3:4b"), ("3b", "qwen2.5:3b")], installed
        )
        threads = 0
        webui_ok = True
        note = "16 ГБ: хватает на Open WebUI и модель 3-4B"
    else:
        ctx = 8192
        model_key, model_tag = _pick_installed(
            [("8b", "qwen3:8b"), ("4b", "qwen3:4b")], installed
        )
        threads = 0
        webui_ok = True
        note = "много ОЗУ: можно модель 8B и длинный контекст"

    return {
        "profile": profile,
        "ctx": ctx,
        "threads": threads,
        "model": model_tag,
        "model_file": model_key,
        "webui_ok": webui_ok,
        "lowvram": bool(vram and vram <= 4096),
        "note": note,
    }


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config()
    data_dir = resolve(cfg, "data_dir")
    index_dir = resolve(cfg, "index_dir")
    db = db_path(cfg)
    print(f"Корень:      {ROOT}")
    print(f"Python:      {sys.version.split()[0]} ({sys.executable})")
    portable = (ROOT / "runtime" / "python" / "python.exe").resolve()
    print(f"Портативный: {'да' if Path(sys.executable).resolve() == portable else 'нет (используется системный Python)'}")
    print(f"SQLite:      {sqlite3.sqlite_version}")
    try:
        probe = sqlite3.connect(":memory:")
        probe.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        probe.close()
        print("FTS5:        да")
    except Exception as exc:
        print(f"FTS5:        НЕТ ({exc})")

    files = 0
    total = 0
    if data_dir.exists():
        for p in data_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in {e.lower() for e in cfg["extensions"]}:
                files += 1
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    print(f"data/:       {data_dir} — {files} файлов, {human_size(total)}")
    print(f"index/:      {index_dir} — {'есть' if db.exists() else 'базы ещё нет'}"
          + (f", {human_size(db.stat().st_size)}" if db.exists() else ""))

    try:
        free = shutil.disk_usage(ROOT).free
        print(f"Свободно:    {human_size(free)} на {ROOT.drive}")
    except Exception:
        pass

    checks = [
        ("Ollama", ROOT / "apps" / "ollama" / "ollama.exe"),
        ("KoboldCpp", ROOT / "apps" / "koboldcpp" / "koboldcpp.exe"),
        ("KoboldCpp (nocuda)", ROOT / "apps" / "koboldcpp" / "koboldcpp-nocuda.exe"),
        ("ComfyUI", ROOT / "apps" / "comfyui" / "ComfyUI_windows_portable" / "ComfyUI" / "main.py"),
        ("Open WebUI", ROOT / "venv" / "Scripts" / "open-webui.exe"),
        ("pypdf", None),
    ]
    print("\nКомпоненты:")
    for name, path in checks:
        if path is None:
            try:
                import pypdf  # noqa: F401
                print(f"  {name:<20} есть")
            except ImportError:
                print(f"  {name:<20} нет (нужен только для PDF)")
        else:
            print(f"  {name:<20} {'есть' if path.exists() else 'нет'}")

    models = ROOT / "models"
    model_files = [p for p in models.rglob("*") if p.is_file() and p.suffix.lower() in (".gguf", ".bin", ".safetensors", ".ggml")] if models.exists() else []
    model_size = sum(p.stat().st_size for p in model_files)
    print(f"\nМодели:      {len(model_files)} файлов, {human_size(model_size)}")

    print("\nЖелезо и профиль:")
    hw = detect_hardware()
    plan = plan_for(hw)
    if hw.get("ram_total_gb"):
        mem = f"{hw['ram_total_gb']:.1f} ГБ"
        if hw.get("ram_avail_gb") is not None:
            mem += f" (свободно {hw['ram_avail_gb']:.1f} ГБ)"
        print(f"  ОЗУ:        {mem}")
    else:
        print("  ОЗУ:        определить не удалось")
    print(f"  Процессор:  {hw.get('cpu_logical') or '?'} потоков")
    if hw.get("gpu_name"):
        print(f"  Видеокарта: {hw['gpu_name']}, {hw['vram_mb']} МБ")
    else:
        print("  Видеокарта: NVIDIA не найдена (CPU/Vulkan)")
    prof_ru = {"low": "слабый (до 10 ГБ)", "medium": "средний (10-24 ГБ)", "high": "мощный (24 ГБ+)"}
    installed = [p.name.lower() for p in model_files if p.suffix.lower() == ".gguf"]
    ctx_note = "" if plan["model_file"] in " ".join(installed) else " — скачайте: launchers\\pull.cmd " + plan["model"]
    print(f"  Профиль:    {plan['profile']} — {prof_ru.get(plan['profile'], '')}")
    print(f"  Контекст:   {plan['ctx']} токенов")
    print(f"  Модель:     {plan['model']}{ctx_note}")
    return 0


def cmd_vacuum(args: argparse.Namespace) -> int:
    cfg = load_config()
    con = connect(cfg)
    before = db_path(cfg).stat().st_size
    con.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.commit()
    after = db_path(cfg).stat().st_size
    print(f"База сжата: {human_size(before)} → {human_size(after)}")
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kb.py",
        description="Портативная база знаний: индексация документов и поиск (SQLite FTS5).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_index = sub.add_parser("index", help="проиндексировать папку data/")
    p_index.add_argument("--full", action="store_true", help="пересобрать индекс с нуля")
    p_index.add_argument("--quiet", action="store_true", help="не выводить каждый файл")
    p_index.set_defaults(func=cmd_index)

    p_search = sub.add_parser("search", help="найти документы")
    p_search.add_argument("query", nargs="+", help="поисковый запрос")
    p_search.add_argument("-n", "--limit", type=int, default=0, help="сколько результатов вывести")
    p_search.add_argument("--per-file", type=int, default=0, help="сколько фрагментов на документ")
    p_search.add_argument("--inside", default="", help="искать только в путях, содержащих подстроку")
    p_search.add_argument("--json", action="store_true", help="вывести результат в JSON")
    p_search.set_defaults(func=cmd_search)

    p_list = sub.add_parser("list", help="список документов в индексе")
    p_list.add_argument("--limit", type=int, default=0)
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="показать документ целиком")
    p_show.add_argument("target", help="путь документа (можно часть пути)")
    p_show.set_defaults(func=cmd_show)

    p_remove = sub.add_parser("remove", help="убрать документ из индекса")
    p_remove.add_argument("target", help="путь документа (можно часть пути)")
    p_remove.add_argument("--yes", action="store_true", help="без подтверждения")
    p_remove.set_defaults(func=cmd_remove)

    p_stats = sub.add_parser("stats", help="статистика базы")
    p_stats.set_defaults(func=cmd_stats)

    p_doctor = sub.add_parser("doctor", help="проверить окружение и компоненты")
    p_doctor.set_defaults(func=cmd_doctor)

    p_vacuum = sub.add_parser("vacuum", help="сжать базу")
    p_vacuum.set_defaults(func=cmd_vacuum)

    return parser


def main(argv: list[str] | None = None) -> int:
    setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
