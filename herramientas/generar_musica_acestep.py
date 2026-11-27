#!/usr/bin/env python3
"""Fondos de música con ACE-Step 1.5 Turbo en local (instrumentales, 60 s, 8 pasos, sin LM). Se usa UNA vez.

Adaptado de vice-city-diario/herramientas/generar_musica_acestep.py.
Plan: herramientas/musica_plan.json (archivo, bpm, tonalidad, prompt SOLO de estilo, semilla).
Salida: musica/<archivo>.wav y su entrada en musica/licencias.json. Lo que ya existe no se rehace.

La GPU es compartida con Vice City Diario: antes de cargar el modelo se espera a que esté libre (candados de Vice
City, tmux «kandinsky», cola de ComfyUI) y, mientras dura, se deja data/logs/gpu-lumbrera.lock aquí y en
~/vice-city-diario/data/logs (sus pasos esperan solos). Solo de día (LUMBRERA_HORARIO).

Uso (desde la raíz de lumbrera-shorts):  ./lumbrera.sh --musica
  (equivale a: <python de ACE-Step> herramientas/generar_musica_acestep.py)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lumbrera import config, gpu  # noqa: E402  (solo biblioteca estándar: vale con el Python de ACE-Step)

PLAN = ROOT / "herramientas" / "musica_plan.json"
LICENCIA = "ACE-Step 1.5 (MIT; la ficha del modelo permite uso comercial del audio generado)"


def registrar(pista: dict) -> None:
    f = config.MUSICA_LICENCIAS
    lic = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    lic[pista["archivo"]] = {
        "licencia": LICENCIA, "autor": "Generada en local con ACE-Step 1.5 Turbo", "estilo": pista["estilo"],
        "origen": (f"acestep-v15-turbo, 8 pasos, sin LM, semilla {pista['semilla']}, {pista['bpm']} BPM, "
                   f"{pista['tonalidad']}, 60 s. Prompt: {pista['prompt']}"),
    }
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(lic, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, f)


def main() -> int:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))["pistas"]
    config.MUSICA_DIR.mkdir(parents=True, exist_ok=True)
    faltan = [p for p in plan if not (config.MUSICA_DIR / p["archivo"]).exists()]
    if not faltan:
        print("Todas las pistas del plan existen.")
        return 0
    forzar = "--forzar" in sys.argv
    with gpu.candado("acestep", forzar_horario=forzar):
        sys.path.insert(0, str(config.ACESTEP_DIR))
        os.chdir(config.ACESTEP_DIR)
        from acestep.handler import AceStepHandler
        from acestep.inference import GenerationConfig, GenerationParams, generate_music

        t0 = time.monotonic()
        handler = AceStepHandler()
        msg, ok = handler.initialize_service(project_root=str(config.ACESTEP_DIR), config_path="acestep-v15-turbo",
                                             device="cuda", offload_to_cpu=False)
        if not ok:
            raise RuntimeError(msg)
        print(f"ACE-Step listo en {time.monotonic() - t0:.1f} s", flush=True)
        tmp = config.DATA_DIR / "acestep_tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        for p in faltan:
            t = time.monotonic()
            params = GenerationParams(task_type="text2music", caption=p["prompt"], lyrics="[Instrumental]",
                                      instrumental=True, bpm=p["bpm"], keyscale=p["tonalidad"], timesignature="4",
                                      duration=60, inference_steps=8, guidance_scale=1.0, seed=p["semilla"],
                                      thinking=False, use_cot_caption=False, use_cot_metas=False,
                                      use_cot_language=False)
            res = generate_music(handler, None, params=params,
                                 config=GenerationConfig(batch_size=1, use_random_seed=False, audio_format="wav"),
                                 save_dir=str(tmp))
            if not res.success:
                raise RuntimeError(res.status_message)
            shutil.move(res.audios[0]["path"], config.MUSICA_DIR / p["archivo"])
            registrar(p)
            print(f"{p['archivo']} {time.monotonic() - t:.1f} s", flush=True)
        print(f"Total {time.monotonic() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
