"""Pruebas automáticas (como JUnit en Java). Desde la carpeta del proyecto:

python3 -m unittest discover tests -v

Cada método que empieza por test_ es una prueba. Se inventan una canción y unos vídeos en una
carpeta temporal, así que nunca tocan los tuyos. Pásalas después de cada cambio: si alguna
falla,
te dice qué has roto.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from actionbeat.config import CUANTAS, ESTILOS, FPS, ORDENES, RITMOS, TRANSICIONES
from actionbeat.exportar import Exportador
from actionbeat.ffmpeg import ejecutar, ffmpeg
from actionbeat.musica import analizar_musica, crear_huecos
from actionbeat.proyecto import Proyecto
from actionbeat.reparto import montar
from actionbeat.servidor import Servidor
from actionbeat.transiciones import poner_transiciones
from actionbeat.youtube import descargar, video_de_youtube


def crear_cancion(ruta, bpm=128, segundos=40, inicio=0.3):
    """Una canción inventada: un bombo en cada golpe y un acorde nuevo en cada compás."""
    sr, paso = 22050, 60 / bpm
    y = np.zeros(int(sr * segundos))
    t = np.arange(int(0.25 * sr)) / sr
    bombo = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 14)
    golpes = np.arange(inicio, segundos - 0.6, paso)
    for i, g in enumerate(golpes):
        a, n = int(g * sr), int(paso * sr)
        y[a : a + len(bombo)] += bombo
        x = np.arange(n) / sr
        for f in ([220, 277, 330], [196, 247, 294], [175, 220, 262], [165, 208, 247])[i // 4 % 4]:
            y[a : a + n] += 0.1 * np.sin(2 * np.pi * f * x)
    y = (y / abs(y).max() * 0.9).astype(np.float32)
    orden = ["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1"]
    subprocess.run([*orden, "-i", "-", str(ruta)], input=y.tobytes(), check=True)
    return golpes


def crear_clip(ruta, segundos, medida="320x180"):
    """Un vídeo inventado, con la carta de ajuste de FFmpeg."""
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=s={medida}:r=30",
        "-t",
        segundos,
        "-preset",
        "ultrafast",
        ruta,
    )


def clip(i, dur, marcas=(), descartes=()):
    """Los datos mínimos de un clip, para probar el reparto sin vídeos de verdad."""
    return {"i": i, "dur": dur, "marcas": list(marcas), "descartes": list(descartes)}


def se_pisan(a, b):
    """Dice si dos trozos del montaje enseñan el mismo vídeo a la vez."""
    fin = lambda h: h["t"] + h["fin"] - h["ini"]
    return a["clip"] == b["clip"] and a["t"] < fin(b) - 0.01 and b["t"] < fin(a) - 0.01


class ConCarpeta(unittest.TestCase):
    """Base de las pruebas que necesitan archivos: crea una carpeta y la borra al acabar."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        cls.golpes = crear_cancion(cls.dir / "cancion.mp3")


class PruebaMusica(ConCarpeta):
    def test_encuentra_el_ritmo(self):
        musica = analizar_musica(self.dir / "cancion.mp3")
        self.assertAlmostEqual(musica["bpm"], 128, delta=1)
        detectados = np.array(musica["golpes"])
        errores = [abs(detectados - g).min() for g in self.golpes]
        self.assertLess(np.percentile(errores, 95), 0.03)

    def test_los_cortes_caen_en_un_golpe(self):
        musica = analizar_musica(self.dir / "cancion.mp3")
        for ritmo in RITMOS:
            huecos = crear_huecos(musica, ritmo, 0.0, musica["dur"])
            self.assertEqual((huecos[0]["ini"], huecos[-1]["fin"]), (0.0, musica["dur"]))
            for h in huecos[1:]:
                self.assertIn(h["ini"], musica["golpes"])


