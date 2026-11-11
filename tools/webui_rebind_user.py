#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""webui_rebind_user.py — «переезд» данных Open WebUI на другой ПК.

История чатов и knowledge-базы привязаны к UUID локального пользователя
(WEBUI_AUTH=false автосоздаёт admin@localhost с новым UUID на каждой машине).
После переноса диска нужно перепривязать данные к UUID текущего пользователя.

Что делает:
  1. находит текущего админа (admin@localhost) в webui.db;
  2. находит «старые» UUID, на которые ссылаются данные;
  3. перепривязывает chat/file/folder/knowledge/note/prompt к текущему UUID;
  4. после этого история и знания видны в Open WebUI как раньше.

Запуск (только ПОСЛЕ остановки веб-сервера):
  runtime\python\python.exe tools\webui_rebind_user.py        (Windows, путь по умолчанию)
  python3 tools/webui_rebind_user.py                          (Linux)

Опциональный аргумент — путь к каталогу данных WebUI (DATA_DIR).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def resolve_data_dir(arg: str | None) -> Path:
    if arg:
        p = Path(arg)
        return p if p.name == "webui" else p
    # Windows по умолчанию: AI_ROOT/index/webui
    return ROOT / "index" / "webui"


def main() -> int:
    data_dir = resolve_data_dir(sys.argv[1] if len(sys.argv) > 1 else None)
    db = data_dir / "webui.db"
    if not db.exists():
        print(f"!! Не найдено {db}. Укажи путь: python {sys.argv[0]} <путь к webui>")
        return 1

    con = sqlite3.connect(str(db), timeout=15)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    # текущий админ
    admins = cur.execute(
        "SELECT id, email, role FROM user WHERE email = 'admin@localhost' ORDER BY rowid DESC"
    ).fetchall()
    if not admins:
        print("!! Пользователь admin@localhost не найден — файлы не те или база повреждена.")
        con.close()
        return 1
    current_id = admins[0]["id"]

    # «старые» пользователи, у которых есть привязанные данные
    legacy_ids: set[str] = set()
    for table, col in (
        ("chat", "user_id"), ("file", "user_id"), ("folder", "user_id"),
        ("knowledge", "user_id"), ("note", "user_id"), ("prompt", "user_id"),
    ):
        try:
            for (u,) in cur.execute(f"SELECT DISTINCT {col} FROM {table}"):
                if u and u != current_id:
                    legacy_ids.add(u)
        except sqlite3.Error:
            pass
    legacy_ids.discard(current_id)

    if not legacy_ids:
        print("OK: переназначать ничего не надо, данные уже привязаны к текущему пользователю.")
        con.close()
        return 0

    print("Текущий пользователь:", current_id)
    print("Перепривязываем данные от:", ", ".join(sorted(legacy_ids)))

    try:
        cur.execute("BEGIN")
        for table, col in (
            ("chat", "user_id"), ("file", "user_id"), ("folder", "user_id"),
            ("knowledge", "user_id"), ("note", "user_id"), ("prompt", "user_id"),
        ):
            for old in legacy_ids:
                cur.execute(f"UPDATE {table} SET {col} = ? WHERE {col} = ?", (current_id, old))
        con.commit()
    except sqlite3.Error as e:
        con.rollback()
        print("!! Ошибка переназначения:", e)
        con.close()
        return 1

    # убрать пустышки-пользователей, кроме текущего админа
    for old in legacy_ids:
        try:
            cur.execute("DELETE FROM user WHERE id = ? AND id != ?", (old, current_id))
            con.commit()
        except sqlite3.Error:
            try:
                con.rollback()
            except sqlite3.Error:
                pass

    print("Готово! Открой Open WebUI — история чатов и knowledge-базы на месте.")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
