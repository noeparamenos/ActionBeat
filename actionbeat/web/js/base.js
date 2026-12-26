/* Lo que usan todas las pantallas.

   Cómo funciona la página: la variable "estado" es una copia de lo que sabe el servidor (la crea
   Proyecto.vista(), en proyecto.py). Todo sigue siempre el mismo camino:

     1. pulsas un botón
     2. envia("accion", datos) se lo manda al servidor
     3. el servidor contesta con el estado nuevo
     4. pinta() vuelve a dibujar la pantalla con ese estado

   Los archivos se cargan en el orden de index.html y comparten variables y funciones entre sí.

   Para leerlo viniendo de Java:
     const / let         variable que no se reasigna (final) / variable normal
     (a, b) => a + b     función flecha, como las lambdas de Java
     `Hola ${nombre}`    texto con valores dentro
     a ?? b              a, salvo que sea null o undefined; entonces b
     a ? b : c           igual que en Java
     +texto              convierte un texto en número
     [...lista]          copia de la lista; dentro de otra, mete sus elementos sueltos */

// $("#montar") busca en la página el elemento con id="montar"; $(".caja"), el primero con esa
// clase. 'audio' es la canción y 'visor' el vídeo del paso 2.
const $ = (q) => document.querySelector(q),
  audio = $("#audio"),
  visor = $("#visor");
// paso: pantalla abierta, de 1 a 4. clipActual y trozoActual: lo que tienes seleccionado.
// historial: montajes anteriores, para Deshacer. rechazos: trozos que no has querido.
// trozoQueEliges: el trozo para el que buscas imagen con "Elegir yo" (-1: ninguno).
// inicioDescarte: dónde empezaste a descartar. firma: ver pintaClips(), en clips.js.
let cerrado = false,
  estado = null,
  paso = 1,
  clipActual = 0,
  trozoActual = -1,
  historial = [],
  rechazos = {},
  trozoQueEliges = -1,
  inicioDescarte = null,
  firma = "",
  montando = false;
// Segundos a minutos: 83 -> "1:23"
const mmss = (s) => {
  s = Math.max(0, s || 0);
  return Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
};
// El mensaje que sale abajo durante 3,5 segundos
function aviso(t) {
  const a = $("#aviso");
  a.textContent = t;
  a.style.display = "block";
  clearTimeout(aviso.t);
  aviso.t = setTimeout(() => (a.style.display = "none"), 3500);
}
// Habla con el servidor. Con datos hace un POST; sin datos, un GET.
// "await" espera la respuesta sin congelar la página, y solo se puede usar dentro de una función
// "async". Se parece a CompletableFuture en Java, pero se lee como código normal.
async function api(r, d) {
  const x = await fetch(
    "/api/" + r,
    d
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }
      : {},
  );
  const j = await x.json();
  if (!x.ok) throw Error(j.error);
  return j;
}
// Manda un cambio, recibe el estado nuevo y repinta. Devuelve si ha ido bien.
async function envia(r, d) {
  try {
    estado = await api(r, d);
    pinta();
    return true;
  } catch (e) {
    aviso(e.message);
    return false;
  }
}
// filter se queda con los que cumplen la condición, como stream().filter() en Java
const listos = () => estado.clips.filter((c) => c.estado == "listo");

// Cambia de pantalla: enseña una <section> y esconde las demás
function irA(n) {
  paso = n;
  for (const i of [1, 2, 3, 4]) $("#paso" + i).hidden = i != n;
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.setAttribute("aria-current", b.dataset.p == n));
  audio.pause();
  visor.pause();
  videos.forEach((v) => v.pause());
  if (n != 2) trozoQueEliges = -1;
  firma = "";
  pinta();
}
// Los cuatro botones de arriba. data-p del HTML se lee aquí como dataset.p.
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => irA(+b.dataset.p)));

// Dibuja la pantalla actual a partir de 'estado'. Se puede llamar las veces que haga falta.
function pinta() {
  const n = estado.clips.length,
    ok = listos().length,
    mal = estado.clips.filter((c) => c.estado == "error").length;
  $("#info").textContent =
    ok + mal < n
      ? `Preparando clips: ${ok + mal} de ${n}`
      : `${ok} clips listos` + (mal ? `, ${mal} con error` : "");
  // La canción solo se carga si ha cambiado; si no, volvería a empezar cada vez
  const s = estado.canciones.indexOf(estado.cancion),
    u = "/cancion/" + s;
  if (estado.musica && audio.dataset.u != u) {
    audio.dataset.u = u;
    audio.src = u;
  }
  document.querySelectorAll(".ritmo").forEach((x) => (x.value = estado.ritmo));
  $("#orden").value = estado.orden;
  $("#final").value = estado.final;
  $("#estiloTrans").value = estado.trans;
  $("#cuantasTrans").value = estado.cuantas;
  $("#cuantasTrans").disabled = estado.trans == "ninguna";
  if (paso == 1) pintaMusica();
  if (paso == 2) pintaClips();
  if (paso == 4) pintaMontaje();
  if (paso == 3) pintaCabecera();
}

$("#cerrar").onclick = async () => {
  try {
    await api("cerrar", {});
  } catch (e) {
    return aviso(e.message);
  }
  for (const m of document.querySelectorAll("audio,video")) m.pause();
  cerrado = true;
  const m = $("main"),
    h = document.createElement("h2"),
    q = document.createElement("p");
  h.textContent = "Programa cerrado";
  q.className = "sub";
  q.textContent = "Tus marcas y tu montaje están guardados. Ya puedes cerrar esta pestaña.";
  document.querySelectorAll("section").forEach((x) => (x.hidden = true));
  $("nav").hidden = true;
  $("#cerrar").hidden = true;
  $("#info").textContent = "";
  m.append(h, q);
};
