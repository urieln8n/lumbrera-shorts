"""Un Short de principio a fin: entrada/<id>/{base.mp4, guion.json} → salida/<id>/{final.mp4, publicacion.md}.

Pasos (todo en la CPU, sin GPU):
  1. comprobar el vídeo base y el guion;
  2. voz de cada frase con Kokoro, colocada en su segundo;
  3. tiempos de cada palabra con WhisperX (alineado forzado) → subtítulos .ass palabra a palabra;
  4. cambios de escena del vídeo base (o los del guion) y momentos de los efectos (golpe, tics, campanitas);
  5. música al azar de musica/ (solo con licencia registrada) + mezcla a -14 LUFS con limitador de pico real;
  6. montaje: Ken Burns 100→104 % por escena, corte suave en cada cambio, subtítulos encima, audio;
  7. comprobación del final.mp4 e informe + publicacion.md.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import alinear, config, guion, musica, publicacion, sonido, subtitulos, video, voz


class ShortError(Exception):
    pass


def generar(gid: str, voz_id: str | None = None, aviso=print) -> dict:
    t0 = time.monotonic()
    carpeta = config.ENTRADA_DIR / gid
    base = carpeta / "base.mp4"
    if not base.is_file():
        raise ShortError(f"Falta {base}")
    info = video.sondear(base)
    avisos: list[str] = []
    if (info["ancho"], info["alto"]) != (config.W, config.H):
        avisos.append(f"El vídeo base es {info['ancho']}x{info['alto']}: se escala y recorta a {config.W}x{config.H}")
    if abs(info["fps"] - config.FPS) > 0.01:
        avisos.append(f"El vídeo base va a {info['fps']:g} fps: se pasa a {config.FPS}")
    if info["audio"]:
        avisos.append("El vídeo base trae sonido: se ignora (solo cuenta la voz, la música y los efectos)")
    duracion = round(round(info["duracion"] * config.FPS) / config.FPS, 3)
    if not 15 <= duracion <= 60:
        avisos.append(f"El vídeo dura {duracion:.1f} s (lo habitual en Lumbrera: 20-30 s)")

    g, av = guion.comprobar(guion.cargar(carpeta), carpeta, duracion)
    avisos += av
    salida = config.SALIDA_DIR / g["id"]
    trabajo = salida / "trabajo"
    trabajo.mkdir(parents=True, exist_ok=True)
    voz_id = voz_id or g.get("voz_kokoro") or config.VOZ_KOKORO

    aviso(f"[{gid}] voz ({voz_id})…")
    lineas, av = voz.sintetizar_lineas(g["voz"], voz_id, trabajo / "voz", duracion)
    avisos += av
    duracion_base = duracion
    fin_voz = max(ln["inicio"] + ln["dur"] for ln in lineas)
    if fin_voz + 0.3 > duracion:          # la última frase no cabe: se congela el cierre lo que falte
        duracion = round(round((fin_voz + 0.3) * config.FPS) / config.FPS, 3)
        avisos.append(f"Cierre alargado {duracion - duracion_base:.2f} s (último fotograma congelado) para que la "
                      f"última frase acabe entera")
    pista_voz = voz.montar_pista(lineas, trabajo / "voz.wav", duracion)

    aviso(f"[{gid}] subtítulos (WhisperX en la CPU)…")
    palabras, inf_alineado = alinear.alinear(pista_voz, lineas)
    avisos += inf_alineado["avisos"]
    (trabajo / "palabras.json").write_text(json.dumps(palabras, ensure_ascii=False, indent=1), encoding="utf-8")
    inf_subs = subtitulos.escribir_ass(palabras, trabajo / "subs.ass", duracion)
    subtitulos.escribir_srt(lineas, salida / "subtitulos.srt")

    if g.get("escenas") is not None:
        cortes = video.limpiar_cortes([float(x) for x in g["escenas"]], duracion_base)
        origen_cortes = "guion"
    else:
        cortes = video.detectar_escenas(base, duracion_base)
        origen_cortes = "detectados en el vídeo"
    eventos, respuestas = guion.efectos(g, lineas, cortes, duracion)

    pista, av = musica.elegir(g["id"], g.get("musica"))
    avisos += av
    aviso(f"[{gid}] mezcla ({pista.name if pista else 'sin música'})…")
    inf_sonido = sonido.mezclar(pista_voz, eventos, duracion, trabajo, pista)

    aviso(f"[{gid}] montaje ({len(cortes) + 1} escenas)…")
    final = salida / "final.mp4"
    inf_video = video.montar(base, trabajo / "subs.ass", trabajo / "audio_final.wav", trabajo / "mezcla.wav",
                             inf_sonido, final, cortes, duracion, duracion_base)

    comprobado = video.sondear(final)
    if (comprobado["ancho"], comprobado["alto"], comprobado["fps"]) != (config.W, config.H, config.FPS):
        raise ShortError(f"El final.mp4 salió a {comprobado['ancho']}x{comprobado['alto']} {comprobado['fps']} fps")
    riesgo = sonido.riesgo_pico(inf_sonido["pico_mp4_dbtp"])
    if riesgo:
        avisos.append("RIESGO: " + riesgo)
    if "musica" in inf_sonido and inf_sonido["musica"].get("lu_bajo_voz", 99) < 8:
        avisos.append(f"La música queda solo {inf_sonido['musica']['lu_bajo_voz']} LU bajo la voz")

    lic = musica.licencias().get(pista.name, {}) if pista else {}
    informe = {
        "id": g["id"], "final": str(final), "segundos_proceso": round(time.monotonic() - t0, 1),
        "video": {**comprobado, **inf_video, "cortes": cortes, "origen_cortes": origen_cortes},
        "voz": {"voz": voz_id, "lineas": [{k: v for k, v in ln.items() if k != "wav"} for ln in lineas]},
        "alineado": inf_alineado, "subtitulos": inf_subs, "efectos": eventos, "respuestas": respuestas,
        "sonido": inf_sonido,
        "musica": ({"archivo": pista.name, "licencia": lic.get("licencia", ""), "atribucion": lic.get("atribucion", "")}
                   if pista else None),
        "avisos": avisos,
    }
    (salida / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=str),
                                         encoding="utf-8")
    publicacion.escribir(g, informe, salida / "publicacion.md")
    return informe
