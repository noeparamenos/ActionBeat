/* Paso 1: la canción, sus golpes y la parte que se usa. */

// Pone al día esta pantalla. La llama pinta(), en base.js.
function pintaMusica() {
  if ($("#cancion").options.length != estado.canciones.length)
    $("#cancion").replaceChildren(...estado.canciones.map((c) => new Option(c, c)));
  $("#cancion").value = estado.cancion;
  pintaYt();
  $("#errorMusica").textContent = estado.error_musica;
  const j = estado.musica && estado.musica.ajuste;
  if (j && document.activeElement != $("#ajusteFino")) $("#ajusteFino").value = j.ms;
  dibuja();
}
/* Canción desde un enlace: se ve abierto si la carpeta no tiene música */
let sinMusica = null;
function pintaYt() {
  const d = estado.descarga,
    no = !estado.canciones.length,
    s = $("#estadoDescarga");
  $("#desdeYoutube summary").textContent = no
    ? "En la carpeta no hay ninguna canción. Pega un enlace de YouTube para bajarla:"
    : "Añadir otra canción desde un enlace de YouTube";
  // Solo se abre o se cierra cuando cambia, para no pelearse contigo si lo abres tú
  if (no != sinMusica) {
    sinMusica = no;
    $("#desdeYoutube").open = no;
  }
  $("#conCancion").hidden = no;
  $("#descargarCancion").disabled = d.estado == "bajando";
  s.className = d.estado == "error" ? "err" : "";
  s.textContent =
    d.estado == "bajando"
      ? d.pct < 90
        ? `Bajando… ${d.pct} %`
        : "Convirtiendo a MP3…"
      : d.estado == "error"
        ? d.error
        : "";
}
$("#descargarCancion").onclick = () => {
  const v = $("#enlaceYoutube").value.trim();
  if (!v) return aviso("Pega primero el enlace");
  envia("bajar", { enlace: v });
};
$("#enlaceYoutube").onkeydown = (e) => {
  if (e.key == "Enter") $("#descargarCancion").click();
};
// Dibuja la onda en el <canvas>, que es un lienzo donde se pintan rectángulos y textos, como
// Graphics2D en Java. Por orden: la onda, los golpes, los cortes, lo que queda fuera y el cursor.
// "(t / m.dur) * w" pasa de segundos de la canción a píxeles del lienzo.
function dibuja() {
  const c = $("#onda"),
    w = (c.width = c.clientWidth * devicePixelRatio),
    h = (c.height = c.clientHeight * devicePixelRatio),
    g = c.getContext("2d"),
    m = estado.musica;
  if (!m) {
    g.fillStyle = "#a3b3c2";
    g.font = 16 * devicePixelRatio + "px sans-serif";
    g.fillText("Escuchando la canción…", 20, h / 2);
    $("#tiempoCancion").textContent = "";
    return;
  }
  g.fillStyle = "#4c6f8a";
  m.onda.forEach((v, i) =>
    g.fillRect(
      (i * w) / m.onda.length,
      h / 2 - v * h * 0.44,
      w / m.onda.length + 0.5,
      v * h * 0.88,
    ),
  );
  // Una raya por golpe: la más alta, donde empieza una frase (16 golpes); la mediana, en cada
  // compás (4). El doble % 16 evita que el resto salga negativo.
  g.fillStyle = "#ffffff40";
  m.golpes.forEach((t, i) => {
    const f = (((i - m.fase) % 16) + 16) % 16,
      z = f == 0 ? 0.24 : f % 4 == 0 ? 0.17 : 0.09;
    g.fillStyle = f == 0 ? "#ffffffb0" : "#ffffff50";
    g.fillRect((t / m.dur) * w, h * (1 - z), 1, h * z);
  });
  // Rayas naranjas: dónde corta el vídeo
  g.fillStyle = "#ff9d3c";
  for (const t of estado.cortes || []) g.fillRect((t / m.dur) * w, 0, devicePixelRatio, h);
  const [pa, pb] = estado.parte.map((t) => (t / m.dur) * w),
    z = devicePixelRatio;
  // Lo que queda fuera de la parte elegida, oscurecido, y los dos tiradores azules
  g.fillStyle = "#10161dcc";
  g.fillRect(0, 0, pa, h);
  g.fillRect(pb, 0, w - pb, h);
  g.fillStyle = "#5cc8ff";
  for (const [x, d] of [
    [pa, 1],
    [pb, -1],
  ]) {
    g.fillRect(d > 0 ? x : x - 3 * z, 0, 3 * z, h);
    g.fillRect(d > 0 ? x : x - 11 * z, h / 2 - 20 * z, 11 * z, 40 * z);
  }
  $("#textoParte").textContent =
    `Se usa de ${mmss(estado.parte[0])} a ${mmss(estado.parte[1])} (${mmss(estado.parte[1] - estado.parte[0])})`;
  // Por dónde va la canción
  g.fillStyle = "#fff";
  g.fillRect((audio.currentTime / m.dur) * w, 0, 2 * devicePixelRatio, h);
  $("#tiempoCancion").textContent =
    `${mmss(audio.currentTime)} de ${mmss(m.dur)} · ${Math.round(m.bpm)} golpes por minuto`;
}
/* Correcciones del ritmo: mueven todos los cortes a la vez */
async function ajusta(golpes, ms) {
  const a = estado.musica.ajuste;
  if (
    (await envia("ajuste", { golpes: a.golpes + golpes, ms: ms == null ? a.ms : ms })) &&
    estado.plan.length
  )
    await monta();
}
// onclick guarda la función que se ejecuta al pulsar, como addActionListener en Swing
$("#cortesAntes").onclick = () => ajusta(-1);
$("#cortesDespues").onclick = () => ajusta(1);
$("#ajusteFino").onchange = (e) => ajusta(0, +e.target.value || 0);
/* Clic en cada golpe, más agudo donde empieza la frase. Se programa con antelación para que suene exacto. */
let contextoAudio = null,
  ultimoClic = -1;
