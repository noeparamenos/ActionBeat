"""Decide qué trozo de vídeo va en cada hueco de la canción.

Es el corazón del programa. La función que se llama desde fuera es montar(), al final:

  montar
    crear_huecos       (musica.py) los huecos vacíos, según el ritmo
    repartir           los rellena todos, o devuelve None si falta vídeo
      elegir_marcas    junta tus marcas cercanas y elige las mejores zonas
      mezclar          pone esas zonas en los huecos, al azar...
      colocar          ...o en el orden del día, según lo que hayas elegido
      Repartidor       apunta qué vídeo está ya usado y busca con qué llenar el resto

Una "zona" es una tupla (clip, primera marca, última marca, cuántas marcas). Una tupla es como
una lista que no se puede cambiar; se parece a un record de Java, pero sin nombres.
"""

import numpy as np

from .config import PASO
from .musica import crear_huecos


class Repartidor:
    """Sabe qué partes de cada clip están libres y cuánto interesa cada instante.

    Divide cada clip en casillas de 0,25 segundos (PASO) y guarda tres listas por clip:

      libre   si esa casilla se puede usar: ni descartada por ti ni usada ya
      suerte  un número al azar, para que cada intento salga distinto
      nota    la suerte más los puntos por estar cerca de tus marcas

    Ejemplo: el segundo 3 de un clip es la casilla 12, porque 3 / 0,25 = 12.
    """

    def __init__(self, clips, azar=None, vistos=(), separa=0.0, orden="mezclado"):
        """El constructor. 'self' es el 'this' de Java, pero en Python hay que escribirlo siempre.

        azar: generador de números aleatorios.
        vistos: tramos (clip, inicio, fin) de otros intentos; bajan de nota para que salgan otros.
        separa: segundos libres entre dos tramos del mismo clip.
        """
        self.clips, self.separa, self.mezclar = clips, separa, orden == "mezclado"
        self.azar = azar or np.random.default_rng()
        self.nota, self.suerte, self.libre = [], [], []
        # Preparar las tres listas de cada clip
        for c in clips:
            largo = int(c["dur"] / PASO)
            t = np.arange(largo) * PASO
            # Un número al azar cada segundo (4 casillas), para que casillas vecinas se parezcan
            suerte = np.repeat(self.azar.normal(0, 0.25, largo // 4 + 1), 4)[:largo]
            ya = np.zeros(largo, bool)
            for i, a, b in vistos:
                if i == c["i"]:
                    ya[int(a / PASO) : int(np.ceil(b / PASO))] = True
            suerte[ya] -= 0.5
            self.suerte.append(suerte)
            # Aquí no se juzga la imagen: solo cuenta lo cerca que está cada instante de tus marcas.
            # Es una campana alrededor de cada una: 1 punto en la marca misma y cada vez menos,
            # hasta casi nada a unos 5 segundos.
            cerca = sum((np.exp(-(((t - m) / 3) ** 2)) for m in c["marcas"]), np.zeros(largo))
            self.nota.append(suerte + 1.5 * np.minimum(cerca, 2))
            ok = np.ones(largo, bool)
            for a, b in c["descartes"]:
                ok[int(a / PASO) : int(np.ceil(b / PASO))] = False
            self.libre.append(ok)
        # En qué momento del día empieza cada clip, de 0 a 1, como si estuvieran todos seguidos
        total = sum(c["dur"] for c in clips)
        acum = np.cumsum([0] + [c["dur"] for c in clips])
        self.inicio, self.total = acum[:-1] / total, total
        # Segundos ya usados de cada clip, para que no salga siempre el mismo
        self.usos = [0.0] * len(clips)

    def ocupar(self, c, t, largo):
        """Marca ese tramo como usado, para que no se repita."""
        a, b = max(0, t - self.separa), t + largo + self.separa
        self.libre[c][int(a / PASO) : int(np.ceil(b / PASO))] = False
        self.usos[c] += largo

    def cabe(self, c, t, largo):
        """Dice si ese tramo está libre y dentro del clip."""
        a, b = int(t / PASO), int(np.ceil((t + largo) / PASO))
        return (
            t >= 0
            and t + largo <= self.clips[c]["dur"] - 0.1
            and b <= len(self.libre[c])
            and self.libre[c][a:b].all()
        )

    def mejor(self, largo, donde, vecinos=(), evitar=()):
        """Busca el mejor tramo libre de 'largo' segundos. Devuelve (clip, segundo) o None.

        donde: de 0 a 1, por qué parte del día se va; mantiene más o menos el orden.
        vecinos: clips que salen justo al lado, para no repetir el mismo seguido.
        evitar: tramos que ya has rechazado con "Cambiar por otro".
        """
        # Cuántas casillas ocupa. Después se puntúan a la vez TODOS los puntos de inicio posibles
        # de cada clip y se van restando puntos a los que no convienen.
        k = int(np.ceil(largo / PASO)) + 1
        mejor = None
        for c, clip in enumerate(self.clips):
            n, ok = self.nota[c], self.libre[c]
            if len(n) < k:
                continue
            # Sumas acumuladas: la suma de cualquier tramo sale con una sola resta, s[fin] -
            # s[inicio], en vez de volver a sumar todas sus casillas
            s = np.concatenate([[0], np.cumsum(n)])
            o = np.concatenate([[0], np.cumsum(~ok)])
            v = (s[k:] - s[:-k]) / k
            # -infinito quiere decir 'prohibido': esos puntos de inicio nunca pueden ganar
            v[(o[k:] - o[:-k]) > 0] = -np.inf
            t = np.arange(len(v)) * PASO
            v[t + largo > clip["dur"] - 0.1] = -np.inf
            for ec, et in evitar:
                if ec == clip["i"]:
                    v[np.abs(t - et) < max(1.0, largo * 0.7)] = -np.inf
            if not self.mezclar:
                v = v - 1.2 * np.abs(self.inicio[c] + t / self.total - donde)
            v -= (1.5 if self.mezclar else 0.35) * vecinos.count(clip["i"]) if vecinos else 0
            v -= 0.25 * self.usos[c] / clip["dur"]
            j = int(np.argmax(v))
            if np.isfinite(v[j]) and (mejor is None or v[j] > mejor[0]):
                mejor = (float(v[j]), c, float(t[j]))
        # Si mejor es None devuelve None; si no, todo menos los puntos: (clip, segundo)
        return mejor and mejor[1:]


INTERES = 0.4  # cuánto sube de nota un tramo por cada marca de más


def elegir_marcas(r, sitios, largo):
    """Junta las marcas cercanas en un solo tramo. Cuantas más marcas juntas, más interesa.

    Si hay más tramos que huecos, reparte los huecos entre todos los clips marcados.
    Devuelve una lista de (clip, primera marca, última marca, cuántas marcas).
    """
    # grupos[clip] = zonas de ese clip, cada una como [primera marca, última marca, cuántas]
    grupos = {}
    for c, clip in enumerate(r.clips):
        lista = []
        for m in sorted(clip["marcas"]):
            # any() responde si alguno lo cumple, como anyMatch en Java. Aquí: ¿la marca cae en una
            # parte que has descartado?
            if any(a <= m < b for a, b in clip["descartes"]):
                continue
            if lista and m - lista[-1][0] < largo * 0.75:  # caben en el mismo trozo: un solo tramo
                lista[-1][1] = m
                lista[-1][2] += 1
            else:
                lista.append([m, m, 1])
        if lista:
            grupos[c] = lista
    total = sum(map(len, grupos.values()))
    if total <= sitios:
        # Hay sitio para todas
        return [(c, *g) for c, lista in grupos.items() for g in lista]

    # La mejor zona de cada clip y después las mejores de todos. Cada zona que ya sale de un clip
    # resta un poco a las demás de ese clip, para que no se lo lleve todo uno solo.
    def nota(c, g):  # si lo has marcado tú, no se juzga la calidad de la imagen
        """Puntos de una zona: algo de azar y más cuantas más marcas tenga (hasta 4)."""
        v = r.suerte[c][int(g[0] / PASO) : int(g[1] / PASO) + 1]
        return (v.mean() if len(v) else -1) + INTERES * (min(g[2], 4) - 1)

    zonas = sorted(((nota(c, g), c, g) for c, lista in grupos.items() for g in lista), reverse=True)
    res, van = [], {}
    # Primera vuelta: una zona por clip. El '_' es el nombre que se da a lo que no se va a usar.
    for _, c, g in zonas:
        if c not in van and len(res) < sitios:
            van[c] = 1
            res.append((c, *g))
    quedan = [z for z in zonas if (z[1], *z[2]) not in res]
    # Segunda vuelta: si sobran huecos, las mejores de las que quedan
    while quedan and len(res) < sitios:
        z = max(quedan, key=lambda z: z[0] - 0.08 * van[z[1]])
        quedan.remove(z)
        van[z[1]] += 1
        res.append((z[1], *z[2]))
    res.sort()
    return res


def colocar(marcas, huecos, r, lugar):
    """Asigna cada momento a un hueco sin cambiar el orden. Devuelve {hueco: tramo}.
    Es programación dinámica: mejor[k][i] = mejor reparto de k momentos en los primeros i huecos."""
    k, n = len(marcas), len(huecos)
    if not k:
        return {}
    mejor = np.full((k + 1, n + 1), -np.inf)
    mejor[0] = 0
    usa = np.zeros((k + 1, n + 1), bool)
    ruido = r.azar.normal(0, 0.1, n)
    # Se rellena la tabla: para cada zona y cada hueco se decide si conviene más ponerla ahí o
    # dejar ese hueco para otra cosa
    for a in range(1, k + 1):
        for i in range(a, n + 1):
            h = huecos[i - 1]
            # Dónde debería caer esta zona dentro del vídeo, de 0 a 1
            sitio = (a - 0.5) / k * 0.5 + 0.5 * (
                r.inicio[marcas[a - 1][0]] + marcas[a - 1][1] / r.total
            )
            corto = 0.3 if h["fin"] - h["ini"] < 1.2 else 0
            v = (
                mejor[a - 1][i - 1]
                + h["e"] * (1 + 0.25 * min(marcas[a - 1][3] - 1, 3))
                + ruido[i - 1]
                - 1.5 * abs(lugar(h) - sitio)
                - corto
            )
            usa[a][i] = v > mejor[a][i - 1]
            mejor[a][i] = max(v, mejor[a][i - 1])
    res, a, i = {}, k, n
    # La tabla solo dice cuánto vale el mejor reparto. Para saber cuál es, se recorre al revés.
    while a:
        if usa[a][i]:
            res[i - 1] = marcas[a - 1]
            a -= 1
        i -= 1
    return res


def mezclar(marcas, huecos, r):
    """Como colocar(), pero en orden aleatorio: va hueco a hueco sacando una zona al azar, evita que
    coincidan clips iguales cerca y guarda las zonas con más marcas para las partes fuertes."""
    quedan = [marcas[k] for k in r.azar.permutation(len(marcas))]
    e = np.array([h["e"] for h in huecos])
    # La energía pasa a ser relativa: más de 0 es más fuerte que la media; menos de 0, más suave
    e = (e - e.mean()) / (e.std() + 1e-9)
    # Si hay menos zonas que huecos, se dejan libres huecos sueltos, sobre todo en las partes suaves
    orden = np.argsort(-(e + r.azar.normal(0, 0.8, len(e))))[: len(quedan)]
    res, ultimos = {}, []
    for n, i in enumerate(sorted(orden)):
        faltan = len(orden) - n
        por_clip = {}
        for z in quedan:
            por_clip[z[0]] = por_clip.get(z[0], 0) + 1

        def valor(z):
            """Puntos de poner la zona z en este hueco. Gana la que más tenga."""
            # Hace cuántos trozos salió este mismo clip (99 si aún no ha salido)
            lejos = next((k for k, c in enumerate(reversed(ultimos), 1) if c == z[0]), 99)
            return (
                # azar + premio por muchas marcas en parte fuerte - castigo por repetir clip muy
                # seguido
                r.azar.normal(0, 0.5)
                + 0.3 * e[i] * (min(z[3], 4) - 1)
                - {1: 9, 2: 3, 3: 1.2}.get(lejos, 0)
                + 12 * max(0, por_clip[z[0]] / faltan - 0.2)
            )  # que un clip no se acumule al final

        z = max(quedan, key=valor)
        quedan.remove(z)
        ultimos.append(z[0])
        res[int(i)] = z
    return res


def repartir(clips, huecos, tope, azar=None, vistos=(), separa=0.0, orden="mezclado"):
    """Rellena los huecos hasta 'tope' segundos. Devuelve None si no hay vídeo suficiente.

    Añade a cada hueco "clip" (qué vídeo), "t" (desde qué segundo del vídeo) y, si muestra
    una de tus marcas, "marcado". Va en dos vueltas: primero tus marcas y después lo que quede
    vacío.
    """
    # dict(h) hace una copia, para no modificar los huecos que nos han pasado
    huecos = [dict(h) for h in huecos if h["fin"] <= tope + 0.01]
    if not huecos:
        return None
    r, base = Repartidor(clips, azar, vistos, separa, orden), huecos[0]["ini"]
    fin = huecos[-1]["fin"] - base
    lugar = lambda h: (h["ini"] - base) / fin  # 0 = principio del vídeo, 1 = final

    # Lo que dura un trozo normal: sirve para saber qué marcas caben juntas
    tipico = float(np.median([h["fin"] - h["ini"] for h in huecos]))
    elegidas = elegir_marcas(r, len(huecos), tipico)
    pendientes = elegir_marcas(r, 10**6, tipico)  # todas las zonas marcadas

    def poner(i, c, m1, m2):
        """Intenta que el hueco i muestre esas marcas. Devuelve si ha podido."""
        largo = huecos[i]["fin"] - huecos[i]["ini"]
        # Empezar en un punto al azar en el que quepan todas las marcas; si no, al menos la primera.
        # Se prueban varios puntos de inicio y se usa el primero que esté libre
        juntas = (
            [r.azar.uniform(m2 + 0.3 - largo, m1 - 0.3) for _ in range(12)]
            if m2 - m1 < largo - 0.6
            else []
        )
        for t in juntas + [m1 - largo * x for x in (0.4, 0.25, 0.55, 0.12, 0.7, 0.85)]:
            t = min(max(0, t), clips[c]["dur"] - 0.1 - largo)
            if r.cabe(c, t, largo):
                huecos[i].update(clip=clips[c]["i"], t=round(t, 3), marcado=True)
                r.ocupar(c, t, largo)
                return True
        return False

    # Primera vuelta: tus momentos marcados, mezclados o en el orden del día
    sitios = mezclar(elegidas, huecos, r) if r.mezclar else colocar(elegidas, huecos, r, lugar)
    for i, (c, m1, m2, _) in sitios.items():
        if poner(i, c, m1, m2):
            pendientes.remove((c, m1, m2, _))
    # Los clips con error no están en la lista, así que el número del clip y su posición pueden no
    # coincidir. Esto traduce de uno a otro.
    pos = {clip["i"]: c for c, clip in enumerate(clips)}

    def donde_toca(i):  # entre los trozos que ya hay a cada lado, para no romper el orden
        """De 0 a 1, qué momento del día encaja en el hueco i, mirando los trozos de los lados."""
        lados = [
            next((huecos[j] for j in g if "clip" in huecos[j]), None)
            for g in (range(i - 1, -1, -1), range(i + 1, len(huecos)))
        ]
        v = [r.inicio[pos[h["clip"]]] + h["t"] / r.total for h in lados if h]
        return sum(v) / len(v) if len(elegidas) > len(huecos) / 2 and v else lugar(huecos[i])

    # Segunda vuelta: los huecos que quedan. Primero los largos, los más difíciles de encajar
    for i in sorted(range(len(huecos)), key=lambda i: huecos[i]["ini"] - huecos[i]["fin"]):
        h = huecos[i]
        if "clip" in h:
            continue
        vecinos = [
            huecos[j]["clip"]
            for j in (i - 2, i - 1, i + 1, i + 2)
            if 0 <= j < len(huecos) and "clip" in huecos[j]
        ]
        # Antes de usar vídeo sin marcar, probar con las zonas marcadas que aún no salen
        donde = donde_toca(i)
        valor = lambda z: (
            INTERES * (min(z[3], 4) - 1)
            + r.suerte[z[0]][min(int(z[1] / PASO), len(r.suerte[z[0]]) - 1)]
            - (
                1.5 * vecinos.count(clips[z[0]]["i"])
                if r.mezclar
                else 1.5 * abs(r.inicio[z[0]] + z[1] / r.total - donde)
            )
        )
        z = next((z for z in sorted(pendientes, key=valor, reverse=True) if poner(i, *z[:3])), None)
        if z:
            pendientes.remove(z)
            continue
        largo = h["fin"] - h["ini"]
        x = r.mejor(largo, donde, vecinos)
        if x is None:
            return None
        h.update(clip=clips[x[0]]["i"], t=round(x[1], 3))
        r.ocupar(x[0], x[1], largo)
    return huecos


def montar(clips, musica, ritmo, corte=None, vistos=(), orden="mezclado"):
    """Cada llamada es un intento distinto: el azar cambia y los tramos ya vistos bajan de nota."""
    desde, hasta = corte or (0.0, musica["dur"])
    huecos = crear_huecos(musica, ritmo, desde, hasta)
    util = sum(c["dur"] - sum(b - a for a, b in c["descartes"]) for c in clips)
    tope = min(hasta - desde, util)
    # Se intenta llenar toda la canción. Si no hay bastante vídeo, primero se permite que los
    # tramos estén más juntos y, si ni así, se hace un vídeo un 5 % más corto y vuelta a empezar.
    while tope > 3:
        for separa in (2.0, 1.0, 0.0):  # segundos sin usar entre dos tramos del mismo clip
            plan = repartir(clips, huecos, desde + tope, None, vistos, separa, orden)
            if plan:
                return plan
        tope *= 0.95  # falta vídeo: acortar en vez de repetir
    raise RuntimeError("No hay vídeo suficiente para montar nada")
