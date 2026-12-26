"""Valores que puedes cambiar sin tocar el resto del programa.

Es el mejor sitio para hacer pruebas: cambia un número, guarda, cierra ActionBeat y vuelve a
abrirlo. Los nombres en MAYÚSCULAS son constantes, como "public static final" en Java, aunque
en Python es solo una costumbre: nada impide cambiarlas.
"""

# Con llaves y sin 'clave: valor' es un conjunto sin repetidos, como un HashSet
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm"}
EXT_AUDIO = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac"}
FPS = 30  # fotogramas por segundo del vídeo final
# Python permite dar varios valores en una sola línea
ANCHO, ALTO = 1920, 1080
PASO = 0.25  # precisión con la que se reparten los clips, en segundos
PREFIJO = "montaje_"  # así se llaman los vídeos exportados
# Golpes que dura cada trozo en partes [suaves, medias, fuertes]. Usa 1, 2, 4, 8 o 16:
# la música se organiza así, y con otros números los cortes caen a mitad de frase.
# Con 'clave: valor' es un diccionario, como un HashMap. Ejemplo: con "medios", un trozo en una
# parte suave dura 16 golpes (unos 8 segundos a 120 golpes por minuto) y en una fuerte, 8.
RITMOS = {
    "largos": [16, 16, 16],
    "mixtos": [16, 16, 8],
    "medios": [16, 8, 8],
    "cortos": [8, 8, 4],
    "muy_cortos": [8, 4, 2],
}
RITMO_INICIAL = "medios"
ORDENES = ("mezclado", "dia")  # clips mezclados al azar o en el orden en que se grabaron
# Transiciones: nombre -> (efecto xfade de FFmpeg o color por el que pasa, segundos que dura)
TRANSICIONES = {
    "fundido": ("fade", 0.7),
    "desenfoque": ("hblur", 0.6),
    "negro": ("black", 0.7),
    "blanco": ("white", 0.7),
    "flash": ("white", 0.4),
    "zoom": ("zoomin", 0.5),
    "deslizar": ("slideleft", 0.4),
    "subir": ("slideup", 0.4),
    "barrido": ("smoothleft", 0.5),
    "circulo": ("circleopen", 0.5),
}
# Qué transiciones puede elegir cada estilo del desplegable
ESTILOS = {
    "ninguna": [],
    "suaves": ["fundido", "desenfoque", "negro"],
    "energia": ["flash", "zoom", "deslizar", "subir", "barrido", "circulo"],
    "negro": ["negro"],
    "blanco": ["blanco"],
}
# lista[:2] son los dos primeros elementos; sumar dos listas las une
ESTILOS["mezcla"] = ESTILOS["suaves"][:2] + ESTILOS["energia"]
# Qué parte de los cortes lleva transición: 0.2 es el 20 %
CUANTAS = {"pocas": 0.2, "bastantes": 0.45, "todas": 1.0}
FINALES = {"negro": "black", "blanco": "white", "corte": ""}  # cómo termina el vídeo
# Cuánto dura el fundido del final. La vista previa tiene su propio 1.8 en montaje.js.
SEGUNDOS_FINAL = 1.8
# Filtro de FFmpeg para cada giro, en grados hacia la derecha
GIROS = {0: "", 90: "transpose=1,", 180: "hflip,vflip,", 270: "transpose=2,"}
# La cabecera de un proyecto nuevo
CABECERA = {
    "activa": True,
    "titulo": "Mi vídeo",
    "sub": "",
    "estilo": "centro",
    "letra": "Ubuntu",
    "negrita": True,
    "fondo": "borroso",
    "color": "#ffffff",
    "segundos": 5,
}
