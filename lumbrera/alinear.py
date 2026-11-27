"""Tiempos de cada palabra por ALINEADO FORZADO con WhisperX (adaptado de vice-city-diario/app/factory/alinear.py).

No se transcribe: al modelo de alineado (wav2vec2 en español) se le da el texto EXACTO que lee la voz y solo calcula
cuándo suena cada palabra. Los subtítulos enseñan lo que pone el guion («Génesis 42:8») y el alineado usa lo que dice
la voz («génesis cuarenta y dos versículo ocho»): palabras_dichas() traduce una cosa a la otra.

Corre en la CPU (CUDA_VISIBLE_DEVICES vacío): no compite por la GPU con la cola de Vice City Diario.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import config, voz

AYUDANTE = config.ROOT / "herramientas" / "alinear_whisperx.py"
SCORE_AVISO = 0.5
_PUNT = '.,;:!?"¿¡()[]…–—«»“”*\''
_SIMBOLOS = {"%": " por ciento ", "&": " y ", "+": " más ", "$": " dólares "}


class AlineadoError(Exception):
    pass


def disponible() -> bool:
    return config.WHISPERX_PYTHON.is_file() and AYUDANTE.is_file()


def _base(token: str) -> str:
    return token.strip(_PUNT)


def _en_letras(texto: str) -> list[str]:
    """Texto ya «dicho» → palabras que conoce el modelo (minúsculas, sin cifras ni signos)."""
    from num2words import num2words

    for k, v in _SIMBOLOS.items():
        texto = texto.replace(k, v)
    texto = re.sub(r"\d+", lambda m: f" {num2words(int(m.group(0)), lang='es')} ", texto)
    texto = re.sub(r"[^\wáéíóúüñ]+", " ", texto.lower())
    return texto.split()


def palabras_dichas(texto: str) -> tuple[list[str], list[list[str]]]:
    """(palabras escritas, lo que dice la voz por cada una). Usa las mismas reglas que voz.para_voz."""
    tokens = texto.split()
    dichas: list[list[str]] = []
    for i, t in enumerate(tokens):
        b = _base(t)
        if re.fullmatch(r"_{2,}", b) or not b:
            dichas.append([])
            continue
        if voz.WEB_RE.fullmatch(b):
            dichas.append(_en_letras(voz.WEB_DICHA))
            continue
        m = re.fullmatch(r"(\d{1,3}):(\d{1,3})(?:[-–](\d{1,3}))?", b)
        if m and i and voz.CITA_RE.search(f"{_base(tokens[i - 1])} {b}"):
            cap, v1, v2 = m.groups()
            dicho = f"{cap} versículos {v1} al {v2}" if v2 else f"{cap} versículo {v1}"
            dichas.append(_en_letras(dicho))
            continue
        dichas.append(_en_letras(t))
    return tokens, dichas


def _rellenar(out: list, tokens: list[str], ini_seg: float, fin_seg: float) -> list[dict]:
    """Las palabras sin tiempo se reparten el hueco entre sus vecinas, en proporción a su largo."""
    j = 0
    while j < len(tokens):
        if out[j] is not None:
            j += 1
            continue
        k = j
        while k < len(tokens) and out[k] is None:
            k += 1
        ini = out[j - 1]["end"] if j else ini_seg
        fin = out[k]["start"] if k < len(tokens) else max(fin_seg, ini)
        largos = [max(len(_base(x)), 1) for x in tokens[j:k]]
        t = ini
        for m, n in zip(range(j, k), largos):
            d = max(fin - ini, 0.0) * n / sum(largos)
            out[m] = {"word": tokens[m], "start": round(t, 3), "end": round(t + d, 3)}
            t += d
        j = k
    return out


def alinear(wav: Path, lineas: list[dict]) -> tuple[list[dict], dict]:
    """lineas: [{texto, inicio, dur}] ya colocadas en la pista. Devuelve (palabras, informe); cada palabra lleva
    {"word", "start", "end", "linea"}."""
    if not disponible():
        raise AlineadoError(f"Falta WhisperX ({config.WHISPERX_PYTHON}); ajusta WHISPERX_PYTHON en el .env")
    segmentos, por_linea = [], []
    for ln in lineas:
        tokens, dichas = palabras_dichas(ln["texto"])
        planas = [p for d in dichas for p in d]
        por_linea.append((tokens, dichas, planas))
        segmentos.append({"start": round(ln["inicio"], 3), "end": round(ln["inicio"] + ln["dur"] + 0.05, 3),
                          "palabras": planas or ["eh"]})
    with tempfile.TemporaryDirectory() as tmp:
        pedido, respuesta = Path(tmp) / "pedido.json", Path(tmp) / "respuesta.json"
        pedido.write_text(json.dumps({"wav": str(Path(wav).resolve()), "segmentos": segmentos, "device": "cpu",
                                      "modelo": config.WHISPERX_MODELO}, ensure_ascii=False), encoding="utf-8")
        entorno = dict(os.environ, CUDA_VISIBLE_DEVICES="")
        proc = subprocess.run([str(config.WHISPERX_PYTHON), str(AYUDANTE), str(pedido), str(respuesta)],
                              capture_output=True, text=True, timeout=900, env=entorno)
        if proc.returncode != 0 or not respuesta.is_file():
            raise AlineadoError(f"WhisperX ha fallado: {(proc.stderr or proc.stdout)[-800:]}")
        res = json.loads(respuesta.read_text(encoding="utf-8"))

    alineadas = res["palabras"]
    palabras, scores, sin_tiempo, pos = [], [], 0, 0
    for n, (ln, (tokens, dichas, planas)) in enumerate(zip(lineas, por_linea)):
        trozo_linea = alineadas[pos:pos + max(len(planas), 1)]
        pos += max(len(planas), 1)
        out, p = [], 0
        for tok, d in zip(tokens, dichas):
            trozo = trozo_linea[p:p + len(d)]
            p += len(d)
            con = [w for w in trozo if w.get("start") is not None and w.get("end") is not None]
            scores += [float(w["score"]) for w in con if w.get("score") is not None]
            out.append({"word": tok, "start": round(float(con[0]["start"]), 3),
                        "end": round(float(con[-1]["end"]), 3)} if con else None)
        sin_tiempo += sum(1 for w in out if w is None)
        out = _rellenar(out, tokens, ln["inicio"], ln["inicio"] + ln["dur"])
        for a, b in zip(out, out[1:]):          # nunca hacia atrás
            b["start"] = max(b["start"], a["end"])
            b["end"] = max(b["end"], b["start"])
        palabras += [{**w, "linea": n} for w in out]
    media = round(sum(scores) / len(scores), 3) if scores else None
    informe = {"metodo": "whisperx (alineado forzado)", "device": res["device"], "segundos": res["segundos"],
               "modelo": config.WHISPERX_MODELO, "palabras": len(palabras), "sin_tiempo": sin_tiempo,
               "score_medio": media,
               "avisos": ([f"Alineado con confianza baja ({media}): ¿la voz dice lo que pone el guion?"]
                          if media is not None and media < SCORE_AVISO else [])}
    return palabras, informe
