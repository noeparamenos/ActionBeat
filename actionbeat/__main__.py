"""Arranque del programa: comprueba lo necesario, abre el proyecto y enciende el servidor."""

import os
import shutil
import sys
import threading
import webbrowser
from pathlib import Path

# El punto delante significa 'de este mismo paquete'.
from .sistema import CON_TERMINAL, elegir_carpeta, recordar_carpeta, salir

try:
    # Si falta numpy, es mejor decir cómo instalarlo que enseñar un error incomprensible.
    from .proyecto import Proyecto
    from .servidor import Servidor
except ModuleNotFoundError as e:
    if e.name != "numpy":
        raise
    salir("Falta numpy. Instálalo con:  sudo apt install python3-numpy")


def main():
    """Los pasos del arranque, en orden."""
    # 1) ¿Está todo? which() busca un programa instalado, igual que el comando 'which'.
    if not shutil.which("ffmpeg"):
        salir("Falta FFmpeg. Instálalo con:  sudo apt install ffmpeg")
    # 2) Qué carpeta se va a montar
    carpeta = elegir_carpeta()
    # En Python, un texto vacío, una lista vacía, 0 y None cuentan como falso. Por eso basta 'not
    # carpeta' en vez de 'carpeta == null || carpeta.isEmpty()'.
    if not carpeta:
        sys.exit("No has elegido ninguna carpeta.")
    if not Path(carpeta).is_dir():
        salir("Esa carpeta no existe.")
    proyecto = Proyecto(carpeta)
    if not proyecto.clips:
        salir(f"En {proyecto.dir} no he encontrado ningún vídeo.")
    recordar_carpeta(proyecto.dir)

    # 3) El servidor. Con el puerto 0, Ubuntu elige uno que esté libre.
    servidor = Servidor(proyecto, int(os.environ.get("PUERTO", 0)))
    # 4) Preparar la canción y los clips tarda, así que va en otro hilo mientras tú ya ves la
    # página. 'daemon' quiere decir que ese hilo no impide cerrar el programa.
    threading.Thread(target=proyecto.preparar, daemon=True).start()
    if not CON_TERMINAL:
        threading.Thread(target=servidor.cerrar_si_no_se_usa, daemon=True).start()
    # 5) Abrir el navegador. f"...{x}..." mete valores dentro de un texto, como String.format en
    # Java.
    url = f"http://127.0.0.1:{servidor.server_port}/"
    print(f"ActionBeat: {len(proyecto.clips)} clips. Abierto en {url}\nPara cerrarlo: Ctrl+C")
    if not os.environ.get("SIN_NAVEGADOR"):
        webbrowser.open(url)
    try:
        # Se queda aquí atendiendo al navegador hasta que cierres el programa
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    print("\nHasta luego. Tus marcas y tu montaje quedan guardados.")


if __name__ == "__main__":
    main()
