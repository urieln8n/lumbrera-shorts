"""publicacion.md: título, descripción con enlace a la app, hashtags, comentario fijado y la revisión antes de subir
(reglas del kit de Lumbrera en YouTube: serie dentro de Brote | Fe que Transforma)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import config

HASHTAGS = ["#Biblia", "#PreguntasBíblicas", "#ReinaValera", "#Shorts"]


def _titulo(t: str) -> str:
    t = t.strip()
    if "#shorts" not in t.lower() and len(t) + 8 <= 100:
        t += " #Shorts"
    return t


def _c(x: float, decimales: int = 1) -> str:
    """Cifra con coma decimal."""
    return f"{x:.{decimales}f}".replace(".", ",").replace("-", "−")


def _fecha(s: str | None) -> str:
    if not s:
        return "sin fecha (decide Andrés)"
    d = datetime.fromisoformat(s)
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    return f"{dias[d.weekday()]} {d:%d-%m-%Y} a las {d:%H:%M}"


def escribir(g: dict, informe: dict, salida: Path) -> Path:
    enlace = f"https://{config.WEB}/{g['enlace']}"
    desc = g["descripcion"].strip()
    if config.WEB not in desc:
        desc += f"\n\n▶ Juega gratis y sin registro: {enlace}"
    if (informe.get("musica") or {}).get("atribucion"):
        desc += f"\n\nMúsica: {informe['musica']['atribucion']}"
    faltan = [h for h in HASHTAGS if h.lower() not in desc.lower()]
    if faltan:
        desc += "\n\n" + " ".join(faltan)
    comentario = g.get("comentario") or f"¿Acertaste? Cuéntanos aquí abajo 👇 y juega el reto de hoy gratis: {enlace}"
    son = informe["sonido"]
    musica = informe.get("musica") or {}
    lineas = "\n".join(f"- {_c(ln['inicio'], 2)} s · {ln['texto']}" + (" *(respuesta)*" if ln.get("respuesta") else "")
                       for ln in informe["voz"]["lineas"])
    avisos = "\n".join(f"- {a}" for a in informe["avisos"]) or "- Ninguno"
    texto = f"""# {g['titulo'].strip()}

Serie **Lumbrera** en el canal **Brote | Fe que Transforma** (@brotedelaraiz) · lista «Lumbrera · Aprende la Biblia».

| | |
|---|---|
| Publicar | {_fecha(g.get('publicar'))} · **solo con el visto bueno de Andrés** |
| Vídeo | `salida/{g['id']}/final.mp4` · {informe['video']['ancho']}x{informe['video']['alto']} · {informe['video']['fps']:g} fps · {_c(informe['video']['duracion'])} s |
| Audio | {_c(son['lufs_mp4'])} LUFS · pico real {_c(son['pico_mp4_dbtp'])} dBTP (máximo −1,0) |
| Voz | Kokoro `{informe['voz']['voz']}` |
| Música | {musica.get('archivo', 'sin música')}{(' · ' + musica['licencia']) if musica.get('licencia') else ''} |
| Audiencia | No, no es contenido creado para niños |
| Subtítulos para YouTube | `salida/{g['id']}/subtitulos.srt` |

## Título

```
{_titulo(g['titulo'])}
```

## Descripción

```
{desc}
```

## Comentario fijado

```
{comentario}
```

## Voz

{lineas}

## Antes de subir

- [ ] Comprobar en YouTube Studio que el canal activo es **Brote** (youtube.com/channel_switcher)
- [ ] Citas de la Reina-Valera 1960 comprobadas, con libro, capítulo y versículo, solo fragmentos cortos
- [ ] Visto en el móvil: subtítulos legibles y nada tapado por los botones de YouTube
- [ ] Visto bueno de Andrés → subir o programar dentro de la lista «Lumbrera · Aprende la Biblia»

## Avisos del montaje

{avisos}
"""
    salida.write_text(texto, encoding="utf-8")
    return salida
