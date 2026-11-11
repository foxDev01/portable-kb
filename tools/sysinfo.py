#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""sysinfo.py — определение железа и выбор профиля для AI_SSD.

Распознаваемая ситуация выбирается по объёму ОЗУ, поэтому папку можно
перенести на слабый ПК — лаунчеры сами подберут модель и контекст.

Режимы:
    sysinfo.py            читаемый отчёт (русский)
    sysinfo.py --env      строки KEY=VALUE для launchers\_env.cmd
    sysinfo.py --json     машина-читаемый вывод
    sysinfo.py --profile low|medium|high   форсировать профиль
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import kb  # noqa: E402

PROFILE_NAME_RU = {
    "low": "слабый (до 10 ГБ ОЗУ)",
    "medium": "средний (10-24 ГБ ОЗУ)",
    "high": "мощный (24 ГБ и больше)",
}


def build_plan(force_profile: str | None) -> tuple[dict, dict]:
    hw = kb.detect_hardware()
    if force_profile:
        # Пересчитываем план, как будто ОЗУ соответствует профилю.
        fake_ram = {"low": 8, "medium": 16, "high": 32}[force_profile]
        hw_for_plan = dict(hw, ram_total_gb=fake_ram)
        plan = kb.plan_for(hw_for_plan)
        plan["forced"] = force_profile
    else:
        plan = kb.plan_for(hw)
        plan["forced"] = None
    return hw, plan


def print_env(hw: dict, plan: dict) -> None:
    lines = [
        f"AI_PROFILE={plan['profile']}",
        f"AI_CTX={plan['ctx']}",
        f"AI_THREADS={plan['threads']}",
        f"AI_RAM_GB={hw.get('ram_total_gb') or 0:.1f}",
        f"AI_VRAM_MB={hw.get('vram_mb') or 0}",
        f"AI_LOWVRAM={1 if plan['lowvram'] else 0}",
        f"AI_RECOMMENDED={plan['model']}",
        f"AI_WEBUI_OK={1 if plan['webui_ok'] else 0}",
    ]
    print("\n".join(lines))


def print_json(hw: dict, plan: dict) -> None:
    print(json.dumps({"hardware": hw, "plan": plan}, ensure_ascii=False, indent=2))


def print_report(hw: dict, plan: dict) -> None:
    ram = hw.get("ram_total_gb")
    avail = hw.get("ram_avail_gb")
    gpu = hw.get("gpu_name")
    vram = hw.get("vram_mb")

    print("Железо:")
    if ram:
        parts = [f"{ram:.1f} ГБ ОЗУ"]
        if avail is not None:
            parts.append(f"свободно {avail:.1f} ГБ")
        print(f"  Память:     {', '.join(parts)}")
    else:
        print("  Память:     определить не удалось")
    print(f"  Процессор:  {hw.get('cpu_logical') or '?'} потоков")
    if gpu:
        print(f"  Видеокарта: {gpu}, {vram} МБ видеопамяти")
    else:
        print("  Видеокарта: NVIDIA GPU не найден (будет работать на CPU/Vulkan)")

    print(f"\nПрофиль:     {plan['profile']} — {PROFILE_NAME_RU[plan['profile']]}")
    if plan["forced"]:
        print("             (задан вручную через AI_PROFILE)")
    print(f"  Контекст:   {plan['ctx']} токенов")
    model = plan["model"]
    have = kb.installed_model_names()
    if plan["model_file"] in " ".join(have):
        print(f"  Модель:     {model} — есть на диске")
    else:
        print(f"  Модель:     {model} — НЕТ, скачайте: launchers\\pull.cmd {model}")
    if plan["threads"]:
        print(f"  Потоки CPU: {plan['threads']}")
    if plan["lowvram"]:
        print("  Видеопамять ограничена (<4 ГБ): KoboldCpp запустится в --lowvram")
    print(f"  Open WebUI: {'можно запускать' if plan['webui_ok'] else 'не рекомендуется, используйте koboldcpp.cmd'}")
    print(f"\n{plan['note']}")

    if plan["profile"] == "low":
        print(
            "\nСоветы для слабого ПК:\n"
            "  - закройте браузер и лишние программы перед генерацией\n"
            "  - не держите две модели загруженными одновременно\n"
            "  - индекс и поиск kb.py работают даже на 4 ГБ ОЗУ"
        )


def main() -> int:
    argv = sys.argv[1:]
    force = None
    if "--profile" in argv:
        i = argv.index("--profile")
        if i + 1 < len(argv):
            force = argv[i + 1].strip().lower()
            if force not in ("low", "medium", "high"):
                print(f"unknown profile: {force}", file=sys.stderr)
                return 2
    else:
        env = os.environ.get("AI_PROFILE", "").strip().lower()
        if env in ("low", "medium", "high"):
            force = env

    hw, plan = build_plan(force)

    if "--env" in argv:
        print_env(hw, plan)
    elif "--json" in argv:
        print_json(hw, plan)
    else:
        print_report(hw, plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