class PruebaReparto(unittest.TestCase):
    def setUp(self):
        """Se ejecuta antes de cada prueba, como @BeforeEach."""
        golpes = [round(i * 0.5, 3) for i in range(1, 239)]
        onda = [0.3 if i % 400 < 150 else 1.0 for i in range(1200)]
        self.musica = {"dur": 120.0, "fase": 0, "golpes": golpes, "onda": onda}
        self.clips = [clip(i, 60, range(5, 55, 7), [[0, 3]]) for i in range(6)]

    def test_no_repite_ni_usa_lo_descartado(self):
        for ritmo in RITMOS:
            for orden in ORDENES:
                plan = montar(self.clips, self.musica, ritmo, orden=orden)
                self.assertEqual(plan[-1]["fin"], 120.0)
                self.assertTrue(all(h["t"] >= 3 for h in plan))
                for i, h in enumerate(plan):
                    self.assertFalse(any(se_pisan(h, otro) for otro in plan[:i]))

    def test_las_marcas_mandan(self):
        plan = montar(self.clips, self.musica, "medios")
        for h in plan:
            fin = h["t"] + h["fin"] - h["ini"]
            self.assertTrue(any(h["t"] <= m <= fin for m in range(5, 55, 7)))
        self.assertEqual({h["clip"] for h in plan}, set(range(6)))

    def test_varias_marcas_juntas_salen_una_vez(self):
        clips = [clip(0, 60, [20, 20.5, 21]), *(clip(i, 60) for i in range(1, 5))]
        plan = montar(clips, self.musica, "medios")
        con_la_zona = [
            h for h in plan if h["clip"] == 0 and h["t"] <= 20.5 <= h["t"] + h["fin"] - h["ini"]
        ]
        self.assertEqual(len(con_la_zona), 1)

    def test_si_falta_video_acorta_en_vez_de_repetir(self):
        plan = montar([clip(0, 30), clip(1, 30)], self.musica, "medios")
        self.assertLessEqual(plan[-1]["fin"], 60)

    def test_transiciones_no_mueven_los_cortes(self):
        plan = montar(self.clips, self.musica, "medios")
        for estilo in ESTILOS:
            for cuantas in CUANTAS:
                nuevo = poner_transiciones(plan, estilo, cuantas)
                self.assertEqual([h["ini"] for h in nuevo], [h["ini"] for h in plan])
                self.assertTrue({h.get("tr") for h in nuevo} <= {None, *TRANSICIONES})
        self.assertEqual(
            sum("tr" in h for h in poner_transiciones(plan, "negro", "todas")), len(plan) - 1
        )


class PruebaYoutube(unittest.TestCase):
    def test_se_queda_solo_con_el_video(self):
        for enlace in (
            "https://www.youtube.com/watch?v=abcdefghijk&list=RDabc&start_radio=1",
            "youtu.be/abcdefghijk?si=x",
            "https://music.youtube.com/watch?v=abcdefghijk",
        ):
            self.assertEqual(video_de_youtube(enlace), "abcdefghijk")

    def test_rechaza_lo_demas(self):
        for enlace in (
            "https://otra.com/watch?v=abcdefghijk",
            "--exec=rm",
            "https://youtube.com/playlist?list=PL1",
        ):
            with self.assertRaises(ValueError):
                video_de_youtube(enlace)


class PruebaDescarga(ConCarpeta):
    """Con un yt-dlp de mentira, para no depender de internet."""

    def descargar_con(self, guion):
        falso = self.dir / "yt-dlp"
        falso.write_text("#!/bin/sh\n" + guion)
        falso.chmod(0o755)
        carpeta = Path(tempfile.mkdtemp(dir=self.dir))
        with unittest.mock.patch("actionbeat.youtube.buscar_ytdlp", return_value=str(falso)):
            return descargar("abcdefghijk", carpeta, lambda pct: None, self.dir / "descarga.log")

    def test_si_falla_prueba_con_el_comando_sencillo(self):
        guion = """case "$*" in
*match-filters*) echo "ERROR: opciones raras"; exit 1;; esac
while [ "$1" != "-P" ]; do shift; done
echo audio > "$2/cancion.mp3"
"""
        self.assertEqual(self.descargar_con(guion).name, "cancion.mp3")
        self.assertIn("opciones raras", (self.dir / "descarga.log").read_text())

    def test_cuenta_por_que_ha_fallado(self):
        with self.assertRaisesRegex(RuntimeError, "Video unavailable"):
            self.descargar_con('echo "ERROR: Video unavailable"; exit 1')


