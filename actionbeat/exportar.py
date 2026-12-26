"""Crea el vídeo final con FFmpeg a partir del montaje.

No se hace de una vez, sino en piezas pequeñas que luego se pegan:

  trozo 1 | transición | trozo 2 | trozo 3 | ...   ->   montaje_1.mp4

Así se crean tres piezas a la vez y cada orden de FFmpeg abre como mucho dos vídeos.

Un filtro de FFmpeg es una lista de pasos separados por comas. Por ejemplo,
"fps=30,scale=1920:1080,fade=t=out" pone 30 fotogramas por segundo, cambia el tamaño y apaga la
imagen. Los nombres entre corchetes, como [A], son etiquetas para conectar unos pasos con otros,
y [0:v] es el vídeo del primer archivo de entrada.
"""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor

from .config import ALTO, ANCHO, FINALES, FPS, GIROS, PREFIJO, SEGUNDOS_FINAL, TRANSICIONES
from .ffmpeg import ffmpeg

# Vídeo horizontal: llena la pantalla
CUBRIR = (
    f"scale={ANCHO}:{ALTO}:force_original_aspect_ratio=increase:out_range=tv,crop={ANCHO}:{ALTO}"
)
# Vídeo vertical: centrado sobre un fondo desenfocado. La # se cambia por una letra distinta
# en cada vídeo, porque FFmpeg no admite dos etiquetas iguales en el mismo filtro.
VERTICAL = (
    "split[a#][b#];[a#]scale=480:270:force_original_aspect_ratio=increase:out_range=tv,"
    f"crop=480:270,boxblur=12,eq=brightness=-0.12,scale={ANCHO}:{ALTO}[f#];"
    f"[b#]scale=-2:{ALTO}:out_range=tv[v#];[f#][v#]overlay=(W-w)/2:0"
)
# Cómo se comprime el vídeo: con la tarjeta gráfica, que es más rápido, o con el procesador
TARJETA = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", 21, "-b:v", 0]
PROCESADOR = ["-c:v", "libx264", "-preset", "veryfast", "-crf", 19]
# Igual en todas las piezas: si no, no se podrían pegar sin volver a comprimir
COMUN = ["-bf", 0, "-g", FPS, "-video_track_timescale", 15360]


def hay_nvidia():
    """Prueba a codificar un vídeo mínimo con la tarjeta gráfica."""
    try:
        ffmpeg(
            "-f", "lavfi", "-i", "color=s=640x360:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"
        )
        return True
    except RuntimeError:
        return False


def cuadros(segundos):
    """Segundos a fotogramas enteros. Contar así evita que el desfase se acumule."""
    return round(segundos * FPS)


def filtro_imagen(clip, marca):
    """Deja un clip a 1920x1080, girado y a 30 fotogramas por segundo."""
    de_pie = clip["pie"] != (clip["giro"] in (90, 270))  # al girarlo de lado cambia de forma
    forma = VERTICAL.replace("#", marca) if de_pie else CUBRIR
    final = ",setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=1"
    return f"fps={FPS}," + GIROS[clip["giro"]] + forma + final


