"""Guion de un Short (entrada/<id>/guion.json): carga, comprobación y momentos de los efectos.

Formato mínimo (lo escribe otro Claude junto con el vídeo base):
{"id": "vf-jose", "formato": "vf|quiz|versiculos|completa",
 "voz": [{"t": 0.0, "texto": "..."}, ...],
 "titulo": "...", "descripcion": "...", "publicar": "2026-11-28T13:00"}

Cada frase empieza en su segundo «t», sincronizada con las escenas del vídeo base (el vídeo no se mueve).

Opcionales:
  voz[i].respuesta: true   esta frase revela una respuesta (campanita). Si no se marca, se detecta por el texto:
                           «¡Falso!», «¡Verdadero!», «La respuesta es…», «¡Correcto!», «Es la B»… o cualquier frase
                           que empiece por «¡» justo después de una pregunta («¡Gabriel! Lucas 1:19.»)
  "cuenta": 3              segundos de cuenta atrás antes de cada respuesta: un tic por segundo, en los N segundos
                           justo antes de la respuesta (0 = sin tics). Sin «cuenta», 3 tics solo si caben en silencio
  "escenas": [5.2, 11.6]   segundos de los cambios de escena del vídeo base; si no se da, se detectan solos
  "efectos": [{"t": 8.6, "sonido": "tic"}]   efectos a mano (sustituyen a los automáticos, salvo el golpe del 0)
  "enlace": "?reto"        parámetro del enlace a la app (?reto, ?temas, ?coleccion)
  "comentario": "..."      comentario fijado
  "voz_kokoro": "ef_dora"  voz de Kokoro de este Short
  "musica": "archivo.wav"  pista concreta de musica/ (si no, una al azar)
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import voz as _voz

FORMATOS = {"vf", "quiz", "versiculos", "completa"}
ENLACES = {"vf": "?reto", "quiz": "?reto", "completa": "?reto", "versiculos": "?temas"}
SONIDOS = {"golpe", "tic", "campanita"}
# Frases que revelan una respuesta (texto ya normalizado: minúsculas, sin tildes ni signos).
RESPUESTA_RE = re.compile(r"^(la respuesta|respuesta|verdadero|falso|correcto|exacto|la correcta|es la [a-d]\b|"
                          r"la [a-d]\b|opcion [a-d]\b)")


class GuionError(Exception):
    pass


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def cargar(carpeta: Path) -> dict:
    p = carpeta / "guion.json"
    if not p.is_file():
        raise GuionError(f"Falta {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise GuionError(f"{p} no es JSON válido: {e}") from e


def comprobar(g: dict, carpeta: Path, duracion_video: float) -> tuple[dict, list[str]]:
    """Valida y normaliza. Devuelve (guion, avisos); lanza GuionError con TODOS los errores juntos."""
    errores, avisos = [], []
    gid = str(g.get("id", ""))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", gid):
        errores.append(f"id «{gid}»: solo minúsculas, números y guiones")
    elif gid != carpeta.name:
        avisos.append(f"El id «{gid}» no coincide con la carpeta entrada/{carpeta.name}/: se usa «{carpeta.name}»")
    fmt = g.get("formato")
    if fmt not in FORMATOS:
        errores.append(f"formato «{fmt}»: debe ser uno de {', '.join(sorted(FORMATOS))}")

    lineas = []
    for i, ln in enumerate(g.get("voz") or []):
        try:
            t, texto = float(ln["t"]), str(ln["texto"]).strip()
        except (KeyError, TypeError, ValueError):
            errores.append(f"voz[{i}] necesita «t» (segundos) y «texto»")
            continue
        if not texto:
            errores.append(f"voz[{i}] está vacía")
        if not 0 <= t < duracion_video - 0.5:
            errores.append(f"voz[{i}] empieza en {t} s, fuera del vídeo base ({duracion_video:.2f} s)")
        lineas.append({"t": t, "texto": texto, "respuesta": ln.get("respuesta")})
    if not lineas:
        errores.append("falta «voz» (las frases con su segundo)")
    lineas.sort(key=lambda x: x["t"])
    for a, b in zip(lineas, lineas[1:]):
        if b["t"] - a["t"] < 0.4:
            errores.append(f"Dos frases casi a la vez ({a['t']} y {b['t']} s)")
    if lineas and lineas[0]["t"] > 0.05:
        avisos.append(f"La voz empieza en {lineas[0]['t']} s: lo normal es arrancar en el 0,0 junto con el golpe")

    for campo in ("titulo", "descripcion"):
        if not str(g.get(campo, "")).strip():
            errores.append(f"falta «{campo}»")
    if g.get("publicar"):
        try:
            datetime.fromisoformat(str(g["publicar"]))
        except ValueError:
            errores.append(f"«publicar» = {g['publicar']!r}: formato AAAA-MM-DDTHH:MM")
    if g.get("voz_kokoro") and g["voz_kokoro"] not in _voz.VOCES_ES:
        errores.append(f"voz_kokoro «{g['voz_kokoro']}»: las voces en español son {', '.join(_voz.VOCES_ES)}")
    for i, ev in enumerate(g.get("efectos") or []):
        if ev.get("sonido") not in SONIDOS or not isinstance(ev.get("t"), (int, float)):
            errores.append(f"efectos[{i}]: necesita «t» y «sonido» ({', '.join(sorted(SONIDOS))})")
    escenas = g.get("escenas")
    if escenas is not None and not all(isinstance(x, (int, float)) for x in escenas):
        errores.append("«escenas» es una lista de segundos (los cambios de escena del vídeo base)")
    if errores:
        raise GuionError("El guion no cumple las reglas:\n  - " + "\n  - ".join(errores))

    for i, ln in enumerate(lineas):
        if ln["respuesta"] is None:
            texto = ln["texto"].lstrip()
            if texto.lstrip("¡ ").startswith("¿"):      # una pregunta («¿Verdadero o falso?…») nunca es la respuesta
                ln["respuesta"] = False
            elif RESPUESTA_RE.match(_norm(texto)):
                ln["respuesta"] = True
            else:
                # «¡Gabriel! Lucas 1:19.» justo después de una pregunta (en los formatos con pregunta)
                ln["respuesta"] = (fmt != "versiculos" and texto.startswith("¡") and i > 0
                                   and "?" in lineas[i - 1]["texto"])
    if fmt in ("vf", "quiz", "completa") and not any(ln["respuesta"] for ln in lineas):
        avisos.append("No encuentro la frase que revela la respuesta (no habrá campanita ni cuenta atrás): "
                      "márcala con \"respuesta\": true")
    return {**g, "id": carpeta.name, "voz": lineas, "enlace": g.get("enlace") or ENLACES.get(fmt, "?reto"),
            "cuenta": int(g.get("cuenta", 3)), "cuenta_fija": "cuenta" in g}, avisos


def efectos(g: dict, lineas: list[dict], cortes: list[float], duracion: float) -> tuple[list[dict], list[dict]]:
    """(eventos de sonido, momentos de respuesta). Golpe en el 0; en cada respuesta, campanita en el momento en que se
    revela (el cambio de escena justo antes de la frase, si lo hay a menos de 0,6 s) y un tic por cada segundo de la
    cuenta atrás que la precede. Si el guion fija "cuenta", los tics van siempre en esos segundos (el vídeo base enseña
    los números ahí), aunque la voz siga hablando; si no, solo caben en el silencio antes de la respuesta."""
    eventos = [{"sonido": "golpe", "t": 0.0}]
    if g.get("efectos"):
        eventos += [{"sonido": e["sonido"], "t": float(e["t"])} for e in g["efectos"] if float(e["t"]) > 0]
        return eventos, []
    respuestas = []
    for i, ln in enumerate(lineas):
        if not ln["respuesta"]:
            continue
        revela = ln["t"]          # el segundo del guion: ahí se revela en pantalla (la voz puede llegar un poco tarde)
        antes = [c for c in cortes if revela - 0.6 <= c <= revela + 0.15]
        if antes:
            revela = max(antes)
        eventos.append({"sonido": "campanita", "t": round(revela, 3)})
        fin_anterior = lineas[i - 1]["inicio"] + lineas[i - 1]["dur"] if i else 0.0
        silencio = revela - fin_anterior
        if g.get("cuenta_fija"):
            n = g["cuenta"]
        else:
            n = min(g["cuenta"], int(silencio - 0.1)) if silencio >= 1.1 else 0   # el 1.er tic, ≥0,1 s tras la voz
        anterior = respuestas[-1]["revela"] if respuestas else 0.0
        n = max(min(n, int(revela - anterior - 1.0)), 0)       # nunca encima de la respuesta anterior
        for k in range(n, 0, -1):
            eventos.append({"sonido": "tic", "t": round(revela - k, 3)})
        respuestas.append({"frase": i + 1, "revela": round(revela, 3), "tics": n, "silencio_s": round(silencio, 2)})
    return [e for e in eventos if 0 <= e["t"] < duracion], respuestas
