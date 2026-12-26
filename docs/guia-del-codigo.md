# Guía del código de ActionBeat

Para entender el programa y atreverte a cambiarlo viniendo de Java. Los archivos ya llevan sus
propios comentarios; aquí está la visión de conjunto.

1. [La idea en un minuto](#1-la-idea-en-un-minuto)
2. [Por dónde empezar a leer](#2-por-dónde-empezar-a-leer)
3. [El dato más importante: el plan](#3-el-dato-más-importante-el-plan)
4. [Qué pasa al pulsar un botón](#4-qué-pasa-al-pulsar-un-botón)
5. [Cómo se decide el montaje](#5-cómo-se-decide-el-montaje)
6. [Cómo se crea el vídeo](#6-cómo-se-crea-el-vídeo)
7. [Python para quien sabe Java](#7-python-para-quien-sabe-java)
8. [JavaScript para quien sabe Java](#8-javascript-para-quien-sabe-java)
9. [Cambios para practicar](#9-cambios-para-practicar)
10. [Si algo falla](#10-si-algo-falla)

## 1. La idea en un minuto

ActionBeat son dos programas que hablan entre ellos dentro de tu ordenador:

```
  NAVEGADOR (JavaScript)                      PYTHON
  lo que ves y pulsas                         el que hace el trabajo

  web/js/*.js      ---- "monta el vídeo" --->   servidor.py   recibe la petición
                                                    |
                                                proyecto.py   guarda y coordina
                                                 /   |   \
                                        musica.py    |    exportar.py ---> FFmpeg
                                               reparto.py
                   <--- estado nuevo (JSON) ---
```

- **Python** analiza la canción, reparte los clips y crea el vídeo.
- **El navegador** solo enseña las cosas y manda lo que pulsas.
- **FFmpeg** es un programa aparte que corta y une los vídeos de verdad.

Si has visto Spring, es lo mismo en pequeño: `servidor.py` es el controlador, `musica.py` y
`reparto.py` son servicios y `proyecto.py` es el modelo que además se guarda a sí mismo.

## 2. Por dónde empezar a leer

En este orden, de fácil a difícil:

| | Archivo | Qué aprendes |
|---|---|---|
| 1 | `actionbeat/config.py` | Qué se puede ajustar. Son solo valores |
| 2 | `actionbeat/__main__.py` | Cómo arranca todo, paso a paso |
| 3 | `actionbeat/servidor.py`, los métodos `api_...` del final | Todo lo que se puede pedir al programa |
| 4 | `actionbeat/proyecto.py` | Qué se guarda y dónde |
| 5 | `actionbeat/web/js/base.js` | Cómo habla la página con Python |
| 6 | `actionbeat/transiciones.py` | Un ejemplo corto de "lógica" en Python |
| 7 | `actionbeat/reparto.py`, empezando por `montar()`, al final | Cómo se elige cada trozo |
| 8 | `actionbeat/exportar.py` | Cómo se usa FFmpeg |
| 9 | `actionbeat/musica.py` | Las matemáticas del ritmo. Puedes dejarlo para el final |

## 3. El dato más importante: el plan

Todo el montaje es una lista de trozos en orden, el **plan**. Si entiendes esto, entiendes el
programa. Un trozo es así:

```json
{ "ini": 7.8, "fin": 11.7, "clip": 2, "t": 14.5, "e": 0.93, "marcado": true, "tr": "flash" }
```

Se lee: *mientras suena la canción del segundo 7,8 al 11,7, enseña el clip 2 desde su segundo 14,5.
Entra con un flash y contiene una marca tuya.*

Ojo con los dos relojes: `ini` y `fin` son segundos **de la canción**; `t` es un segundo **del
clip**. Como el corte está en `ini`, puedes cambiar la imagen (`clip` y `t`) sin que el corte se
mueva de su golpe.

En Java sería algo así:

```java
class Trozo {
    double ini, fin;    // segundos de la canción
    int clip;           // número del vídeo
    double t;           // desde qué segundo del vídeo
    double e;           // lo fuerte que suena la música
    boolean marcado;    // contiene una marca tuya
    String tr;          // transición de entrada, o null
}
List<Trozo> plan;
```

## 4. Qué pasa al pulsar un botón

Ejemplo: pulsas **Otro intento**.

1. `montaje.js`: el botón llama a `monta()`, que hace `envia("montar", {})`.
2. `base.js`: `envia` manda una petición `POST /api/montar` y espera la respuesta.
3. `servidor.py`: `do_POST` ve que la dirección es `/api/montar` y llama a `api_montar`.
4. `proyecto.py`: `nuevo_intento()` pide el reparto a `reparto.montar()` y después pone las
   transiciones. El resultado queda en `self.plan`.
5. `servidor.py`: como `api_montar` no devuelve nada, guarda el proyecto en
   `.montaje/estado.json` y contesta con todo el estado (`vista()`).
6. `base.js`: guarda la respuesta en la variable `estado` y llama a `pinta()`.
7. `montaje.js`: `pintaMontaje()` dibuja la tira de trozos nueva.

Casi todos los botones siguen este mismo camino. Para seguir cualquiera, busca su `id` en
`index.html` y después ese mismo `id` en la carpeta `js`.

**¿Y lo que tarda?** Exportar o bajar una canción dura demasiado para dejar la página esperando.
Python lo hace en otro hilo (`en_segundo_plano`) y contesta enseguida. La página pregunta el
estado cada segundo (`consultaEstado`, en `inicio.js`), y así avanza la barra de progreso.

## 5. Cómo se decide el montaje

Con el ritmo "medios" y una canción a 120 golpes por minuto (medio segundo por golpe):

**Paso 1. Encontrar los golpes** (`musica.analizar_musica`). Sale una lista de segundos:
`0.5, 1.0, 1.5, 2.0...`

**Paso 2. Hacer los huecos** (`musica.crear_huecos`). Agrupa los golpes según lo fuerte que suene
la música. "medios" es `[16, 8, 8]`: 16 golpes en las partes suaves, 8 en las medias y 8 en las
fuertes. Quedan huecos de unos 8 y 4 segundos.

**Paso 3. Rellenar los huecos** (`reparto.repartir`):

- Junta tus marcas cercanas en zonas. Tres marcas en los segundos 20, 20,5 y 21 son **una** zona
  con tres marcas: sale una sola vez, pero con más preferencia.
- Pone las zonas en los huecos, al azar o en el orden del día. Procura que no salga el mismo clip
  dos veces seguidas y guarda las zonas con más marcas para las partes fuertes.
- Si sobran huecos, los llena con vídeo sin marcar que esté libre.
- Cada tramo usado se tacha en `libre`, y por eso nunca se repite.

**Paso 4. Transiciones** (`transiciones.poner_transiciones`). Las pone en los cortes donde más
cambia la fuerza de la música.

Si no hay vídeo para toda la canción, `montar()` prueba con un vídeo un poco más corto, las veces
que haga falta. Prefiere acabar antes que repetir.

## 6. Cómo se crea el vídeo

`exportar.py` fabrica piezas y luego las pega:

```
trozo 1 | trozo 2 | transición | trozo 3 | ...  ->  se pegan  ->  + canción  ->  montaje_1.mp4
```

Cada pieza es una orden de FFmpeg. Esta, simplificada, corta 4 segundos de un clip a partir del 14,5:

```bash
ffmpeg -ss 14.5 -t 4 -i GX010042.MP4 -an trozo.mp4
```

Dos detalles que evitan problemas:

- **Se cuenta en fotogramas, no en segundos.** Si cada trozo se desviara una centésima, al final de
  la canción los cortes ya no caerían en el golpe.
- **La transición se centra en el corte.** Una de 0,6 s empieza 0,3 s antes del golpe y acaba 0,3 s
  después, así que el momento central coincide con la música.

La vista previa no usa nada de esto: `animar()`, en `montaje.js`, imita el resultado con dos vídeos
que se turnan y efectos de CSS. Por eso es inmediata.

## 7. Python para quien sabe Java

| Python | Java | Ejemplo en el programa |
|---|---|---|
| `None` | `null` | `reparto.py` |
| `self.plan` | `this.plan` | `proyecto.py` |
| `def __init__(self, x):` | El constructor | `Proyecto` |
| `[1, 2, 3]` | `List` | `RITMOS` |
| `{"a": 1}` | `Map` | Cada trozo del plan |
| `{"a", "b"}` | `Set` | `EXT_VIDEO` |
| `(c, t)` | Un `record` sin nombres | Las zonas de `reparto.py` |
| `d.get("tr", "")` | `d.getOrDefault("tr", "")` | `proyecto.py` |
| `x if cond else y` | `cond ? x : y` | `musica.py` |
| `f"clip {n}"` | `"clip " + n` | Por todas partes |
| `lambda h: h["fin"]` | `h -> h.fin` | `reparto.py` |
| `with cerrojo:` | `synchronized (cerrojo) { }` | `exportar.py` |
| `with open(...) as f:` | `try (var f = ...) { }` | `youtube.py` |
| `raise` / `except` | `throw` / `catch` | Por todas partes |
| `pass` | `{ }` vacío | `sistema.py` |

En Python no hay llaves: **los espacios del principio de la línea marcan qué va dentro de qué**.

Lo que más extraña al principio son las listas escritas en una línea:

```python
listos = [c["nombre"] for c in clips if c["estado"] == "listo"]
```

```java
List<String> listos = clips.stream()
    .filter(c -> c.estado.equals("listo"))
    .map(c -> c.nombre)
    .toList();
```

Se lee de fuera hacia dentro: *dame el nombre, de cada clip, si está listo.*

Otras formas que verás a menudo:

```python
lista[-1]          # el último elemento
lista[2:5]         # los elementos 2, 3 y 4
lista[::-1]        # la lista al revés
a, b = 1, 2        # dos variables a la vez
for i, c in enumerate(clips):        # el índice y el elemento
for a, b in zip(plan, plan[1:]):     # cada trozo junto con el siguiente
{**trozo, "t": 3}  # copia de un diccionario cambiando un valor
```

## 8. JavaScript para quien sabe Java

Se llama parecido, pero es otro lenguaje. Lo básico para leer la carpeta `js`:

| JavaScript | Java |
|---|---|
| `const x = 1` / `let x = 1` | `final var x = 1` / `var x = 1` |
| `(a) => a * 2` | `a -> a * 2` |
| `lista.filter(...).map(...)` | `lista.stream().filter(...).map(...)` |
| `` `Trozo ${n}` `` | `"Trozo " + n` |
| `boton.onclick = () => ...` | `boton.addActionListener(e -> ...)` |
| `await envia(...)` | `envia(...).join()`, pero sin congelar la pantalla |

El HTML son los elementos, el CSS su aspecto y el JavaScript lo que hacen. `$("#montar")` busca el
elemento que en `index.html` tiene `id="montar"`.

En estos archivos hay muchos nombres de una letra. Los más repetidos: `p` es el plan, `h` un trozo
(hueco), `c` un clip, `v` un vídeo, `t` un tiempo en segundos, `e` un evento y `g` un golpe o el
lienzo donde se dibuja.

## 9. Cambios para practicar

Antes de empezar, haz una copia de la carpeta o un `git commit`: así siempre puedes volver atrás.

Para ver un cambio en los archivos de `web/`, recarga la página con F5. Para uno en los `.py`, pulsa
"Cerrar programa" y vuelve a abrirlo.

### Fácil: otro título de partida

En `config.py`, cambia `"titulo"` dentro de `CABECERA`. Solo afecta a los proyectos nuevos, porque
los demás ya tienen el suyo guardado.

### Medio: un ritmo nuevo

1. En `config.py`, añade una línea a `RITMOS`:

   ```python
   "contraste": [16, 8, 2],
   ```

2. En `web/index.html` busca `value="muy_cortos"`. Sale dos veces, porque ese desplegable está en
   dos pantallas. Debajo de cada una añade:

   ```html
   <option value="contraste">Con contraste</option>
   ```

3. Pasa las pruebas: comprueban todos los ritmos, así que el tuyo también.

### Más difícil: una transición nueva

FFmpeg trae [muchas hechas](https://trac.ffmpeg.org/wiki/Xfade). Por ejemplo, `wipeleft`, en la que
la imagen nueva tapa a la otra como una cortina:

1. En `config.py`, en `TRANSICIONES`: `"cortina": ("wipeleft", 0.5),`
2. Ahí mismo, añade `"cortina"` a la lista `"energia"` de `ESTILOS`, para que también salga sola.
3. En `montaje.js`, en `TRANSICIONES`: `cortina: ["Cortina", 0.5],`
4. En `montaje.js`, al final de la función `efecto`, imítala para la vista previa:

   ```js
   else if (tr == "cortina") b.clipPath = `inset(0 0 0 ${100 - 100 * q}%)`;
   ```

Este ejemplo enseña el precio de la vista previa inmediata: cada efecto existe dos veces, en FFmpeg
para el vídeo final y en CSS para verlo al momento.

### Pasar las pruebas

Después de cualquier cambio, desde la carpeta del proyecto:

```bash
python3 -m unittest discover tests -v
```

Usan vídeos y canciones inventados, nunca los tuyos. Si una falla, su nombre dice qué se ha roto.

## 10. Si algo falla

- **Abre el programa desde la terminal**, no desde el menú:
  `python3 ~/Programas/ActionBeat/actionbeat.py`. Los errores inesperados de Python salen ahí.
- **Si la página no responde bien**, pulsa F12 en el navegador y mira la pestaña *Consola*. En la
  pestaña *Red* se ve cada petición a `/api/...` y lo que contestó Python.
- **Si no baja una canción**, mira `.montaje/descarga.log` en la carpeta de los vídeos. Las carpetas
  que empiezan por punto están ocultas: Ctrl+H en el explorador de archivos las enseña.
- **Para mirar un valor por dentro**, escribe `print(plan)` en Python (sale en la terminal) o
  `console.log(estado.plan)` en JavaScript (sale en la Consola), como un `System.out.println`.
