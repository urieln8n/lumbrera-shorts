"""GPU compartida con Vice City Diario: nunca dos generaciones a la vez, y solo de día.

Antes de generar (voz, alineado, música o el montaje de un Short) se comprueba que nadie más está generando:
  - candados de Vice City Diario: data/logs/kandinsky-clips.lock y data/logs/gpu*.lock (ComfyUI, ACE-Step...);
  - una sesión de tmux llamada "kandinsky";
  - la cola de ComfyUI (127.0.0.1:8188/queue) con trabajos;
  - nuestro propio candado (otro Short de Lumbrera a medias).
Mientras generamos dejamos data/logs/gpu-lumbrera.lock aquí y en la carpeta de candados de Vice City, para que sus
pasos esperen a que terminemos. Se borra siempre al acabar, aunque algo falle.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from . import config

NOMBRE_CANDADO = "gpu-lumbrera.lock"


class GpuOcupada(Exception):
    pass


class FueraDeHorario(Exception):
    pass


def _franja() -> tuple[int, int]:
    ini, fin = config.HORARIO_DIA.split("-")
    a = [int(x) for x in ini.split(":")]
    b = [int(x) for x in fin.split(":")]
    return a[0] * 60 + (a[1] if len(a) > 1 else 0), b[0] * 60 + (b[1] if len(b) > 1 else 0)


def de_dia(ahora: datetime | None = None) -> bool:
    ahora = ahora or datetime.now()
    ini, fin = _franja()
    m = ahora.hour * 60 + ahora.minute
    return ini <= m < fin


def exigir_dia(forzar: bool = False) -> None:
    if not forzar and not de_dia():
        raise FueraDeHorario(f"Fuera del horario de día ({config.HORARIO_DIA}): las generaciones solo se lanzan de día "
                             f"(LUMBRERA_HORARIO en el .env; --forzar para saltárselo a mano)")


def _cola_comfyui() -> int:
    """Trabajos en la cola de ComfyUI (0 si no está abierto). Desde WSL el loopback de Windows solo responde a
    curl.exe de Windows, así que se prueba primero con curl normal y luego con curl.exe."""
    url = config.COMFYUI_URL.rstrip("/") + "/queue"
    for exe in (shutil.which("curl"), "/mnt/c/Windows/System32/curl.exe"):
        if not exe or not Path(exe).exists():
            continue
        try:
            proc = subprocess.run([exe, "-s", "-m", "2", url], capture_output=True, text=True, timeout=5)
            datos = json.loads(proc.stdout or "{}")
        except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
            continue
        if datos:
            return len(datos.get("queue_running", [])) + len(datos.get("queue_pending", []))
    return 0


def _tmux_kandinsky() -> bool:
    if not shutil.which("tmux"):
        return False
    proc = subprocess.run(["tmux", "has-session", "-t", "kandinsky"], capture_output=True)
    return proc.returncode == 0


def _candado_vivo(f: Path) -> bool:
    """Nuestro propio candado de un proceso que ya murió no cuenta (los de Vice City sí, siempre)."""
    if f.name != NOMBRE_CANDADO:
        return True
    try:
        pid = int(f.read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return True
    if pid == os.getpid():
        return False
    return Path(f"/proc/{pid}").exists()


def gpu_ocupada() -> str | None:
    """Motivo por el que no se puede generar ahora, o None si está libre."""
    for d in config.CANDADOS_DIRS:
        if not d.is_dir():
            continue
        for f in sorted(list(d.glob("gpu*.lock")) + list(d.glob("kandinsky-clips.lock"))):
            if _candado_vivo(f):
                return f"candado {f}"
    if _tmux_kandinsky():
        return "sesión de tmux «kandinsky»"
    n = _cola_comfyui()
    if n:
        return f"ComfyUI tiene {n} trabajo(s) en cola"
    return None


def esperar_gpu(espera_max_s: float = 3600, cada_s: float = 20, aviso=print) -> None:
    """Espera a que la GPU quede libre (hasta espera_max_s). Lanza GpuOcupada si no se libera."""
    t0 = time.monotonic()
    ultimo = None
    while True:
        motivo = gpu_ocupada()
        if not motivo:
            return
        if motivo != ultimo:
            aviso(f"GPU ocupada ({motivo}): espero…")
            ultimo = motivo
        if time.monotonic() - t0 > espera_max_s:
            raise GpuOcupada(f"La GPU sigue ocupada tras {espera_max_s / 60:.0f} min: {motivo}")
        time.sleep(cada_s)


@contextlib.contextmanager
def candado(que: str, esperar: bool = True, forzar_horario: bool = False, espera_max_s: float = 3600):
    """Bloque de generación: comprueba el horario, espera a la GPU y deja nuestro candado mientras dura."""
    exigir_dia(forzar_horario)
    if esperar:
        esperar_gpu(espera_max_s)
    else:
        motivo = gpu_ocupada()
        if motivo:
            raise GpuOcupada(motivo)
    hechos = []
    try:
        for d in config.CANDADOS_DIRS:
            if d.is_dir() or d == config.LOGS_DIR:
                d.mkdir(parents=True, exist_ok=True)
                f = d / NOMBRE_CANDADO
                f.write_text(f"{os.getpid()} lumbrera-shorts {que} {datetime.now():%Y-%m-%d %H:%M}\n")
                hechos.append(f)
        yield
    finally:
        for f in hechos:
            with contextlib.suppress(OSError):
                f.unlink()
