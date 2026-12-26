"""Ayudas para llamar a FFmpeg, el programa que de verdad lee, corta y crea los vídeos.

ActionBeat no toca los vídeos por sí mismo: escribe órdenes como las que tú pondrías en la
terminal y FFmpeg las ejecuta. ffprobe viene con FFmpeg y sirve para consultar un archivo.
"""

import subprocess


def ejecutar(args):
    """Lanza un programa y devuelve lo que escribe (como ProcessBuilder en Java).

    Si el programa falla, lanza un RuntimeError con la última línea de su mensaje de error.
    """
    # [str(a) for a in args] crea una lista nueva convirtiendo cada elemento a texto. En Java:
    # args.stream().map(String::valueOf).toList()
    r = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, capture_output=True)
    if r.returncode != 0:
        lineas = r.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError(lineas[-1] if lineas else "error desconocido")
    return r.stdout


def ffmpeg(*args):
    """Lanza FFmpeg sin que pregunte nada.

    El asterisco de *args recoge todos los parámetros en una lista, como "Object... args" en
    Java.
    Ejemplo: ffmpeg("-i", "clip.mp4", "clip.mkv")
    """
    # Con el asterisco delante de args se hace lo contrario: la lista se reparte en elementos
    # sueltos
    return ejecutar(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args])


def medidas(ruta):
    """Ancho y alto de un vídeo, en píxeles. Ejemplo: (1920, 1080)"""
    # ffprobe responde un texto como "1920x1080"; se parte por la x
    w, h = (
        ejecutar(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0:s=x",
                ruta,
            ]
        )
        .decode()
        .split()[0]
        .strip("x")
        .split("x")
    )
    return int(w), int(h)


def duracion(ruta):
    """Segundos que dura un vídeo o una canción."""
    return float(
        ejecutar(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta]
        )
        .decode()
        .strip()
    )
