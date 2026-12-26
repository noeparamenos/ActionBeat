/* Paso 3: la cabecera con el título.

   titulo()           dibuja el texto en un lienzo de 1920x1080
   fondo()            dibuja las montañas, si has elegido ese fondo
   pintaCabecera()    pone al día la pantalla
   animaCabecera()    la animación de entrada y salida en la vista previa */

/* El navegador dibuja el título en una imagen y FFmpeg la pone encima del vídeo:
   así los emojis salen en color y ves exactamente lo que se exporta. */
// El tipo de letra en formato CSS. Ejemplo: 700 190px "Ubuntu", ...
const letra = (k, n, fina) =>
  `${fina ? (k.negrita ? 500 : 400) : k.negrita ? 700 : 400} ${n}px "${k.letra.replace(/["\\]/g, "")}", Ubuntu, "Noto Sans", sans-serif`;
function titulo(c) {
  const k = estado.cabecera,
    W = (c.width = 1920),
    H = (c.height = 1080),
    g = c.getContext("2d");
  if (!k.activa) return;
  // W y H son el ancho y el alto del lienzo; z, el tamaño de la letra; l, las líneas
  const izq = k.estilo == "abajo",
    cine = k.estilo == "cine",
    x = izq ? 120 : W / 2;
  let t = k.titulo.trim(),
    z = izq ? 130 : cine ? 120 : 190;
  if (cine) t = t.toUpperCase();
  /* Si has puesto saltos de línea, mandan los tuyos */
  const mias = t.split("\n").map((q) => q.trim()),
    hueco = (n) => {
      if ("letterSpacing" in g) g.letterSpacing = n + "px";
    };
  g.textAlign = izq ? "left" : "center";
  g.textBaseline = "alphabetic";
  g.fillStyle = k.color;
  g.shadowColor = "#000a";
  g.shadowBlur = 30;
  g.shadowOffsetY = 4;
  hueco(cine ? 14 : 0);
  g.font = letra(k, z);
  const max = W - 2 * (cine ? 220 : 130);
  let l = mias;
  const ancho = (a) => Math.max(...a.map((q) => g.measureText(q).width));
  /* Si no cabe por poco, más pequeño; si se pasa mucho, en dos líneas equilibradas */
  if (l.length == 1 && ancho(l) > max * 1.4 && t.includes(" ")) {
    const p = t.split(" ");
    let m = 1e9;
    for (let i = 1; i < p.length; i++) {
      const a = [p.slice(0, i).join(" "), p.slice(i).join(" ")],
        w = ancho(a);
      if (w < m) {
        m = w;
        l = a;
      }
    }
  }
  const w0 = ancho(l),
    cabe = Math.min(1, max / w0, (H * 0.72) / (z * 1.15 * l.length));
  if (cabe < 1) {
    z = Math.floor(z * cabe);
    g.font = letra(k, z);
  }
  const alto = z * 1.15,
    zs = Math.max(44, Math.min(64, z * 0.4)),
    tot = alto * l.length + (k.sub ? zs * 1.7 : 0);
  let y = (izq ? H - 110 - tot : (H - tot) / 2) + z * 0.88;
  const y0 = y - z;
  // Por fin, se escribe cada línea y se baja a la siguiente
  for (const q of l) {
    g.fillText(q, x, y);
    y += alto;
  }
  const w1 = Math.min(max, ancho(l));
  let y1 = y - alto + z * 0.3;
  if (k.sub) {
    hueco(cine ? 6 : 1);
    g.font = letra(k, zs, 1);
    const a = g.measureText(k.sub).width;
    if (a > max) g.font = letra(k, Math.floor((zs * max) / a), 1);
    y1 = y - alto + z * 0.32 + zs * 1.05;
    g.fillText(k.sub, x, y1);
    y1 += zs * 0.4;
  }
  if (cine) {
    // El estilo cine lleva una raya encima y otra debajo
    g.fillRect(W / 2 - w1 / 2, y0 - 34, w1, 4);
    g.fillRect(W / 2 - w1 / 2, y1 + 34, w1, 4);
  }
}
// Dibuja el cielo, tres filas de montañas nevadas y la nieve de delante
function fondo(c) {
  c.width = 1920;
  c.height = 1080;
  const k = estado.cabecera;
  if (!k.activa || k.fondo != "montanas") return;
  const g = c.getContext("2d");
  const d = g.createLinearGradient(0, 0, 0, 1080);
  d.addColorStop(0, "#1d3f72");
  d.addColorStop(0.6, "#6fa3cf");
  d.addColorStop(1, "#d9e8f2");
  g.fillStyle = d;
  g.fillRect(0, 0, 1920, 1080);
  // Números que parecen al azar pero salen siempre iguales, para que las montañas no cambien cada
  // vez que se dibujan
  let r = 7;
  const az = () => (r = (r * 16807) % 2147483647) / 2147483647;
  [
    ["#7f9fc0", "#e9f2f9", 560, 330, 5],
    ["#4f7196", "#fff", 740, 300, 6],
    ["#29486b", "#f4f9fd", 930, 250, 7],
  ].forEach(([roca, nieve, base, alto, n]) => {
    // Puntos del perfil de la montaña: valle, pico, valle, pico...
    const p = [];
    for (let i = 0; i <= n; i++) {
      const x = (i * 1920) / n + (az() - 0.5) * 120;
      p.push([x - 960 / n, base - az() * 60]);
      p.push([x, base - alto * (0.55 + az() * 0.45)]);
    }
    g.fillStyle = roca;
    g.beginPath();
    g.moveTo(-300, 1080);
    p.forEach((q) => g.lineTo(...q));
    g.lineTo(2300, 1080);
    g.fill();
    g.fillStyle = nieve;
    // La nieve de cada pico, con el borde de abajo irregular
    for (let i = 1; i < p.length; i += 2) {
      const c = p[i],
        a = p[i - 1],
        b = p[i + 1] || [c[0] + 960 / n, base],
        m = (u, v) => [c[0] + (u[0] - c[0]) * v, c[1] + (u[1] - c[1]) * v];
      const A = m(a, 0.42),
        B = m(b, 0.42),
        w = B[0] - A[0],
        h = Math.max(A[1], B[1]) - c[1];
      g.beginPath();
      g.moveTo(...c);
      g.lineTo(...A);
      g.lineTo(A[0] + w * 0.25, A[1] - h * 0.28);
      g.lineTo(A[0] + w * 0.42, A[1] + h * 0.12);
      g.lineTo(A[0] + w * 0.6, B[1] - h * 0.3);
      g.lineTo(A[0] + w * 0.78, B[1] + h * 0.05);
      g.lineTo(...B);
      g.fill();
    }
  });
  g.fillStyle = "#f7fbfe";
  g.beginPath();
  g.moveTo(0, 1080);
  g.lineTo(0, 960);
  g.bezierCurveTo(500, 880, 900, 1040, 1920, 900);
  g.lineTo(1920, 1080);
  g.fill();
}
let pintaLetras = () => {}; // se define abajo, cuando se conocen las letras instaladas
let firmaCabecera = "";
const fondoCabecera = (b) => {
  const k = estado.cabecera;
  b.classList.toggle("borroso", k.activa && k.fondo == "borroso");
  b.classList.toggle("nitido", k.activa && k.fondo == "nitido");
};
// Vuelve a dibujar los lienzos solo si ha cambiado algo de la cabecera
function dibujaCabecera() {
  const f = JSON.stringify(estado.cabecera);
  if (f == firmaCabecera) return;
  firmaCabecera = f;
  document.querySelectorAll(".lienzoTitulo").forEach(titulo);
  document.querySelectorAll(".lienzoFondo").forEach(fondo);
}
// Rellena el formulario con lo guardado, sin tocar el campo en el que estás escribiendo
function pintaCabecera() {
  const k = estado.cabecera,
    F = $("#formCabecera");
  for (const n in k) {
    const i = F.elements[n];
    if (!i || (document.activeElement == i && /text/.test(i.type))) continue;
    if (i.type == "checkbox") i.checked = k[n];
    else i.value = k[n];
  }
  dibujaCabecera();
  fondoCabecera($("#pantallaCabecera"));
  const v = $("#pantallaCabecera video"),
    h = estado.plan[0] || (listos()[0] && { clip: listos()[0].i, t: 1 });
  if (h) {
    const u = h.clip + "/" + h.t;
    orienta(v, estado.clips[h.clip]);
    if (v.dataset.u != u) {
      v.dataset.u = u;
      v.src = "/clip/" + h.clip;
      v.currentTime = h.t + 0.5;
    }
  }
  // Solo la primera vez: enseña las letras y baja hasta la elegida
  if (!pintaCabecera.l) {
    pintaCabecera.l = 1;
    pintaLetras();
    const s = $("#letras [aria-selected=true]");
    if (s) $("#letras").scrollTop = s.offsetTop - $("#letras").offsetTop - 60;
  }
  $("#verCabecera").disabled = !estado.plan.length;
  $("#verCabecera").textContent = estado.plan.length
    ? "Ver con música"
    : "Primero pulsa Montar en el paso 4";
}
// Estas llaves sueltas crean un bloque: lo que se declara dentro no se ve desde los demás archivos
{
  const F = $("#formCabecera");
  let espera;
  // Lee el formulario, lo dibuja al momento y lo guarda cuando llevas 350 ms sin escribir, para no
  // enviar una petición por cada letra
  const lee = () => {
    for (const n in estado.cabecera) {
      const i = F.elements[n];
      if (!i) continue;
      estado.cabecera[n] = i.type == "checkbox" ? i.checked : n == "segundos" ? +i.value : i.value;
    }
    pintaCabecera();
    clearTimeout(espera);
    espera = setTimeout(() => envia("cabecera", estado.cabecera), 350);
  };
  F.oninput = lee;
  // Mete el emoji donde está el cursor, con un espacio delante si hace falta
  const mete = (e) => {
    const i = F.elements.titulo,
      v = i.value,
      q = i.selectionStart ?? v.length,
      z = i.selectionEnd ?? q,
      sep = /[\p{L}\p{N}]$/u.test(v.slice(0, q)) ? " " : "";
    i.value = v.slice(0, q) + sep + e + v.slice(z);
    i.selectionStart = i.selectionEnd = q + sep.length + e.length;
    lee();
  };
  let dn;
  try {
    dn = new Intl.DisplayNames("es", { type: "region" });
  } catch {
    dn = null; // navegador antiguo: banderas sin nombre
  }
  // Una bandera son dos letras especiales seguidas: la A y la D especiales forman 🇦🇩. Aquí se
  // fabrican todas a partir del código de cada país.
  const BA = PAISES.map((c) => [
    String.fromCodePoint(...[...c].map((l) => 127397 + l.charCodeAt())),
    "bandera pais " + c + " " + (dn ? dn.of(c) : ""),
  ]);
  // llano() quita acentos y mayúsculas: así "montana" encuentra "montaña"
  const TODO = [...EMOJIS.slice(0, 5), BA[0], ...EMOJIS.slice(5), ...BA.slice(1)],
    llano = (x) =>
      x
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();
  const verE = () => {
    const q = llano($("#buscaEmoji").value.trim()),
      l = TODO.filter((x) => llano(x[1]).includes(q));
    $("#emojis").replaceChildren(
      ...l.map(([e, n]) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = e;
        b.title = n.replace("bandera pais", "Bandera").replace(/^Bandera \w\w /, "Bandera de ");
        b.setAttribute("aria-label", "Añadir " + b.title);
        b.onclick = () => mete(e);
        return b;
      }),
    );
    if (!l.length) {
      const p = document.createElement("p");
      p.textContent =
        "No lo encuentro aquí. También puedes copiarlo de otra página y pegarlo en el título.";
      $("#emojis").append(p);
    }
  };
  $("#buscaEmoji").oninput = (e) => {
    e.stopPropagation();
    verE();
  };
  verE();
  let FU = [];
  pintaLetras = () => {
    const q = llano($("#buscaLetra").value.trim());
    $("#letras").replaceChildren(
      ...FU.filter((x) => llano(x).includes(q)).map((n) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = n;
        b.style.fontFamily = `"${n}"`;
        b.setAttribute("role", "option");
        b.setAttribute("aria-selected", n == estado.cabecera.letra);
        b.onclick = () => {
          estado.cabecera.letra = n;
          const y = $("#letras").scrollTop;
          pintaLetras();
          $("#letras").scrollTop = y;
          lee();
        };
        return b;
      }),
    );
  };
  $("#buscaLetra").oninput = (e) => {
    e.stopPropagation();
    pintaLetras();
  };
  // Las letras instaladas se piden al servidor; .then() se ejecuta cuando llega la respuesta
  api("letras").then((l) => {
    FU = l;
    if (estado) pintaLetras();
  });
}
$("#verCabecera").onclick = () => {
  irA(4);
  salta(estado.plan[0].ini);
  audio.play();
};
/* Misma animación que al exportar: entra subiendo un poco y se va en el golpe */
function animaCabecera(t) {
  const b = $("#pantalla"),
    k = estado.cabecera,
    a = t - estado.plan[0].ini,
    q = estado.cabecera_fin == null ? -1 : estado.cabecera_fin - t,
    ver = q > 0,
    [f, c] = b.querySelectorAll("canvas");
  b.classList.toggle("borroso", ver && k.fondo == "borroso");
  b.classList.toggle("nitido", ver && k.fondo == "nitido");
  f.style.opacity = ver ? 1 : 0;
  c.style.opacity = !ver
    ? 0
    : audio.paused
      ? 1
      : Math.max(0, Math.min(1, (a - 0.2) / 0.5, q / 0.25));
  c.style.transform = audio.paused ? "" : `translateY(${3.7 * Math.exp(-5 * a)}%)`;
}
