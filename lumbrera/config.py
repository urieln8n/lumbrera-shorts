"""Rutas y ajustes de Lumbrera Shorts. Lo que cambia de un PC a otro va en el .env (ver .env.example)."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # el .env es opcional
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

HOME = Path.home()

ENTRADA_DIR = ROOT / "entrada"          # entrada/<id>/base.mp4 + guion.json
SALIDA_DIR = ROOT / "salida"            # salida/<id>/final.mp4 + publicacion.md
MUSICA_DIR = ROOT / "musica"            # fondos libres de derechos + licencias.json
MUSICA_LICENCIAS = MUSICA_DIR / "licencias.json"
MUESTRAS_VOZ_DIR = ROOT / "muestras_voz"
DATA_DIR = ROOT / "data"
LOGS_DIR = DATA_DIR / "logs"
SFX_DIR = DATA_DIR / "sfx"              # efectos sintetizados aquí mismo (sin licencias de terceros)
FONTS_DIR = ROOT / "assets" / "fonts"
LOGO = ROOT / "assets" / "marca" / "lumbrera-logo-800.png"

# Vídeo
W, H, FPS = 1080, 1920, 30
WEB = "genesis.andresrendon.com"

# Voz (Kokoro, en la CPU). Provisional hasta que Andrés elija entre las muestras de muestras_voz/.
VOZ_KOKORO = os.getenv("LUMBRERA_VOZ", "ef_dora")
VELOCIDAD_VOZ = float(os.getenv("LUMBRERA_VELOCIDAD_VOZ", "1.0"))
# Acento: «latam» (espeak es-419: seseo y yeísmo, para el público latinoamericano) o «es» (castellano, con ceceo).
ACENTO = os.getenv("LUMBRERA_ACENTO", "latam").strip().lower()
VELOCIDAD_MAX = 1.15                    # aceleración máxima de una frase que no cabe (más ya suena atropellada)

# Motores que se REUTILIZAN de donde ya están (no se duplican modelos ni entornos):
#  - Kokoro: el modelo está en la caché de Hugging Face (~/.cache/huggingface), igual que el de WhisperX.
#  - WhisperX (alineado forzado, en la CPU): el entorno .venv-whisperx de Vice City Diario, solo se ejecuta.
#  - ACE-Step 1.5 (solo para generar la música UNA vez): su propio entorno y sus checkpoints.
WHISPERX_PYTHON = Path(os.getenv("WHISPERX_PYTHON", str(HOME / "vice-city-diario/.venv-whisperx/bin/python")))
WHISPERX_MODELO = os.getenv("WHISPERX_MODELO_ES", "jonatasgrosman/wav2vec2-large-xlsr-53-spanish")
ACESTEP_DIR = Path(os.getenv("ACESTEP_DIR", str(HOME / "proyectos/musica-ia/ACE-Step-1.5")))
ACESTEP_PYTHON = Path(os.getenv("ACESTEP_PYTHON", str(ACESTEP_DIR / ".venv/bin/python")))

# GPU compartida con Vice City Diario (solo la usa la generación de música con ACE-Step, una vez):
# Vice City espera si existe cualquier gpu*.lock o kandinsky-clips.lock en su data/logs, así que nuestro candado se
# deja también allí mientras dura (es un archivo temporal; no se toca su código).
CANDADOS_DIRS = [Path(p) for p in os.getenv(
    "GPU_CANDADOS_DIRS", f"{LOGS_DIR}:{HOME / 'vice-city-diario/data/logs'}").split(":") if p]
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188")
HORARIO_DIA = os.getenv("LUMBRERA_HORARIO", "08:00-22:00")   # la GPU solo se usa de día (el PC se apaga de noche)
