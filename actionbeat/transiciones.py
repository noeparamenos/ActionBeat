"""Reparte las transiciones entre los cortes."""

import numpy as np

from .config import CUANTAS, ESTILOS


def poner_transiciones(plan, estilo, cuantas):
    """Pone transiciones donde más cambia la fuerza de la música. No mueve ningún corte.

    Devuelve un plan nuevo en el que algunos trozos llevan "tr", el nombre de la transición con
    la
    que entran. Ejemplo: {"ini": 7.8, "fin": 11.7, "clip": 2, "t": 14.5, "e": 0.9, "tr":
    "flash"}
    """
    azar, tipos = np.random.default_rng(), ESTILOS[estilo]
    # Copia de cada trozo sin la transición que tuviera
    plan = [{k: v for k, v in h.items() if k != "tr"} for h in plan]
    if not tipos or len(plan) < 2:
        return plan
    # Cuánto cambia la energía en cada corte, con un poco de azar para que no salga siempre igual.
    # zip(plan, plan[1:]) recorre cada trozo junto con el siguiente.
    cambio = [abs(b["e"] - a["e"]) + azar.uniform(0, 0.15) for a, b in zip(plan, plan[1:])]
    n = max(1, round(CUANTAS[cuantas] * len(cambio)))
    anterior = None
    # np.argsort da las posiciones ordenadas de menos a más cambio; [::-1] les da la vuelta y [:n]
    # se queda con las n primeras
    for i in sorted(np.argsort(cambio)[::-1][:n]):
        # Una al azar, distinta de la anterior si se puede
        tipo = str(azar.choice([t for t in tipos if t != anterior] or tipos))
        plan[i + 1]["tr"] = anterior = tipo
    return plan
