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
# «Lucas 24:11» → «Lucas 24, 11»; «Génesis 1:26-31» → «Génesis 1, 26 al 31» (como se citan de palabra; «versículo»
# alargaba cada cita medio segundo y las frases no cabían en su hueco)
CITA_RE = re.compile(rf"\b((?:[123]\s)?(?:{LIBROS}))\s+(\d{{1,3}}):(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?")
WEB_RE = re.compile(r"\bgenesis\.andresrendon\.com(/\S*)?", re.I)
WEB_DICHA = "génesis punto andrés rendón punto com"


def _cita_dicha(m: re.Match) -> str:
    libro, cap, v1, v2 = m.groups()
    if v2:
        return f"{libro} {cap}, {v1} al {v2}"
    return f"{libro} {cap}, {v1}"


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
    audio = acortar_pausas(recortar(audio))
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


def acortar_pausas(audio, max_s: float = 0.2, desde_s: float = 0.25, umbral_db: float = -38.0):
    """Los silencios de Kokoro entre frases (0,3-0,5 s) se dejan en max_s: la voz suena más viva y cabe en su hueco."""
    import numpy as np

    w = int(SR * 0.02)
    env = np.sqrt(np.convolve(audio.astype(np.float64) ** 2, np.ones(w) / w, mode="same"))
    callado = env < 10 ** (umbral_db / 20)
    trozos, i, n = [], 0, len(audio)
    while i < n:
        j = i
        while j < n and callado[j] == callado[i]:
            j += 1
        if callado[i] and j - i > SR * desde_s and i > 0 and j < n:
            m = int(SR * max_s) // 2
            trozos += [audio[i:i + m], audio[j - m:j]]
        else:
            trozos.append(audio[i:j])
        i = j
    return np.concatenate(trozos) if trozos else audio


def _ajustar(texto: str, voz: str, wav: Path, objetivo: float, vel_max: float) -> tuple[float, float]:
    """Genera la frase; si dura más que `objetivo`, la repite más rápida (la velocidad de Kokoro no es proporcional:
    hasta 4 intentos) sin pasar de vel_max. Devuelve (duración, velocidad)."""
    vel = config.VELOCIDAD_VOZ
    dur = sintetizar(texto, voz, wav, vel)
    for _ in range(4):
        if dur <= objetivo or vel >= vel_max - 1e-3 or objetivo <= 0:
            break
        vel = min(vel * dur / objetivo * 1.02, vel_max)
        dur = sintetizar(texto, voz, wav, vel)
    return dur, vel


HUECO = 0.15          # silencio mínimo entre dos frases
VEL_SUAVE = 1.08      # aceleración que no se nota
MAX_RETRASO = 0.5     # lo que puede retrasarse una frase si la anterior no cabe
MAX_ALARGAR = 1.5     # lo que puede alargarse el último plano (cierre congelado) si la última frase no cabe


def sintetizar_lineas(lineas: list[dict], voz: str, carpeta: Path, duracion_video: float) -> tuple[list[dict], list[str]]:
    """[{t, texto}] → [{t, texto, inicio, dur, velocidad, wav}]. Nunca dos voces a la vez.

    Cada frase empieza en su segundo. Si no cabe antes de la siguiente (o del final del vídeo):
      1. se acelera un poco, hasta ×VEL_SUAVE;
      2. si aun así no cabe, la siguiente frase se retrasa (hasta MAX_RETRASO) o, si es la última, el vídeo se alarga
         congelando el cierre (hasta MAX_ALARGAR: generar lo calcula con el fin de la última frase);
      3. solo si tampoco basta, se acelera hasta ×VELOCIDAD_MAX y se avisa.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    out, avisos = [], []
    fin_anterior = None
    for i, ln in enumerate(lineas):
        wav = carpeta / f"linea_{i:02d}.wav"
        inicio = ln["t"] if fin_anterior is None else max(ln["t"], fin_anterior + HUECO)
        if inicio - ln["t"] > 0.01:
            avisos.append(f"La frase {i + 1} empieza {inicio - ln['t']:.2f} s tarde (la anterior no cabía)")
        if i + 1 < len(lineas):
            limpio = lineas[i + 1]["t"] - HUECO
            tope = lineas[i + 1]["t"] + MAX_RETRASO - HUECO
        else:
            limpio = duracion_video - 0.3
            tope = duracion_video + MAX_ALARGAR - 0.3
        dur, vel = _ajustar(ln["texto"], voz, wav, limpio - inicio, VEL_SUAVE)
        if inicio + dur > tope:
            dur, vel = _ajustar(ln["texto"], voz, wav, tope - inicio, config.VELOCIDAD_MAX)
            avisos.append(f"La frase {i + 1} no cabía: generada a ×{vel:.2f}"
                          + ("" if inicio + dur <= tope else f" y aun así acaba en {inicio + dur:.2f} s"))
        out.append({**ln, "inicio": round(inicio, 3), "dur": round(dur, 3), "velocidad": round(vel, 3), "wav": wav})
        fin_anterior = inicio + dur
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
