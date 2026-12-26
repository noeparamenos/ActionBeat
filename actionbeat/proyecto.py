"""El proyecto: todo lo que el programa sabe de una carpeta de vídeos.

Es el "modelo". El servidor recibe lo que haces en la página y se lo pide a esta clase, que lo
guarda en la subcarpeta oculta .montaje:

  estado.json          tus marcas, recortes, cabecera, ajustes y el montaje
  <código>.mp4         copias pequeñas de los clips, para que la página vaya fluida
  <código>.wav         la canción sin comprimir
  <código>_*.jpg       miniaturas
  exportados.json      tamaños de los vídeos exportados, para no tomarlos por clips
  descarga.log         lo que dijo yt-dlp en la última descarga

Puedes borrar .montaje sin miedo a perder vídeos, pero perderás las marcas y el montaje.
"""

import hashlib
import json
import shutil
import threading
from pathlib import Path

from . import youtube
from .config import (
    CABECERA,
    CUANTAS,
    ESTILOS,
    EXT_AUDIO,
    EXT_VIDEO,
    FINALES,
    FPS,
    GIROS,
    ORDENES,
    PREFIJO,
    RITMO_INICIAL,
    RITMOS,
    TRANSICIONES,
)
from .ffmpeg import duracion, ffmpeg, medidas
from .musica import analizar_musica, crear_huecos
from .reparto import Repartidor, montar
from .transiciones import poner_transiciones


def crear_copia(origen, destino):
    """Copia pequeña para verla con fluidez. El original no se toca."""
    tmp = destino.with_suffix(".tmp.mp4")
    ffmpeg(
        "-i",
        origen,
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-dn",
        # El lado corto mide 480: así un clip vertical conserva la calidad al girarlo
        "-vf",
        f"fps={FPS},scale='if(gte(iw,ih),-2,480)':'if(gte(iw,ih),480,-2)':out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        27,
        "-g",
        15,
        "-c:a",
        "aac",
        "-ac",
        2,
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        tmp,
    )
    tmp.rename(destino)


