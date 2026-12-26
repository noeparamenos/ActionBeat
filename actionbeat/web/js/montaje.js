/* Paso 4: la vista previa y los cambios en cada trozo.

   estado.plan es la lista de trozos en orden. Cada trozo h (de hueco) tiene:
     h.ini, h.fin   de qué segundo a qué segundo de la CANCIÓN se ve
     h.clip, h.t    qué clip es y desde qué segundo del CLIP
     h.tr           transición con la que entra, si tiene
     h.marcado      si contiene una de tus marcas

   Partes del archivo: vista previa (hasta salta), pantalla (pintaMontaje y editor) y cambios
   (desde cambia hasta el final). */

/* La vista previa no exporta nada: alterna dos vídeos siguiendo la canción. */
const videos = [...document.querySelectorAll("#pantalla video")];
// videoVisible: cuál de los dos vídeos se está viendo, 0 o 1.
// trozoPuesto, trozoPreparado, trozoPrevio: qué trozo está en pantalla, cuál espera cargado en el
// otro vídeo y cuál acaba de salir. Tener el siguiente ya cargado evita tirones en los cortes.
let videoVisible = 0,
  trozoPuesto = -1,
  trozoPreparado = -1,
  trozoPrevio = -1,
  firmaPlan = "";
// Nombre que se enseña y segundos que dura. Los segundos deben ser los mismos que en config.py,
// para que la vista previa coincida con el vídeo exportado.
const TRANSICIONES = {
  fundido: ["Fundido", 0.7],
  desenfoque: ["Desenfoque", 0.6],
  negro: ["Fundido a negro", 0.7],
  blanco: ["Fundido a blanco", 0.7],
  flash: ["Flash blanco", 0.4],
  zoom: ["Zoom", 0.5],
  deslizar: ["Deslizar a un lado", 0.4],
  subir: ["Deslizar hacia arriba", 0.4],
  barrido: ["Barrido", 0.5],
  circulo: ["Círculo", 0.5],
};
/* Media transición a cada lado del corte, igual que al exportar */
function mediaTransicion(i) {
  const p = estado.plan,
    h = p[i],
    a = p[i - 1];
  if (!a || !h || !h.tr || h.ini <= (estado.cabecera_fin ?? -1) + 0.01) return 0;
  return Math.min(TRANSICIONES[h.tr][1] / 2, 0.3 * (h.fin - h.ini), 0.3 * (a.fin - a.ini));
}
// limpio() quita los efectos de la imagen anterior; 'velo' es la capa blanca o negra que se pone
// encima para los fundidos
const caja = (v) => v.parentElement,
  limpio = () => {
    for (const v of videos) {
      const s = caja(v).style;
      s.opacity = s.transform = s.filter = s.clipPath = s.maskImage = "";
      s.zIndex = 1;
    }
    $("#velo").style.opacity = 0;
  };
