"""Servidor web local: solo se puede abrir desde este ordenador.

La página y Python son dos programas distintos que hablan por HTTP, como cualquier web, solo que
aquí los dos están en tu ordenador:

  GET  /                  la página, y sus archivos .js y .css
  GET  /api/estado        todo lo que sabe el proyecto, en JSON
  GET  /clip/3            el vídeo número 3 (su copia pequeña)
  GET  /mini/3/145/0      miniatura del clip 3 en el segundo 14,5 sin girar
  POST /api/montar        una acción; ver los métodos api_... del final
"""

import base64
import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .config import CUANTAS, ESTILOS, FINALES, GIROS, ORDENES, PREFIJO, RITMOS
from .exportar import Exportador
from .sistema import letras_instaladas
from .transiciones import poner_transiciones
from .youtube import video_de_youtube

WEB = Path(__file__).parent / "web"
# Qué es cada archivo, para que el navegador sepa interpretarlo
TIPOS = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".svg": "image/svg+xml",
}
# Solo se sirven estos archivos: así nadie puede pedir otros del ordenador
PAGINAS = {f"/{f.relative_to(WEB).as_posix()}": f for f in WEB.rglob("*") if f.suffix in TIPOS}
PAGINAS["/"] = WEB / "index.html"


def en_segundo_plano(funcion, *args):
    """Lo ejecuta en otro hilo para no dejar la página esperando (como un Thread en Java)."""
    threading.Thread(target=funcion, args=args, daemon=True).start()


