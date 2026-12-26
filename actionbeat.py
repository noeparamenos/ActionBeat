#!/usr/bin/env python3
"""Abre ActionBeat:  python3 actionbeat.py [carpeta]

Es solo la puerta de entrada: el código está en la carpeta actionbeat/, que en Python se llama
"paquete" (como un package de Java). Para entenderlo, empieza por docs/guia-del-codigo.md.
"""

from actionbeat.__main__ import main

# Un archivo de Python se ejecuta de arriba abajo, sin necesidad de una clase. Esta condición
# solo se cumple si lo abres directamente, no si otro archivo lo importa. Hace el papel de
# "public static void main" en Java.
if __name__ == "__main__":
    main()
