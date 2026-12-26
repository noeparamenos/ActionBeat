"""Lo que depende del ordenador: ventanas, letras instaladas y carpetas."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from .ffmpeg import ejecutar

AJUSTES = Path.home() / ".config/actionbeat.json"  # recuerda la última carpeta de vídeos
# Falso cuando se abre desde el menú: no hay terminal donde escribir mensajes
CON_TERMINAL = sys.stdin is not None and sys.stdin.isatty()


def salir(mensaje):
    """Muestra el error donde se vea (terminal o, si se abrió desde el menú, ventana) y sale."""
    if not CON_TERMINAL and shutil.which("zenity"):
        subprocess.run(
            ["zenity", "--error", "--no-markup", "--title=ActionBeat", f"--text={mensaje}"],
            capture_output=True,
        )
    sys.exit(mensaje)


def carpeta_inicial():
    """Dónde se abre la ventana: junto al último proyecto o, la primera vez, en tus vídeos."""
    try:
        anterior = Path(json.loads(AJUSTES.read_text())["carpeta"]).parent
        if anterior.is_dir():
            return anterior
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        return Path(ejecutar(["xdg-user-dir", "VIDEOS"]).decode().strip())
    except (OSError, RuntimeError):
        return Path.home()


def elegir_carpeta():
    """La carpeta con los clips: la que se escribió al abrirlo o la que elijas en una ventana."""
    # sys.argv son los args del main de Java, pero el 0 es el nombre del programa
    if len(sys.argv) > 1:
        return sys.argv[1]
    # zenity es un programa de Ubuntu que enseña ventanas sencillas
    if shutil.which("zenity"):
        r = subprocess.run(
            [
                "zenity",
                "--file-selection",
                "--directory",
                f"--filename={carpeta_inicial()}/",
                "--title=Elige la carpeta con los clips",
            ],
            capture_output=True,
            text=True,
        )
        return r.stdout.strip()
    if CON_TERMINAL:
        return input("Carpeta con los clips: ").strip()
    return ""


def letras_instaladas():
    """Tipos de letra del ordenador que tienen acentos y eñes."""
    try:
        lineas = (
            ejecutar(["fc-list", "-f", "%{family[0]}\t%{fontformat}\n", ":lang=es"])
            .decode()
            .splitlines()
        )
        # El navegador solo sabe dibujar TrueType y OpenType (CFF)
        lineas = [x.split("\t")[0] for x in lineas if x.endswith(("TrueType", "CFF"))]
    except (OSError, RuntimeError):
        return ["Ubuntu", "sans-serif", "serif"]
    # {... for x in ...} crea un conjunto, así que elimina los repetidos
    return sorted({x.replace("\\", "").strip() for x in lineas if x.strip()}, key=str.lower)


def recordar_carpeta(carpeta):
    """Guarda la última carpeta usada, para empezar ahí la próxima vez."""
    try:
        AJUSTES.parent.mkdir(exist_ok=True)
        AJUSTES.write_text(json.dumps({"carpeta": str(carpeta)}))
    except OSError:
        pass  # no es grave: solo no recordará la carpeta
