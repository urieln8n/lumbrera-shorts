"""Alineado forzado con WhisperX (wav2vec2 en español). Lo llama lumbrera/alinear.py con el Python del entorno de
WhisperX que ya existe en Vice City Diario (WHISPERX_PYTHON), para no duplicar torch ni el modelo.

Adaptado de vice-city-diario/herramientas/alinear_whisperx.py: aquí se alinean VARIOS segmentos (una línea de voz
cada uno, con su inicio y su fin en la pista), así una línea mal leída no descoloca las demás.

Uso: <python de whisperx> herramientas/alinear_whisperx.py pedido.json respuesta.json
  pedido    {"wav": "...", "segmentos": [{"start", "end", "palabras": [...]}, ...], "device": "cpu", "modelo": "..."}
  respuesta {"device", "duracion", "segundos", "palabras": [{"word", "start", "end", "score"}, ...]}
No transcribe: solo calcula cuándo suena cada palabra del texto exacto que se le da.
"""
from __future__ import annotations

import json
import sys
import time


def main(pedido: str, respuesta: str) -> None:
    t0 = time.time()
    import torch
    import whisperx

    req = json.loads(open(pedido, encoding="utf-8").read())
    dev = req.get("device") or ("cuda" if torch.cuda.is_available() else "cpu")
    audio = whisperx.load_audio(req["wav"])
    duracion = len(audio) / 16000
    modelo, meta = whisperx.load_align_model(language_code="es", device=dev, model_name=req.get("modelo") or None)
    out = []
    for seg in req["segmentos"]:
        res = whisperx.align([{"text": " ".join(seg["palabras"]), "start": seg["start"], "end": seg["end"]}],
                             modelo, meta, audio, dev, return_char_alignments=False)
        palabras = res.get("word_segments", [])
        if len(palabras) != len(seg["palabras"]):   # no debería pasar: se avisa con el recuento en la respuesta
            palabras = (palabras + [{}] * len(seg["palabras"]))[:len(seg["palabras"])]
        out += [{"word": w.get("word"), "start": w.get("start"), "end": w.get("end"), "score": w.get("score")}
                for w in palabras]
    with open(respuesta, "w", encoding="utf-8") as f:
        json.dump({"device": dev, "duracion": round(duracion, 3), "segundos": round(time.time() - t0, 2),
                   "palabras": out}, f, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
