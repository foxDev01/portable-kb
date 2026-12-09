# Запуск AI_SSD на Linux

Папку можно перенести на Linux-машину (rsync/tar). Для сохранения жёстких ссылок копируйте в пределах одной ФС, например:
`tar -czf ai-ssd.tar.gz AI_SSD/` или `rsync -aH AI_SSD/ /путь/назначения/`.

## Что работает «как есть»
| Компонент | Путь | Комментарий |
|---|---|---|
| База знаний и поиск `kb.py` | `kb.py`, `config.json` | Чистый Python, относительные пути |
| Документы | `data/` | Файлы как есть |
| Индекс FTS | `index/kb.sqlite` | SQLite |
| Модели Ollama (blobs/manifests) | `models/llm/` | GGUF/манифесты кросс-платформенные, переиспользуются |
| Данные Open WebUI | `index/webui/` | Чаты, настройки, knowledge/векторы (SQLite + Chroma) |
| Сборники для WebUI | `index/webdocs-build/` | Текстовые корпуса/бины |
| Бэкапы | `backup/` | Архивы |

## Что нужно установить/заменить нативно под Linux
| Компонент | Что использовать на Linux |
|---|---|
| Ollama | Системный Ollama (`curl -fsSL https://ollama.com/install.sh | sh`) или portable в `apps/ollama-linux/` (см. `linux/update-ollama.sh`) |
| Python | Системный `python3` + venv (Windows `runtime\python` не используется) |
| Open WebUI | `python3 -m venv venv && venv/bin/pip install open-webui pypdf` (данные берутся из `index/webui`) |
| KoboldCpp | Linux-сборка (например `koboldcpp-linux-x64`) — отдельная установка, GGUF из `models/llm/` можно использовать |
| ComfyUI | Установка из исходников/под Linux (Windows portable не подходит); модели в `models/sd/` можно переиспользовать при правильных путях |
| Лаунчеры/утилиты | Скрипты в `linux/` вместо `*.cmd`/PowerShell |

## Быстрый старт
```bash
cd /путь/к/AI_SSD
chmod +x linux/*.sh

# (один раз) подготовка Open WebUI
python3 -m venv venv
venv/bin/pip install open-webui pypdf

# (при необходимости) установить/обновить Ollama в apps/ollama-linux
linux/update-ollama.sh

# проверка окружения
linux/doctor.sh

# запуск
linux/start.sh        # Ollama + Open WebUI (http://127.0.0.1:8081)
linux/search.sh "запрос"
linux/stop.sh
```

## Скрипты `linux/`
- `_env.sh` — общие переменные окружения (`AI_ROOT`, `OLLAMA_MODELS`, `DATA_DIR`, `HF_HOME`, выбор `PY` и т.д.), подключается другими скриптами.
- `start.sh` — запуск Ollama и Open WebUI (повторный запуск пропускает уже работающие сервисы).
- `stop.sh` — остановка сервисов на портах 8081/11434/5001.
- `search.sh` — локальный поиск через `kb.py` (FTS5).
- `doctor.sh` — базовая диагностика окружения/компонентов.
- `update-ollama.sh` — скачать актуальный Linux-релиз Ollama в `apps/ollama-linux/` с бэкапом предыдущей версии (модели в `models/llm` не трогаются). Опции: `--no-stop`, `--keep-backup`.
- `update-webui.sh` — обновить `open-webui` в `venv` (`pip install -U open-webui`). Опция: `--no-stop`.

## Переменные окружения (основные)
```bash
export AI_ROOT="/путь/к/AI_SSD"
export OLLAMA_MODELS="$AI_ROOT/models/llm"
export DATA_DIR="$AI_ROOT/index/webui"
export HF_HOME="$AI_ROOT/models/hf"
export WEBUI_AUTH=false
export WEBUI_SECRET_KEY='local-kb-portable-secret-key-2026'
export PYTHONUTF8=1
```
(обычно достаточно `linux/_env.sh`, задавать вручную не обязательно)

## Обновление компонентов на Linux
- **Ollama (portable в папке проекта):** `linux/update-ollama.sh` (требуются `curl`, `tar`, `python3`; для `.tar.zst` — `zstd`). Модели в `models/llm` сохраняются.
- **Open WebUI:** сделать бэкап `index/webui`, затем `linux/update-webui.sh` (или `venv/bin/pip install -U open-webui`).
- **Модели Ollama:** запустить Ollama и выполнить `ollama pull <model>` (при `OLLAMA_MODELS=$AI_ROOT/models/llm` модели попадут в папку проекта).
- **GGUF/SD-модели:** добавлять/заменять файлы в `models/llm/` и `models/sd/`.

## Особенности
- **Порты:** 8081 (WebUI), 11434 (Ollama), 5001 (KoboldCpp), 8188 (ComfyUI).
- **GPU:** зависит от драйверов и сборок (NVIDIA/ROCm). Ollama обычно использует доступный ускоритель автоматически; KoboldCpp/ComfyUI требуют соответствующих Linux-сборок и зависимостей.
- **Совместимость данных:** `index/webui` (в т.ч. векторы knowledge) переносится между Windows/Linux; при смене версии Open WebUI возможны миграции БД.
- **`tools/sysinfo.py` и часть Windows-скриптов:** ориентированы на Windows (`.ps1/.cmd`); на Linux используйте аналоги из `linux/` и стандартные системные утилиты.
