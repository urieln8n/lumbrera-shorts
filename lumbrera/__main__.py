"""Lumbrera Shorts · línea de comandos (normalmente a través de ./lumbrera.sh).

  ./lumbrera.sh <id> [<id> ...]   un Short (o varios) de entrada/<id>/
  ./lumbrera.sh                   todos los de entrada/ que tengan base.mp4 y guion.json
  ./lumbrera.sh --voz em_alex <id>  con otra voz de Kokoro (ef_dora, em_alex, em_santa)
  ./lumbrera.sh --comprobar <id>  solo comprueba el guion, sin generar nada
  ./lumbrera.sh --voces           muestras de las 3 voces en muestras_voz/
  ./lumbrera.sh --musica          genera los fondos de musica/ con ACE-Step (una vez; usa la GPU, solo de día)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")     # nada de GPU en el pipeline


def main() -> int:
    from . import config

    ap = argparse.ArgumentParser(prog="lumbrera.sh", description="Voz y edición de los Shorts de Lumbrera")
    ap.add_argument("ids", nargs="*", help="carpetas de entrada/ (vacío = todas)")
    ap.add_argument("--voz", help="voz de Kokoro para estos Shorts (ef_dora, em_alex, em_santa)")
    ap.add_argument("--comprobar", action="store_true", help="solo comprobar los guiones")
    ap.add_argument("--voces", action="store_true", help="muestras de voz en muestras_voz/")
    ap.add_argument("--musica", action="store_true", help="generar la música con ACE-Step (una vez)")
    ap.add_argument("--forzar", action="store_true", help="con --musica: saltarse el horario de día")
    a = ap.parse_args()

    if a.musica:
        cmd = [str(config.ACESTEP_PYTHON), str(config.ROOT / "herramientas" / "generar_musica_acestep.py")]
        env = {k: v for k, v in os.environ.items() if k != "CUDA_VISIBLE_DEVICES"}
        return subprocess.call(cmd + (["--forzar"] if a.forzar else []), env=env)

    if a.voces:
        from . import voz
        print(f"Frase: «{voz.FRASE_MUESTRA}»")
        for f in voz.muestras():
            acento = "España" if f.parent.name == "espana" else "latinoamericano"
            print(f"  {f.relative_to(config.ROOT)}  ·  {voz.VOCES_ES[f.stem.split('-', 1)[1]]} · acento {acento}")
        return 0

    ids = a.ids or sorted(p.name for p in config.ENTRADA_DIR.iterdir()
                          if p.is_dir() and (p / "base.mp4").is_file() and (p / "guion.json").is_file())
    if not ids:
        print("No hay nada en entrada/ (cada Short: entrada/<id>/base.mp4 + guion.json)")
        return 1

    if a.comprobar:
        from . import guion, video
        fallos = 0
        for gid in ids:
            carpeta = config.ENTRADA_DIR / gid
            try:
                dur = video.sondear(carpeta / "base.mp4")["duracion"]
                g, avisos = guion.comprobar(guion.cargar(carpeta), carpeta, dur)
                print(f"✔ {gid}: {len(g['voz'])} frases, {dur:.1f} s" + "".join(f"\n    aviso: {x}" for x in avisos))
            except Exception as e:  # noqa: BLE001
                fallos += 1
                print(f"✘ {gid}: {e}")
        return 1 if fallos else 0

    from .generar import generar
    fallos = 0
    for gid in ids:
        try:
            inf = generar(gid, a.voz)
        except Exception as e:  # noqa: BLE001  (un Short que falla no para los demás)
            fallos += 1
            print(f"✘ {gid}: {e}", file=sys.stderr)
            continue
        s = inf["sonido"]
        print(f"✔ {gid}: {inf['final']}\n    {inf['video']['duracion']:.1f} s · {s['lufs_mp4']} LUFS · "
              f"{s['pico_mp4_dbtp']} dBTP · {len(inf['video']['cortes']) + 1} escenas · "
              f"{inf['segundos_proceso']:.0f} s de proceso")
        for x in inf["avisos"]:
            print(f"    aviso: {x}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