function suenaClics() {
  if (!$("#oirGolpes").checked || audio.paused || !estado.musica) {
    ultimoClic = audio.currentTime;
    return;
  }
  contextoAudio = contextoAudio || new AudioContext();
  const t = audio.currentTime,
    m = estado.musica;
  if (ultimoClic < t - 0.3 || ultimoClic > t + 0.3) ultimoClic = t;
  m.golpes.forEach((g, i) => {
    if (g > ultimoClic && g <= t + 0.12) {
      const f = (((i - m.fase) % 16) + 16) % 16,
        // Un pitido corto: un oscilador (el tono) y un volumen que baja rápido
        o = contextoAudio.createOscillator(),
        v = contextoAudio.createGain(),
        z = contextoAudio.currentTime + Math.max(0, g - t);
      o.frequency.value = f == 0 ? 1760 : f % 4 == 0 ? 1320 : 880;
      v.gain.setValueAtTime(f % 4 ? 0.25 : 0.5, z);
      v.gain.exponentialRampToValueAtTime(0.001, z + 0.06);
      o.connect(v).connect(contextoAudio.destination);
      o.start(z);
      o.stop(z + 0.07);
    }
  });
  ultimoClic = t + 0.12;
}
/* Tiradores: arrastrar cambia el principio o el final; un clic en otro sitio solo mueve la reproducción */
let tirador = -1,
  solo = false;
const onda = $("#onda"),
  // El segundo de la canción que hay bajo el ratón
  seg = (e) => Math.max(0, Math.min(1, e.offsetX / onda.clientWidth)) * estado.musica.dur;