// Imita con CSS lo que hará FFmpeg al exportar. A es el vídeo que sale y B el que entra.
// q va de 0 (solo se ve A) a 1 (solo se ve B).
function efecto(tr, q, A, B) {
  const a = caja(A).style,
    b = caja(B).style,
    v = $("#velo").style;
  b.zIndex = 2;
  const medio = 1 - Math.abs(2 * q - 1);
  if (tr == "fundido") b.opacity = q;
  else if (tr == "desenfoque") {
    b.opacity = q;
    a.filter = b.filter = `blur(${medio * 3}cqw)`;
  } else if (tr == "negro" || tr == "flash" || tr == "blanco") {
    b.opacity = q < 0.5 ? 0 : 1;
    v.background = tr == "negro" ? "#000" : "#fff";
    v.opacity = medio;
  } else if (tr == "zoom") {
    b.zIndex = 0;
    a.zIndex = 2;
    a.transform = `scale(${1 + 3 * Math.min(1, q * 1.6) ** 2})`;
    a.opacity = Math.min(1, 2 * (1 - q));
  } else if (tr == "deslizar") {
    a.transform = `translateX(${-100 * q}%)`;
    b.transform = `translateX(${100 - 100 * q}%)`;
  } else if (tr == "subir") {
    a.transform = `translateY(${-100 * q}%)`;
    b.transform = `translateY(${100 - 100 * q}%)`;
  } else if (tr == "barrido")
    b.maskImage = `linear-gradient(to left,#000 ${q * 200 - 100}%,transparent ${q * 200}%)`;
  else if (tr == "circulo") b.clipPath = `circle(${q * 60}% at 50% 50%)`;
}
// Qué trozo toca en el segundo t de la canción
const trozoEn = (t) => {
  const p = estado.plan;
  let i = p.findIndex((h) => t < h.fin);
  return i < 0 ? p.length - 1 : i;
};
// Pone un vídeo en el clip y el segundo de un trozo, listo para verse
function carga(v, h, extra = 0) {
  orienta(v, estado.clips[h.clip]);
  const u = "/clip/" + h.clip;
  if (v.dataset.u != u) {
    v.dataset.u = u;
    v.src = u;
  }
  v.currentTime = Math.max(0, h.t + extra);
}
// El motor de la vista previa: se ejecuta unas 60 veces por segundo, en cada imagen que dibuja
// la pantalla (se vuelve a pedir a sí misma en la última línea). Manda la canción: mira por qué
// segundo va el audio y coloca los vídeos en consecuencia.
function animar() {
  if (estado) suenaClics();
  if (estado && paso == 1) {
    if (!audio.paused && estado.musica) {
      if (solo && audio.currentTime >= estado.parte[1]) {
        audio.pause();
        solo = false;
      }
      dibuja();
      $("#golpe").classList.toggle(
        "on",
        estado.musica.golpes.some((g) => audio.currentTime >= g && audio.currentTime < g + 0.11),
      );
    }
  } else if (estado && paso == 2) pintaBarra();
  else if (estado && paso == 4 && estado.plan.length) {
    const p = estado.plan,
      t = audio.currentTime,
      i = trozoEn(t),
      h = p[i];
    if (t >= p[p.length - 1].fin && !audio.paused) audio.pause();
    // Ha empezado otro trozo: si ya estaba preparado, basta con cambiar de vídeo
    if (i != trozoPuesto) {
      if (trozoPreparado == i) {
        videoVisible = 1 - videoVisible;
        trozoPrevio = i - 1;
      } else {
        carga(videos[videoVisible], h, Math.max(0, t - h.ini));
        trozoPrevio = -1;
      }
      trozoPuesto = i;
      trozoPreparado = -1;
      document.querySelectorAll(".trozo").forEach((b, k) => b.classList.toggle("act", k == i));
      const b = $("#tira").children[i];
      if (b && !audio.paused)
        $("#tira").scrollLeft = b.offsetLeft - $("#tira").offsetLeft - $("#tira").clientWidth / 2;
    }
    const A = videos[videoVisible],
      B = videos[1 - videoVisible],
      entra = mediaTransicion(i),
      sale = mediaTransicion(i + 1);
    // ¿Estamos en mitad de una transición? 'entra': la primera mitad de este trozo. 'sale': el
    // final, cuando ya asoma el siguiente. q va de 0 a 1 y vale 0.5 justo en el golpe.
    let otro = null,
      q;
    limpio();
    if (trozoPrevio == i - 1 && t < h.ini + entra) {
      otro = p[i - 1];
      q = 0.5 + (0.5 * (t - h.ini)) / entra;
      efecto(h.tr, q, B, A);
    } else {
      if (trozoPreparado < 0 && p[i + 1]) {
        carga(B, p[i + 1], -sale);
        trozoPreparado = i + 1;
      }
      if (sale && trozoPreparado == i + 1 && t > h.fin - sale) {
        otro = p[i + 1];
        q = 0.5 - (0.5 * (h.fin - t)) / sale;
        efecto(otro.tr, q, A, B);
      }
    }
    caja(A).classList.add("on");
    caja(B).classList.toggle("on", !!otro);
    animaCabecera(t);
    // Fundido final: los mismos 1,8 segundos que SEGUNDOS_FINAL en config.py
    if (i == p.length - 1 && estado.final != "corte") {
      const d = Math.min(1.8, 0.8 * (h.fin - h.ini)),
        k = 1 - (h.fin - t) / d;
      if (k > 0) {
        $("#velo").style.background = estado.final == "negro" ? "#000" : "#fff";
        $("#velo").style.opacity = Math.min(1, k);
      }
    }
    // El vídeo se deja correr solo y únicamente se corrige si se separa más de 0,2 s de la
    // canción: corregirlo todo el rato daría tirones
    const sincroniza = (v, x) => {
      const m = x.t + t - x.ini;
      if (audio.paused || m < 0) {
        v.pause();
        return;
      }
      if (v.paused) v.play().catch(() => {});
      if (v.readyState > 2 && !v.seeking && Math.abs(v.currentTime - m) > 0.2) v.currentTime = m;
    };
    sincroniza(A, h);
    if (otro) sincroniza(B, otro);
    else B.pause();
  }
  requestAnimationFrame(animar);
}
// Lleva la canción a ese segundo y obliga a colocar los vídeos otra vez
function salta(t) {
  audio.currentTime = t + 0.01;
  trozoPuesto = trozoPreparado = trozoPrevio = -1;
}
// ¿Sale el mismo vídeo en otro trozo? Solo puede pasar con tus cambios a mano.
function repetido(i) {
  const a = estado.plan[i];
  return estado.plan.some(
    (b, k) =>
      k != i &&
      b.clip == a.clip &&
      b.t < a.t + a.fin - a.ini - 0.05 &&
      a.t < b.t + b.fin - b.ini - 0.05,
  );
}
// Los botones, el texto de resumen, el progreso de exportar y la tira de trozos
function pintaMontaje() {
  dibujaCabecera();
  const p = estado.plan,
    falta = estado.clips.some((c) => c.estado == "espera" || c.estado == "preparando"),
    x = estado.export;
  $("#montar").disabled = montando || !estado.musica || falta;
  $("#montar").textContent = montando
    ? "Montando…"
    : !estado.cancion
      ? "Falta la canción"
      : falta
        ? "Preparando clips…"
        : p.length
          ? "Otro intento"
          : "Montar";
  $("#reproducir").disabled = !p.length;
  $("#deshacer").disabled = !historial.length;
  $("#exportar").disabled = !p.length || x.estado == "trabajando";
  // El estado de la exportación solo se redibuja si ha cambiado
  const fx = JSON.stringify(x);
  if ($("#estadoExport").dataset.f != fx) {
    $("#estadoExport").dataset.f = fx;
    $("#estadoExport").className = x.estado == "error" ? "err" : "";
    $("#estadoExport").replaceChildren();
    if (x.estado == "trabajando") {
      const b = document.createElement("progress");
      b.max = 100;
      b.value = x.pct;
      $("#estadoExport").append(b, ` ${x.pct} %`);
    }
    if (x.estado == "error") $("#estadoExport").textContent = "No se pudo exportar: " + x.error;
    if (x.estado == "hecho") {
      const a = document.createElement("a");
      a.href = "/final/" + x.archivo.match(/\d+/)[0];
      a.target = "_blank";
      a.style.color = "var(--v)";
      a.textContent = "Ver " + x.archivo;
      a.title = "Guardado en " + estado.carpeta;
      $("#estadoExport").append(a);
    }
  }
  const fin = p.length ? p[p.length - 1].fin - p[0].ini : 0,
    quiere = estado.parte ? estado.parte[1] - estado.parte[0] : 0;
  $("#resumen").textContent = !p.length
    ? "Pulsa Montar para repartir los clips por la canción."
    : `${p.length} trozos, ${mmss(fin)}. De tus marcas: ${p.filter((h) => h.marcado).length} (★)${p.some((h) => !h.marcado) ? ". El resto, de vídeo sin marcar" : ""}.` +
      (estado.musica && fin < quiere - 1
        ? ` No había vídeo suficiente para toda la parte elegida (${mmss(quiere)}), así que termina antes, sin repetir trozos.`
        : "") +
      (() => {
        const s = listos()
          .filter(
            (c) =>
              !p.some((h) => h.clip == c.i) && !c.descartes.some((x) => x[1] - x[0] >= c.dur - 0.2),
          )
          .map((c) => c.nombre);
        return p.length && s.length ? ` Sin usar: ${s.join(", ")}.` : "";
      })();
  // La tira de abajo, con la misma idea de la "firma" que en clips.js
  const f = JSON.stringify([p, trozoActual, estado.clips.map((c) => c.giro)]);
  if (f != firma) {
    firma = f;
    const y = $("#tira").scrollLeft;
    $("#tira").replaceChildren(
      ...p.map((h, i) => {
        const b = document.createElement("button");
        b.className = "trozo" + (i == trozoActual ? " sel" : "");
        b.style.width = Math.max(34, (h.fin - h.ini) * 42) + "px";
        b.style.backgroundImage = `url(${mini(estado.clips[h.clip], Math.round((h.t + (h.fin - h.ini) / 2) * 10))})`;
        b.setAttribute("aria-label", "Trozo " + (i + 1));
        const s = document.createElement("span");
        s.textContent = i + 1;
        b.append(s);
        if (mediaTransicion(i)) {
          const u = document.createElement("u");
          u.textContent = "◆";
          u.title = "Transición: " + TRANSICIONES[h.tr][0];
          b.append(u);
        }
        if (h.marcado || repetido(i)) {
          const e = document.createElement("em");
          e.textContent = repetido(i) ? "×2" : "★";
          b.append(e);
        }
        b.onclick = () => {
          trozoActual = i;
          salta(h.ini);
          pinta();
        };
        return b;
      }),
    );
    $("#tira").scrollLeft = y;
    editor();
  }
  const g = JSON.stringify([p, estado.clips.map((c) => c.giro)]);
  if (g != firmaPlan) {
    firmaPlan = g;
    trozoPuesto = trozoPreparado = trozoPrevio = -1;
  }
}
// El cuadro para cambiar el trozo seleccionado. Se construye entero cada vez con tres ayudas:
//   G(nombre, ayuda)               empieza un grupo de botones
//   B(texto, función, apagado)     añade un botón al grupo
//   T(nombre, apagado, opciones, valor, función)   añade un desplegable
function editor() {
  const e = $("#editor"),
    h = estado.plan[trozoActual];
  e.replaceChildren();
  if (!h) {
    e.textContent = estado.plan.length ? "Toca un trozo de la tira de abajo para cambiarlo." : "";
    return;
  }
  const t = document.createElement("div");
  t.innerHTML = "<b></b>";
  t.firstChild.textContent = `Trozo ${trozoActual + 1}`;
  t.append(
    ` · ${estado.clips[h.clip].nombre} desde ${mmss(h.t)} · dura ${(h.fin - h.ini).toFixed(1)} s` +
      (repetido(trozoActual) ? " · se repite en otro trozo" : ""),
  );
  const f = document.createElement("div");
  f.className = "grupos";
  let g = null;
  const G = (n, ayuda) => {
    const x = document.createElement("fieldset"),
      l = document.createElement("legend");
    x.className = "grupo";
    l.textContent = n;
    x.title = ayuda;
    g = document.createElement("div");
    x.append(l, g);
    f.append(x);
  };
  const B = (n, fn, no) => {
    const b = document.createElement("button");
    b.textContent = n;
    b.disabled = !!no;
    b.onclick = fn;
    g.append(b);
  };
  // L: cuántos trozos hay. n: el seleccionado. mitad: golpes por donde se puede partir. g0 y g3:
  // el golpe anterior y el siguiente al corte, para poder moverlo.
  const L = estado.plan.length,
    n = trozoActual,
    mitad = estado.musica && estado.musica.golpes.filter((g) => g > h.ini + 0.4 && g < h.fin - 0.4);
  const gs = estado.musica ? estado.musica.golpes : [],
    an = estado.plan[n - 1],
    g0 = an && gs.filter((g) => g < h.ini - 0.1 && g > an.ini + 0.3).pop(),
    g3 = gs.find((g) => g > h.ini + 0.1 && g < h.fin - 0.3);
  // Mover un corte es cambiar a la vez el fin de un trozo y el inicio del siguiente
  const corte = (g) =>
    cambia((p) => {
      p[n - 1].fin = g;
      p[n].ini = g;
    });
  G("Qué imagen sale", "Cambia el vídeo de este trozo");
  B("Cambiar por otro", otro);
  B("Elegir yo", () => {
    const i = h.clip,
      t0 = h.t;
    irA(2);
    trozoQueEliges = n;
    abre(i, t0);
  });
  B("Girar clip", () => gira(h.clip));
  G(
    "Ajustar la imagen",
    "Mismo vídeo, pero empezando un poco antes o después. No cambia la música ni el corte",
  );
  B("0,5 s antes", () => cambia((p) => (p[n].t = Math.max(0, p[n].t - 0.5))), h.t <= 0);
  B("0,5 s después", () => cambia((p) => (p[n].t += 0.5)));
  G("Mover el trozo", "Lo cambia de sitio con el de al lado");
  B("← Izquierda", () => mueve(-1), n == 0);
  B("Derecha →", () => mueve(1), n == L - 1);
  G(
    "Mover el corte",
    "Hace que este trozo entre un golpe de la canción antes o después. El trozo anterior se acorta o se alarga",
  );
  B("Un golpe antes", () => corte(g0), g0 == null);
  B("Un golpe después", () => corte(g3), !an || g3 == null);
  G("Tamaño", "Alargar ocupa el sitio del siguiente. Quitar deja su sitio al anterior");
  B(
    "Alargar",
    () =>
      cambia((p) => {
        p[n].fin = p[n + 1].fin;
        p.splice(n + 1, 1);
      }),
    n == L - 1 || h.t + estado.plan[n + 1].fin - h.ini > estado.clips[h.clip].dur,
  );
  B(
    "Partir en dos",
    () => {
      const c = mitad.reduce((a, b) =>
        Math.abs(b - (h.ini + h.fin) / 2) < Math.abs(a - (h.ini + h.fin) / 2) ? b : a,
      );
      cambia((p) => p.splice(n, 1, { ...h, fin: c }, { ...h, ini: c, t: h.t + c - h.ini, tr: "" }));
    },
    !mitad || !mitad.length,
  );
  B("Quitar", () => quitaTrozo(n), L < 2);
  G(
    "Transiciones de este trozo",
    "La de salida de un trozo es la misma que la de entrada del siguiente",
  );
  const T = (nombre, k, ops, valor, fn) => {
    const l = document.createElement("label"),
      x = document.createElement("select");
    l.append(nombre + " ");
    x.append(...ops.map((o) => new Option(...o)));
    l.append(x);
    g.append(l);
    if (k) x.disabled = true;
    x.value = valor;
    x.onchange = () => fn(x.value);
  };
  const tipos = [["Corte seco", ""], ...Object.entries(TRANSICIONES).map(([k, v]) => [v[0], k])],
    tapa = (i) => estado.plan[i].ini <= (estado.cabecera_fin ?? -1) + 0.01;
  // Una función que devuelve otra función: pone(3) es "cambiar la transición del trozo 3"
  const pone = (i) => async (v) => {
    if ((await cambia((p) => (p[i].tr = v))) && v) {
      salta(Math.max(estado.plan[i - 1].ini, estado.plan[i].ini - 1.5));
      audio.play();
    }
  };
  if (n == 0) T("Entra", 1, [["Empieza el vídeo", ""]], "");
  else if (tapa(n)) T("Entra", 1, [["Tras la cabecera", ""]], "");
  else T("Entra", 0, tipos, h.tr || "", pone(n));
  if (n == L - 1)
    T(
      "Sale",
      0,
      [
        ["Fundido a negro", "negro"],
        ["Fundido a blanco", "blanco"],
        ["Corte seco", "corte"],
      ],
      estado.final,
      cambiaFinal,
    );
  else if (tapa(n + 1)) T("Sale", 1, [["Aquí acaba la cabecera", ""]], "");
  else T("Sale", 0, tipos, estado.plan[n + 1].tr || "", pone(n + 1));
  const y = document.createElement("p");
  y.className = "ayuda";
  y.textContent = "Pasa el ratón por encima de cada grupo para ver qué hace.";
  e.append(t, f, y);
}
// Todos los cambios del montaje pasan por aquí. Recibe una función que modifica una copia del
// plan; el servidor la revisa y, si la acepta, el plan anterior queda guardado para Deshacer.
// Ejemplo: cambia((p) => (p[2].t += 0.5))
async function cambia(fn) {
  const antes = JSON.stringify(estado.plan),
    p = JSON.parse(antes);
  fn(p);
  if (await envia("plan", { plan: p })) {
    historial.push(antes);
    pinta();
    if (estado.plan[trozoActual]) salta(estado.plan[trozoActual].ini);
    return true;
  }
}
/* Intercambia las imágenes de dos huecos; los cortes siguen en su golpe */
async function mueve(d) {
  const n = trozoActual;
  trozoActual = n + d;
  await cambia((p) => {
    const a = p[n],
      b = p[n + d];
    for (const k of ["clip", "t", "marcado"]) {
      const x = a[k];
      a[k] = b[k];
      b[k] = x;
    }
  });
}
/* Al quitar un trozo, el vecino se alarga para ocupar su sitio */
function quitaTrozo(n) {
  trozoActual = Math.max(0, n - 1);
  cambia((p) => {
    const q = p[n];
    if (n > 0) {
      p[n - 1].fin = q.fin;
    } else {
      const l = q.fin - q.ini;
      p[1].ini = q.ini;
      p[1].t = Math.max(0, p[1].t - l);
    }
    p.splice(n, 1);
  });
}
// Botón Cambiar por otro. Se acuerda de lo rechazado para no volver a proponerlo.
async function otro() {
  const n = trozoActual,
    h = estado.plan[n],
    k = h.ini;
  (rechazos[k] = rechazos[k] || []).push([h.clip, h.t]);
  try {
    const r = await api("otro", { n, rechazos: rechazos[k] });
    if (!r.trozo) {
      rechazos[k] = [];
      return aviso('No quedan más trozos sin usar. Prueba con "Elegir yo".');
    }
    cambia((p) => {
      p[n].clip = r.trozo.clip;
      p[n].t = r.trozo.t;
      delete p[n].marcado;
    });
  } catch (e) {
    aviso(e.message);
  }
}
// Botones Montar y Otro intento
async function monta() {
  const antes = JSON.stringify(estado.plan);
  montando = true;
  pinta();
  const ok = await envia("montar", {});
  montando = false;
  if (ok && antes != "[]" && paso == 4) aviso("Nuevo intento. Con Deshacer vuelves al anterior.");
  if (ok) {
    if (antes != "[]") historial.push(antes);
    trozoActual = -1;
    rechazos = {};
    if (paso == 4) salta(estado.plan[0].ini);
  }
  pinta();
}
$("#montar").onclick = monta;
$("#reproducir").onclick = () => {
  if (audio.paused) {
    if (
      audio.currentTime >= estado.plan[estado.plan.length - 1].fin - 0.1 ||
      audio.currentTime < estado.plan[0].ini
    )
      salta(estado.plan[0].ini);
    audio.play();
  } else audio.pause();
};
// pop() saca el último montaje guardado, como en una pila (Stack)
const deshaz = async () => {
  if (!historial.length) return;
  const p = JSON.parse(historial.pop());
  if (p.length) {
    await envia("plan", { plan: p });
    if (trozoActual >= estado.plan.length) trozoActual = -1;
    pinta();
  }
};
$("#deshacer").onclick = deshaz;
// Manda el título como imagen PNG. A partir de ahí trabaja exportar.py, y la página se entera del
// progreso porque pregunta el estado cada segundo.
$("#exportar").onclick = () => {
  const k = estado.cabecera,
    d = {};
  if (k.activa) {
    dibujaCabecera();
    d.titulo = $("#pantalla .lienzoTitulo").toDataURL("image/png");
    if (k.fondo == "montanas") d.fondo = $("#pantalla .lienzoFondo").toDataURL("image/png");
  }
  envia("exportar", d);
};
