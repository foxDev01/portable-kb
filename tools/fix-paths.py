#!/usr/bin/env python
"""Repair absolute paths after the drive letter or folder changes.

The stack stays portable, but a few places on Windows embed absolute paths:
  * venv/pyvenv.cfg          (home/executable/command)
  * venv/Scripts/*.exe       (console-script shebangs)
  * venv/Scripts/activate*   (VIRTUAL_ENV, PATH)
  * index/webui/webui.db     (file.path of knowledge files)

Run it whenever the folder is moved to another drive letter. The launchers
call it automatically through launchers/_env.cmd when pyvenv.cfg is stale.

Usage:  python tools/fix-paths.py [--dry-run]
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / "venv"
CFG = VENV / "pyvenv.cfg"
DB = ROOT / "index" / "webui" / "webui.db"

dry = "--dry-run" in sys.argv
changes = 0


def say(msg: str) -> None:
    print(msg)


def same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def replace_bytes(path: Path, old: bytes, new: bytes) -> bool:
    """Byte-level replace (console codepage safe)."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if old not in data:
        return False
    if not dry:
        path.write_bytes(data.replace(old, new))
    return True


def patch_exe(path: Path, old: bytes, new: bytes) -> bool:
    """Rewrite the '#!...python.exe' shebang inside a console-script wrapper."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if old not in data:
        return False
    i = data.find(b"#!")
    while i != -1:
        j = data.find(b"\n", i)
        if j == -1:
            break
        line = data[i:j]
        if old in line:
            fixed = line.replace(old, new)
            if not dry:
                path.write_bytes(data[:i] + fixed + data[j:])
            return True
        i = data.find(b"#!", j + 1)
    return False


def read_cfg() -> dict[str, str]:
    cfg = {}
    for line in CFG.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip().lower()] = v.strip()
    return cfg


def old_root_from_cfg(cfg: dict[str, str]) -> str:
    """Project root the venv was created in."""
    command = cfg.get("command", "")
    if " -m venv " in command:
        venv_path = command.rsplit(" -m venv ", 1)[1].strip().strip('"')
        return str(Path(venv_path).parent)
    home = cfg.get("home", "")
    if home:
        return str(Path(home).parent.parent)
    return ""


def fix_venv() -> None:
    global changes
    if not CFG.exists():
        say("[skip] no venv/pyvenv.cfg")
        return

    cfg = read_cfg()
    old_root = old_root_from_cfg(cfg)
    if not old_root:
        say("[skip] cannot determine old project root from pyvenv.cfg")
        return

    if same(old_root, str(ROOT)):
        say("[ok] pyvenv.cfg already points at " + str(ROOT))
        return

    say("[fix] venv root: %s -> %s" % (old_root, ROOT))
    if not dry:
        text = CFG.read_text(encoding="utf-8", errors="replace")
        CFG.write_text(text.replace(old_root, str(ROOT)), encoding="utf-8", newline="\n")
    changes += 1

    old_b = old_root.encode("mbcs", "replace")
    new_b = str(ROOT).encode("mbcs", "replace")

    scripts = VENV / "Scripts"
    exes = patched = 0
    for exe in scripts.glob("*.exe"):
        exes += 1
        if patch_exe(exe, old_b, new_b):
            patched += 1
    if patched:
        say("[fix] console scripts rewired: %d/%d" % (patched, exes))
        changes += patched

    done = 0
    for name in ("activate", "activate.bat", "Activate.ps1", "deactivate.bat"):
        p = scripts / name
        if p.exists() and replace_bytes(p, old_b, new_b):
            done += 1
    if done:
        say("[fix] activate scripts rewired: %d" % done)
        changes += done


def fix_db() -> None:
    global changes
    if not DB.exists():
        say("[skip] no index/webui/webui.db")
        return
    try:
        con = sqlite3.connect(str(DB))
        cur = con.cursor()
        where = "path like ? or path like ?"
        args = ("%\\index\\webui\\%", "%/index/webui/%")
        rows = cur.execute("select count(*) from file where " + where, args).fetchone()[0]
        if not rows:
            say("[ok] webui.db paths are correct")
            con.close()
            return
        stale = cur.execute("select path from file where " + where + " limit 1", args).fetchone()[0]
        marker = "\\index\\webui"
        idx = stale.find(marker)
        if idx < 0:
            say("[warn] cannot parse webui.db path: " + stale)
            con.close()
            return
        old_root = stale[:idx]
        new_root = str(ROOT)
        if same(old_root, new_root):
            say("[ok] webui.db paths already point at " + new_root)
            con.close()
            return
        say("[fix] webui.db file.path: %s -> %s (%d rows)" % (old_root, new_root, rows))
        if not dry:
            cur.execute(
                "update file set path = ? || substr(path, ?) where " + where,
                (new_root, len(old_root) + 1) + args,
            )
            con.commit()
        changes += rows
        con.close()
    except sqlite3.Error as exc:
        say("[warn] webui.db busy or unreadable (%s); stop Open WebUI and retry" % exc)


def main() -> int:
    say("AI_SSD path repair, root = " + str(ROOT) + (" [dry-run]" if dry else ""))
    fix_venv()
    fix_db()
    say("Done: %d change(s)." % changes if changes else "Nothing to repair.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
