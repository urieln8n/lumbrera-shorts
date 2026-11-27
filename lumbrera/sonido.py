"""Mezcla: voz + música por debajo + efectos, nivelada a -14 LUFS con limitador de pico real.

Adaptado de vice-city-diario/app/factory/sonido.py (reglas del 26-nov):
- Nivel en dos pasadas: se MIDE la mezcla y se corrige con UNA ganancia pareja de principio a fin (sin loudnorm, que
  con los picos de Kokoro se pasa a modo dinámico y el volumen sube y baja).
- Limitador de pico real como ÚLTIMO paso (trabaja a 192 kHz, como el medidor EBU R128), techo -1,5 dBTP: el AAC
  del mp4 sube el pico hasta 1,5 dB, así que render.py mide el mp4 y, si pasa de -1,5, rehace solo el audio con el
  techo más bajo. El mp4 nunca debe pasar de -1,0 dBTP (riesgo_pico).
- Música MUSICA_BAJO_VOZ LU por debajo de la voz y con ducking: siempre bajo la voz.
- Efectos sintetizados (sfx.py) con la ganancia relativa a la voz MEDIDA, así suenan igual aunque Kokoro saque la voz
  más alta o más baja.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import sfx

LUFS_OBJETIVO = -14.0
TECHO_TP = -1.5          # dBTP del limitador (deja margen para el AAC)
RIESGO_TP = -1.0         # dBTP: el mp4 no puede pasar de aquí
SOBREMUESTREO = 4
MUSICA_BAJO_VOZ = 13.0   # LU que la música queda por debajo de la voz antes del ducking (suave e inspiradora)
TOLERANCIA = 0.15

FORMATO = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
CADENA_VOZ = "highpass=f=70,acompressor=threshold=-24dB:ratio=3:attack=6:release=120"
DUCKING = "sidechaincompress=threshold=0.03:ratio=2.5:attack=30:release=450"
# Nivelador lento de la música (ventana de ~4 s): algunas pistas de ACE-Step empiezan bajas y suben 10 dB a mitad;
# así la música queda siempre a la misma distancia bajo la voz, sin bombeo.
NIVELADOR_MUSICA = "dynaudnorm=f=250:g=15:p=0.9:m=10:r=0.2"
# Ganancia lineal de cada efecto con la voz a -14 LUFS.
GANANCIAS = {"golpe": 0.32, "tic": 0.36, "campanita": 0.5}


class SonidoError(Exception):
    pass


def _ffmpeg(args: list) -> str:
    proc = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-y", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise SonidoError(proc.stderr[-1500:])
    return proc.stderr


def medir(archivo: Path, filtro: str = "", segundos: float | None = None, bucle: bool = False) -> tuple[float, float]:
    """(LUFS integrados, pico real en dBTP) con el medidor EBU R128 de ffmpeg."""
    entrada = (["-stream_loop", "-1"] if bucle else []) + ["-i", archivo]
    if segundos:
        entrada = entrada + ["-t", f"{segundos:.3f}"] if bucle else ["-t", f"{segundos:.3f}"] + entrada
    af = ",".join(x for x in (FORMATO, filtro, "ebur128=peak=true") if x)
    err = _ffmpeg([*entrada, "-af", af, "-f", "null", "-"])
    resumen = err[err.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", resumen)
    p = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", resumen)
    if not i or not p or "inf" in i.group(1):
        raise SonidoError(f"No he podido medir el volumen de {archivo} (¿está en silencio?)")
    return float(i.group(1)), float(p.group(1))


def limitador(techo_db: float) -> str:
    return (f"aresample={48000 * SOBREMUESTREO},alimiter=limit={techo_db:.2f}dB:attack=5:release=60:level=disabled,"
            f"aresample=48000")


def nivelar(premezcla: Path, final: Path, techo: float = TECHO_TP, ganancia: float | None = None) -> dict:
    """Ganancia pareja hasta -14 LUFS y limitador de pico real (último paso) hasta que `final` quede ≤ techo."""
    if ganancia is None:
        mix_i, _ = medir(premezcla)
        ganancia = LUFS_OBJETIVO - mix_i
    limite = techo
    for _ in range(6):
        _ffmpeg(["-i", premezcla, "-af", f"volume={ganancia:.2f}dB,{limitador(limite)}", "-c:a", "pcm_f32le", final])
        fin_i, fin_tp = medir(final)
        if fin_tp > techo + 0.05:
            limite -= fin_tp - techo + 0.1
            continue
        if abs(fin_i - LUFS_OBJETIVO) <= TOLERANCIA:
            break
        ganancia += LUFS_OBJETIVO - fin_i
    return {"ganancia": ganancia, "limite_db": round(limite, 2), "lufs_final": round(fin_i, 1),
            "pico_final_dbtp": round(fin_tp, 1)}


def riesgo_pico(pico_dbtp: float | None) -> str | None:
    if pico_dbtp is not None and pico_dbtp > RIESGO_TP:
        return f"Pico real del audio a {pico_dbtp:.1f} dBTP (máximo {RIESGO_TP:.1f} dBTP)"
    return None


def mezclar(voz: Path, eventos: list[dict], duracion: float, carpeta: Path, musica: Path | None = None) -> dict:
    """Escribe carpeta/audio_final.wav (-14 LUFS, ≤ -1,5 dBTP) y devuelve el informe del sonido.
    eventos: [{"sonido": "golpe"|"tic"|"campanita", "t": segundos}]."""
    carpeta.mkdir(parents=True, exist_ok=True)
    voz_i, _ = medir(voz, CADENA_VOZ)
    ajuste = 10 ** ((voz_i - LUFS_OBJETIVO) / 20)
    entradas = ["-i", voz]
    filtros = [f"[0:a]{FORMATO},{CADENA_VOZ},apad=whole_dur={duracion:.3f},asplit[voz][clave]"]
    mezcla = ["[voz]"]
    extra: list = []
    informe: dict = {"voz_lufs": round(voz_i, 1), "efectos": []}

    if musica:
        mus_i, _ = medir(musica, NIVELADOR_MUSICA, segundos=duracion, bucle=True)
        g = voz_i - MUSICA_BAJO_VOZ - mus_i
        fuera = max(duracion - 1.8, 0)
        entradas += ["-stream_loop", "-1", "-i", musica]
        filtros.append(f"[1:a]{FORMATO},atrim=0:{duracion:.3f},{NIVELADOR_MUSICA},volume={g:.2f}dB,afade=t=in:d=0.3,"
                       f"afade=t=out:st={fuera:.3f}:d=1.8[mus]")
        filtros.append(f"[mus][clave]{DUCKING},asplit[musd][musstem]")
        mezcla.append("[musd]")
        extra = ["-map", "[musstem]", "-c:a", "pcm_f32le", carpeta / "musica_stem.wav"]
        informe["musica"] = {"archivo": musica.name, "lufs_pista": round(mus_i, 1), "ganancia_db": round(g, 1)}
    else:
        filtros.append("[clave]anullsink")

    base = 2 if musica else 1
    for i, ev in enumerate(sorted(eventos, key=lambda e: e["t"])):
        if not 0 <= ev["t"] < duracion:
            continue
        entradas += ["-i", sfx.archivo(ev["sonido"])]
        g = ev.get("ganancia", GANANCIAS[ev["sonido"]]) * ajuste
        ms = int(round(ev["t"] * 1000))
        cadena = f"[{base + len(informe['efectos'])}:a]{FORMATO},volume={g:.4f}"
        if ms > 0:
            cadena += f",adelay={ms}|{ms}"
        filtros.append(cadena + f"[e{i}]")
        mezcla.append(f"[e{i}]")
        informe["efectos"].append({"sonido": ev["sonido"], "t": round(ev["t"], 3)})

    filtros.append(f"{''.join(mezcla)}amix=inputs={len(mezcla)}:normalize=0:duration=first:dropout_transition=0,"
                   f"atrim=0:{duracion:.3f}[mix]")
    premezcla = carpeta / "mezcla.wav"
    _ffmpeg([*entradas, "-filter_complex", ";".join(filtros), "-map", "[mix]", "-c:a", "pcm_f32le", premezcla,
             *extra])
    mix_i, _ = medir(premezcla)
    niv = nivelar(premezcla, carpeta / "audio_final.wav", TECHO_TP, LUFS_OBJETIVO - mix_i)
    informe.update({"mezcla_lufs": round(mix_i, 1), "limitador": "pico real", "techo_tp_db": TECHO_TP,
                    "limite_db": niv["limite_db"], "ganancia_exacta_db": round(niv["ganancia"], 3),
                    "lufs_final": niv["lufs_final"], "pico_final_dbtp": niv["pico_final_dbtp"]})
    if musica:
        mus_i, _ = medir(carpeta / "musica_stem.wav")
        informe["musica"]["lu_bajo_voz"] = round(voz_i - mus_i, 1)
    return informe