class PruebaProyecto(ConCarpeta):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        crear_clip(cls.dir / "a.mp4", 30)
        crear_clip(cls.dir / "b vertical.mp4", 25, "180x320")
        (cls.dir / "roto.mp4").write_bytes(b"esto no es un video")
        cls.p = Proyecto(cls.dir)
        cls.p.preparar()

    def test_1_prepara_los_clips(self):
        self.assertEqual([c["estado"] for c in self.p.clips], ["listo", "listo", "error"])
        self.assertEqual([c["pie"] for c in self.p.listos()], [False, True])

    def test_1b_ensena_los_cortes_antes_de_montar(self):
        nuevo = Proyecto(self.dir)
        nuevo.plan = []
        nuevo.cargar_musica()
        previstos = nuevo.vista()["cortes"]
        self.assertGreater(len(previstos), 3)
        self.assertTrue(set(previstos[1:]) <= set(nuevo.musica["golpes"]))

    def test_2_guarda_y_recupera(self):
        self.p.clips[0]["marcas"], self.p.clips[1]["giro"] = [4.0, 12.0], 90
        self.p.nuevo_intento()
        self.p.guardar()
        otro = Proyecto(self.dir)
        self.assertEqual(otro.clips[0]["marcas"], [4.0, 12.0])
        self.assertEqual(otro.clips[1]["giro"], 90)
        self.assertEqual(otro.plan, self.p.plan)

    def test_3_rechaza_un_montaje_con_huecos(self):
        self.p.nuevo_intento()
        malo = [dict(h) for h in self.p.plan]
        malo[1]["ini"] += 1
        with self.assertRaises(ValueError):
            self.p.revisar_plan(malo)

    def test_4_exporta_con_la_duracion_exacta(self):
        self.p.elegir_parte(5, 20)
        self.p.trans, self.p.cuantas, self.p.cabecera["activa"] = "mezcla", "todas", False
        self.p.nuevo_intento()
        Exportador(self.p, {}).exportar()
        self.assertEqual(self.p.export["estado"], "hecho", self.p.export["error"])
        video = self.dir / self.p.export["archivo"]
        orden = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v"]
        salida = ejecutar(
            [*orden, "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", video]
        )
        esperados = round((self.p.plan[-1]["fin"] - self.p.plan[0]["ini"]) * FPS)
        self.assertEqual(int(salida.decode().strip().strip(",")), esperados)
        # Aunque se renombre, no se cuela como clip la próxima vez
        video.rename(self.dir / "mis vacaciones.mp4")
        self.assertNotIn("mis vacaciones.mp4", [c["nombre"] for c in Proyecto(self.dir).clips])

    def test_5_el_servidor_solo_atiende_a_este_ordenador(self):
        servidor = Servidor(self.p)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        base = f"http://127.0.0.1:{servidor.server_port}"

        def pedir(ruta, **cabeceras):
            try:
                return urllib.request.urlopen(
                    urllib.request.Request(base + ruta, headers=cabeceras)
                )
            except urllib.error.HTTPError as e:
                e.close()
                return e

        self.assertEqual(json.load(pedir("/api/estado"))["cancion"], "cancion.mp3")
        self.assertEqual(pedir("/").status, 200)
        self.assertEqual(pedir("/js/base.js").status, 200)
        self.assertEqual(pedir("/../config.py").status, 404)
        self.assertEqual(pedir("/api/estado", Host="otra.com").status, 403)


if __name__ == "__main__":
    unittest.main()