class Proyecto:
    """Una carpeta con sus clips, su canción, tus marcas y el montaje.

    Lo más importante es self.plan, la lista de trozos del montaje en orden. Un trozo es así:

      {"ini": 7.8, "fin": 11.7,   de qué segundo a qué segundo de la CANCIÓN se ve
       "clip": 2, "t": 14.5,      qué clip es y desde qué segundo del CLIP
       "e": 0.93,                 lo fuerte que suena la música ahí, de 0 a 1 más o menos
       "marcado": True,           contiene una de tus marcas (si no, la clave no está)
       "tr": "flash"}             transición con la que entra (si no, corte seco)

    Se usan diccionarios, y no clases, porque así se convierten en JSON sin trabajo extra.
    """

    def __init__(self, carpeta):
        """Lee la carpeta y recupera lo guardado la última vez."""
        self.dir = Path(carpeta).resolve()
        self.cache = self.dir / ".montaje"
        self.cache.mkdir(exist_ok=True)
        self.cerrojo = threading.RLock()  # como "synchronized" en Java
        # Deja pasar solo a tres a la vez, para no lanzar cien FFmpeg al pintar las miniaturas
        self.minis = threading.Semaphore(3)
        # ---- Lo guardado la última vez ----
        # Si no hay archivo o está mal, se empieza de cero. 'pass' significa 'no hagas nada'.
        guardado = {}
        try:
            guardado = json.loads((self.cache / "estado.json").read_text())
        except (OSError, ValueError):
            pass
        # Los vídeos que ha exportado el programa se reconocen por su tamaño,
        # aunque les cambies el nombre
        try:
            self.exportados = set(json.loads((self.cache / "exportados.json").read_text()))
        except (OSError, ValueError):
            self.exportados = set()
        # ---- Los archivos de la carpeta ----
        # Por orden alfabético, sin los ocultos ni los que ha creado el propio programa
        archivos = sorted(
            (
                p
                for p in self.dir.iterdir()
                if p.is_file()
                and not p.name.startswith((PREFIJO, "."))
                and p.stat().st_size not in self.exportados
            ),
            key=lambda p: p.name.lower(),
        )
        self.canciones = [p.name for p in archivos if p.suffix.lower() in EXT_AUDIO]
        self.clips = []
        for p in archivos:
            if p.suffix.lower() not in EXT_VIDEO:
                continue
            # get(clave, valor) es el getOrDefault de Java: no falla si la clave no está
            g = guardado.get("clips", {}).get(p.name, {})
            s = p.stat()
            # Un código que cambia si el archivo cambia. Da nombre a su copia: si editas el clip,
            # el código es otro y la copia se vuelve a crear.
            clave = hashlib.sha1(f"{p.name}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:16]
            self.clips.append(
                {
                    # Cada clip es un diccionario. 'i' es su número, que usan el montaje y la
                    # página; 'pie' dice si es vertical y 'giro' cuánto lo has girado.
                    "i": len(self.clips),
                    "nombre": p.name,
                    "clave": clave,
                    "dur": 0,
                    "estado": "espera",
                    "error": "",
                    "pie": False,
                    "giro": g.get("giro", 0) if g.get("giro") in GIROS else 0,
                    "marcas": g.get("marcas", []),
                    "descartes": g.get("descartes", []),
                }
            )
        # ---- Tus ajustes ----
        # Si algo guardado ya no vale, se usa el valor inicial
        self.cancion = guardado.get("cancion")
        if self.cancion not in self.canciones:
            self.cancion = self.canciones[0] if self.canciones else None
        self.ritmo = guardado.get("ritmo")
        if self.ritmo not in RITMOS:
            self.ritmo = RITMO_INICIAL
        self.orden = guardado.get("orden") if guardado.get("orden") in ORDENES else ORDENES[0]
        self.trans = guardado.get("trans") if guardado.get("trans") in ESTILOS else "ninguna"
        self.cuantas = guardado.get("cuantas") if guardado.get("cuantas") in CUANTAS else "pocas"
        self.final = guardado.get("final") if guardado.get("final") in FINALES else "negro"
        self.cabecera = self.revisar_cabecera(guardado.get("cabecera", {}))
        self.ajustes = guardado.get("ajustes", {})  # canción -> correcciones del ritmo
        self.partes = guardado.get("partes", {})  # canción -> [inicio, fin] elegidos
        # ---- Lo que solo dura mientras el programa está abierto ----
        self.vistos = []  # tramos de los últimos intentos
        self.musica, self.error_musica = None, ""
        self.export = {"estado": "", "pct": 0, "archivo": "", "error": ""}
        self.descarga = {"estado": "", "pct": 0, "error": ""}
        # El plan guarda nombres de archivo, por si añades o quitas clips entre sesiones
        indice = {c["nombre"]: c["i"] for c in self.clips}
        plan = guardado.get("plan", []) if guardado.get("plan_cancion") == self.cancion else []
        self.plan = (
            [{**h, "clip": indice[h["clip"]]} for h in plan]
            if all(h["clip"] in indice for h in plan)
            else []
        )

    def guardar(self):
        """Escribe estado.json. Se llama después de cada cambio, por eso no hay botón Guardar."""
        with self.cerrojo:
            # El archivo guarda nombres en vez de números, porque estos cambian si añades clips
            nombres = [c["nombre"] for c in self.clips]
            d = {
                "cancion": self.cancion,
                "ritmo": self.ritmo,
                "orden": self.orden,
                "trans": self.trans,
                "final": self.final,
                "cuantas": self.cuantas,
                "plan_cancion": self.cancion,
                "partes": self.partes,
                "ajustes": self.ajustes,
                "cabecera": self.cabecera,
                "clips": {
                    c["nombre"]: {
                        "marcas": c["marcas"],
                        "descartes": c["descartes"],
                        "giro": c["giro"],
                    }
                    for c in self.clips
                },
                "plan": [{**h, "clip": nombres[h["clip"]]} for h in self.plan],
            }
            # Primero se escribe en otro archivo y luego se cambia de golpe. Si se fuera la luz a
            # mitad, seguirías teniendo el anterior entero.
            tmp = self.cache / "estado.tmp"
            tmp.write_text(json.dumps(d, ensure_ascii=False))
            tmp.replace(self.cache / "estado.json")

    def parte(self):
        """La parte de la canción que se usa: la elegida o, si no hay, entera."""
        if not self.musica:
            return None
        a, b = self.partes.get(self.cancion, (0.0, self.musica["dur"]))
        return [a, min(b, self.musica["dur"])]

    def elegir_parte(self, a, b):
        """Guarda qué parte de la canción se usa, ajustada al golpe más cercano."""
        dur = self.musica["dur"]
        # min con key: el golpe cuya distancia a t es la más pequeña
        iman = lambda t: min(
            self.musica_ajustada()["golpes"], key=lambda g: abs(g - t)
        )  # al golpe más cercano
        a = 0.0 if a < 0.3 else iman(a)
        b = dur if b > dur - 0.3 else iman(b)
        if b - a < 8:
            raise ValueError("Deja al menos 8 segundos de canción")
        self.partes[self.cancion] = [a, b]

    def copia(self, c):
        """Dónde está la copia pequeña de un clip."""
        return self.cache / f"{c['clave']}.mp4"

    def wav(self):
        """La canción sin comprimir: en muchos MP3 los saltos no son exactos."""
        p = self.dir / self.cancion
        s = p.stat()
        clave = hashlib.sha1(f"{p.name}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:16]
        destino = self.cache / f"{clave}.wav"
        if not destino.exists():
            tmp = destino.with_suffix(".tmp.wav")
            ffmpeg("-i", p, "-map", "0:a:0", "-ac", 2, "-ar", 44100, "-c:a", "pcm_s16le", tmp)
            tmp.replace(destino)
        return destino

    def musica_ajustada(self):
        """Los golpes detectados más las correcciones que hayas hecho a mano."""
        if not self.musica:
            return None
        aj, m = self.ajustes.get(self.cancion, {}), self.musica
        d = aj.get("ms", 0) / 1000
        return {
            **m,
            "golpes": [round(min(m["dur"], max(0, g + d)), 3) for g in m["golpes"]],
            "fase": (m["fase"] + aj.get("golpes", 0)) % 16,
            "ajuste": {"golpes": 0, "ms": 0, **aj},
        }

    def cargar_musica(self):
        """Analiza la canción elegida. Tarda unos segundos, así que se llama desde otro hilo."""
        nombre = self.cancion
        if not nombre:
            return
        self.musica, self.error_musica = None, ""
        try:
            # Si mientras tanto has cambiado de canción, este resultado ya no sirve
            m = analizar_musica(self.wav())
            if nombre == self.cancion:
                self.musica = m
        except Exception as e:
            self.error_musica = str(e)

    def bajar_cancion(self, codigo):
        """Baja la canción a una carpeta temporal y, solo si termina bien, la añade al proyecto."""
        tmp = self.cache / "descarga"

        def avisar(pct):
            self.descarga["pct"] = round(pct * 0.9)  # el resto es convertir a MP3

        try:
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir()
            mp3 = youtube.descargar(codigo, tmp, avisar, self.cache / "descarga.log")
            destino, n = self.dir / mp3.name, 2
            while destino.exists():
                destino, n = self.dir / f"{mp3.stem} ({n}).mp3", n + 1
            shutil.move(mp3, destino)
            self.canciones.append(destino.name)
            self.cancion, self.plan = destino.name, []
            self.descarga = {"estado": "", "pct": 0, "error": ""}
            self.guardar()
            self.cargar_musica()
        except (OSError, RuntimeError) as e:
            self.descarga = {"estado": "error", "pct": 0, "error": str(e)}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def preparar(self):
        """Analiza la canción y crea las copias pequeñas. Solo tarda la primera vez."""
        self.cargar_musica()
        for c in self.clips:
            try:
                c["estado"] = "preparando"
                copia = self.copia(c)
                # Hasta la versión 1.6 las copias verticales salían muy pequeñas: se rehacen
                if not copia.exists() or min(medidas(copia)) < 400:
                    crear_copia(self.dir / c["nombre"], copia)
                    # Las miniaturas antiguas ya no valen
                    for img in self.cache.glob(f"{c['clave']}_*.jpg"):
                        img.unlink()
                c["dur"] = min(duracion(copia), duracion(self.dir / c["nombre"]))
                w, h = medidas(copia)
                c["pie"] = h > w
                c["estado"] = "listo"
            except Exception as e:
                c["estado"], c["error"] = "error", str(e)

    def listos(self):
        """Los clips que ya se pueden usar."""
        return [c for c in self.clips if c["estado"] == "listo"]

    def cortes(self):
        """Dónde corta el vídeo: los del montaje o, si aún no hay, los que saldrían al montar."""
        if self.plan:
            return [h["ini"] for h in self.plan]
        if not self.musica:
            return []
        try:
            # El asterisco reparte la lista [inicio, fin] en dos parámetros
            huecos = crear_huecos(self.musica_ajustada(), self.ritmo, *self.parte())
        except RuntimeError:  # la parte elegida es demasiado corta
            return []
        return [h["ini"] for h in huecos]

    def vista(self):
        """Todo lo que necesita la página, listo para enviarlo como JSON (como un DTO en Java).

        Es la variable "estado" del JavaScript: si añades algo aquí, allí será estado.loquesea.
        """
        return {
            "carpeta": str(self.dir),
            "canciones": self.canciones,
            "cancion": self.cancion,
            "ritmo": self.ritmo,
            "orden": self.orden,
            "trans": self.trans,
            "cuantas": self.cuantas,
            "final": self.final,
            "musica": self.musica_ajustada(),
            "parte": self.parte(),
            "error_musica": self.error_musica,
            "clips": [
                {
                    k: c[k]
                    for k in (
                        "i",
                        "nombre",
                        "dur",
                        "estado",
                        "error",
                        "marcas",
                        "descartes",
                        "giro",
                        "pie",
                    )
                }
                for c in self.clips
            ],
            "plan": self.plan,
            "cortes": self.cortes(),
            "export": self.export,
            "descarga": self.descarga,
            "cabecera": self.cabecera,
            "cabecera_fin": self.cabecera_fin(),
        }

    @staticmethod
    def revisar_cabecera(d):
        """Completa y limita los datos de la cabecera, para que nunca falte ni sobre nada."""
        c = {**CABECERA, **{k: v for k, v in d.items() if k in CABECERA}}
        c["activa"], c["segundos"] = bool(c["activa"]), max(2.0, min(15.0, float(c["segundos"])))
        c["titulo"], c["sub"] = str(c["titulo"])[:160], str(c["sub"])[:120]
        antiguas = {
            "moderna": ("Ubuntu", True),
            "fina": ("Ubuntu", False),
            "clasica": ("Liberation Serif", True),
        }
        if c["letra"] in antiguas:  # proyectos de la versión 1.5
            c["letra"], c["negrita"] = antiguas[c["letra"]]
        c["letra"], c["negrita"] = str(c["letra"])[:80], bool(c["negrita"])
        return c

    def cabecera_fin(self):
        """Segundo de la canción en que se va la cabecera: en un corte o, si no, en un golpe."""
        if not (self.plan and self.musica and self.cabecera["activa"]):
            return None
        base, final = self.plan[0]["ini"], self.plan[-1]["fin"]
        quiero = base + self.cabecera["segundos"]
        cortes = [h["fin"] for h in self.plan if abs(h["fin"] - quiero) < 1.2]
        golpes = [g for g in self.musica_ajustada()["golpes"] if g > base + 1]
        return min(final, min(cortes or golpes or [final], key=lambda t: abs(t - quiero)))

    def revisar_plan(self, plan):
        """Comprueba lo que llega del navegador antes de fiarse."""
        # El plan llega del navegador entero. Se comprueba que cada trozo empiece donde acaba el
        # anterior y se copia dato a dato, para no guardar nada raro.
        ok, antes = [], max(0.0, float(plan[0]["ini"]))
        for h in plan:
            c = self.clips[int(h["clip"])]
            ini, fin = float(h["ini"]), float(h["fin"])
            if abs(ini - antes) > 0.01 or fin <= ini or c["estado"] != "listo":
                raise ValueError("El montaje no es válido")
            t = max(0.0, min(float(h["t"]), c["dur"] - (fin - ini)))
            ok.append(
                {
                    "ini": ini,
                    "fin": fin,
                    "e": float(h.get("e", 0)),
                    "clip": c["i"],
                    "t": round(t, 3),
                    **(
                        {"marcado": True}
                        if any(t <= m <= t + fin - ini for m in c["marcas"])
                        else {}
                    ),
                    **({"tr": h["tr"]} if h.get("tr") in TRANSICIONES else {}),
                }
            )
            antes = fin
        return ok

    def alternativa(self, n, rechazos):
        """Otro trozo para el hueco n que no se use ya en el montaje ("Cambiar por otro").

        rechazos: los que ya te ha propuesto para ese hueco y no has querido.
        """
        listos = self.listos()
        pos = {c["i"]: k for k, c in enumerate(listos)}
        h, base = self.plan[n], self.plan[0]["ini"]
        for separa in (2.0, 0.0):  # si no queda nada suelto, vale un tramo pegado a otro
            r = Repartidor(listos, separa=separa, orden=self.orden)
            for otro in self.plan:
                r.ocupar(pos[otro["clip"]], otro["t"], otro["fin"] - otro["ini"])
            x = r.mejor(
                h["fin"] - h["ini"],
                (h["ini"] - base) / (self.plan[-1]["fin"] - base),
                [self.plan[j]["clip"] for j in (n - 1, n + 1) if 0 <= j < len(self.plan)],
                [(int(a), float(b)) for a, b in rechazos],
            )
            if x:
                break
        return x and {"clip": listos[x[0]]["i"], "t": round(x[1], 3)}

    def nuevo_intento(self):
        """Monta otra vez. Recuerda los últimos intentos para dar preferencia a tramos distintos."""
        if not self.musica or not self.listos():
            raise ValueError("Todavía falta preparar la música o los clips")
        # Se recuerdan los cinco últimos intentos: [-5:] son los cinco últimos de la lista
        usados = [(h["clip"], h["t"], h["t"] + h["fin"] - h["ini"]) for h in self.plan]
        self.vistos = (self.vistos + [usados])[-5:]
        vistos = [tramo for intento in self.vistos for tramo in intento]
        plan = montar(
            self.listos(), self.musica_ajustada(), self.ritmo, self.parte(), vistos, self.orden
        )
        self.plan = poner_transiciones(plan, self.trans, self.cuantas)

    def miniatura(self, i, decimas):
        """Imagen pequeña del clip en ese instante (en décimas de segundo)."""
        clip = self.clips[i]
        img = self.cache / f"{clip['clave']}_{decimas}_{clip['giro']}.jpg"
        # Se crea la primera vez que se pide; después ya está guardada
        if not img.exists():
            with self.minis:
                tmp = img.with_suffix(f".{threading.get_ident()}.jpg")
                ffmpeg(
                    "-ss",
                    decimas / 10,
                    "-i",
                    self.copia(clip),
                    "-frames:v",
                    1,
                    "-vf",
                    GIROS[clip["giro"]] + "scale=-2:120",
                    tmp,
                )
                tmp.replace(img)
        return img