class Servidor(ThreadingHTTPServer):
    """El servidor y el proyecto que tiene abierto.

    ThreadingHTTPServer viene con Python y atiende cada petición en un hilo distinto. Los
    paréntesis
    de la clase indican de quién hereda: class Servidor extends ThreadingHTTPServer.
    """

    daemon_threads = True

    def __init__(self, proyecto, puerto=0):
        # 127.0.0.1 es 'este mismo ordenador': nadie más de la red puede entrar
        super().__init__(("127.0.0.1", puerto), Peticion)
        self.proyecto = proyecto
        self.visto = time.monotonic()  # última vez que el navegador pidió algo

    def handle_error(self, request, client_address):
        # El navegador corta conexiones al saltar dentro de un vídeo: no es un error
        """Se llama sola cuando falla una petición."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def cerrar_si_no_se_usa(self, minutos=10):
        """Abierto desde el menú no hay Ctrl+C: si cierras la pestaña, se cierra solo."""
        p = self.proyecto
        # Cada 20 segundos mira si la página sigue abierta (pregunta el estado cada segundo)
        while True:
            time.sleep(20)
            preparando = any(c["estado"] in ("espera", "preparando") for c in p.clips)
            if (
                preparando
                or p.export["estado"] == "trabajando"
                or p.descarga["estado"] == "bajando"
            ):
                self.visto = time.monotonic()
            elif time.monotonic() - self.visto > minutos * 60:
                self.shutdown()
                return


class Peticion(BaseHTTPRequestHandler):
    """Atiende cada petición del navegador (como un @RestController en Spring).

    Python crea un objeto de esta clase para cada conexión y llama a do_GET o do_POST.
    """

    protocol_version = "HTTP/1.1"

    @property
    def proyecto(self):
        """Con @property se usa sin paréntesis, self.proyecto, pero por dentro es un getter."""
        return self.server.proyecto

    def log_message(self, *a):
        """Vacío a propósito: así no se llena la terminal con una línea por petición."""
        pass

    # ----- Respuestas -----
    def permitido(self):
        """Impide que otra página web abierta en tu navegador use el programa a escondidas."""
        puerto = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{puerto}", f"localhost:{puerto}")

    def responder(self, cuerpo, tipo="application/json", codigo=200):
        """Envía una respuesta. Si no son bytes, lo convierte antes en JSON."""
        if not isinstance(cuerpo, bytes):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "max-age=86400" if tipo == "image/jpeg" else "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def archivo(self, ruta, tipo):
        """Envía un archivo por partes: el navegador lo necesita para saltar dentro del vídeo.

        El navegador pide, por ejemplo, "Range: bytes=1000-1999" y se le contesta con el código
        206 y solo
        esos bytes. Sin esto, habría que cargar el vídeo entero para ir al final.
        """
        tam = ruta.stat().st_size
        a, b = 0, tam - 1
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            if m[1]:
                a, b = int(m[1]), min(int(m[2]) if m[2] else b, b)
            else:
                a = max(0, tam - int(m[2]))
            if a > b:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{tam}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", tipo)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if m:
            self.send_header("Content-Range", f"bytes {a}-{b}/{tam}")
        self.end_headers()
        with open(ruta, "rb") as f:
            f.seek(a)
            falta = b - a + 1
            while falta > 0:
                x = f.read(min(1 << 18, falta))
                if not x:
                    break
                self.wfile.write(x)
                falta -= len(x)

    # ----- Lo que el navegador pide -----
    def do_GET(self):
        """Lo que el navegador pide: páginas, vídeos, imágenes y el estado."""
        p, ruta = self.proyecto, urlparse(self.path).path
        try:
            if not self.permitido():
                return self.responder({"error": "no permitido"}, codigo=403)
            if ruta in PAGINAS:
                f = PAGINAS[ruta]
                return self.responder(f.read_bytes(), TIPOS[f.suffix] + "; charset=utf-8")
            self.server.visto = time.monotonic()
            # "/mini/3/145/0" se parte en seccion = "mini" y resto = ["3", "145", "0"]
            _, seccion, *resto = ruta.split("/")
            if ruta == "/api/estado":
                self.responder(p.vista())
            elif ruta == "/api/letras":
                self.responder(letras_instaladas())
            elif seccion == "cancion":
                self.archivo(p.wav(), "audio/wav")
            elif seccion == "clip":
                self.archivo(p.copia(p.clips[int(resto[0])]), "video/mp4")
            elif seccion == "final":
                self.archivo(p.dir / f"{PREFIJO}{int(resto[0])}.mp4", "video/mp4")
            elif seccion == "mini":  # el giro va al final para que no se use la imagen antigua
                self.responder(p.miniatura(int(resto[0]), int(resto[1])).read_bytes(), "image/jpeg")
            else:
                self.responder({"error": "no existe"}, codigo=404)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except (OSError, IndexError, ValueError, RuntimeError) as e:
            self.responder({"error": str(e)}, codigo=404)

    # ----- Lo que el navegador manda -----
    def do_POST(self):
        """Lo que haces en la página: /api/xxx llama al método api_xxx.

        Si el método no devuelve nada, se guarda el proyecto y se responde con el estado
        completo.
        """
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if not self.permitido() or self.headers.get("Content-Type") != "application/json":
                return self.responder({"error": "no permitido"}, codigo=403)
            # Busca un método por su nombre, como la reflexión de Java (getMethod). Para añadir una
            # acción nueva basta con escribir un método que empiece por api_.
            metodo = getattr(self, "api_" + self.path.removeprefix("/api/"), None)
            if not self.path.startswith("/api/") or metodo is None:
                return self.responder({"error": "no existe"}, codigo=404)
            respuesta = metodo(self.proyecto, d)
            if respuesta is None:
                self.proyecto.guardar()
                respuesta = self.proyecto.vista()
            self.responder(respuesta)
        except (ValueError, KeyError, IndexError, TypeError, RuntimeError) as e:
            self.responder({"error": str(e)}, codigo=400)

    def api_config(self, p, d):
        """Cambia el ritmo, el final, el orden o la canción."""
        if d.get("ritmo") in RITMOS:
            p.ritmo = d["ritmo"]
        if d.get("final") in FINALES:
            p.final = d["final"]
        if d.get("orden") in ORDENES:
            p.orden = d["orden"]
        if d.get("cancion") in p.canciones and d["cancion"] != p.cancion:
            p.cancion, p.plan, p.musica = d["cancion"], [], None
            en_segundo_plano(p.cargar_musica)

    def api_bajar(self, p, d):
        """Empieza a bajar una canción de YouTube."""
        codigo = video_de_youtube(str(d["enlace"]))
        with p.cerrojo:
            if p.descarga["estado"] != "bajando":
                p.descarga = {"estado": "bajando", "pct": 0, "error": ""}
                en_segundo_plano(p.bajar_cancion, codigo)

    def api_transiciones(self, p, d):
        """Reparte otra vez las transiciones, sin tocar los trozos."""
        if d["trans"] not in ESTILOS or d["cuantas"] not in CUANTAS:
            raise ValueError("Transición no válida")
        p.trans, p.cuantas = d["trans"], d["cuantas"]
        p.plan = poner_transiciones(p.plan, p.trans, p.cuantas)

    def api_parte(self, p, d):
        """Elige qué parte de la canción se usa."""
        if not p.musica:
            raise ValueError("Todavía estoy escuchando la canción")
        p.elegir_parte(float(d["desde"]), float(d["hasta"]))

    def api_ajuste(self, p, d):
        """Corrige el ritmo a mano: golpes enteros o milésimas de segundo."""
        ms = max(-400, min(400, int(d["ms"])))
        p.ajustes[p.cancion] = {"golpes": int(d["golpes"]) % 16, "ms": ms}
        if p.cancion in p.partes and p.musica:
            p.elegir_parte(*p.partes[p.cancion])

    def api_marcas(self, p, d):
        """Guarda las marcas y los recortes de un clip."""
        c = p.clips[int(d["clip"])]
        c["marcas"] = sorted(float(x) for x in d["marcas"])
        c["descartes"] = [[float(a), float(b)] for a, b in d["descartes"] if b > a]

    def api_girar(self, p, d):
        """Gira un clip: 0, 90, 180 o 270 grados."""
        if d["giro"] not in GIROS:
            raise ValueError("Giro no válido")
        p.clips[int(d["clip"])]["giro"] = d["giro"]

    def api_cabecera(self, p, d):
        """Guarda la cabecera."""
        p.cabecera = p.revisar_cabecera(d)

    def api_montar(self, p, d):
        """Los botones "Montar" y "Otro intento"."""
        p.nuevo_intento()

    def api_plan(self, p, d):
        """Guarda un montaje que has cambiado trozo a trozo en la página."""
        p.plan = p.revisar_plan(d["plan"])

    def api_otro(self, p, d):
        """Propone otro trozo. Devuelve algo, así que no se guarda ni se envía el estado."""
        return {"trozo": p.alternativa(int(d["n"]), d["rechazos"])}

    def api_exportar(self, p, d):
        """Empieza a exportar. El título llega dibujado por el navegador como imagen PNG."""
        imagenes = {}
        for nombre in ("titulo", "fondo"):
            if d.get(nombre):
                # Una imagen dentro de un JSON viaja como texto en base64. Se comprueba que sea
                # PNG.
                datos = base64.b64decode(d[nombre].split(",", 1)[1])
                if not datos.startswith(b"\x89PNG"):
                    raise ValueError("La imagen de la cabecera no es válida")
                imagenes[nombre] = datos
        with p.cerrojo:
            if not p.plan:
                raise ValueError("Primero hay que montar el vídeo")
            if p.export["estado"] != "trabajando":
                p.export = {"estado": "trabajando", "pct": 0, "archivo": "", "error": ""}
                en_segundo_plano(Exportador(p, imagenes).exportar)

    def api_cerrar(self, p, d):
        """El botón "Cerrar programa"."""
        if p.export["estado"] == "trabajando":
            raise ValueError("Se está exportando un vídeo. Espera a que termine.")
        # En otro hilo: si no, el servidor se esperaría a sí mismo y se quedaría bloqueado
        en_segundo_plano(self.server.shutdown)
        return {"cerrado": True}
