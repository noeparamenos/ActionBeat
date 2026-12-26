/* Teclado y arranque. Se carga el último, cuando ya existen todas las funciones. */

// Atajos de teclado. No se usan mientras escribes en un campo de texto.
addEventListener("keydown", (e) => {
  if (
    !estado ||
    (["SELECT", "INPUT", "TEXTAREA"].includes(e.target.tagName) && e.target.type != "checkbox")
  )
    return;
  const k = e.key.toLowerCase();
  let hecho = true;
  if (e.ctrlKey || e.metaKey) {
    if (k == "z" && paso == 4) deshaz();
    else return;
  } else if (k == " ") {
    if (paso != 3)
      $(paso == 1 ? "#reproducirCancion" : paso == 2 ? "#reproducirClip" : "#reproducir").click();
    else hecho = false;
  } else if (paso == 1 && estado.musica && k == "i") $("#empezarAqui").click();
  else if (paso == 1 && estado.musica && k == "o") $("#terminarAqui").click();
  else if (paso == 2 && k == "m") marca();
  else if (paso == 2 && k == "i") recorta(false);
  else if (paso == 2 && k == "o") recorta(true);
  else if (paso == 2 && k == "r") $("#girar").click();
  else if (paso == 2 && k == "x") descarta();
  else if (paso == 2 && k == "z") quita();
  else if (paso == 2 && k == "arrowright") visor.currentTime += 2;
  else if (paso == 2 && k == "arrowleft") visor.currentTime = Math.max(0, visor.currentTime - 2);
  else if (paso == 2 && (k == "arrowdown" || k == "arrowup")) {
    const l = listos(),
      i = l.findIndex((c) => c.i == clipActual) + (k == "arrowdown" ? 1 : -1);
    if (l[i]) abre(l[i].i);
  } else hecho = false;
  // Que el navegador no haga además lo suyo; con el espacio, bajar la página
  if (hecho) e.preventDefault();
});
addEventListener("resize", () => estado && paso == 1 && dibuja());
// Pregunta al servidor cada segundo cómo va todo: clips preparados, descarga, exportación.
// La primera vez, además, arranca la página. Solo repinta si ha cambiado algo de lo que avanza
// por su cuenta, para no molestarte mientras editas.
async function consultaEstado() {
  if (cerrado) return;
  try {
    const n = await api("estado");
    if (estado) {
      const cambio =
        tirador < 0 &&
        JSON.stringify([
          n.musica && [n.musica.bpm, n.musica.fase],
          n.clips.map((c) => c.estado),
          n.export,
          n.cancion,
          n.canciones,
          n.descarga,
        ]) !=
          JSON.stringify([
            estado.musica && [estado.musica.bpm, estado.musica.fase],
            estado.clips.map((c) => c.estado),
            estado.export,
            estado.cancion,
            estado.canciones,
            estado.descarga,
          ]);
      if (cambio) {
        if (n.cancion != estado.cancion) {
          estado.plan = n.plan;
          estado.cabecera_fin = n.cabecera_fin;
          historial = [];
          trozoActual = -1;
          $("#enlaceYoutube").value = "";
          aviso("Canción lista: " + n.cancion);
        }
        // Se copia dato a dato: sustituir el estado entero podría pisar un cambio tuyo que todavía
        // está de camino al servidor
        estado.cancion = n.cancion;
        estado.canciones = n.canciones;
        estado.descarga = n.descarga;
        estado.musica = n.musica;
        estado.parte = n.parte;
        estado.cortes = n.cortes;
        estado.error_musica = n.error_musica;
        estado.export = n.export;
        estado.clips.forEach((c, i) => {
          for (const k of ["estado", "error", "dur", "pie"]) c[k] = n.clips[i][k];
        });
        pinta();
      }
    } else {
      estado = n;
      irA(1);
      animar();
    }
  } catch {
    if (estado) $("#info").textContent = "El programa está cerrado. Vuelve a abrirlo.";
  }
  // Otra vez dentro de un segundo (1000 milisegundos)
  setTimeout(consultaEstado, 1000);
}
consultaEstado();
