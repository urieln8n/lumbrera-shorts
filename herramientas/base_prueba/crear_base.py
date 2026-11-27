#!/usr/bin/env python3
"""Crea un vídeo base de PRUEBA (1080x1920, 30 fps, sin sonido) con el estilo de la app, para probar el pipeline.

El base.mp4 de verdad llega ya hecho; esto solo sirve para tener uno con el que ensayar. Lee un JSON de escenas
(pregunta, opciones con cuenta atrás, respuesta con su cita y cierre con el logo), pinta cada fotograma con Chromium
(Playwright, en la CPU) y lo codifica con ffmpeg. Varios procesos a la vez, cada uno un tramo de fotogramas.

Uso: .venv/bin/python herramientas/base_prueba/crear_base.py herramientas/base_prueba/prueba.json entrada/prueba/base.mp4
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLANTILLA = Path(__file__).with_name("escena.html")
FPS, W, H = 30, 1080, 1920


def _html(spec: dict, destino: Path) -> Path:
    datos = {**spec, "logo": (ROOT / "assets/marca/lumbrera-logo-800.png").as_uri(),
             "web": spec.get("web", "genesis.andresrendon.com")}
    html = PLANTILLA.read_text(encoding="utf-8").replace("{{FUENTES}}", (ROOT / "assets/fonts").as_uri()) \
        .replace("{{DATOS}}", json.dumps(datos, ensure_ascii=False))
    destino.write_text(html, encoding="utf-8")
    return destino


def _tramo(args: tuple) -> str:
    html, desde, hasta, out = args
    from playwright.sync_api import sync_playwright

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                           "-c:v", "png", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                           "-pix_fmt", "yuv420p", "-r", str(FPS), out], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pag = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        pag.goto(Path(html).as_uri())
        if not pag.evaluate("iniciar()"):
            raise RuntimeError("No cargaron las fuentes")
        for f in range(desde, hasta):
            pag.evaluate(f"pintar({f / FPS:.5f})")
            ff.stdin.write(pag.screenshot(type="png"))
        b.close()
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"ffmpeg falló en el tramo {desde}-{hasta}")
    return out


def crear(spec_path: Path, salida: Path, procesos: int = 4) -> Path:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    total = round(spec["escenas"][-1]["hasta"] * FPS)
    salida.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "data") as tmp:
        tmp = Path(tmp)
        html = _html(spec, tmp / "escena.html")
        cortes = [round(i * total / procesos) for i in range(procesos + 1)]
        trabajos = [(str(html), a, b, str(tmp / f"tramo_{i}.mp4")) for i, (a, b) in enumerate(zip(cortes, cortes[1:]))]
        with ProcessPoolExecutor(procesos) as ex:
            tramos = list(ex.map(_tramo, trabajos))
        lista = tmp / "lista.txt"
        lista.write_text("".join(f"file '{t}'\n" for t in tramos), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-c", "copy", "-an", "-movflags", "+faststart", str(salida)], check=True)
    return salida


if __name__ == "__main__":
    (ROOT / "data").mkdir(exist_ok=True)
    print(crear(Path(sys.argv[1]), Path(sys.argv[2])))
