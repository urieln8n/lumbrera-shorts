# Lumbrera Shorts

Voz y edición de los Shorts de **Lumbrera**, la serie para aprender la Biblia jugando del canal
**Brote | Fe que Transforma**. Cada Short invita a jugar gratis en [genesis.andresrendon.com](https://genesis.andresrendon.com).

El vídeo base llega **ya montado** (1080x1920, sin sonido). Este proyecto no genera imágenes ni vídeo: le pone
**voz, subtítulos, efectos, música y acabado**, y deja listo el texto para publicar. Todo corre en la **CPU**: no hace
falta GPU para hacer un Short.

## Hacer un Short

1. Crea la carpeta `entrada/<id>/` con dos archivos:
   - `base.mp4`: el vídeo vertical 1080x1920 ya montado, sin sonido (si trae sonido, se ignora).
   - `guion.json`: las frases de la voz, cada una con el segundo en que empieza (ver abajo).
2. Ejecuta:

   ```bash
   ./lumbrera.sh <id>          # un Short
   ./lumbrera.sh               # todos los de entrada/
   ./lumbrera.sh --comprobar   # solo revisa los guiones, sin generar nada
   ```

3. Resultado en `salida/<id>/`:
   - `final.mp4`: 1080x1920, 30 fps, H.264 + AAC, a −14 LUFS y con el pico real por debajo de −1 dBTP.
   - `publicacion.md`: título, descripción con el enlace a la app y hashtags, comentario fijado y la lista de
     revisión antes de subir.
   - `subtitulos.srt` (por si se quieren subir a YouTube) e `informe.json` (todos los datos del montaje).

Un Short de 25 s tarda unos 45 s en un PC normal.

## El guion (`entrada/<id>/guion.json`)

```json
{
  "id": "vf-jose",
  "formato": "vf",
  "voz": [
    {"t": 0.0,  "texto": "¿Verdadero o falso? Al llegar a Egipto, los hermanos reconocieron enseguida a José."},
    {"t": 5.5,  "texto": "Piénsalo bien. Tienes tres segundos."},
    {"t": 11.0, "texto": "¡Falso! José sí los reconoció, pero ellos a él no."},
    {"t": 14.1, "texto": "Génesis 42:8: «José, pues, conoció a sus hermanos; pero ellos no le conocieron.»"},
    {"t": 20.7, "texto": "¿Lo sabías? Juega gratis en genesis.andresrendon.com"}
  ],
  "titulo": "¿Los hermanos de José lo reconocieron en Egipto? 🤔 #Biblia",
  "descripcion": "¡Falso! «José, pues, conoció a sus hermanos; pero ellos no le conocieron» (Génesis 42:8)…",
  "publicar": "2026-11-28T13:00"
}
```

| Campo | Qué es |
|---|---|
| `id` | El nombre de la carpeta: minúsculas, números y guiones. |
| `formato` | `vf` (verdadero o falso), `quiz`, `versiculos` o `completa` (completa el versículo). |
| `voz` | Las frases. `t` = segundo en que empieza, sincronizado con las escenas del vídeo base. |
| `titulo`, `descripcion` | Textos de YouTube. A la descripción se le añaden el enlace a la app y los hashtags si faltan. |
| `publicar` | Fecha y hora previstas (`AAAA-MM-DDTHH:MM`). Nada se publica sin el visto bueno de Andrés. |

Opcionales:

| Campo | Qué es |
|---|---|
| `voz[i].respuesta` | `true` si esa frase revela una respuesta. Si no se pone, se detecta por el texto: «¡Falso!», «¡Verdadero!», «La respuesta es…», «¡Correcto!», «Es la B»… o cualquier frase que empiece por «¡» justo después de una pregunta («¡Gabriel! Lucas 1:19.»), salvo en `versiculos`. Una frase que empieza con «¿» nunca cuenta como respuesta. |
| `cuenta` | Segundos de cuenta atrás antes de cada respuesta: un tic por segundo en los N segundos justo antes de la frase de la respuesta (cuando el vídeo base enseña el 3, el 2 y el 1), aunque la voz siga hablando. `0` = sin tics. Si no se pone, hasta 3 tics y solo en el silencio antes de la respuesta. |
| `escenas` | Segundos de los cambios de escena del vídeo base, p. ej. `[5.4, 10.9, 21.7]`. Si no se pone, se detectan solos. |
| `efectos` | Efectos a mano: `[{"t": 8.6, "sonido": "tic"}, {"t": 10.9, "sonido": "campanita"}]`. Sustituyen a los automáticos (el golpe del segundo 0 se queda). |
| `enlace` | Parámetro del enlace a la app: `?reto` (por defecto), `?temas` (por defecto en `versiculos`) o `?coleccion`. |
| `comentario` | Comentario fijado. Si no se pone, se escribe uno con la invitación a jugar. |
| `voz_kokoro` | Voz de este Short: `ef_dora`, `em_alex` o `em_santa`. |
| `musica` | Nombre de una pista concreta de `musica/`. Si no se pone, se elige una al azar. |

**Reglas del texto**: citas de la Reina-Valera 1960 solo en fragmentos cortos y siempre con libro, capítulo y
versículo; el contenido sale de los datos ya revisados de la app. La voz lee las citas como se dicen de palabra
(«Lucas 24:11» → «Lucas 24, 11»; «Lucas 2:25-28» → «Lucas 2, 25 al 28») y la web como «génesis punto andrés rendón
punto com». En los subtítulos se ve tal cual está escrito.

**Tiempo de cada frase**: Kokoro lee unas 2,7 palabras por segundo y la web sola ocupa unos 2 s. La frase final con
«…genesis.andresrendon.com» necesita unos 4 s: si el cierre dura 3,6 s, el vídeo se alarga solo lo que falte.

## Qué hace el montaje

1. **Voz** (Kokoro, en la CPU): cada frase se genera aparte y empieza en su segundo; las pausas largas entre frases
   se dejan en 0,2 s. Nunca suenan dos frases a la vez. Si una no cabe antes de la siguiente: primero se acelera un
   poco (hasta ×1,08); si no basta, la siguiente se retrasa (hasta 0,5 s) o, si es la última, se alarga el cierre
   congelando su último fotograma (hasta 1,5 s); solo después se acelera más (hasta ×1,15) y se avisa. Acento
   latinoamericano por defecto (seseo y yeísmo); `LUMBRERA_ACENTO=es` para el de España.
2. **Subtítulos palabra a palabra**: los tiempos salen del alineado forzado de WhisperX (en la CPU) con el texto
   exacto del guion, no de una transcripción. Baloo 2 ExtraBold, crema `#F4F1EA` con borde oscuro y la palabra que
   suena en ámbar `#F2C46B`. Grupos de 1 a 3 palabras en una línea, entre x = 140 y x = 940 (los botones de YouTube
   tapan la derecha), y siempre por encima del 18 % inferior: no se pinta nada por debajo de y = 1550.
3. **Efectos** (sintetizados aquí mismo, sin licencias de terceros): golpe suave con whoosh en el segundo 0, un tic
   por segundo de cada cuenta atrás y una campanita en cada respuesta, en el segundo que marca el guion (el de la
   revelación en pantalla), aunque la voz llegue un poco tarde.
4. **Música** suave al azar de `musica/`, 13 LU por debajo de la voz y con ducking (baja aún más cuando se habla).
5. **Imagen**: zoom lento (Ken Burns) del 100 al 104 % en cada escena. Las escenas alternan acercar y alejar, así la
   escala es la misma en cada corte, y cada cambio de escena lleva un **corte suave** (fundido de 0,3 s desde el último
   fotograma de la escena anterior, sin retrasar nada).
6. **Sonido final**: mezcla nivelada a −14 LUFS con una sola ganancia pareja y limitador de pico real como último paso
   (techo −1,5 dBTP). El audio del mp4 va en AAC a 256 kbps; si aun así el códec crea un sobrepico en un ataque brusco,
   se atenúa solo ese punto (unas décimas de dB) y se rehace la pista de audio. El mp4 nunca pasa de −1 dBTP.

### Cómo tiene que venir el vídeo base

- 1080x1920 y 30 fps (si no, se escala, se recorta y se pasa a 30 fps, con aviso). Sin sonido.
- **Deja libre la franja de los subtítulos** (y de 1380 a 1574 px) y nada importante en el 18 % inferior ni en los
  140 px de la derecha.
- Cambios de escena **en seco** (de un fotograma a otro): el montaje los suaviza. La detección busca el fotograma que
  cambia mucho más que los de alrededor, así que las animaciones dentro de una escena no cuentan como corte. Si una
  escena entra con un fundido propio, mejor pasar los segundos en `escenas`.
- La pregunta, en grande desde el primer fotograma, y los últimos 3 s con el logo y «Juega gratis:
  genesis.andresrendon.com».

## Música (`musica/`)

Cada Short elige una pista al azar (la misma para el mismo `id`, así rehacer un Short no le cambia la música). **Solo
se usan las pistas registradas en `musica/licencias.json`**: un archivo sin entrada no se usa nunca. Los audios no se
suben al repo.

- **Generada con ACE-Step** (una sola vez): `./lumbrera.sh --musica` crea los 6 fondos de
  `herramientas/musica_plan.json` (2 de piano, 2 de pad y 2 de gospel suave, instrumentales, 60 s) y los registra.
  Es lo único que usa la GPU: espera a que esté libre, deja su candado mientras dura y solo arranca de día.
- **Biblioteca de Audio de YouTube**: copia la pista a `musica/` y añade su entrada a `musica/licencias.json` con
  `"licencia"` (y `"atribucion"` si la pide; entonces se añade sola a la descripción).

## Voces

`./lumbrera.sh --voces` genera la misma frase con las 3 voces en español de Kokoro: en `muestras_voz/` con acento
latinoamericano y en `muestras_voz/espana/` con el de España. La elegida se fija en el `.env` con `LUMBRERA_VOZ`
(por defecto `ef_dora`, provisional) o por Short con `voz_kokoro`.

## Instalación

Necesita Python 3.12, [uv](https://docs.astral.sh/uv/) y ffmpeg.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env        # solo si algo está en otra ruta
```

Los modelos no se copian ni se suben: se reutilizan desde donde ya están.

- **Kokoro** y el modelo de alineado (wav2vec2 en español) se leen de la caché de Hugging Face (`~/.cache/huggingface`).
- **WhisperX** se ejecuta con un entorno que ya lo tiene instalado (`WHISPERX_PYTHON`; por defecto, el
  `.venv-whisperx` del proyecto de Shorts que ya existe en este PC).
- **ACE-Step 1.5**, solo para `--musica`: `ACESTEP_DIR`.

## Vídeo base de prueba

`herramientas/base_prueba/` fabrica un `base.mp4` con el estilo de la app (pregunta, verdadero o falso con cuenta
atrás, respuesta con su cita y cierre con el logo) para ensayar el pipeline. **No forma parte del montaje.** Usa
Playwright con Chromium (`.venv/bin/python -m playwright install chromium` si no está).

```bash
.venv/bin/python herramientas/base_prueba/crear_base.py herramientas/base_prueba/prueba.json entrada/prueba/base.mp4
./lumbrera.sh prueba
```

## Carpetas

```
lumbrera.sh                 el comando
lumbrera/
  generar.py                un Short de principio a fin
  guion.py                  comprobación del guion y momentos de los efectos
  voz.py                    Kokoro: frases colocadas en su segundo, lectura de citas y de la web
  alinear.py                tiempos de cada palabra con WhisperX (alineado forzado, CPU)
  subtitulos.py             .ass palabra a palabra con el estilo Lumbrera (+ .srt por frase)
  sfx.py                    golpe, tic y campanita sintetizados
  musica.py                 pista al azar con licencia registrada
  sonido.py                 mezcla, ducking, −14 LUFS y limitador de pico real
  video.py                  cortes de escena, Ken Burns, cortes suaves, subtítulos y mp4 final
  publicacion.py            publicacion.md
  gpu.py                    candado de GPU y horario de día (solo para --musica)
herramientas/
  alinear_whisperx.py       ayudante que corre con el Python de WhisperX
  generar_musica_acestep.py fondos con ACE-Step (una vez)
  musica_plan.json          los 6 fondos: estilo, tempo, tonalidad y semilla
  base_prueba/              vídeo base de prueba (Playwright)
assets/fonts/               Baloo 2 y Nunito (OFL, las de la app)
assets/marca/               logo de Lumbrera
entrada/<id>/               base.mp4 + guion.json (los vídeos no se suben al repo)
musica/                     fondos + licencias.json
muestras_voz/               muestras de las voces
salida/<id>/                final.mp4, publicacion.md, subtitulos.srt, informe.json
```
