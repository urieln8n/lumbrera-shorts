"""Música de fondo: una pista al azar de musica/, solo si está registrada en musica/licencias.json.

Nada de música con derechos: una pista que no esté en licencias.json no se usa nunca (se avisa). Para añadir una de
la Biblioteca de Audio de YouTube, cópiala a musica/ y añade su entrada a licencias.json (ver README).
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from . import config

EXTENSIONES = {".wav", ".mp3", ".m4a", ".ogg", ".flac"}


def licencias() -> dict:
    if not config.MUSICA_LICENCIAS.is_file():
        return {}
    datos = json.loads(config.MUSICA_LICENCIAS.read_text(encoding="utf-8"))
    return {k: v for k, v in datos.items() if not k.startswith("_")}


def disponibles() -> tuple[list[Path], list[str]]:
    """(pistas con licencia registrada, avisos por las que no la tienen)."""
    lic = licencias()
    pistas, avisos = [], []
    for f in sorted(config.MUSICA_DIR.iterdir() if config.MUSICA_DIR.is_dir() else []):
        if f.suffix.lower() not in EXTENSIONES:
            continue
        if f.name in lic and lic[f.name].get("licencia"):
            pistas.append(f)
        else:
            avisos.append(f"musica/{f.name} no está en musica/licencias.json: no se usa")
    return pistas, avisos


def elegir(gid: str, pedida: str | None = None) -> tuple[Path | None, list[str]]:
    """Una pista al azar (la misma para el mismo id, así rehacer un Short no le cambia la música)."""
    pistas, avisos = disponibles()
    if pedida:
        p = config.MUSICA_DIR / pedida
        if p in pistas:
            return p, avisos
        avisos.append(f"La pista pedida «{pedida}» no existe o no tiene licencia registrada: se elige otra")
    if not pistas:
        avisos.append("No hay música con licencia en musica/: el Short sale sin música")
        return None, avisos
    return random.Random(gid).choice(pistas), avisos
