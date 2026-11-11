# Запуск AI_SSD на Linux

Папку целиком переносят на Linux-машину (rsync/tar — жёсткие ссылки сохраняются:
`tar -czf ai-ssd.tar.gz AI_SSD/` и распаковка на той же ФС-структуре сохраняет
связи; при rsync используйте `rsync -aH`).

## Что работает «как есть» (копировать нечего менять)

| Компонент | Путь | Почему переносится |
|---|---|---|
| База знаний и поиск kb.py | `kb.py`, `config.json` | чистый Python, пути в `config.json` относительные |
| Документы | `data/` | просто файлы |
| Индекс kb.py | `index/kb.sqlite` | обычный SQLite |
| Модели Ollama | `models/llm` (блобы + manifests) | формат GGUF кросс-платформенный |
| Векторы knowledge WebUI | `index/webui/` | SQLite + Chroma-файлы, без пересчёта |
| Текстовые сборники | `index/webdocs-build` | обычные .txt |
| MDN-исходники | `data/Справочники/MDN Web` | обычные .md |
| Резервная копия | `backup/` | обычный tar.gz |

## Что нужно заменить

| Компонент | Что взять на Linux |
|---|---|
| Ollama | официальный Linux-бинарник (`curl -fsSL https://ollama.com/install.sh \| sh`) или tgz со страницы релизов; каталог моделей указать `OLLAMA_MODELS=/путь/AI_SSD/models/llm` |
| KoboldCpp | сборка `koboldcpp-linux-x64` (CUDA) или `koboldcpp-linux-x64-cu121`; CUDA-вариант требует свежего драйвера NVIDIA |
| ComfyUI | портативная папка `ComfyUI_windows_portable` в Linux не работает (внутри Windows-exe); ставится из исходников: `git clone` + `pip install -r requirements.txt` |
| Open WebUI | `pip install open-webui` в venv; существующий `index/webui` (знания/векторы/чаты)/fw переносится — ретрекинг не нужен |
| Python | системный `python3.12` + `pip install pypdf` — runtime\python (Windows-порт) не используется |
| Лаунчеры | вместо `*.cmd` — скрипты из папки `linux/` (start.sh, stop.sh, ...) |

## Переменные окружения (linux особый):

```bash
export AI_ROOT="$(pwd)"          # каталог AI_SSD
export OLLAMA_MODELS="$AI_ROOT/models/llm"
export DATA_DIR="$AI_ROOT/index/webui"
export HF_HOME="$AI_ROOT/models/hf"
export WEBUI_AUTH=false
export WEBUI_SECRET_KEY='local-kb-portable-secret-key-2026'   # тот же ключ — token/сессии переносимы
export PYTHONUTF8=1
```

## Быстрый запуск

```bash
cd /путь/к/AI_SSD
chmod +x linux/*.sh
linux/start.sh        # ollama serve + open-webui, открыть :8081
linux/search.sh "запрос"     # поиск по базе (kb.py)
linux/stop.sh
```

Предусловие: `python3 -m venv venv && venv/bin/pip install open-webui pypdf`
(одноразовая установка; ~2 ГБ, как на Windows).

## Особенности

- **Hardlink .gguf**: tar/rsync сохраняют связи, если источник получатель на той же ФС.
  Если модель переместилась без связей, повторной `ln` не нужно — KoboldCpp читает файл напрямую.
- **GPU**: у Ollama CUDA/ROCm работает из коробки при свежем драйвере. PyTorch ComfyUI в Linux использует
  официальный `pip install torch --index-url https://download.pytorch.org/whl/cu121`.
- **Кэш `models/hf`**: на Windows он хранится как обычные файлы (без симлинков) и на Linux
  работает без изменений.
- **Порты**: 8081 (WebUI), 11434 (Ollama); на Linux они свободны по умолчанию.
- **Профиль железа**: `tools/sysinfo.py` работает и на Linux (ctypes-ветка для ОЗУ
  обрабатывает POSIX через os.sysconf; nvidia-smi определяется поиском в PATH).
