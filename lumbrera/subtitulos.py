"""Subtítulos .ass palabra a palabra, estilo Lumbrera (adaptado del karaoke de vice-city-diario/app/factory/subtitles.py).

- Baloo 2 ExtraBold (800), crema #F4F1EA con borde oscuro, y la palabra que suena en ámbar #F2C46B.
- Grupos de 1-3 palabras en UNA línea que cabe entre x=140 y x=940 (los botones de YouTube tapan la derecha).
- Siempre por encima del 18 % inferior: el borde de abajo de la caja de texto queda en y = 1920 - MARGEN_V (1550 px,
  por debajo de 1574 = 82 % no se pinta nada).
- Un grupo nunca mezcla dos frases del guion ni cruza un punto o un silencio largo.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from . import config

FUENTE, ARCHIVO = "Baloo 2 ExtraBold", "Baloo2-ExtraBold.ttf"
CREMA, AMBAR, BORDE, SOMBRA = "&H00EAF1F4", "&H006BC4F2", "&H002C0E12", "&H96100A20"   # &HAABBGGRR
EM_PX = 108                     # tamaño real de la letra (em) en píxeles
CONTORNO, SOMBRA_PX = 8, 4
MARGEN_LADOS = 140
MARGEN_V = 370                  # caja de texto hasta y = 1550; el 18 % inferior empieza en y = 1574
ANCHO_MAX = config.W - 2 * MARGEN_LADOS
MAX_PALABRAS = 3
HUECO_GRUPO = 0.5               # a partir de este silencio, grupo nuevo
ADELANTO, COLA = 0.06, 0.18
_PUNT = '.,;:!?"¿¡()[]…–—«»“”'


@lru_cache(maxsize=1)
def _medidas():
    """(tamaño .ass, fuente de Pillow con el em real). libass mide la CELDA (usWinAscent + usWinDescent), no el em."""
    from fontTools.ttLib import TTFont
    from PIL import ImageFont

    f = config.FONTS_DIR / ARCHIVO
    tt = TTFont(str(f))
    celda = (tt["OS/2"].usWinAscent + tt["OS/2"].usWinDescent) / tt["head"].unitsPerEm
    return round(EM_PX * celda), ImageFont.truetype(str(f), EM_PX)


def ancho_px(palabras: list[dict]) -> float:
    return _medidas()[1].getlength(" ".join(_limpia(w["word"]) for w in palabras)) + 2 * CONTORNO


def _limpia(texto: str) -> str:
    return texto.replace("\\", "").replace("{", "(").replace("}", ")").strip()


def _fin_frase(w: dict) -> bool:
    return w["word"].rstrip("»”\"')")[-1:] in ".?!…:;"


def agrupar(palabras: list[dict]) -> list[list[dict]]:
    grupos: list[list[dict]] = []
    g: list[dict] = []
    for w in palabras:
        if g and (len(g) >= MAX_PALABRAS or w["linea"] != g[-1]["linea"] or _fin_frase(g[-1])
                  or w["start"] - g[-1]["end"] > HUECO_GRUPO or ancho_px(g + [w]) > ANCHO_MAX):
            grupos.append(g)
            g = []
        g.append(w)
    if g:
        grupos.append(g)
    # Una palabra sola se une al grupo de antes si cabe y es la misma frase sin punto entre medias.
    out: list[list[dict]] = []
    for g in grupos:
        if (len(g) == 1 and out and len(out[-1]) < MAX_PALABRAS and out[-1][-1]["linea"] == g[0]["linea"]
                and not _fin_frase(out[-1][-1]) and g[0]["start"] - out[-1][-1]["end"] <= HUECO_GRUPO
                and ancho_px(out[-1] + g) <= ANCHO_MAX):
            out[-1] = out[-1] + g
        else:
            out.append(g)
    return out


def _ts(t: float) -> str:
    t = max(t, 0.0)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def escribir_ass(palabras: list[dict], salida: Path, duracion: float) -> dict:
    """Escribe el .ass y devuelve un informe (grupos, el más ancho)."""
    tam, _ = _medidas()
    grupos = agrupar(palabras)
    cab = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {config.W}", f"PlayResY: {config.H}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Sub,{FUENTE},{tam},{CREMA},{CREMA},{BORDE},{SOMBRA},0,0,0,0,100,100,0,0,1,{CONTORNO},{SOMBRA_PX},2,"
        f"{MARGEN_LADOS},{MARGEN_LADOS},{MARGEN_V},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    eventos = []
    for n, g in enumerate(grupos):
        ini = max(g[0]["start"] - ADELANTO, 0.0)
        fin = g[-1]["end"] + COLA
        if n + 1 < len(grupos):
            sig = max(grupos[n + 1][0]["start"] - ADELANTO, 0.0)
            fin = sig if sig - fin < 0.3 else fin       # sin parpadeo entre grupos seguidos
            fin = min(fin, sig)
        fin = min(fin, duracion)
        ancho = ancho_px(g)
        encoge = f"\\fs{int(tam * ANCHO_MAX / ancho * 0.97)}" if ancho > ANCHO_MAX else ""   # una palabra larga (la web)
        for k, w in enumerate(g):
            a = ini if k == 0 else w["start"]
            b = fin if k == len(g) - 1 else g[k + 1]["start"]
            if b - a < 0.01:
                continue
            texto = " ".join((f"{{\\c{AMBAR}}}{_limpia(x['word'])}{{\\c{CREMA}}}" if j == k else _limpia(x["word"]))
                             for j, x in enumerate(g))
            pop = "\\fscx90\\fscy90\\t(0,90,\\fscx100\\fscy100)" if k == 0 else ""
            cab_ev = f"{{{encoge}{pop}}}" if encoge or pop else ""
            eventos.append(f"Dialogue: 0,{_ts(a)},{_ts(b)},Sub,,0,0,0,,{cab_ev}{texto}")
    salida.write_text("\n".join(cab + eventos) + "\n", encoding="utf-8")
    anchos = [min(ancho_px(g), ANCHO_MAX) for g in grupos]
    encogidos = [" ".join(w["word"] for w in g) for g in grupos if ancho_px(g) > ANCHO_MAX]
    return {"grupos": len(grupos), "ancho_max_px": round(max(anchos), 1) if anchos else 0, "encogidos": encogidos,
            "limite_px": ANCHO_MAX, "fuente": FUENTE, "em_px": EM_PX,
            "borde_inferior_y": config.H - MARGEN_V}


def escribir_srt(lineas: list[dict], salida: Path) -> None:
    """Subtítulos por frase para subirlos a YouTube (opcional)."""
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    bloques = [f"{i}\n{ts(ln['inicio'])} --> {ts(ln['inicio'] + ln['dur'])}\n{ln['texto']}\n"
               for i, ln in enumerate(lineas, 1)]
    salida.write_text("\n".join(bloques), encoding="utf-8")
