/* Paso 2: ver los clips, recortarlos y marcar momentos.

   De cada clip se guardan dos listas, en segundos del vídeo:
     marcas     [12.4, 13.1, 40.2]     tus buenos momentos
     descartes  [[0, 3.5], [50, 58]]   partes que no se pueden usar; recortar es descartar una punta */

/* El giro se ve al momento con CSS; FFmpeg lo aplica de verdad al exportar */
function orienta(v, c) {
  v.style.setProperty("--g", c.giro + "deg");
  v.classList.toggle("lado", c.giro % 180 != 0);
  v.classList.toggle("llena", c.pie == (c.giro % 180 != 0));
}
// 90 grados más cada vez; el % 360 hace que después de 270 vuelva a 0
const gira = (i) => envia("girar", { clip: i, giro: (estado.clips[i].giro + 90) % 360 });
// Dirección de una miniatura; d son décimas de segundo
const mini = (c, d) => `/mini/${c.i}/${d}/${c.giro}`;
// Selecciona un clip y, si se indica, lo pone en el segundo t
function abre(i, t) {
  clipActual = i;
  inicioDescarte = null;
  const c = estado.clips[i];
  if (c.estado != "listo") return pinta();
  const u = "/clip/" + i;
  if (visor.dataset.u != u) {
    visor.dataset.u = u;
    visor.src = u;
  }
  if (t != null) visor.currentTime = t;
  pinta();
}
// Dibuja la lista y los botones. Rehacer la lista entera cada vez la haría parpadear, así que
// se guarda una "firma": un texto con todo lo que se ve. Si no ha cambiado, no se toca.
function pintaClips() {
  const f = JSON.stringify([estado.clips, clipActual, estado.plan.map((h) => h.clip)]);
  if (f != firma) {
    firma = f;
    const y = $("#lista").scrollTop;
    $("#lista").replaceChildren(
      // map convierte cada clip en un botón, como stream().map() en Java
      ...estado.clips.map((c) => {
        const b = document.createElement("button");
        b.className = "clip" + (c.i == clipActual ? " sel" : "");
        const im = new Image();
        im.alt = "";
        if (c.estado == "listo") im.src = mini(c, Math.round(c.dur * 3));
        const d = document.createElement("div"),
          n = document.createElement("b"),
          s = document.createElement("small");
        n.textContent = c.nombre;
        s.textContent =
          c.estado == "listo"
            ? mmss(c.dur) +
              (c.marcas.length ? ` · ${c.marcas.length} ★` : "") +
              (estado.plan.length
                ? ` · ${estado.plan.filter((h) => h.clip == c.i).length || "nada"} en el montaje`
                : "") +
              (c.descartes.some((x) => x[1] - x[0] >= c.dur - 0.2) ? " · descartado" : "")
            : c.estado == "error"
              ? "No se pudo leer: " + c.error
              : c.estado == "preparando"
                ? "Preparando…"
                : "En espera";
        if (c.estado == "error") s.className = "err";
        d.append(n, s);
        b.append(im, d);
        b.onclick = () => abre(c.i);
        return b;
      }),
    );
    $("#lista").scrollTop = y;
  }
  const c = estado.clips[clipActual];
  if (c.estado == "listo" && !visor.dataset.u) return abre(clipActual);
  orienta(visor, c);
  // Aviso azul de "Elegir yo", cuando vienes desde un trozo del montaje
  $("#eligiendo").hidden = trozoQueEliges < 0;
  if (trozoQueEliges >= 0) {
    const e = $("#eligiendo");
    e.textContent = `Busca el inicio que quieras para el trozo ${trozoQueEliges + 1} (${(estado.plan[trozoQueEliges].fin - estado.plan[trozoQueEliges].ini).toFixed(1)} s). `;
    const b = document.createElement("button");
    b.textContent = "Usar desde aquí";
    b.onclick = usa;
    const k = document.createElement("button");
    k.textContent = "Cancelar";
    k.onclick = () => irA(4);
    e.append(b, " ", k);
  }
  $("#descartarTramo").firstChild.textContent =
    inicioDescarte == null ? "Descartar desde aquí" : "Descartar hasta aquí";
  $("#quitarRecortes").disabled = !c.descartes.length;
  $("#descartarClip").textContent = c.descartes.some((x) => x[1] - x[0] >= c.dur - 0.2)
    ? "Recuperar clip"
    : "Descartar clip entero";
  pintaBarra();
}
// La barra de debajo del vídeo: lo usado, lo descartado, las marcas y la posición. Todo se coloca
// en porcentaje, así vale para cualquier ancho de pantalla.
function pintaBarra() {
  const c = estado.clips[clipActual];
  if (!c.dur) return;
  const p = (t) => (t / c.dur) * 100 + "%",
    h = [];
  const add = (k, a, b) => {
    const i = document.createElement("i");
    i.className = k;
    i.style.left = p(a);
    if (b != null) i.style.width = p(b - a);
    h.push(i);
  };
  estado.plan
    .filter((x) => x.clip == clipActual)
    .forEach((x) => add("usado", x.t, x.t + x.fin - x.ini));
  c.descartes.forEach((x) => add("descarte", x[0], x[1]));
  if (inicioDescarte != null)
    add(
      "descarte",
      Math.min(inicioDescarte, visor.currentTime),
      Math.max(inicioDescarte, visor.currentTime),
    );
  c.marcas.forEach((t) => add("marca", t));
  add("posicion", visor.currentTime);
  $("#barraClip").replaceChildren(...h);
  $("#tiempoClip").textContent = mmss(visor.currentTime) + " de " + mmss(c.dur);
}
// Manda al servidor las marcas y descartes del clip abierto
const guardaClip = () => {
  const c = estado.clips[clipActual];
  return envia("marcas", { clip: clipActual, marcas: c.marcas, descartes: c.descartes });
};
// Botón Marcar momento (M)
function marca() {
  const c = estado.clips[clipActual];
  if (c.estado != "listo") return;
  c.marcas.push(+visor.currentTime.toFixed(2));
  aviso("Momento marcado en " + mmss(visor.currentTime));
  guardaClip();
}
// Botón Descartar (X): la primera vez apunta dónde empieza y la segunda, dónde acaba
function descarta() {
  const c = estado.clips[clipActual],
    t = visor.currentTime;
  if (inicioDescarte == null) inicioDescarte = t;
  else {
    const a = Math.min(inicioDescarte, t),
      b = Math.max(inicioDescarte, t);
    inicioDescarte = null;
    if (b - a > 0.1) c.descartes.push([a, b]);
  }
  guardaClip();
}
/* Recortar es descartar desde el principio hasta aquí, o desde aquí hasta el final */
function recorta(final) {
  const c = estado.clips[clipActual],
    t = +visor.currentTime.toFixed(2);
  if (c.estado != "listo") return;
  // Los demás descartes se conservan, quitándoles lo que ya cubre el recorte nuevo
  const otros = c.descartes
    .filter((x) => (final ? x[1] < c.dur - 0.2 : x[0] > 0.05))
    .map((x) => (final ? [x[0], Math.min(x[1], t)] : [Math.max(x[0], t), x[1]]))
    .filter((x) => x[1] - x[0] > 0.05);
  c.descartes = [
    ...otros,
    ...(final ? (t < c.dur - 0.2 ? [[t, c.dur]] : []) : t > 0.05 ? [[0, t]] : []),
  ].sort((a, b) => a[0] - b[0]);
  inicioDescarte = null;
  aviso(final ? "El clip termina en " + mmss(t) : "El clip empieza en " + mmss(t));
  guardaClip();
}
$("#recortaInicio").onclick = () => recorta(false);
$("#recortaFinal").onclick = () => recorta(true);
$("#quitarRecortes").onclick = () => {
  estado.clips[clipActual].descartes = [];
  inicioDescarte = null;
  guardaClip();
};
$("#girar").onclick = () => gira(clipActual);
$("#marcar").onclick = marca;
$("#descartarTramo").onclick = descarta;
$("#reproducirClip").onclick = () => (visor.paused ? visor.play() : visor.pause());
$("#descartarClip").onclick = () => {
  const c = estado.clips[clipActual];
  c.descartes = c.descartes.some((x) => x[1] - x[0] >= c.dur - 0.2) ? [] : [[0, c.dur]];
  inicioDescarte = null;
  guardaClip();
};
// Botón Borrar la última marca (Z): quita la anterior al punto en el que estás
const quita = () => {
  const c = estado.clips[clipActual];
  if (!c.marcas.length) return aviso("Este clip no tiene marcas");
  let k = 0;
  c.marcas.forEach((t, i) => {
    if (t <= visor.currentTime + 0.05) k = i;
  });
  c.marcas.splice(k, 1);
  guardaClip();
};
$("#quitarMarca").onclick = quita;
$("#quitarMarca").firstChild.textContent = "Quitar marca";
$("#barraClip").onclick = (e) => {
  const r = $("#barraClip").getBoundingClientRect();
  visor.currentTime = ((e.clientX - r.left) / r.width) * estado.clips[clipActual].dur;
};
visor.onplay = visor.onpause = () =>
  ($("#reproducirClip").firstChild.textContent = visor.paused ? "Reproducir" : "Pausa");
// Botón Usar desde aquí: pone en el trozo del montaje la imagen que has buscado
async function usa() {
  const n = trozoQueEliges;
  await cambia((p) => {
    p[n].clip = clipActual;
    p[n].t = visor.currentTime;
    delete p[n].marcado;
  });
  trozoActual = n;
  irA(4);
  salta(estado.plan[n].ini);
}
