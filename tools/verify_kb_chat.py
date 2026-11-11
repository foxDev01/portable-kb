# -*- coding: utf-8 -*-
"""verify_kb_chat.py — быстрая проверка RAG-модели qwen2.5-coder-docs.

Пример: runtime\\python\\python.exe tools\\verify_kb_chat.py [вопрос]
Ответ пишется в index\\chat_verify.txt (UTF-8).
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8081"

SYSTEM_SIGNIN = "/api/v1/auths/signin"
QUESTION = sys.argv[1] if len(sys.argv) > 1 else "Как в C++ вставить элемент в std::map и узнать, была ли вставка новой?"


def main() -> int:
    req = urllib.request.Request(
        BASE + SYSTEM_SIGNIN,
        data=json.dumps({"email": "", "password": ""}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        token = json.loads(resp.read().decode("utf-8"))["token"]

    payload = {
        "model": "qwen2.5-coder-docs",
        "messages": [{"role": "user", "content": QUESTION}],
        "stream": False,
    }
    req = urllib.request.Request(
        BASE + "/api/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={**{"Authorization": "Bearer " + token}, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        text = d["choices"][0]["message"]["content"]
        out = "MODEL: " + str(d.get("model", "?")) + "\nANSWER:\n" + text
    except urllib.error.HTTPError as e:
        out = "HTTPERROR " + str(e.code) + ":\n" + e.read().decode("utf-8", "replace")[:600]

    (ROOT / "index" / "chat_verify.txt").write_text(out + "\n", encoding="utf-8")
    print("written index/chat_verify.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
