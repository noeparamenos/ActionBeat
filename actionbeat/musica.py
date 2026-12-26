"""Encuentra los golpes de la canción y decide dónde cortar.

Es el archivo con más matemáticas. No hace falta entender cada fórmula para trabajar con el
resto: basta con saber qué entra y qué sale de cada función.

  analizar_musica(canción)  ->  duración, golpes por minuto y segundo exacto de cada golpe
  crear_huecos(música, ...) ->  los huecos entre corte y corte, que luego se llenan de vídeo

Usa numpy, que trabaja con listas enteras de números de una vez. Por ejemplo, 'onda * 2' duplica
todos los valores sin escribir un bucle, y va mucho más rápido.
"""

import numpy as np

from .config import RITMOS
from .ffmpeg import ffmpeg

# SR: muestras de sonido por segundo. VENTANA: cuántas se miran cada vez. SALTO: cuántas se avanza
# para mirar otra vez (unos 12 milésimas de segundo).
SR, SALTO, VENTANA = 22050, 256, 1024


def analizar_musica(ruta):
    """Escucha la canción y devuelve un diccionario con lo que ha encontrado.

    dur     segundos que dura
    bpm     golpes por minuto
    golpes  en qué segundo cae cada golpe: [0.31, 0.82, 1.33, ...]
    fase    en cuál de los 16 primeros golpes empieza una frase musical (de 0 a 15)
    onda    1200 valores de volumen, para dibujar la onda y saber qué partes son fuertes
    """
    # FFmpeg convierte la canción en una lista larguísima de números: la altura de la onda en cada
    # instante. El '-' final le dice que la entregue aquí en vez de guardar un archivo.
    pcm = ffmpeg("-i", ruta, "-vn", "-ac", 1, "-ar", SR, "-f", "f32le", "-")
    y = np.frombuffer(pcm, dtype=np.float32)
    dur = len(y) / SR
    if dur < 5:
        raise RuntimeError("La canción es demasiado corta")

    # 1) "Flujo": cuánta energía nueva aparece en cada instante. Un golpe = un pico.
    marcos = 1 + (len(y) - VENTANA) // SALTO
    # El sonido se separa en 28 bandas, de graves a agudos, como en un ecualizador
    bandas = np.unique(np.geomspace(1, VENTANA // 2, 28).astype(int))
    hann = np.hanning(VENTANA).astype(np.float32)
    espectro = np.empty((marcos, len(bandas)), np.float32)
    # Se hace por partes para no llenar la memoria con canciones largas. np.fft.rfft es la
    # transformada de Fourier: dice cuánto hay de cada frecuencia en un trocito de sonido.
    for a in range(0, marcos, 4096):
        b = min(marcos, a + 4096)
        idx = np.arange(a, b)[:, None] * SALTO + np.arange(VENTANA)
        mag = np.abs(np.fft.rfft(y[idx] * hann, axis=1))
        espectro[a:b] = np.add.reduceat(mag, bandas, axis=1)
    # Solo interesa la energía que aparece de nuevo (lo que sube), no la que se apaga
    sube = np.maximum(
        0, np.diff(np.log1p(espectro * 10), axis=0, prepend=np.log1p(espectro[:1] * 10))
    )
    flujo, graves = sube.mean(1), sube[:, bandas[: len(bandas)] < 8].mean(1)
    fps = SR / SALTO
    n = int(fps)
    # Una lambda es una función corta sin nombre, como v -> ... en Java. Esta quita el volumen de
    # fondo para que solo destaquen los picos.
    limpia = lambda v: (lambda d: d / (d.std() + 1e-9))(
        np.maximum(0, v - np.convolve(v, np.ones(n) / n, "same"))
    )
    flujo = limpia(flujo) + 1.5 * limpia(graves)  # el bombo manda: es lo que marca el pulso
    flujo /= flujo.std()

    # 2) Tempo: a qué distancia se repite mejor el patrón de golpes.
    f = np.fft.rfft(flujo, 2 * len(flujo))
    auto = np.fft.irfft(np.abs(f) ** 2)[: len(flujo)]
    # Se prueban todos los tempos entre 65 y 190 golpes por minuto, con preferencia por los que se
    # acercan a 120, que son los más normales
    lags = np.arange(int(fps * 60 / 190), int(fps * 60 / 65))
    peso = np.exp(-0.5 * (np.log2(60 * fps / lags / 120) / 0.7) ** 2)
    # Un pulso de verdad también se repite al doble y al cuádruple de distancia
    cerca = lambda x: np.max(
        [auto[np.clip(x + d, 0, len(auto) - 1)] for d in (-2, -1, 0, 1, 2)], axis=0
    )
    # El tempo ganador: cuántos pasos hay entre un golpe y el siguiente
    periodo = float(
        lags[np.argmax(np.maximum(0, auto[lags]) * (cerca(2 * lags) + cerca(4 * lags)) * peso)]
    )

    # 3) Elegir la cadena de golpes que cae en picos y mantiene el tempo.
    k = np.exp(-0.5 * (np.arange(-3, 4) / 1.2) ** 2)
    local = np.convolve(flujo, k / k.sum(), "same")
    # Programación dinámica: para cada instante se guarda la mejor puntuación de una cadena de
    # golpes que termine ahí ('total') y cuál era el golpe anterior ('previo'). Así no hay que
    # probar todas las cadenas posibles, que serían millones.
    total, previo = local.copy(), np.full(marcos, -1)
    atras = np.arange(-int(2 * periodo), -int(periodo / 2))
    # Cuanto más se aparta del tempo la distancia entre dos golpes, más puntos se restan
    castigo = -100 * np.log(-atras / periodo) ** 2
    for i in range(int(2 * periodo), marcos):
        v = total[i + atras] + castigo
        j = int(np.argmax(v))
        total[i] += v[j]
        previo[i] = i + atras[j]
    # Ahora se recorre al revés: se empieza por el mejor golpe final y se va saltando a su anterior
    cola = int(2 * periodo)
    i = marcos - cola + int(np.argmax(total[-cola:]))
    golpes = []
    while i >= 0:
        golpes.append(i)
        i = previo[i]
    # golpes[::-1] es la lista al revés. Después se pasa de pasos a segundos.
    marcos_g = np.array(golpes[::-1])
    t = (marcos_g * SALTO + VENTANA * 0.62) / SR
    p = float(np.median(np.diff(t)))
    # Completar principio y final si allí la música es muy suave
    antes = np.arange(t[0] - p, 0.05, -p)[::-1]
    despues = np.arange(t[-1] + p, dur - 0.1, p)
    t = np.concatenate([antes, t, despues])

    # 4) Dónde empieza cada frase. Se mira en qué golpes cambia la música: acordes, instrumentos
    #    que entran o salen y bombo. En casi todas las canciones eso pasa cada 4, 8 o 16 golpes.
    fase = buscar_frase(y, t, graves)

    # 5) Volumen para dibujar la onda y saber qué partes son fuertes
    trozos = 1200
    corte = len(y) // trozos
    onda = np.sqrt((y[: corte * trozos].reshape(trozos, corte) ** 2).mean(1))
    onda = onda / (np.percentile(onda, 99) + 1e-9)
    return {
        "dur": round(dur, 3),
        "bpm": round(60 * (len(t) - 1) / float(t[-1] - t[0]), 1),
        "fase": fase,
        "golpes": [round(float(x), 3) for x in t],
        "onda": [round(float(min(1, x)), 3) for x in onda],
    }


def buscar_frase(y, t, graves):
    """Devuelve la posición (0 a 15) del golpe donde empieza cada frase de 16 golpes.

    Se prueban las posibles posiciones y se elige aquella en la que más cambia la música.
    """
    n = 4096
    frec = np.fft.rfftfreq(n, 1 / SR)
    util = (frec > 55) & (frec < 2000)
    # A qué nota (do, do#, re...) corresponde cada frecuencia. Son 12, de ahí el '% 12'.
    nota = np.round(12 * np.log2(frec[util] / 440)).astype(int) % 12
    ancho = np.searchsorted(frec, np.geomspace(30, 9000, 13))
    ventana = np.hanning(n).astype(np.float32)
    acorde, timbre = [], []
    # zip recorre dos listas a la vez: 'a' es un golpe y 'b' el siguiente. De cada golpe se apunta
    # qué acorde suena y con qué timbre (qué instrumentos).
    for a, b in zip(t, np.append(t[1:], t[-1] + np.median(np.diff(t)))):
        ini = np.linspace(a * SR, max(a * SR, b * SR - n), 3).astype(int)
        mag = sum(
            np.abs(
                np.fft.rfft(
                    np.pad(y[max(0, i) : max(0, i) + n], (0, n - len(y[max(0, i) : max(0, i) + n])))
                    * ventana
                )
            )
            for i in ini
        )
        c = np.bincount(nota, mag[util], 12)
        acorde.append(c / (np.linalg.norm(c) + 1e-6))
        timbre.append(np.log1p(np.array([mag[u:v].sum() for u, v in zip(ancho, ancho[1:])])))
    acorde, timbre = np.array(acorde), np.array(timbre)

    def cambio(x, k):  # diferencia entre los k golpes de antes y los k de después
        s = np.vstack([np.zeros(x.shape[1]), np.cumsum(x, axis=0)])
        r = np.zeros(len(x))
        for i in range(k, len(x) - k + 1):
            r[i] = np.linalg.norm((s[i + k] - s[i]) - (s[i] - s[i - k])) / k
        return r / (r.std() + 1e-9)

    m = np.clip(((t * SR - VENTANA * 0.62) / SALTO).astype(int), 0, len(graves) - 1)
    bombo = np.array([graves[max(0, x - 3) : x + 4].max() for x in m])
    bombo = bombo / (bombo.std() + 1e-9)
    corto = cambio(acorde, 1) + cambio(acorde, 2) + cambio(timbre, 2) + 0.5 * bombo
    largo = cambio(timbre, 8) + cambio(timbre, 4) + 0.5 * cambio(acorde, 4)
    corto, largo = np.minimum(corto, np.percentile(corto, 98)), largo**2
    # Primero se decide entre 4 posiciones (el compás), luego entre 8 y al final entre 16.
    # 'max(..., key=...)' devuelve el elemento con más puntos, como stream().max(comparator) en
    # Java. corto[q::4] son los valores q, q+4, q+8...
    f4 = max(range(4), key=lambda q: corto[q::4].mean() + 0.4 * largo[q::4].mean())
    f8 = max((f4, f4 + 4), key=lambda q: corto[q::8].mean() + largo[q::8].mean())
    return max((f8, f8 + 8), key=lambda q: corto[q::16].mean() + largo[q::16].mean())


def crear_huecos(musica, ritmo, desde, hasta):
    """Convierte los golpes en huecos (inicio, fin, energía) que hay que rellenar.

    Ejemplo de resultado: [{"ini": 0.0, "fin": 7.8, "e": 0.41}, {"ini": 7.8, "fin": 11.7,
    "e": 0.93}]. Son segundos de la canción; "e" es la energía, es decir, lo fuerte que suena ahí.
    """
    onda, dur = np.array(musica["onda"]), musica["dur"]
    # Solo los golpes de la parte elegida; se recalcula cuál es el "1" del compás
    dentro = [i for i, x in enumerate(musica["golpes"]) if desde - 0.02 <= x < hasta - 0.05]
    if len(dentro) < 8:
        raise RuntimeError("La parte elegida de la canción es demasiado corta")
    g = [musica["golpes"][i] for i in dentro]
    fase = (musica["fase"] - dentro[0]) % 16

    # Una función dentro de otra: solo existe aquí y puede usar las variables de fuera
    def energia(a, b):
        i = int(a / dur * len(onda))
        return float(onda[i : max(i + 1, int(b / dur * len(onda)))].mean())

    # Se calcula la fuerza de cada compás (4 golpes) y se clasifica en suave, media o fuerte
    # comparando con el resto de la canción
    primero = fase % 4
    compases = list(range(primero, len(g), 4))
    lim = compases + [len(g)]
    fin = lambda i: g[i] if i < len(g) else hasta
    e = np.array([energia(g[a], fin(b)) for a, b in zip(lim, lim[1:])])
    bajo, alto = np.percentile(e, [30, 62])
    # Cuantos golpes por segundo tenga la canción, menos dura cada golpe: en las muy lentas
    # se corta el doble de a menudo, para que los segundos salgan parecidos
    golpe = (g[-1] - g[0]) / (len(g) - 1)
    factor = 2 if golpe > 0.75 else 1
    # Se avanza por los golpes. En cada parada se mira si la música es suave, media o fuerte y se
    # salta el número de golpes que toque según RITMOS.
    cortes, i = [desde], primero
    while i < len(g):
        cortes.append(g[i])
        k = min((i - primero) // 4, len(e) - 1)
        # [0 si es suave, 1 si es media, 2 si es fuerte]. En Python, 'x if condición
        # else y' es el 'condición ? x : y' de Java, y '//' es la división entera.
        n = max(1, RITMOS[ritmo][0 if e[k] < bajo else (1 if e[k] < alto else 2)] // factor)
        while n > 1 and (i - fase) % n:  # solo empezar donde empieza una frase
            n //= 2
        i += n
    cortes.append(hasta)
    # Repaso final: fuera los cortes demasiado juntos
    limpios = [desde]
    for c in cortes[1:]:
        if c - limpios[-1] >= 0.45:
            limpios.append(c)
    if len(limpios) > 1:
        limpios[-1] = hasta
    minimo = max(
        0.45, golpe * min(RITMOS[ritmo]) * 0.45
    )  # que no quede un trocito suelto en las puntas
    if len(limpios) > 2 and limpios[1] - desde < minimo:
        del limpios[1]
    if len(limpios) > 2 and limpios[-1] - limpios[-2] < minimo:
        del limpios[-2]
    return [
        # De los cortes [0, 7.8, 11.7] salen los huecos 0 a 7.8 y 7.8 a 11.7
        {"ini": round(a, 3), "fin": round(b, 3), "e": round(energia(a, b), 3)}
        for a, b in zip(limpios, limpios[1:])
    ]
