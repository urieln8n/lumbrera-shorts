"""Voz con Kokoro (en la CPU: no toca la GPU). Adaptado de vice-city-diario/app/factory/tts.py.

- para_voz(): lo que se escribe en pantalla → lo que debe leer la voz (citas «Génesis 42:8», la web, comillas).
- sintetizar_lineas(): una pista por cada línea del guion, sin el silencio inicial del TTS (la voz arranca en
  el segundo 0, regla de cada Short).
- montar_pista(): coloca cada línea en su segundo y escribe voz.wav.

Kokoro-82M trae 3 voces en español: ef_dora (mujer), em_alex (hombre) y em_santa (hombre, grave).
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from . import config

SR = 24000
VOCES_ES = {
    "ef_dora": "Dora · mujer, cálida y clara",
    "em_alex": "Álex · hombre, cercano (es la voz de Vice City Diario)",
    "em_santa": "Santa · hombre, grave y pausado",
}

LIBROS = ("Génesis|Éxodo|Levítico|Números|Deuteronomio|Josué|Jueces|Rut|Samuel|Reyes|Crónicas|Esdras|Nehemías|"
          "Ester|Job|Salmos?|Proverbios|Eclesiastés|Cantares|Isaías|Jeremías|Lamentaciones|Ezequiel|Daniel|Oseas|"
          "Joel|Amós|Abdías|Jonás|Miqueas|Nahúm|Habacuc|Sofonías|Hageo|Zacarías|Malaquías|Mateo|Marcos|Lucas|Juan|"
          "Hechos|Romanos|Corintios|Gálatas|Efesios|Filipenses|Colosenses|Tesalonicenses|Timoteo|Tito|Filemón|"
          "Hebreos|Santiago|Pedro|Judas|Apocalipsis")
# «Génesis 42:8» → «Génesis 42, versículo 8»; «Génesis 1:26-31» → «Génesis 1, versículos 26 al 31»
CITA_RE = re.compile(rf"\b((?:[123]\s)?(?:{LIBROS}))\s+(\d{{1,3}}):(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?")
WEB_RE = re.compile(r"\bgenesis\.andresrendon\.com(/\S*)?", re.I)
WEB_DICHA = "génesis punto andrés rendón punto com"


def _cita_dicha(m: re.Match) -> str:
    libro, cap, v1, v2 = m.groups()
    if v2:
        return f"{libro} {cap}, versículos {v1} al {v2}"
    return f"{libro} {cap}, versículo {v1}"


def para_voz(texto: str) -> str:
    texto = CITA_RE.sub(_cita_dicha, texto)
    texto = WEB_RE.sub(WEB_DICHA, texto)
    texto = re.sub(r"[«»“”\"]", "", texto)
    texto = re.sub(r"_{2,}", "...", texto).replace("…", "...")
    texto = re.sub(r"\s+([.,;:!?])", r"\1", texto)
    return re.sub(r"\s+", " ", texto).strip()


@lru_cache(maxsize=2)
def _pipeline(acento: str | None = None):
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")   # Kokoro en la CPU: la GPU es de la cola de Vice City
    try:
        from kokoro import KPipeline
    except ImportError as e:
        raise RuntimeError("Falta Kokoro en el .venv: uv pip install -r requirements.txt") from e
    pipe = KPipeline(lang_code="e", repo_id="hexgrad/Kokoro-82M", device="cpu")
    if (acento or config.ACENTO) == "latam":
        # espeak «es» es castellano (ceceo: «gracia» → ɣɾˈaθja); «es-419» es latinoamericano (seseo y yeísmo)
        from misaki.espeak import EspeakG2P
        pipe.g2p = EspeakG2P(language="es-419")
    return pipe


def sintetizar(texto: str, voz: str, salida: Path, velocidad: float | None = None, acento: str | None = None) -> float:
    """Escribe salida (wav 24 kHz) y devuelve su duración en segundos."""
    import numpy as np
    import soundfile as sf

    trozos = [a for _, _, a in _pipeline(acento)(para_voz(texto), voice=voz, speed=velocidad or config.VELOCIDAD_VOZ)]
    if not trozos:
        raise RuntimeError(f"Kokoro no devolvió audio para: {texto!r}")
    audio = np.concatenate([np.asarray(t, dtype=np.float32) for t in trozos])
    audio = recortar(audio)
    sf.write(str(salida), audio, SR)
    return len(audio) / SR


def recortar(audio, umbral_db: float = -40.0, fundido_ms: float = 3.0, cola_ms: float = 60.0):
    """Quita el silencio del principio (la voz empieza en 0,0 s, con 3 ms de fundido para que no haga clic) y deja
    solo cola_ms de silencio al final."""
    import numpy as np

    env = np.abs(audio)
    sobre = np.flatnonzero(env > 10 ** (umbral_db / 20))
    if not len(sobre):
        return audio
    fin = min(len(audio), sobre[-1] + int(SR * cola_ms / 1000))
    audio = audio[sobre[0]:fin].copy()
    n = min(int(SR * fundido_ms / 1000), len(audio))
    audio[:n] *= np.linspace(0.0, 1.0, n)
    return audio


def sintetizar_lineas(lineas: list[dict], voz: str, carpeta: Path, duracion_video: float) -> tuple[list[dict], list[str]]:
    """[{t, texto}] → [{t, texto, inicio, dur, velocidad, wav}]. Cada frase empieza EXACTAMENTE en su segundo (el vídeo
    base no se mueve). Si no cabe antes de la siguiente frase (o del final del vídeo), se vuelve a generar más rápida,
    hasta ×VELOCIDAD_MAX; si ni así cabe, se avisa."""
    carpeta.mkdir(parents=True, exist_ok=True)
    out, avisos = [], []
    for i, ln in enumerate(lineas):
        wav = carpeta / f"linea_{i:02d}.wav"
        fin_hueco = lineas[i + 1]["t"] - 0.12 if i + 1 < len(lineas) else duracion_video - 0.25
        hueco = fin_hueco - ln["t"]
        vel = config.VELOCIDAD_VOZ
        dur = sintetizar(ln["texto"], voz, wav, vel)
        if dur > hueco > 0:
            vel = min(config.VELOCIDAD_VOZ * dur / hueco * 1.03, config.VELOCIDAD_MAX)
            dur = sintetizar(ln["texto"], voz, wav, vel)
            avisos.append(f"La frase {i + 1} no cabía en {hueco:.2f} s: generada a ×{vel:.2f}"
                          + ("" if dur <= hueco else f" y aun así dura {dur:.2f} s (se pisa con la siguiente)"))
        out.append({**ln, "inicio": ln["t"], "dur": round(dur, 3), "velocidad": round(vel, 3), "wav": wav})
    return out, avisos


def montar_pista(lineas: list[dict], salida: Path, duracion: float) -> Path:
    """Coloca cada línea (ya con su 'inicio' definitivo) en una pista de `duracion` segundos."""
    import numpy as np
    import soundfile as sf

    pista = np.zeros(int(round(duracion * SR)) + 1, dtype=np.float32)
    for ln in lineas:
        a, sr = sf.read(str(ln["wav"]), dtype="float32")
        assert sr == SR
        i = int(round(ln["inicio"] * SR))
        a = a[: max(len(pista) - i, 0)]
        pista[i:i + len(a)] += a
    sf.write(str(salida), pista, SR)
    return salida


FRASE_MUESTRA = "¿Sabías que Noé halló gracia ante los ojos de Dios? Vamos a comprobarlo."


def muestras(frase: str = FRASE_MUESTRA, voces: list[str] | None = None) -> list[Path]:
    """La misma frase con las 3 voces, para elegir: muestras_voz/ con acento latinoamericano (el de por defecto) y
    muestras_voz/espana/ con acento de España, para comparar."""
    hechas = []
    for acento, carpeta in (("latam", config.MUESTRAS_VOZ_DIR), ("es", config.MUESTRAS_VOZ_DIR / "espana")):
        carpeta.mkdir(parents=True, exist_ok=True)
        for v in voces or list(VOCES_ES):
            f = carpeta / f"kokoro-{v}.wav"
            sintetizar(frase, v, f, acento=acento)
            hechas.append(f)
    return hechas
