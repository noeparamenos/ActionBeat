"""Baja la canción de un enlace de YouTube con yt-dlp, un programa aparte.

Si algo falla, lo que ha dicho yt-dlp queda en .montaje/descarga.log, dentro de tu carpeta.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEMASIADO_LARGA = "dura más de 20 minutos o es un directo"


def video_de_youtube(enlace):
    """Saca el código del vídeo de un enlace, o lanza ValueError si no es de YouTube.

    Ejemplo: "https://www.youtube.com/watch?v=abcdefghijk&list=RD123" -> "abcdefghijk"
    El resto se descarta: así las listas no se bajan enteras. También es una medida de
    seguridad,
    porque a yt-dlp nunca le llega el texto que se ha pegado tal cual.
    """
    u = urlparse(enlace.strip() if "://" in enlace else "https://" + enlace.strip())
    sitio, partes = (u.hostname or "").lower(), [x for x in u.path.split("/") if x]
    codigo = ""
    if sitio == "youtu.be" and partes:
        codigo = partes[0]
    elif sitio in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        if partes[:1] == ["watch"]:
            codigo = parse_qs(u.query).get("v", [""])[0]
        elif len(partes) > 1 and partes[0] in ("shorts", "live", "embed"):
            codigo = partes[1]
    # Una expresión regular: el código debe tener justo 11 letras, números, guiones o _
    if not re.fullmatch(r"[\w-]{11}", codigo, re.ASCII):
        raise ValueError(
            "Ese enlace no es de un vídeo de YouTube. Abre la canción y copia su enlace."
        )
    return codigo


def buscar_ytdlp():
    """Dónde está yt-dlp, o None. pipx lo deja en ~/.local/bin, que a veces no está en el PATH."""
    local = Path.home() / ".local/bin/yt-dlp"
    return shutil.which("yt-dlp") or (str(local) if local.exists() else None)


def entorno():
    """Las variables del sistema, con las carpetas donde suelen estar yt-dlp y sus ayudantes.

    Al abrir el programa desde el menú, Ubuntu no carga lo que tu terminal añade al PATH.
    """
    # Con Path, la barra une carpetas: casa / ".deno/bin" es /home/tu_usuario/.deno/bin
    casa = Path.home()
    node = sorted(casa.glob(".nvm/versions/node/*/bin"), reverse=True)
    extra = [casa / ".local/bin", casa / ".deno/bin", *node[:1]]
    ruta = os.pathsep.join([os.environ.get("PATH", ""), *(str(x) for x in extra if x.is_dir())])
    return {**os.environ, "PATH": ruta}


def ejecutar_ytdlp(orden, avisar, registro):
    """Lanza yt-dlp, apunta todo lo que dice en el registro y devuelve el error, si lo hay."""
    fallo = ""
    registro.write("$ " + " ".join(orden) + "\n")
    # Popen no espera a que termine, así se puede leer lo que dice línea a línea y enseñar el
    # progreso
    proceso = subprocess.Popen(
        orden,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        env=entorno(),
    )
    for linea in proceso.stdout:
        m = re.search(r"\[download\]\s+([\d.]+)%", linea)
        if m:
            avisar(float(m[1]))
            continue
        registro.write(linea)
        if "ERROR" in linea or "error:" in linea:
            fallo = re.sub(r"^.*?(ERROR|error):\s*", "", linea).strip()
        elif "does not pass filter" in linea:
            fallo = DEMASIADO_LARGA
    codigo = proceso.wait()
    registro.write(f"(terminado con código {codigo})\n\n")
    return fallo or (f"yt-dlp terminó con el código {codigo}" if codigo else "")


def descargar(codigo, carpeta, avisar, ruta_registro):
    """Baja el audio como MP3 a esa carpeta y devuelve el archivo.

    Prueba varias órdenes, de la más completa a la más sencilla, hasta que una funciona.

    avisar: función a la que se le va pasando el porcentaje, como un Consumer<Float> en Java.
    """
    programa = buscar_ytdlp()
    if not programa:
        raise RuntimeError("No encuentro yt-dlp. Instálalo con:  pipx install yt-dlp")
    enlace = f"https://www.youtube.com/watch?v={codigo}"
    # Con "<?" se aceptan también los vídeos de los que YouTube no dice la duración
    filtro = ["--match-filters", "!is_live & duration<?1200"]
    basico = [programa, "--no-playlist", "--newline", "-x", "--audio-format", "mp3"]
    destino = ["-P", str(carpeta), "-o", "%(title).100B.%(ext)s", "--", enlace]
    intentos = [[*basico, *filtro, "--audio-quality", "0", *destino], [*basico, *destino]]
    ruta = entorno()["PATH"]
    if not shutil.which("deno", path=ruta) and shutil.which("node", path=ruta):
        # YouTube obliga a ejecutar JavaScript: sin Deno, se puede usar Node
        intentos.insert(1, [*basico, *filtro, "--js-runtimes", "node", *destino])
    fallo = ""
    with open(ruta_registro, "w") as registro:
        for orden in intentos:
            nuevo = ejecutar_ytdlp(orden, avisar, registro)
            # El primer .mp3 de la carpeta, o None si no hay ninguno
            mp3 = next(iter(carpeta.glob("*.mp3")), None)
            if mp3:
                return mp3
            # Se cuenta el primer error, que suele ser el más claro
            fallo = fallo or nuevo
            if nuevo == DEMASIADO_LARGA:
                break
    raise RuntimeError(
        f"No se pudo bajar: {fallo or 'error desconocido'}. "
        "Si el enlace está bien, prueba con:  pipx upgrade yt-dlp"
    )
