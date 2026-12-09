# apps — сторонние программы

Сюда распаковываются портативные приложения. Ничего не устанавливается в систему.

```
apps/
├── ollama/      ollama.exe + lib/                     движок LLM (v0.40.21)
├── koboldcpp/   koboldcpp.exe       (CUDA, 630 МБ)
│                koboldcpp-nocuda.exe (Vulkan/CPU, 86 МБ)
└── comfyui/     ComfyUI_windows_portable/            генерация изображений (v0.47.5)
```

Open WebUI ставится не сюда, а в `../venv` (см. `launchers/setup-webui.cmd`).

## Что уже установлено

| Программа | Версия | Запуск |
|---|---|---|
| Ollama | 0.40.21 | `launchers\ollama.cmd` |
| KoboldCpp | 1.126.2 | `launchers\koboldcpp.cmd` |
| ComfyUI | 0.47.5 | `launchers\comfyui.cmd` |
| Open WebUI | 0.14.0 | `launchers\webui.cmd` |

## Ollama

`launchers\ollama.cmd` задаёт `OLLAMA_MODELS=<папка проекта>\models\llm`, поэтому модели
остаются на этом диске. API — `http://127.0.0.1:11434`. Проверено: `qwen3:4b`
работает на GPU, 100% слоёв на видеокарте.

## KoboldCpp

`launchers\koboldcpp.cmd` берёт первую `.gguf` из `models\llm` и по умолчанию
запускает `koboldcpp-nocuda.exe`.

Модель и контекст подбираются автоматически под железо (см. `launchers\_env.cmd` и
`launchers\profile.cmd`): на слабом ПК (до 10 ГБ ОЗУ) — `qwen2.5-1.5b` с контекстом
2048, на среднем — `qwen3-4b` с 4096, на мощном — тот же 4B с контекстом 8192.
Если видеопамяти меньше 4 ГБ, автоматически добавляется `--lowvram`.

Для кодовых задач укажите модель напрямую:

```
set AI_MODEL=%AI_ROOT%\models\llm\qwen2.5-coder-7b-instruct-q4_k_m.gguf
launchers\koboldcpp.cmd
```

Почему по умолчанию не CUDA-сборка: на старом драйвере NVIDIA 528.92 она падала с ошибкой
`the provided PTX was compiled with an unsupported toolchain` — драйвер не умел
запускать скомпилированный код. Сейчас стоит драйвер 621.14, CUDA-сборку можно
проверить снова. Сборка без CUDA сама выбирает Vulkan и всё равно
грузит модель на RTX 4060: проверено 36–44 ток/с, 37/37 слоёв на GPU.

После обновления драйвера можно попробовать CUDA-сборку:

```
apps\koboldcpp\koboldcpp.exe --model models\llm\qwen3-4b-q4_k_m.gguf --contextsize 8192 --port 5001 --usecublas
```

## ComfyUI

Структура после распаковки:

```
apps\comfyui\ComfyUI_windows_portable\
├── ComfyUI\main.py
├── python_embeded\python.exe    Python 3.13.14 + torch 2.14.1+cu130
├── run_nvidia_gpu.bat
└── run_cpu.bat
```

Пути к моделям уже прописаны в `ComfyUI\extra_model_paths.yaml`
(при отсутствии файла `launchers\comfyui.cmd` создаёт его из `tools\comfyui-extra-model-paths.yaml`):

```yaml
ai_ssd:
    base_path: ../../../../models/sd
    checkpoints: checkpoints
    loras: loras
    vae: vae
```

`base_path` относительный — считается от папки `ComfyUI`, поэтому при смене буквы диска
править ничего не нужно.

**Драйвер.** На драйвере 528.92 `python_embeded` сообщал `torch.cuda.is_available() = False`
и ComfyUI работал на CPU. Сейчас установлен драйвер 621.14 — проверьте снова:
`apps\comfyui\ComfyUI_windows_portable\python_embeded\python.exe -c "import torch; print(torch.cuda.is_available())"`.
Если `False` — пересоздайте `venv`/обновите `torch` под новую CUDA.

Моделей пока нет: положите `.safetensors` в `models\sd\checkpoints`.
Для 8 ГБ видеопамяти подойдут SD 1.5 или SDXL.

## Автоматическая загрузка

```
powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What ollama
powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What koboldcpp-nocuda
powershell -ExecutionPolicy Bypass -File tools\download-tools.ps1 -What comfyui
```

`download-tools.ps1` в режиме `-File` не принимает список через запятую — запускайте
по одному компоненту. Для распаковки 7z используется `tools\7zr.exe`.
