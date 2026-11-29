# Vídeos base de los Shorts de Lumbrera

Generador de los `base.mp4` (1080x1920, sin voz) que luego monta `./lumbrera.sh`.

- `guiones.json`: escenas de cada Short (`vf`, `op` con o sin `n`, `verso`; `piensa`, `resp`; opcional `tema: "navidad"` y `deco` con un emoji para el hueco de los V/F).
- `plantilla-voz2.html`: plantilla actual (gancho visible desde el primer fotograma, letra grande, fondo de Navidad opcional).
- Render: `PLANTILLA=plantilla-voz2.html python3 render.py <id> [<id>...]` → `<id>.mp4` y `<id>.ev.json` (tiempos de cada tic, respuesta y cierre).
- Los tiempos de la voz del `guion.json` salen del `.ev.json`: en un quiz, la pregunta en el inicio de la escena + 0,4 s y la respuesta en el `ding`; en V/F y Completa, la respuesta a 7,6 s y el cierre a 12,8 s.
- Necesita Python con Playwright (Chromium), numpy y ffmpeg.