class Exportador:
    """Una exportación. El vídeo se hace por piezas (trozos y transiciones) que luego se unen.

    El servidor la usa así, en otro hilo:  Exportador(proyecto, imagenes).exportar()
    """

    def __init__(self, proyecto, imagenes):
        self.proyecto = proyecto
        self.imagenes = imagenes  # título y fondo de la cabecera, dibujados por el navegador
        self.trabajo = proyecto.cache / "trozos"
        # A partir de aquí el vídeo cuenta desde 0, aunque la canción empiece más adelante
        self.base = proyecto.plan[0]["ini"]
        self.plan = [
            # {**h, ...} copia el diccionario h cambiando solo las claves que se indican
            {**h, "ini": h["ini"] - self.base, "fin": h["fin"] - self.base}
            for h in proyecto.plan
        ]
        fin = proyecto.cabecera_fin()
        self.fin_cabecera = fin - self.base if fin and "titulo" in imagenes else 0
        # Fotogramas de cada trozo. Se restan dos posiciones ya redondeadas, en vez de redondear
        # cada duración: así los errores no se suman a lo largo del vídeo.
        self.largo = [cuadros(h["fin"]) - cuadros(h["ini"]) for h in self.plan]
        self.medio = self.medias_transiciones()

    def medias_transiciones(self):
        """Fotogramas de transición a cada lado de cada corte: el centro cae justo en el golpe.

        medio[i] es la mitad de la transición con la que entra el trozo i; 0 es un corte seco.
        Ejemplo: una de 0,6 s ocupa 9 fotogramas antes del corte y 9 después.
        """
        medio = [0] * (len(self.plan) + 1)
        for i in range(1, len(self.plan)):
            h = self.plan[i]
            if h.get("tr") and h["ini"] > self.fin_cabecera + 0.01:
                quiere = round(TRANSICIONES[h["tr"]][1] * FPS / 2)
                # Como mucho el 30 % de cada trozo, para que en los cortos no sea todo transición
                m = min(quiere, int(0.3 * self.largo[i - 1]), int(0.3 * self.largo[i]))
                medio[i] = m if m >= 2 else 0
        return medio

    def exportar(self):
        """Hace todo el trabajo y deja el resultado en proyecto.export."""
        p = self.proyecto
        try:
            shutil.rmtree(self.trabajo, ignore_errors=True)
            self.trabajo.mkdir()
            for nombre, datos in self.imagenes.items():
                (self.trabajo / f"{nombre}.png").write_bytes(datos)
            if hay_nvidia():
                try:
                    piezas = self.crear_piezas(TARJETA)
                except RuntimeError:  # si la gráfica falla, con el procesador
                    piezas = self.crear_piezas(PROCESADOR)
            else:
                piezas = self.crear_piezas(PROCESADOR)
            # Se apunta el tamaño del vídeo creado, para no tomarlo por un clip la próxima vez
            destino = self.unir(piezas)
            p.exportados.add(destino.stat().st_size)
            (p.cache / "exportados.json").write_text(json.dumps(sorted(p.exportados)))
            p.export = {"estado": "hecho", "pct": 100, "archivo": destino.name, "error": ""}
        # Este código corre en otro hilo: si el error se escapara, nadie lo vería. Se guarda en
        # p.export y el navegador lo enseña.
        except Exception as e:
            p.export = {"estado": "error", "pct": 0, "archivo": "", "error": str(e)}
        # Pase lo que pase, se borran las piezas (igual que en Java)
        finally:
            shutil.rmtree(self.trabajo, ignore_errors=True)

    def crear_piezas(self, codec):
        """Crea todas las piezas, tres a la vez, y devuelve cuántas son."""
        # La lista guarda qué método hay que llamar y con qué trozo. En Python un método se puede
        # guardar en una variable, como una referencia this::trozo en Java.
        piezas = []
        for i in range(len(self.plan)):
            if self.medio[i]:
                piezas.append((self.transicion, i))
            piezas.append((self.trozo, i))
        hechas = 0

        def crear(numerada):
            """Crea una pieza y actualiza el porcentaje. Varias llamadas funcionan a la vez."""
            # Sin esta línea, 'hechas += 1' crearía otra variable en vez de cambiar la de fuera
            nonlocal hechas
            k, (metodo, i) = numerada
            # 0007.mp4, por ejemplo: el número deja las piezas en su orden
            metodo(i, [*codec, *COMUN, self.trabajo / f"{k:04d}.mp4"])
            # Solo un hilo a la vez puede entrar aquí, como en un bloque synchronized de Java
            with self.proyecto.cerrojo:
                hechas += 1
                self.proyecto.export["pct"] = round(95 * hechas / len(piezas))

        with ThreadPoolExecutor(3) as grupo:  # como un ExecutorService
            # list() obliga a esperar a que terminen todas, y si una falla lanza aquí su error
            list(grupo.map(crear, enumerate(piezas)))
        return len(piezas)

    def trozo(self, i, salida):
        """Crea la parte de un trozo que queda entre dos transiciones."""
        h = self.plan[i]
        n = self.largo[i] - self.medio[i] - self.medio[i + 1]
        clip = self.proyecto.clips[h["clip"]]
        filtro, extra = filtro_imagen(clip, "z"), []
        # ¿Se ve el título durante este trozo?
        if self.fin_cabecera - h["ini"] > 0.02:
            capa, extra = self.capa_cabecera(h["ini"], n)
            filtro += capa
        color = FINALES[self.proyecto.final]
        if i == len(self.plan) - 1 and color:  # el último trozo se apaga hasta el final
            dura = min(SEGUNDOS_FINAL, 0.8 * n / FPS)
            filtro += f",fade=t=out:st={(n - 1) / FPS - dura:.3f}:d={dura:.3f}:color={color}"
        ffmpeg(
            # -ss: desde qué segundo del clip. -t: cuánto leer, con medio segundo de margen.
            # -frames:v: cuántos fotogramas exactos debe tener la pieza. -an: sin el sonido del
            # clip.
            *("-ss", f"{h['t'] + self.medio[i] / FPS:.3f}", "-t", f"{n / FPS + 0.5:.3f}"),
            *("-i", self.proyecto.dir / clip["nombre"], *extra),
            *("-filter_complex", f"[0:v:0]{filtro}[s]"),
            *("-map", "[s]", "-an", "-frames:v", n, *salida),
        )

    def capa_cabecera(self, desde, n):
        """Filtro y entradas para poner el título encima. 'desde' es cuándo empieza el trozo."""
        si = f"enable='lt(t,{self.fin_cabecera - desde:.3f})'"
        filtro = {
            "borroso": f",boxblur=24:2:{si},eq=brightness=-0.16:{si}",
            "nitido": f",eq=brightness=-0.1:{si}",
        }.get(self.proyecto.cabecera["fondo"], "")
        titulo, fondo = self.trabajo / "titulo.png", self.trabajo / "fondo.png"
        extra = ["-loop", 1, "-framerate", FPS, "-t", n / FPS + 1, "-i", titulo]
        if fondo.exists():
            extra += ["-i", fondo]
            filtro += f"[b0];[b0][2:v]overlay={si}"
        filtro += (
            f"[b];[1:v]format=rgba,setpts=PTS+{desde:.3f}/TB,fade=in:st=0.2:d=0.5:alpha=1,"
            f"fade=out:st={self.fin_cabecera - 0.25:.3f}:d=0.25:alpha=1,"
            f"setpts=PTS-{desde:.3f}/TB[t];"
            f"[b][t]overlay=0:'40*exp(-5*(t+{desde:.3f}))':{si},format=yuv420p"
        )
        return filtro, extra

    def transicion(self, i, salida):
        """Crea el paso del trozo anterior al trozo i."""
        m, a, b = self.medio[i], self.plan[i - 1], self.plan[i]
        dura, clips = 2 * m / FPS, self.proyecto.clips
        clip_a, clip_b = clips[a["clip"]], clips[b["clip"]]
        # La transición empieza un poco antes del golpe y termina un poco después. Hace falta el
        # final del vídeo A y un poco de lo que hay ANTES del principio elegido del vídeo B.
        ini_a = a["t"] + (self.largo[i - 1] - m) / FPS
        ini_b = b["t"] - m / FPS
        # Si el segundo clip no tiene imagen antes de ese punto, se congela la primera
        falta = f",tpad=start_mode=clone:start_duration={-ini_b:.3f}" if ini_b < 0 else ""
        efecto = TRANSICIONES[b["tr"]][0]
        if efecto in ("black", "white"):  # pasar por un color: el máximo, justo en el golpe
            fundido = f"d={m / FPS:.4f}:color={efecto}"
            une = (
                f"[A]trim=end_frame={m},fade=t=out:st=0:{fundido}[A1];"
                f"[B]trim=start_frame={m},setpts=PTS-STARTPTS,fade=t=in:st=0:{fundido}[B1];"
                f"[A1][B1]concat=n=2:v=1:a=0,fps={FPS}"
            )
        else:
            # xfade es el filtro de FFmpeg que mezcla dos vídeos con un efecto
            une = f"[A][B]xfade=transition={efecto}:duration={dura:.4f}:offset=0"
        ffmpeg(
            *("-ss", f"{ini_a:.3f}", "-t", dura + 0.5, "-i", self.proyecto.dir / clip_a["nombre"]),
            *("-ss", f"{max(0, ini_b):.3f}", "-t", dura + 0.5),
            *("-i", self.proyecto.dir / clip_b["nombre"]),
            "-filter_complex",
            f"[0:v:0]{filtro_imagen(clip_a, 'x')},settb=1/{FPS}[A];"
            f"[1:v:0]{filtro_imagen(clip_b, 'y')}{falta},settb=1/{FPS}[B];{une},format=yuv420p[s]",
            *("-map", "[s]", "-an", "-frames:v", 2 * m, *salida),
        )

    def unir(self, piezas):
        """Pega las piezas, añade la música y guarda el vídeo con el primer número libre."""
        # FFmpeg pide un archivo de texto con las piezas en orden. '-c:v copy' las pega sin volver
        # a comprimir, así que es casi instantáneo y no se pierde calidad.
        p, lista, tmp = self.proyecto, self.trabajo / "lista.txt", self.trabajo / "final.mp4"
        lista.write_text("".join(f"file '{i:04d}.mp4'\n" for i in range(piezas)))
        total = cuadros(self.plan[-1]["fin"]) / FPS
        entrada = "afade=t=in:d=0.08," if self.base else ""
        ffmpeg(
            *("-f", "concat", "-safe", 0, "-i", lista, "-ss", f"{self.base:.3f}", "-i", p.wav()),
            *("-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k"),
            *("-af", f"{entrada}afade=t=out:st={max(0, total - 2):.3f}:d=2", "-t", f"{total:.3f}"),
            *("-movflags", "+faststart", tmp),
        )
        # montaje_1.mp4, montaje_2.mp4...: nunca se machaca uno que ya existe
        n = 1
        while (p.dir / f"{PREFIJO}{n}.mp4").exists():
            n += 1
        destino = p.dir / f"{PREFIJO}{n}.mp4"
        shutil.move(tmp, destino)
        return destino