// Qué tirador se está tocando: 0 el de inicio, 1 el de final, -1 ninguno
const toca = (e) => {
  const d = estado.parte.map((t) =>
    Math.abs((t / estado.musica.dur) * onda.clientWidth - e.offsetX),
  );
  const i = d[0] < d[1] ? 0 : 1;
  return d[i] < 14 ? i : -1;
};
onda.onpointerdown = (e) => {
  if (!estado.musica) return;
  tirador = toca(e);
  if (tirador < 0) {
    solo = false;
    audio.currentTime = seg(e);
    dibuja();
  } else onda.setPointerCapture(e.pointerId);
};
onda.onpointermove = (e) => {
  if (!estado.musica) return;
  if (tirador < 0) {
    onda.style.cursor = toca(e) < 0 ? "pointer" : "ew-resize";
    return;
  }
  const t = seg(e);
  estado.parte[tirador] = tirador
    ? Math.max(t, estado.parte[0] + 8)
    : Math.min(t, estado.parte[1] - 8);
  dibuja();
};
onda.onpointerup = onda.onpointercancel = () => {
  if (tirador < 0) return;
  tirador = -1;
  parte(...estado.parte);
};
// Guarda la parte elegida. Si el servidor no la acepta, se recupera la de antes.
async function parte(a, b) {
  const ok = await envia("parte", { desde: a, hasta: b });
  if (!ok) {
    estado.parte = (await api("estado")).parte;
    pinta();
  } else if (estado.plan.length) await monta();
}
$("#empezarAqui").onclick = () => parte(audio.currentTime, estado.parte[1]);
$("#terminarAqui").onclick = () => parte(estado.parte[0], audio.currentTime);
$("#cancionEntera").onclick = () => parte(0, estado.musica.dur);
$("#oirParte").onclick = () => {
  solo = true;
  audio.currentTime = estado.parte[0];
  audio.play();
};
$("#reproducirCancion").onclick = () => {
  solo = false;
  audio.paused ? audio.play() : audio.pause();
};
$("#cancion").onchange = (e) => {
  historial = [];
  trozoActual = -1;
  envia("config", { cancion: e.target.value });
};
// El desplegable del ritmo está en dos pantallas; por eso es una clase y no un id
document.querySelectorAll(".ritmo").forEach(
  (x) =>
    (x.onchange = async (e) => {
      if ((await envia("config", { ritmo: e.target.value })) && estado.plan.length) monta();
      e.target.blur();
    }),
);
// Cambia el final del vídeo y reproduce los últimos segundos para que lo veas
async function cambiaFinal(v) {
  if ((await envia("config", { final: v })) && estado.plan.length) {
    editor();
    salta(Math.max(estado.plan[0].ini, estado.plan[estado.plan.length - 1].fin - 4));
    audio.play();
  }
}
$("#final").onchange = (e) => {
  cambiaFinal(e.target.value);
  e.target.blur();
};
// Al cambiar las transiciones, el montaje anterior queda en el historial
for (const q of ["#estiloTrans", "#cuantasTrans"])
  $(q).onchange = async (e) => {
    const a = JSON.stringify(estado.plan);
    if (
      (await envia("transiciones", {
        trans: $("#estiloTrans").value,
        cuantas: $("#cuantasTrans").value,
      })) &&
      estado.plan.length
    ) {
      historial.push(a);
      const i = estado.plan.findIndex((h) => h.tr);
      pinta();
      if (i > 0) {
        salta(Math.max(estado.plan[0].ini, estado.plan[i].ini - 2));
        aviso("Dale a Reproducir: estás justo antes de una transición.");
      }
    }
    e.target.blur();
  };
$("#orden").onchange = async (e) => {
  if ((await envia("config", { orden: e.target.value })) && estado.plan.length) monta();
  e.target.blur();
};
$("#irAClips").onclick = () => irA(2);
audio.onplay = audio.onpause = () => {
  const t = audio.paused ? "Reproducir" : "Pausa";
  $("#reproducirCancion").textContent = t;
  $("#reproducir").textContent = t;
};
