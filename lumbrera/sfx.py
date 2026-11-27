"""Efectos sintetizados aquí mismo con numpy: sin bancos de sonidos de terceros, cero licencias.

- golpe: el golpe suave del segundo 0 (whoosh de aire que cae + bombo grave y blando + brillo lejano).
- tic: cada segundo de una cuenta atrás (madera suave).
- campanita: al revelar cada respuesta (dos notas de campana).
Se generan una vez en data/sfx/ (48 kHz, estéreo) y se reutilizan. Para cambiarlos, borra data/sfx/.
"""
from __future__ import annotations

from pathlib import Path

from . import config

SR = 48000


def _env(n: int, ataque: float, caida: float):
    import numpy as np

    t = np.arange(n) / SR
    return np.clip(t / max(ataque, 1e-4), 0, 1) * np.exp(-t / caida)


def _campana(f: float, dur: float, caida: float, parciales=((1, 1.0), (2.76, 0.32), (5.4, 0.1))):
    import numpy as np

    n = int(SR * dur)
    t = np.arange(n) / SR
    s = sum(g * np.sin(2 * np.pi * f * k * t) * np.exp(-t / (caida / k ** 0.5)) for k, g in parciales)
    return s * np.clip(t / 0.004, 0, 1)


def _paso_bajo(x, corte_hz):
    """Filtro paso bajo de un polo con corte variable (array por muestra)."""
    import numpy as np

    a = np.exp(-2 * np.pi * np.asarray(corte_hz) / SR) * np.ones(len(x))
    y = np.zeros_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def golpe():
    import numpy as np

    dur = 1.4
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    ruido = rng.standard_normal(n)
    # whoosh: aire filtrado que baja de 6 kHz a 300 Hz mientras se apaga
    corte = 300 + 5700 * np.exp(-t / 0.18)
    whoosh = _paso_bajo(ruido, corte) * _env(n, 0.012, 0.22) * 1.6
    f = 46 + 64 * np.exp(-t / 0.07)                        # bombo blando: 110 Hz → 46 Hz
    bombo = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.004, 0.26)
    brillo = _campana(659.25, dur, 0.8) * 0.07 + _campana(987.77, dur, 0.6) * 0.04
    return 0.55 * whoosh + 0.8 * bombo + brillo


def tic():
    import numpy as np

    n = int(SR * 0.12)
    t = np.arange(n) / SR
    return 0.5 * (np.sin(2 * np.pi * 1450 * t) * _env(n, 0.001, 0.016)
                  + 0.6 * np.sin(2 * np.pi * 620 * t) * _env(n, 0.001, 0.03))


def campanita():
    import numpy as np

    a = _campana(783.99, 1.8, 0.75)                        # sol
    b = _campana(1174.66, 1.6, 0.75)                       # re, una quinta por encima
    hueco = int(SR * 0.11)
    s = np.zeros(len(a) + hueco)
    s[: len(a)] += 0.5 * a
    s[hueco: hueco + len(b)] += 0.45 * b
    return s


EFECTOS = {"golpe": golpe, "tic": tic, "campanita": campanita}


def archivo(nombre: str) -> Path:
    import numpy as np
    import soundfile as sf

    config.SFX_DIR.mkdir(parents=True, exist_ok=True)
    f = config.SFX_DIR / f"{nombre}.wav"
    if not f.is_file():
        s = EFECTOS[nombre]()
        s = s / max(np.abs(s).max(), 1e-9) * 0.7          # pico a -3 dBFS; la ganancia real la pone la mezcla
        sf.write(str(f), np.stack([s, s], axis=1).astype("float32"), SR)
    return f
