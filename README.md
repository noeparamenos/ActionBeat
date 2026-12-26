# ActionBeat

Monta tus vídeos de acción al ritmo de una canción. Tú marcas los buenos momentos y el programa
corta, reparte y une los clips para que cada cambio de imagen caiga en un golpe de la música.

Funciona entero en tu ordenador: no sube tus vídeos a internet y nunca modifica los originales.

## Qué hace

- Detecta el ritmo de la canción y corta donde empiezan las frases musicales.
- Da prioridad a los momentos que marcas y no repite ningún tramo.
- Cabecera con título, emojis y tus tipos de letra.
- Transiciones centradas en el golpe y fundido final.
- Vista previa inmediata y cambios trozo a trozo, sin tener que exportar.
- Exporta a 1080p, con la tarjeta gráfica NVIDIA si la hay.

## Instalar (Ubuntu)

```bash
sudo apt install ffmpeg python3-numpy zenity
pipx install yt-dlp     # opcional: para bajar la canción desde un enlace
```

## Usar

```bash
python3 actionbeat.py                  # pregunta la carpeta
python3 actionbeat.py ~/Vídeos/esqui   # abre esa carpeta
```

1. Pon tus clips en una carpeta, con la canción si ya la tienes.
2. **Música:** comprueba los golpes y elige qué parte usar.
3. **Clips:** recorta con `I` y `O`, y pulsa `M` en cada buen momento.
4. **Cabecera:** escribe el título.
5. **Montaje:** pulsa *Montar*, cambia lo que quieras y exporta.

El vídeo se guarda en la misma carpeta como `montaje_1.mp4`. Las marcas y el montaje quedan en
una subcarpeta oculta, `.montaje`.

Usa solo música que tengas permiso para descargar y utilizar.

## Cómo está organizado

Python hace el trabajo y el navegador enseña la interfaz. Se comunican por un pequeño servidor web
que solo atiende a este ordenador.

| Archivo | Qué hace | En Java sería |
|---|---|---|
| `actionbeat.py` | Abre el programa | La clase con `main` |
| `actionbeat/config.py` | Valores que puedes cambiar | `application.properties` |
| `actionbeat/musica.py` | Encuentra los golpes y decide los cortes | Un servicio |
| `actionbeat/reparto.py` | Elige qué trozo va en cada hueco | Un servicio |
| `actionbeat/transiciones.py` | Reparte las transiciones | Un servicio |
| `actionbeat/exportar.py` | Crea el vídeo final | Un servicio |
| `actionbeat/youtube.py` | Baja la canción con yt-dlp | Un cliente externo |
| `actionbeat/proyecto.py` | Lo que se sabe de una carpeta, y cómo se guarda | El modelo y su repositorio |
| `actionbeat/servidor.py` | Recibe las peticiones del navegador | Un `@RestController` |
| `actionbeat/ffmpeg.py`, `sistema.py` | Ayudas para FFmpeg y para el escritorio | Clases de utilidades |
| `actionbeat/web/` | La interfaz: HTML, CSS y un JavaScript por pantalla | `resources/static` |
| `tests/` | Pruebas automáticas | JUnit |

Por ejemplo, al pulsar *Otro intento*, `web/js/montaje.js` llama a `/api/montar`, `servidor.py` lo
recibe en `api_montar`, `proyecto.py` pide el reparto a `reparto.py` y devuelve el nuevo montaje.

Para entenderlo a fondo, con ejemplos y cambios para practicar: [Guía del código](docs/guia-del-codigo.md).

## Pruebas

```bash
python3 -m unittest discover tests -v
```

## Licencia

© 2026 Noé Tostón. Todos los derechos reservados. Puedes ver el código, pero para usarlo, copiarlo o
modificarlo necesitas mi permiso. Los detalles están en [LICENSE](LICENSE).
