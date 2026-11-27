"""Montaje con FFmpeg sobre el vídeo base (adaptado de vice-city-diario/app/factory/render.py). Todo en la CPU.

Capas, de abajo a arriba:
  1. base.mp4 troceado por escenas; cada escena con un zoom lento (Ken Burns) entre el 100 y el 104 %, centrado y
     calculado al doble de tamaño para que no dé saltitos. Las escenas alternan acercar (100→104) y alejar (104→100):
     en cada corte la escala es la misma y lo que no cambia (la cabecera, el fondo) no se desdobla en el fundido.
  2. Corte suave en cada cambio de escena: fundido de CORTE_S desde el último fotograma de la escena anterior. La
     escena nueva empieza en su segundo exacto (la voz sigue sincronizada).
  3. Subtítulos .ass (siempre lo último, para que nada los tape).
Salida: 1080x1920, 30 fps, H.264 (-preset veryfast), AAC 48 kHz estéreo. Si el AAC sube el pico real por encima del
techo, se rehace solo la pista de audio (el vídeo se copia).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from . import config, sonido

ZOOM_FINAL = 1.04
CORTE_S = 0.30                  # duración del corte suave
PICO_MIN = 0.035                # detección de cortes: puntuación mínima del fotograma del corte (0-1)
PICO_RELATIVO = 3.0             # … y cuántas veces más que los fotogramas de alrededor
VECINOS = 3
ESCENA_MIN_S = 0.8              # escenas más cortas se juntan con la anterior
SUPERMUESTREO = 2
AAC_KBPS = "256k"               # con 192k el AAC llegó a crear un sobrepico de 3 dB en un ataque


class VideoError(Exception):
    pass


def _run(cmd: list, cwd: Path | None = None) -> str:
    proc = subprocess.run([str(c) for c in cmd], cwd=cwd or config.ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise VideoError(proc.stderr[-2000:])
    return proc.stderr


def _rel(p: Path) -> str:
    p = Path(p).resolve()
    try:
        return p.relative_to(config.ROOT).as_posix()
    except ValueError:
        return str(p)


def sondear(video: Path) -> dict:
    proc = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(video)],
                          capture_output=True, text=True)
    try:
        d = json.loads(proc.stdout)
        v = next(s for s in d["streams"] if s["codec_type"] == "video")
        num, den = (int(x) for x in v["r_frame_rate"].split("/"))
        return {"ancho": int(v["width"]), "alto": int(v["height"]), "fps": round(num / den, 3),
                "duracion": float(d["format"]["duration"]),
                "audio": any(s["codec_type"] == "audio" for s in d["streams"])}
    except (KeyError, StopIteration, ValueError, json.JSONDecodeError, ZeroDivisionError) as e:
        raise VideoError(f"No puedo leer {video}: ¿es un vídeo válido?") from e


def puntuaciones_escena(video: Path) -> list[tuple[float, float]]:
    """(segundo, puntuación de cambio de escena) de cada fotograma, con el filtro scene de ffmpeg."""
    err = _run(["ffmpeg", "-hide_banner", "-nostdin", "-i", _rel(video), "-an",
                "-vf", "select='gte(scene,0)',metadata=print", "-f", "null", "-"])
    tiempos = [float(x) for x in re.findall(r"pts_time:([\d.]+)", err)]
    puntos = [float(x) for x in re.findall(r"lavfi\.scene_score=([\d.]+)", err)]
    return list(zip(tiempos, puntos))


def detectar_escenas(video: Path, duracion: float) -> list[float]:
    """Segundos de los cambios de escena (cortes) del vídeo base.

    En vídeos de tarjetas sobre fondo oscuro un corte puntúa poco (0,05-0,1; con imagen real, >0,3), así que no
    vale un umbral fijo: un corte es un PICO aislado de un fotograma (≥ PICO_MIN y ≥ PICO_RELATIVO veces lo que
    cambian los fotogramas de alrededor). Una animación cambia varios fotogramas seguidos y no cuenta."""
    s = puntuaciones_escena(video)
    cortes = []
    for i, (t, v) in enumerate(s):
        vecinos = [x for _, x in s[max(i - VECINOS, 0):i] + s[i + 1:i + 1 + VECINOS]]
        if v >= PICO_MIN and v >= PICO_RELATIVO * max(vecinos or [0.0]):
            cortes.append(t)
    return limpiar_cortes(cortes, duracion)


def limpiar_cortes(tiempos: list[float], duracion: float) -> list[float]:
    out: list[float] = []
    for t in sorted(tiempos):
        if t < ESCENA_MIN_S or t > duracion - ESCENA_MIN_S:
            continue
        if out and t - out[-1] < ESCENA_MIN_S:
            continue
        out.append(round(t, 3))
    return out


def _segmentos(cortes: list[float], total_frames: int) -> list[tuple[int, int]]:
    marcas = [0] + [round(c * config.FPS) for c in cortes] + [total_frames]
    return [(a, b) for a, b in zip(marcas, marcas[1:]) if b > a]


def filtro_video(cortes: list[float], total_frames: int, ass: Path | None,
                 base_frames: int | None = None) -> tuple[str, list[dict]]:
    """filter_complex: escenas con Ken Burns + cortes suaves + subtítulos. Devuelve (filtro, escenas).
    Si total_frames > base_frames (la última frase no cabía), el último fotograma del base (el cierre) se congela lo
    que falte, ANTES del zoom: el Ken Burns sigue suave hasta el final."""
    W, H, fps = config.W, config.H, config.FPS
    base_frames = base_frames or total_frames
    extra = max(total_frames - base_frames, 0)
    segs = _segmentos(cortes, base_frames)
    d_frames = round(CORTE_S * fps)
    f = [f"[0:v]fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
         f"split={len(segs)}" + "".join(f"[s{i}]" for i in range(len(segs)))]
    escenas = []
    for i, (a, b) in enumerate(segs):
        ultimo = i == len(segs) - 1
        n = b - a + (extra if ultimo else 0)
        u = f"on/{max(n - 1, 1)}"            # 0 → 1 a lo largo de la escena
        acerca = i % 2 == 0                  # escenas pares acercan (100→104 %), impares alejan (104→100 %)
        z = f"1+{ZOOM_FINAL - 1:.4f}*" + (u if acerca else f"(1-{u})")
        cola = f",tpad=stop_mode=clone:stop={d_frames}" if i < len(segs) - 1 else ""
        congela = f"tpad=stop_mode=clone:stop={extra}," if ultimo and extra else ""
        f.append(f"[s{i}]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,{congela}"
                 f"scale={W * SUPERMUESTREO}:{H * SUPERMUESTREO}:flags=lanczos,"
                 f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={fps},"
                 f"setsar=1,format=yuv420p{cola}[k{i}]")
        escenas.append({"desde": round(a / fps, 3), "hasta": round((a + n) / fps, 3),
                        "zoom": "100→104 %" if acerca else "104→100 %"})
    actual, acumulado = "k0", segs[0][1] - segs[0][0]
    for i in range(1, len(segs)):
        f.append(f"[{actual}][k{i}]xfade=transition=fade:duration={CORTE_S:.3f}:offset={acumulado / fps:.4f}[x{i}]")
        actual, acumulado = f"x{i}", acumulado + segs[i][1] - segs[i][0]
    fuentes = _rel(config.FONTS_DIR)
    final = f"subtitles={_rel(ass)}:fontsdir={fuentes}," if ass else ""
    f.append(f"[{actual}]{final}format=yuv420p[v]")
    return ";".join(f), escenas


def _poner_audio(out: Path, wav: Path, duracion: float) -> None:
    tmp = out.with_name(out.stem + "_audio.mp4")
    _run(["ffmpeg", "-y", "-nostdin", "-i", _rel(out), "-i", _rel(wav), "-map", "0:v", "-map", "1:a",
          "-t", f"{duracion:.3f}", "-c:v", "copy", "-c:a", "aac", "-b:a", AAC_KBPS, "-ar", "48000", "-ac", "2",
          "-movflags", "+faststart", _rel(tmp)])
    tmp.replace(out)


def montar(base: Path, ass: Path, audio: Path, mezcla: Path, informe_sonido: dict, out: Path,
           cortes: list[float], duracion: float, duracion_base: float | None = None) -> dict:
    total_frames = round(duracion * config.FPS)
    base_frames = round((duracion_base or duracion) * config.FPS)
    filtro, escenas = filtro_video(cortes, total_frames, ass, base_frames)
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-y", "-nostdin", "-i", _rel(base), "-i", _rel(audio), "-filter_complex", filtro,
          "-map", "[v]", "-map", "1:a", "-frames:v", str(total_frames), "-t", f"{duracion:.3f}", "-r", str(config.FPS),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", AAC_KBPS, "-ar", "48000", "-ac", "2", "-movflags", "+faststart", _rel(out)])
    lufs, pico = sonido.medir(out)
    repasos, atenuados = 0, []
    while pico > sonido.TECHO_TP + 0.05 and repasos < 4:   # sobrepico del AAC: se atenúa solo ese tramo del audio
        tramos = sonido.picos_aac(out, sonido.TECHO_TP)
        if not tramos:
            break
        sonido.atenuar_tramos(audio, tramos)
        _poner_audio(out, audio, duracion)
        lufs, pico = sonido.medir(out)
        repasos += 1
        atenuados += [{"t": round(tr["desde"], 2), "db": round(tr["exceso_db"] + 0.3, 1)} for tr in tramos]
    informe_sonido.update({"repasos_aac": repasos, "tramos_atenuados": atenuados,
                           "lufs_mp4": round(lufs, 1), "pico_mp4_dbtp": round(pico, 1)})
    return {"escenas": escenas, "corte_suave_s": CORTE_S,
            "cierre_alargado_s": round(max(total_frames - base_frames, 0) / config.FPS, 3)}
