#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simple local UI for extracting notes (MIDI) from audio via basic-pitch (ONNX)."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "Notes"
PY = Path(sys.executable)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("basic-pitch — аудио в ноты (MIDI)")
        self.geometry("760x520")
        self.minsize(640, 420)

        self.files: list[str] = []
        self.out_dir = tk.StringVar(value=str(DEFAULT_OUT))
        self.status = tk.StringVar(value="Готово. Выберите аудиофайл(ы).")
        self.proc: subprocess.Popen | None = None
        self.q: queue.Queue[str | tuple] = queue.Queue()

        self._build()
        self.after(100, self._poll)

    def _build(self):
        pad = {"padx": 8, "pady": 4}

        frm = ttk.Frame(self)
        frm.pack(fill="x", **pad)

        ttk.Label(frm, text="Аудиофайлы:").grid(row=0, column=0, sticky="w")
        self.files_lbl = ttk.Label(frm, text="(не выбрано)", foreground="#555")
        self.files_lbl.grid(row=0, column=1, sticky="w", padx=6)

        btns = ttk.Frame(frm)
        btns.grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Button(btns, text="Выбрать файлы...", command=self.pick_files).pack(side="left")
        ttk.Button(btns, text="Очистить", command=self.clear_files).pack(side="left", padx=6)

        outfrm = ttk.Frame(self)
        outfrm.pack(fill="x", **pad)
        ttk.Label(outfrm, text="Папка результатов:").pack(anchor="w")
        row = ttk.Frame(outfrm)
        row.pack(fill="x")
        self.out_entry = ttk.Entry(row, textvariable=self.out_dir)
        self.out_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Обзор...", command=self.pick_out).pack(side="left", padx=6)
        ttk.Button(row, text="Открыть", command=self.open_out).pack(side="left")

        runfrm = ttk.Frame(self)
        runfrm.pack(fill="x", **pad)
        self.run_btn = ttk.Button(runfrm, text="Извлечь ноты (MIDI)", command=self.run)
        self.run_btn.pack(side="left")
        self.stop_btn = ttk.Button(runfrm, text="Стоп", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        ttk.Label(runfrm, text="(движок: ONNX, первый запуск может докачать модель)").pack(side="left", padx=8)

        ttk.Label(self, textvariable=self.status).pack(fill="x", padx=10, pady=(2, 0))

        logfrm = ttk.LabelFrame(self, text="Лог")
        logfrm.pack(fill="both", expand=True, padx=8, pady=6)
        self.log = scrolledtext.ScrolledText(logfrm, wrap="word", height=14, state="disabled")
        self.log.pack(fill="both", expand=True, padx=4, pady=4)

        self.drop_hint = ttk.Label(
            self,
            text="Подсказка: можно запускать из launchers\\basic-pitch-ui.cmd. MIDI откроется в MuseScore/Reaper и т.п.",
            foreground="#666",
        )
        self.drop_hint.pack(anchor="w", padx=10, pady=(0, 8))

    def log_write(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def pick_files(self):
        paths = filedialog.askopenfilenames(
            title="Выберите аудиофайлы",
            filetypes=[
                ("Аудио", "*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.wma"),
                ("Все файлы", "*.*"),
            ],
        )
        if paths:
            self.files = list(paths)
            self._update_files_label()

    def clear_files(self):
        self.files = []
        self._update_files_label()

    def _update_files_label(self):
        if not self.files:
            self.files_lbl.config(text="(не выбрано)")
        elif len(self.files) == 1:
            self.files_lbl.config(text=Path(self.files[0]).name)
        else:
            self.files_lbl.config(text=f"{len(self.files)} файлов: " + ", ".join(Path(p).name for p in self.files[:3]) + ("…" if len(self.files) > 3 else ""))

    def pick_out(self):
        d = filedialog.askdirectory(title="Папка для результатов", initialdir=self.out_dir.get() or str(DEFAULT_OUT))
        if d:
            self.out_dir.set(d)

    def open_out(self):
        d = Path(self.out_dir.get() or str(DEFAULT_OUT))
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(d))
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))

    def run(self):
        if self.proc is not None:
            return
        if not self.files:
            messagebox.showwarning("Нет файлов", "Сначала выберите один или несколько аудиофайлов.")
            return
        out = Path(self.out_dir.get().strip() or str(DEFAULT_OUT))
        out.mkdir(parents=True, exist_ok=True)

        cmd = [str(PY), "-m", "basic_pitch.predict", "--model-serialization", "onnx", str(out)] + self.files
        self.log_write("\n$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd) + "\n\n")
        self.status.set("Выполняется…")
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def worker():
            try:
                env = os.environ.copy()
                env.setdefault("PYTHONUTF8", "1")
                self.proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    cwd=str(ROOT),
                    env=env,
                )
                assert self.proc.stdout is not None
                for line in self.proc.stdout:
                    self.q.put(line)
                rc = self.proc.wait()
                self.q.put(("done", rc, str(out)))
            except Exception as e:
                self.q.put(("error", str(e)))
            finally:
                self.proc = None

        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.status.set("Останавливаю…")
            except Exception:
                pass

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, tuple):
                    if item[0] == "done":
                        rc, out = item[1], item[2]
                        self.run_btn.config(state="normal")
                        self.stop_btn.config(state="disabled")
                        if rc == 0:
                            self.status.set(f"Готово. Результаты: {out}")
                            self.log_write(f"\n[OK] Завершено. MIDI в: {out}\n")
                        else:
                            self.status.set(f"Ошибка (код {rc}). См. лог.")
                            self.log_write(f"\n[!] Код выхода: {rc}\n")
                    elif item[0] == "error":
                        self.run_btn.config(state="normal")
                        self.stop_btn.config(state="disabled")
                        self.status.set("Ошибка запуска.")
                        self.log_write(f"\n[!] {item[1]}\n")
                else:
                    self.log_write(item)
        except queue.Empty:
            pass
        self.after(100, self._poll)


def main():
    try:
        app = App()
        app.mainloop()
    except Exception as e:
        messagebox.showerror("Ошибка", str(e))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
