"use strict";

/* ---------------------------------------------------------------- costanti */
const LIVELLI = ["Regno", "Phylum", "Classe", "Ordine", "Famiglia", "Genere", "Specie"];
const LONTANO = .3;              // sotto questo zoom i nodi diventano sagome senza testo né foto
const SPECIE = 6, LARGO = 212, ALTO = 46, PASSO_X = 262, PASSO_Y = 54, MARGINE = 20;
const STATI = {
  LC: ["Rischio minimo", "#1f7a4d", "#fff"], NT: ["Quasi minacciata", "#6f8f1f", "#fff"],
  VU: ["Vulnerabile", "#e0b000", "#231b00"], EN: ["In pericolo", "#e07a1b", "#231100"],
  CR: ["In pericolo critico", "#c62f1d", "#fff"], EW: ["Estinta in natura", "#6b4a86", "#fff"],
  EX: ["Estinta", "#23272b", "#fff"], DD: ["Dati insufficienti", "#6d7b80", "#fff"],
};
const SCALA = ["LC", "NT", "VU", "EN", "CR", "EW", "EX"];
const GRUPPI = ["Mammiferi", "Uccelli", "Rettili", "Anfibi", "Pesci", "Insetti", "Aracnidi", "Crostacei", "Molluschi", "Altri invertebrati"];
const ASSENTE = "Non indicata";
const FILTRI = [
  { id: "gruppo", titolo: "Gruppo", valori: s => [s.gruppo], ordine: GRUPPI },
  { id: "stato", titolo: "Stato di conservazione", breve: "Conservazione", valori: s => [s.stato || ASSENTE], ordine: [...Object.keys(STATI), ASSENTE], etichetta: v => STATI[v]?.[0] || v },
  { id: "area", titolo: "Area geografica", breve: "Area", valori: s => s.aree.length ? s.aree : [ASSENTE], dedotto: true,
    ordine: ["Africa", "Asia", "Europa", "Nord America", "Centro e Sud America", "Oceania", "Antartide", "Artico", "Oceano Atlantico", "Oceano Pacifico", "Oceano Indiano", "Mar Mediterraneo", "Tutto il mondo", ASSENTE] },
  { id: "dieta", titolo: "Dieta", valori: s => [s.dieta || ASSENTE], dedotto: true,
    ordine: ["Carnivoro", "Erbivoro", "Onnivoro", "Insettivoro", "Plancton e particelle", ASSENTE] },
];

/* ---------------------------------------------------------------- stato */
let dati, perId = new Map(), radice, nodi = new Map(), nodiTutti = new Map();
const aperti = new Set(innerWidth > 760 ? ["0:Animalia", "1:Chordata"] : ["0:Animalia"]);
const tolti = Object.fromEntries(FILTRI.map(f => [f.id, new Set()]));     // voci senza spunta: all'inizio si vede tutto
let partenza = 0, scelto = null;
let zoom = 1, zoomX = null;       // zoomX: scala orizzontale propria, solo nella panoramica di "Adatta"
let adattato = false;
let mondo = {};                  // misure dell'albero disegnato, a zoom 100%
let confronto = null;            // {a, b}: valgono null finché l'animale non è stato scelto
const ricorda = {                // preferenze del browser; senza localStorage valgono solo per questa visita
  leggi(k, base) { try { return JSON.parse(localStorage.getItem(k)) ?? base; } catch { return base; } },
  scrivi(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const lista = new Set(ricorda.leggi("lista", []));      // id delle specie
let evidenziaLista = ricorda.leggi("evidenzia", true), righe = ricorda.leggi("righe", false), righeLivelli = ricorda.leggi("righeLivelli", false);
let inScheda = null;             // specie mostrata nella scheda

const $ = id => document.getElementById(id);
const ANTEPRIMA = !!window.ANTEPRIMA;      // pagina dimostrativa online: senza server non si possono aggiungere specie
const scalaX = () => zoomX ?? zoom;
function impostaZoom(z, x = null) { zoom = z; zoomX = x; adattato = false; }
const calmo = matchMedia("(prefers-reduced-motion: reduce)").matches;
const stretto = () => innerWidth <= 760;

/** Crea un elemento; i testi passano sempre da textContent, mai da innerHTML. */
function el(tag, attributi = {}, ...figli) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attributi)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...figli.flat().filter(f => f != null && f !== false));
  return e;
}
const senzaAccenti = t => (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

let timerAvviso;
function avvisa(testo) {
  $("avviso").textContent = testo;
  $("avviso").hidden = false;
  clearTimeout(timerAvviso);
  timerAvviso = setTimeout(() => $("avviso").hidden = true, 4500);
}

/* ---------------------------------------------------------------- albero */
function costruisci(specie) {
  const mappa = new Map();
  const nuovo = (livello, nome, padre) => {
    const n = { id: livello + ":" + nome, livello, nome, padre, figli: [], specie: null, conta: 0 };
    mappa.set(n.id, n);
    padre?.figli.push(n);
    return n;
  };
  const base = nuovo(0, "Animalia", null);
  for (const s of specie) {
    let n = base;
    n.conta++;
    s.linea.forEach((nome, i) => {
      if (!nome) return;
      n = mappa.get(i + 1 + ":" + nome) || nuovo(i + 1, nome, n);
      n.conta++;
    });
    const foglia = nuovo(SPECIE, s.id, n);
    foglia.specie = s;
    foglia.conta = 1;
  }
  const ordina = n => {
    n.figli.sort((a, b) => b.conta - a.conta || titolo(a).localeCompare(titolo(b), "it"));
    n.figli.forEach(ordina);
  };
  ordina(base);
  return [base, mappa];
}

const taxon = n => n.taxon || dati.taxa[n.nome] || {};       // n.taxon e n.rango: solo nelle card fuori dall'albero
const titolo = n => n.specie ? n.specie.nome || n.specie.scientifico : taxon(n).nome || n.nome;
const latino = n => n.specie ? n.specie.scientifico : n.nome;
const rango = n => n.rango || (n.specie?.rango === "sottospecie" ? "Sottospecie" : LIVELLI[n.livello]);
const antenati = n => { const v = []; for (; n; n = n.padre) v.unshift(n); return v; };
const foglie = n => n.specie ? [n.specie] : n.figli.flatMap(foglie);
function immagine(n) {
  if (n.specie) return n.specie.immagine;
  return taxon(n).immagine || foglie(n).find(s => s.immagine)?.immagine;
}
function foto(n) {
  const img = immagine(n);
  return img ? el("img", { class: "foto", src: img.src, alt: "", loading: "lazy", decoding: "async", draggable: "false" })
    : el("span", { class: "foto", "aria-hidden": "true" }, latino(n)[0]);
}
/** Nome italiano e latino; solo generi e specie vanno in corsivo, per convenzione. */
function nomi(n) {
  const corsivo = n.livello >= 5 ? "i" : "span", l = latino(n);
  return titolo(n) === l ? el("span", { class: "due" }, el(corsivo, { class: "lat solo" }, l))
    : el("span", { class: "due" }, el("b", {}, titolo(n)), el(corsivo, { class: "lat" }, l));
}

const passa = (s, tranne) => FILTRI.every(f => f.id === tranne || f.valori(s).some(v => !tolti[f.id].has(v)));
const filtrando = () => FILTRI.some(f => tolti[f.id].size);

function ricalcola() {
  const doppio = confronto?.b;
  const visibili = doppio ? [confronto.a, confronto.b] : dati.specie.filter(s => passa(s));
  [radice, nodi] = costruisci(visibili);
  disegna();
  if (adattato) adatta();
  disegnaFiltri(visibili.length);
}

function disegna(ancora) {
  const doppio = !!confronto?.b, da = doppio ? 0 : partenza;     // rango della prima colonna
  const prima = ancora && nodi.get(ancora)?.y, fuoco = document.activeElement?.closest?.(".nodo")?.dataset.id;
  const elenco = [], separa = [], cime = [];
  let riga = 0;
  const figliVisibili = n => (doppio || aperti.has(n.id)) ? n.figli : [];
  // Una riga tratteggiata separa due rami vicini quando almeno uno dei due è aperto.
  const confini = (rami, x) => rami.forEach((b, i) => {
    if (i && (b.mostrati.length || rami[i - 1].mostrati.length)) separa.push([x, MARGINE + b.riga * PASSO_Y - (PASSO_Y - ALTO) / 2]);
  });
  const posa = n => {
    elenco.push(n);
    n.x = MARGINE + (n.livello - da) * PASSO_X;
    n.mostrati = figliVisibili(n);
    n.riga = riga;
    n.mostrati.forEach(posa);
    n.righe = Math.max(1, riga - n.riga);
    confini(n.mostrati, n.x + PASSO_X);
    n.y = n.mostrati.length ? (n.mostrati[0].y + n.mostrati.at(-1).y) / 2 : MARGINE + riga++ * PASSO_Y;
  };
  // Se si parte da un rango più basso, i nodi superiori spariscono e i loro rami diventano radici.
  (function radici(n) { n.livello >= da ? (posa(n), cime.push(n)) : n.figli.forEach(radici); })(radice);
  confini(cime, MARGINE);

  const via = new Set(), via2 = new Set();
  const segna = (id, insieme) => nodi.get(id) && antenati(nodi.get(id)).forEach(n => insieme.add(n.id));
  if (doppio) { segna(SPECIE + ":" + confronto.a.id, via); segna(SPECIE + ":" + confronto.b.id, via2); }
  else if (scelto) segna(scelto, via);
  const viaLista = new Set();
  if (evidenziaLista && !doppio) lista.forEach(id => segna(SPECIE + ":" + id, viaLista));
  const classe = n => via.has(n.id) ? "via" : via2.has(n.id) ? "via2" : viaLista.has(n.id) ? "vialista" : "";

  const NS = "http://www.w3.org/2000/svg", strati = { "": [], vialista: [], via: [], via2: [] };
  for (const n of elenco) for (const f of n.mostrati) {
    // Se manca un rango intermedio il ramo prosegue sulla riga del figlio, dove non incrocia altri nodi.
    const p = document.createElementNS(NS, "path");
    const x1 = n.x + LARGO, y1 = n.y + ALTO / 2, x2 = f.x, y2 = f.y + ALTO / 2, m = x1 + 25;
    p.setAttribute("d", `M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x1 + 50} ${y2}H${x2}`);
    p.setAttribute("class", classe(f));
    strati[classe(f)].push(p);
  }
  const usato = elenco.reduce((m, n) => Math.max(m, n.x), 0) + LARGO + MARGINE;
  const tratti = separa.map(([x, y]) => {
    const l = document.createElementNS(NS, "line");
    for (const [k, v] of Object.entries({ x1: x, x2: usato - MARGINE, y1: y, y2: y, class: x <= MARGINE + PASSO_X * 2 ? "alta" : "" })) l.setAttribute(k, v);
    return l;
  });
  // I rami evidenziati vanno disegnati per ultimi, sopra gli altri.
  $("rami").replaceChildren(...tratti, ...Object.values(strati).flat());

  $("nodi").replaceChildren(...elenco.map(n => {
    const apribile = !doppio && n.figli.length > 0;
    return el("div", { class: `nodo ${classe(n)} ${n.id === scelto ? "scelto" : ""} ${n.specie && viaLista.has(n.id) ? "inlista" : ""}`, "data-id": n.id, style: `left:${n.x}px;top:${n.y}px` },
      el("button", { class: "corpo", title: `${rango(n)}: ${titolo(n)}`, "aria-expanded": apribile ? String(n.mostrati.length > 0) : null, onclick: () => clicca(n.id) },
        foto(n), nomi(n), !n.specie && el("span", { class: "conta", title: "Specie presenti" }, String(n.conta))),
      apribile && el("button", { class: "info", "aria-label": "Scheda di " + titolo(n), onclick: () => scegli(n.id, { scheda: true }) }, "i"));
  }));

  mondo = {
    da, elenco, w: MARGINE * 2 + (SPECIE - da) * PASSO_X + LARGO, h: MARGINE * 2 + Math.max(1, riga) * PASSO_Y + 60,
    usato, alto: MARGINE * 2 + riga * PASSO_Y,
  };
  misura();
  $("vuoto").hidden = radice.conta > 0;
  $("mondo").hidden = radice.conta === 0;
  if (prima != null) $("scorri").scrollTop += (nodi.get(ancora).y - prima) * zoom;
  if (fuoco) document.querySelector(`.nodo[data-id="${CSS.escape(fuoco)}"] .corpo`)?.focus({ preventScroll: true });
}

function misura() {
  const m = $("mondo");
  m.style.width = $("testata").style.width = mondo.w * scalaX() + "px";
  m.style.height = (zoomX == null ? mondo.h : mondo.alto) * zoom + "px";
  $("palco").style.cssText = `width:${mondo.w}px;height:${mondo.h}px;transform:scale(${scalaX()},${zoom})`;
  $("palco").classList.toggle("lontano", zoom < LONTANO);
  $("cento").textContent = Math.max(1, Math.round(zoom * 100)) + "%";
  $("stato-vista").textContent = `da ${LIVELLI[mondo.da]} · ${$("cento").textContent}`;
  // Da molto lontano le intestazioni si sovrapporrebbero.
  const colonne = PASSO_X * scalaX() < 64 ? [] : LIVELLI.slice(mondo.da);
  $("testata").replaceChildren(...colonne.map((l, i) => el("span", { style: `left:${(MARGINE + i * PASSO_X) * scalaX()}px` }, l)));
  // Una riga verticale a metà dello spazio tra due livelli.
  $("colonne").replaceChildren(...colonne.slice(1).map((_, i) => el("span", { style: `left:${(MARGINE + (i + 1) * PASSO_X - (PASSO_X - LARGO) / 2) * scalaX()}px` })));
  // Nella panoramica i nodi sono sagome: si scrive il nome solo dove il ramo è abbastanza alto da contenerlo.
  $("etichette").replaceChildren(...(zoomX == null ? [] : mondo.elenco.filter(n => n.righe * PASSO_Y * zoom >= 17).map(n =>
    el("span", { style: `left:${n.x * zoomX}px;top:${(n.y + ALTO / 2) * zoom}px;max-width:${LARGO * zoomX}px` }, titolo(n)))));
}

function apri(n) {                // se c'è un solo ramo prosegue fino al prossimo bivio
  aperti.add(n.id);
  while (n.figli.length === 1 && n.figli[0].figli.length) aperti.add((n = n.figli[0]).id);
  return n;
}

function clicca(id) {
  const n = nodi.get(id);
  if (confronto && !confronto.b && n.specie) return completaConfronto(n.specie);
  if (zoom < LONTANO) return scegli(id);        // da lontano il clic serve ad avvicinarsi
  let fondo = n;
  if (!n.specie && !confronto?.b) {
    if (aperti.has(id)) aperti.delete(id); else fondo = apri(n);
  }
  scelto = id;
  disegna(id);
  if (n.specie || !stretto()) mostraScheda(n);
  if (aperti.has(id) && fondo.mostrati?.length) {   // porta in vista la colonna appena aperta
    const s = $("scorri"), destra = (fondo.mostrati[0].x + LARGO + MARGINE) * scalaX();
    if (destra > s.scrollLeft + s.clientWidth) s.scrollTo({ left: Math.min(destra - s.clientWidth, (n.x - MARGINE) * scalaX()), behavior: calmo ? "auto" : "smooth" });
  }
}

/** Seleziona un nodo ovunque sia, aprendo i rami che lo contengono. */
function scegli(id, { scheda = true } = {}) {
  const tutti = nodiTutti.get(id);
  if (!tutti) return;
  if (confronto && !confronto.b && tutti.specie) return completaConfronto(tutti.specie);
  if (confronto?.b && !nodi.has(id)) { confronto = null; mostraConfronto(); ricalcola(); }
  if (!nodi.has(id)) {
    azzeraFiltri();
    avvisa("Ho azzerato i filtri per mostrare " + titolo(tutti) + ".");
  }
  if (tutti.livello < partenza) { partenza = tutti.livello; disegnaFiltri(radice.conta); }
  if (zoom < .4) impostaZoom(1);
  const n = nodi.get(id);
  antenati(n).slice(0, -1).forEach(a => aperti.add(a.id));
  scelto = id;
  if (scheda) mostraScheda(n);
  disegna();
  centra(n);
}

function centra(n) {
  const s = $("scorri");
  // Su telefono la scheda copre la parte bassa: il nodo va nel terzo superiore.
  const quota = stretto() && !$("scheda").hidden ? .16 : .45;
  s.scrollTo({ left: (n.x + LARGO / 2) * scalaX() - s.clientWidth * .6, top: n.y * zoom - s.clientHeight * quota, behavior: calmo ? "auto" : "smooth" });
}

/* ---------------------------------------------------------------- filtri */
let menuAperto = null;            // id del pannello aperto: uno solo per volta

function apriMenu(id) {
  menuAperto = id;
  document.querySelectorAll("[data-menu]").forEach(b => {
    b.setAttribute("aria-expanded", String(b.dataset.menu === id));
    $(b.dataset.menu).hidden = b.dataset.menu !== id;
  });
}

/** Un pulsante con tendina per ogni filtro; il contenuto si ridisegna in disegnaFiltri. */
function creaMenuFiltri() {
  $("menu-filtri").replaceChildren(...FILTRI.map(f => el("div", { class: "menu" },
    el("button", { class: "tasto", "data-menu": "filtro-" + f.id, "aria-expanded": "false", "aria-controls": "filtro-" + f.id }),
    el("section", { id: "filtro-" + f.id, class: "tendina", "aria-label": f.titolo, hidden: true }))));
}

function disegnaFiltri(quanti) {
  const totale = dati.specie.length;
  $("conteggio").textContent = quanti === totale ? `${totale} specie` : `${quanti} specie su ${totale}`;
  $("azzera").hidden = !filtrando();
  const fuoco = document.activeElement?.dataset?.chiave;

  $("livelli").replaceChildren(el("fieldset", {}, el("legend", {}, "Mostra solo a partire da"), el("div", { class: "livelli" },
    LIVELLI.slice(0, SPECIE).map((t, v) => el("label", {},
      el("input", { type: "radio", name: "livello", value: v, checked: v === partenza, "data-chiave": "livello" + v,
        onchange: () => { partenza = v; ricalcola(); $("scorri").scrollTo({ left: 0, top: 0 }); } }), el("span", {}, t))))));

  for (const f of FILTRI) {
    const conta = new Map(), pannello = $("filtro-" + f.id), scorrimento = pannello.scrollTop;
    for (const s of dati.specie) if (passa(s, f.id)) for (const v of f.valori(s)) conta.set(v, (conta.get(v) || 0) + 1);
    const esistenti = new Set(dati.specie.flatMap(f.valori)), voci = f.ordine.filter(v => esistenti.has(v)), tolte = tolti[f.id];
    const scelte = voci.filter(v => !tolte.has(v)).length;
    document.querySelector(`[data-menu="filtro-${f.id}"]`).replaceChildren(f.breve || f.titolo,
      ...(tolte.size ? [el("span", { class: "attivi" }, String(scelte))] : []), el("span", { class: "freccia", "aria-hidden": "true" }));
    const tutti = el("input", { type: "checkbox", checked: !tolte.size, "data-chiave": f.id + ":tutti", onchange: () => {
      scelte === voci.length ? voci.forEach(v => tolte.add(v)) : tolte.clear();
      filtraEApri();
    } });
    tutti.indeterminate = scelte > 0 && scelte < voci.length;
    pannello.replaceChildren(el("h2", {}, f.titolo), el("label", { class: "scelta tutti" }, tutti, "Tutti"),
      ...voci.map(v => el("label", { class: "scelta" + (conta.get(v) ? "" : " zero") },
        el("input", { type: "checkbox", checked: !tolte.has(v), "data-chiave": f.id + v, onchange: e => {
          e.target.checked ? tolte.delete(v) : tolte.add(v);
          filtraEApri();
        } }), f.etichetta ? f.etichetta(v) : v, el("span", { class: "n" }, String(conta.get(v) || 0)))),
      ...(f.dedotto ? [el("p", { class: "nota-filtro" }, "Dedotta automaticamente dal testo di Wikipedia: può contenere imprecisioni.")] : []));
    pannello.scrollTop = scorrimento;
  }
  if (fuoco) document.querySelector(`[data-chiave="${CSS.escape(fuoco)}"]`)?.focus({ preventScroll: true });
}

function filtraEApri() {
  if (confronto) { confronto = null; mostraConfronto(); }
  ricalcola();
  // Con pochi risultati conviene vederli subito tutti.
  if (filtrando() && radice.conta <= 40) nodi.forEach(n => aperti.add(n.id));
  else aperti.add("0:Animalia");
  disegna();
  $("scorri").scrollTo({ left: 0, top: 0 });
}

function azzeraFiltri() {
  FILTRI.forEach(f => tolti[f.id].clear());
  ricalcola();
}

/* ---------------------------------------------------------------- scheda */
function parenti(n) {
  // Risale di rango in rango finché trova altri animali: i primi sono i parenti più stretti.
  const visti = new Set([n.specie.id]), esito = [];
  for (let p = (nodiTutti.get(n.id) || n).padre; p && esito.length < 5; p = p.padre) {
    if (p.livello < 2) break;
    for (const s of foglie(p)) if (!visti.has(s.id) && esito.length < 5) { visti.add(s.id); esito.push([s, p]); }
  }
  return esito;
}

function chiudiScheda() { $("scheda").hidden = true; scelto = null; disegna(); }
/** La barra di destra ha due linguette: la card dell'animale e la fonte aperta dalla chat. */
function mostraLinguetta(quale) {
  for (const id of ["card", "fonte"]) {
    $(id).hidden = id !== quale;
    $("linguetta-" + id).setAttribute("aria-selected", String(id === quale));
  }
  $("linguetta-" + quale).disabled = false;
  $("linguetta-card").disabled = !$("card").childElementCount;
  $("scheda").hidden = false;
}

/** Con `apri: false` ridisegna la card senza aprire la barra laterale né cambiare linguetta. */
function mostraScheda(n, { apri = true } = {}) {
  const s = n.specie, t = s || taxon(n), img = immagine(n), completo = nodiTutti.get(n.id) || n;
  inScheda = s;
  const pezzi = [];
  if (img) pezzi.push(el("figure", {}, el("img", { src: img.src, alt: titolo(n) }),
    el("figcaption", {}, "Foto: ", img.autore || "autore indicato su Wikimedia Commons", ", ",
      el("a", { href: img.pagina, target: "_blank", rel: "noopener" }, img.licenza || "licenza"))));

  const corsivo = n.livello >= 5 ? "i" : "span";
  const d = el("div", { class: "dentro" },
    el("h2", { class: titolo(n) === latino(n) ? "lat" : "" }, titolo(n)),
    el("p", { class: "sotto" }, rango(n), titolo(n) !== latino(n) ? [" · ", el(corsivo, { class: "lat" }, latino(n))] : ""));

  if (s) {
    d.append(el("div", { class: "azioni" },
      !n.fuori && el("button", { class: "tasto pieno", id: "al-confronto", onclick: () => alConfronto(s) }),
      !n.fuori && el("button", { class: "tasto", id: "alla-lista", onclick: () => allaLista(s) }),
      n.fuori && !ANTEPRIMA && el("button", { class: "tasto pieno", onclick: e => aggiungiDaCard(e.target, s) }, "Aggiungi all'albero"),
      s.incompleta && !ANTEPRIMA && el("button", { class: "tasto", onclick: e => aggiungiDaCard(e.target, s) }, "Scarica la foto"),
      el("a", { href: s.url, target: "_blank", rel: "noopener" }, "Leggi su Wikipedia")));
    if (s.stato) d.append(
      el("div", { class: "scala", "aria-hidden": "true" }, SCALA.map(c => el("span", c === s.stato ? { class: "qui", style: `--c:${STATI[c][1]};--t:${STATI[c][2]}` } : {}, c))),
      el("p", {}, STATI[s.stato][0]));
    d.append(el("dl", {}, el("dt", {}, "Dieta"), el("dd", {}, s.dieta || ASSENTE), el("dt", {}, "Area"), el("dd", {}, s.aree.join(", ") || ASSENTE)));
  } else if (!n.fuori) {
    d.append(el("p", {}, completo.conta === 1 ? "Contiene 1 specie in questa raccolta." : `Contiene ${completo.conta} specie in questa raccolta.`));
  }
  if (n.fuori) d.append(el("p", { class: "piccolo" }, "Non è nell'albero" + (n.padre.livello ? `: il gruppo più vicino è ${titolo(n.padre)}.` : ".")));
  (t.testo || (s ? "" : "Wikipedia in italiano non ha una voce su questo gruppo.")).split("\n").filter(Boolean).forEach(p => d.append(el("p", {}, p)));
  if (!s) d.append(el("div", { class: "azioni" },
    !n.fuori && !ANTEPRIMA && el("button", { class: "tasto", onclick: () => apriAltre(n.nome) }, "Cerca altre specie qui"),
    t.url && el("a", { href: t.url, target: "_blank", rel: "noopener" }, "Leggi su Wikipedia")));

  const vai = (nodo, ...dentro) => el("li", {}, el("button", { onclick: () => scegli(nodo.id) }, dentro));
  if (n.fuori) d.append(el("h3", {}, "Classificazione"), el("ul", { class: "stirpe" }, n.stirpe.map(([livello, nome]) => {
    const nodo = nodiTutti.get(livello + ":" + nome);
    return nodo ? vai(nodo, el("small", {}, rango(nodo)), el("span", {}, titolo(nodo)))
      : el("li", { class: "assente" }, el("small", {}, LIVELLI[livello]), el("span", {}, nome));
  })));
  else if (completo.padre) d.append(el("h3", {}, "Classificazione"),
    el("ul", { class: "stirpe" }, antenati(completo).slice(0, -1).map(a => vai(a, el("small", {}, rango(a)), el("span", {}, titolo(a))))));
  if (s) {
    const vicini = parenti(n);
    if (vicini.length) d.append(el("h3", {}, "Parenti più stretti nella raccolta"), el("ul", { class: "parenti" }, vicini.map(([v, p]) => {
      const nodo = nodiTutti.get(SPECIE + ":" + v.id);
      return vai(nodo, foto(nodo), el("span", { class: "due" }, el("b", {}, titolo(nodo)), el("span", { class: "piccolo" }, `${rango(p)} ${p.nome}`)));
    })));
  } else if (!n.fuori) d.append(el("h3", {}, "Comprende"), el("ul", { class: "parenti" }, completo.figli.map(f => vai(f, foto(f), nomi(f)))));
  d.append(el("p", { class: "piccolo", style: "margin-top:24px" }, "Testi di Wikipedia in italiano, licenza ",
    el("a", { href: "https://creativecommons.org/licenses/by-sa/4.0/deed.it", target: "_blank", rel: "noopener" }, "CC BY-SA 4.0"), "."));
  $("card").replaceChildren(...pezzi, d);
  aggiornaAzioni();
  if (apri) mostraLinguetta("card");
  $("card").scrollTop = 0;
}

/** Card di una voce che non è nell'albero: `c` arriva dall'archivio offline. */
function mostraCardFuori(c, cliccata) {
  const stirpe = [[0, "Animalia"], ...c.linea.map((nome, i) => [i + 1, nome])].filter(([, nome]) => nome);
  const padre = nodiTutti.get(stirpe.map(v => v.join(":")).findLast(id => nodiTutti.has(id)));
  if (!padre) return avvisa("L'albero è vuoto: non posso mostrare la card.");
  // Il gruppo stesso compare già nel titolo: nella classificazione restano solo quelli che lo contengono.
  const sopra = stirpe.filter(([, nome]) => c.specie || nome !== c.scientifico);
  const suo = LIVELLI.findIndex(l => l.toLowerCase() === c.rango), livello = c.specie ? SPECIE : suo < 0 ? padre.livello : suo;
  const n = { id: "fuori:" + c.id, livello, nome: c.scientifico, padre, figli: [], fuori: true, stirpe: sopra,
    specie: c.specie ? c : null, taxon: c.specie ? null : c, rango: c.rango[0].toUpperCase() + c.rango.slice(1) };
  mostraScheda(n);
  seguiNellAlbero(padre.id, cliccata);
}
/** Evidenzia un nodo per conto della chat. Solo un clic può azzerare i filtri; il confronto resta com'è. */
function seguiNellAlbero(id, cliccata) {
  if (confronto) return;
  if (cliccata || nodi.has(id)) return scegli(id, { scheda: false });
  scelto = null;             // nascosto dai filtri: non deve restare evidenziato un altro animale
  disegna();
}
/** Porta nell'albero la specie della card; senza internet la prende dall'archivio offline, che non ha foto. */
async function aggiungiDaCard(tasto, s) {
  const scritta = tasto.textContent, ancoraQui = () => tasto.isConnected && !$("scheda").hidden;
  tasto.disabled = true;
  tasto.textContent = "Scarico…";
  try {
    const esito = await conPausa(() => aggiungiSpecie([s.id]), t => tasto.textContent = t, ancoraQui);
    const nodo = nodiTutti.get(SPECIE + ":" + esito.ids[0]), inVista = !$("scheda").hidden && !$("card").hidden;
    // Nel frattempo si può aver chiuso la barra, aperto una fonte o iniziato un confronto: la card si aggiorna e basta.
    if (tasto.isConnected) inVista && !confronto ? scegli(nodo.id) : mostraScheda(nodo, { apri: inVista });
    avvisa(esito.offline ? "Aggiunto all'albero senza foto: Wikipedia non è raggiungibile."
      : nodo.specie.incompleta ? "Aggiunto all'albero, ma la foto non è disponibile adesso: riprova più tardi." : titolo(nodo) + " è ora nella raccolta.");
  } catch (e) {
    avvisa(e.message);
    tasto.disabled = false;
    tasto.textContent = scritta;
  }
}

/** Testi dei due pulsanti della scheda, secondo ciò che è già in lista o nel confronto. */
function aggiornaAzioni() {
  if (!$("al-confronto") || !inScheda) return;
  const nel = confronto && [confronto.a?.id, confronto.b?.id].includes(inScheda.id);
  $("al-confronto").textContent = nel ? "Nel confronto" : "Aggiungi al confronto";
  $("al-confronto").disabled = !!nel;
  $("alla-lista").textContent = lista.has(inScheda.id) ? "Togli dalla lista" : "Aggiungi alla lista";
}

/* ---------------------------------------------------------------- lista */
function listaCambiata() {
  ricorda.scrivi("lista", [...lista]);
  ricorda.scrivi("evidenzia", evidenziaLista);
  disegnaLista();
  aggiornaAzioni();
  disegna();
}
function allaLista(s) {
  lista.has(s.id) ? lista.delete(s.id) : lista.add(s.id);
  listaCambiata();
}
/** Apre i rami che portano agli animali in lista; non chiude e non nasconde nulla. */
function apriRamiLista() {
  lista.forEach(id => { const n = nodiTutti.get(SPECIE + ":" + id); if (n) antenati(n).slice(0, -1).forEach(a => aperti.add(a.id)); });
}
function mostraLista() {
  if (confronto) annullaConfronto();
  evidenziaLista = true;
  apriRamiLista();
  listaCambiata();
  apriMenu(null);
  const visibili = [...lista].map(id => nodi.get(SPECIE + ":" + id)).filter(Boolean).sort((a, b) => a.y - b.y);
  if (!visibili.length) return avvisa("I filtri attivi nascondono gli animali della lista.");
  if (zoom < LONTANO) { impostaZoom(1); misura(); }
  centra(visibili[0]);
  if (visibili.length < lista.size) avvisa(`I filtri attivi nascondono ${lista.size - visibili.length} animali della lista.`);
}
function disegnaLista() {
  $("quanti-lista").textContent = lista.size;
  const animali = [...lista].map(id => nodiTutti.get(SPECIE + ":" + id));
  $("lista").replaceChildren(
    el("div", { class: "testa" }, el("h2", {}, "La tua lista"), el("button", { class: "tasto quadro", "aria-label": "Chiudi la lista", onclick: () => apriMenu(null) }, "×")),
    animali.length ? el("ul", { class: "parenti" }, animali.map(n => el("li", {},
      el("button", { onclick: () => { apriMenu(null); scegli(n.id); } }, foto(n), nomi(n)),
      el("button", { class: "togli", "aria-label": `Togli ${titolo(n)} dalla lista`, title: "Togli", onclick: () => allaLista(n.specie) }, "×"))))
      : el("p", {}, "La lista è vuota. Apri la scheda di un animale e scegli «Aggiungi alla lista»."),
    animali.length > 0 && el("label", { class: "scelta" }, el("input", { type: "checkbox", checked: evidenziaLista,
      onchange: e => { evidenziaLista = e.target.checked; if (evidenziaLista) apriRamiLista(); listaCambiata(); } }), "Evidenzia nell'albero"),
    animali.length > 0 && el("div", { class: "azioni" }, el("button", { class: "tasto pieno", onclick: mostraLista }, "Mostra nell'albero"),
      el("button", { class: "tasto", onclick: () => { lista.clear(); listaCambiata(); } }, "Svuota")));
}

/* ---------------------------------------------------------------- confronto */
/** Il primo animale apre il confronto, il secondo lo completa. */
function alConfronto(s) { confronto && !confronto.b ? completaConfronto(s) : iniziaConfronto(s); }
function annullaConfronto() { confronto = null; mostraConfronto(); ricalcola(); }
function iniziaConfronto(s) {
  confronto = { a: s, b: null };
  mostraConfronto();
  ricalcola();
  if (stretto()) $("scheda").hidden = true;
  $("cerca").focus();
}
function completaConfronto(s) {
  if (!confronto.a) return iniziaConfronto(s);
  if (s.id === confronto.a.id) return avvisa("Scegli un animale diverso.");
  confronto.b = s;
  scelto = null;
  $("scheda").hidden = true;
  mostraConfronto();
  ricalcola();
  impostaZoom(Math.max(.55, Math.min(1, $("scorri").clientWidth / mondo.w)));
  misura();
  $("scorri").scrollTo({ left: 0, top: 0 });
}
function chiudiConfronto() {
  const a = confronto.a;
  confronto = null;
  impostaZoom(1);
  mostraConfronto();
  ricalcola();
  scegli(SPECIE + ":" + a.id);
}
function mostraConfronto() {
  const box = $("confronto");
  box.hidden = !confronto;
  $("apri-confronto").setAttribute("aria-pressed", String(!!confronto));
  aggiornaAzioni();
  if (!confronto) return;
  const { a, b } = confronto, nodo = s => nodiTutti.get(SPECIE + ":" + s.id);
  if (!a) {
    box.replaceChildren(el("p", {}, "Scegli il primo animale da confrontare: cercalo per nome o cliccalo nell'albero."),
      el("button", { class: "tasto", onclick: annullaConfronto }, "Annulla"));
    return;
  }
  const na = nodo(a);
  if (!b) {
    box.replaceChildren(foto(na), el("p", {}, "Scegli l'animale da confrontare con ", el("b", {}, titolo(na)), ": cercalo per nome o cliccalo nell'albero."),
      el("button", { class: "tasto", onclick: annullaConfronto }, "Annulla"));
    return;
  }
  const nb = nodo(b), va = new Set(antenati(na)), comune = antenati(nb).filter(n => va.has(n)).at(-1);
  const articolo = ["il regno", "il phylum", "la classe", "l'ordine", "la famiglia", "il genere"][comune.livello];
  const nome = titolo(comune) === comune.nome ? comune.nome : `${titolo(comune)} (${comune.nome})`;
  box.replaceChildren(el("span", { class: "coppia" }, foto(na), foto(nb)),
    el("p", {}, el("b", {}, titolo(na)), " e ", el("b", {}, titolo(nb)), ` hanno in comune ${articolo} `, el("b", {}, nome), ". Da lì in poi i rami si separano."),
    el("button", { class: "tasto", onclick: chiudiConfronto }, "Chiudi confronto"));
}

/* ---------------------------------------------------------------- ricerca */
let voci = [], evidenziata = -1, turno = 0;

function cercaLocale(q) {
  const k = senzaAccenti(q.trim());
  if (!k) return [];
  const punti = n => {
    let m = 0;
    for (const t of [titolo(n), latino(n)].map(senzaAccenti)) {
      const v = t === k ? 5 : t.startsWith(k) ? 4 : t.split(/[\s'’-]+/).some(p => p.startsWith(k)) ? 3 : k.length > 2 && t.includes(k) ? 1 : 0;
      m = Math.max(m, v);
    }
    return m;
  };
  return [...nodiTutti.values()].map(n => [punti(n), n]).filter(([p]) => p)
    .sort(([p, a], [r, b]) => r - p || b.livello - a.livello || titolo(a).length - titolo(b).length).slice(0, 8).map(([, n]) => n);
}

function mostraEsiti(elenco, nota) {
  voci = elenco;
  evidenziata = elenco.length ? 0 : -1;
  const righe = elenco.map((v, i) => el("li", { role: "option", id: "esito" + i, class: v.classe, "aria-selected": String(i === 0),
    onmousedown: e => e.preventDefault(), onclick: () => v.fai(), onmousemove: () => evidenzia(i) }, v.dentro));
  if (nota) righe.unshift(el("li", { class: "nota", role: "presentation" }, nota));
  $("esiti").replaceChildren(...righe);
  $("esiti").hidden = !righe.length;
  $("cerca").setAttribute("aria-expanded", String(righe.length > 0));
  evidenzia(evidenziata);
}
function evidenzia(i) {
  evidenziata = i;
  document.querySelectorAll("#esiti [role=option]").forEach((li, j) => li.setAttribute("aria-selected", String(j === i)));
  i >= 0 ? $("cerca").setAttribute("aria-activedescendant", "esito" + i) : $("cerca").removeAttribute("aria-activedescendant");
  $("esito" + i)?.scrollIntoView({ block: "nearest" });
}
function chiudiEsiti() { turno++; mostraEsiti([]); }

function suggerisci() {
  turno++;
  const q = $("cerca").value.trim();
  if (!q) return chiudiEsiti();
  const trovati = cercaLocale(q);
  const locali = trovati.map(n => ({ dentro: [foto(n), nomi(n), el("small", {}, rango(n))], fai: () => { finisciRicerca(); scegli(n.id); } }));
  if (q.length > 1 && !ANTEPRIMA) locali.push({ classe: "live", dentro: [`Cerca «${q}» su Wikipedia`], fai: () => cercaLive(q) });
  mostraEsiti(locali, trovati.length ? null : "Nessun risultato nella raccolta.");
}
function finisciRicerca() { $("cerca").value = ""; chiudiEsiti(); $("cerca").blur(); }

async function chiedi(url, opzioni) {
  let r, corpo;
  try { r = await fetch(url, opzioni); corpo = await r.json(); }
  catch { throw new Error("Il server locale non risponde. Controlla che la finestra di avvio sia ancora aperta."); }
  if (!r.ok) throw Object.assign(new Error(corpo.errore || "Qualcosa è andato storto."), { attesa: corpo.attesa });
  return corpo;
}

/** Cerca specie su Wikipedia direttamente dal browser: una sola richiesta porta titoli, testi e miniature.
    Il server locale riceve i testi e ne ricava le schede. */
async function cercaWikipedia({ testo = "", taxon = "", offset = 0, quanti = 50 }) {
  const n = [...nodiTutti.values()].find(n => !n.specie && n.nome === taxon), rango = n ? dati.ranghi[n.livello - 1] : "classe";
  const q = new URLSearchParams({ action: "query", format: "json", formatversion: 2, origin: "*",
    generator: "search", gsrnamespace: 0, gsrlimit: quanti, gsroffset: offset,
    gsrsearch: `${testo} hastemplate:Tassobox${taxon ? ` insource:"${rango} ${taxon}"` : ""}`.trim(),
    ...(testo ? {} : { gsrqiprofile: "popular_inclinks_pv" }),       // senza un nome: dalle voci più popolari
    prop: "revisions|pageimages", rvprop: "content", rvslots: "main", piprop: "name|thumbnail", pithumbsize: 250, pilimit: 50 });
  const pausa = attesa => Object.assign(new Error("Wikipedia chiede una pausa: riprova tra un minuto."), { attesa });
  let r, d;
  try { r = await fetch("https://it.wikipedia.org/w/api.php?" + q); }
  catch { throw new Error("Wikipedia non risponde. Controlla la connessione e riprova."); }
  if (r.status === 429) throw pausa(Number(r.headers.get("Retry-After")) || 30);
  try { d = await r.json(); } catch { throw new Error("Wikipedia non risponde. Riprova tra poco."); }
  if (d.error) throw /limit|busy/.test(d.error.code + d.error.info) ? pausa(10) : new Error("Wikipedia non ha potuto eseguire la ricerca.");
  const pagine = (d.query?.pages || []).sort((a, b) => a.index - b.index);
  const { risultati } = pagine.length ? await manda("/api/leggi", { pagine, taxon }) : { risultati: [] };
  return { risultati, prossimo: d.continue?.gsroffset ?? null };
}
const manda = (url, corpo) => chiedi(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });

/** Esegue `fai`; se Wikipedia chiede una pausa breve mostra il conto alla rovescia e riprova. */
async function conPausa(fai, stato, valido) {
  for (;;) {
    try { return await fai(); }
    catch (e) {
      if (!(e.attesa <= 90)) throw e;
      for (let s = e.attesa + 1; s > 0 && valido(); s--) {
        stato(`Wikipedia chiede una pausa: riprovo tra ${s} ${s === 1 ? "secondo" : "secondi"}.`);
        await new Promise(fatto => setTimeout(fatto, 1000));
      }
      if (!valido()) throw e;
    }
  }
}

async function cercaLive(q) {
  const mio = ++turno;
  mostraEsiti([], "Cerco su Wikipedia…");
  try {
    const risultati = (await cercaWikipedia({ testo: q, quanti: 12 })).risultati.slice(0, 8);
    if (mio !== turno) return;
    mostraEsiti(risultati.map(r => ({
      dentro: [el("span", { class: "due" }, el("b", {}, r.nome || r.scientifico), el("i", { class: "lat" }, r.scientifico)), el("small", {}, r.presente ? "Già presente" : "Aggiungi")],
      fai: () => { if (r.presente) { finisciRicerca(); scegli(SPECIE + ":" + r.id); } else aggiungi(r); },
    })), risultati.length ? "Da Wikipedia:" : "Wikipedia non ha trovato specie animali con questo nome.");
  } catch (e) { if (mio === turno) mostraEsiti([], e.message); }
}

/** Aggiunge alla raccolta le voci indicate e ridisegna l'albero. Restituisce { ids, offline }. */
async function aggiungiSpecie(titoli) {
  const esito = await manda("/api/aggiungi", { titoli });
  carica(esito.dati);
  return esito;
}

async function aggiungi(r) {
  const mio = ++turno, nome = r.nome || r.scientifico;
  mostraEsiti([], `Aggiungo ${nome}: scarico voce e immagini…`);
  try {
    const { ids } = await conPausa(() => aggiungiSpecie([r.id]), t => mostraEsiti([], t), () => mio === turno);
    if (mio === turno) { finisciRicerca(); scegli(SPECIE + ":" + ids[0]); }
    avvisa(nome + " è ora nella raccolta.");
  } catch (e) { mio === turno ? mostraEsiti([], e.message) : avvisa(e.message); }
}

/* ---------------------------------------------------------------- eventi */
creaMenuFiltri();
$("cerca").addEventListener("input", suggerisci);
$("cerca").addEventListener("focus", () => $("cerca").value && suggerisci());
$("cerca").addEventListener("blur", chiudiEsiti);
$("cerca").addEventListener("keydown", e => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (voci.length) evidenzia((evidenziata + (e.key === "ArrowDown" ? 1 : -1) + voci.length) % voci.length);
  } else if (e.key === "Enter") { e.preventDefault(); voci[evidenziata]?.fai(); }
  else if (e.key === "Escape") { e.stopPropagation(); finisciRicerca(); }
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (menuAperto) { const b = document.querySelector(`[data-menu="${menuAperto}"]`); apriMenu(null); b.focus(); }
  else if (!$("scheda").hidden) chiudiScheda();
  else if (confronto?.b) chiudiConfronto();
});
$("chiudi-scheda").onclick = chiudiScheda;
$("linguetta-card").onclick = () => mostraLinguetta("card");
$("linguetta-fonte").onclick = () => mostraLinguetta("fonte");
$("azzera").onclick = $("vuoto-azzera").onclick = azzeraFiltri;
const chiudiSuTelefono = () => stretto() && apriMenu(null);      // lì il pannello copre l'albero
$("espandi").onclick = () => { nodi.forEach(n => aperti.add(n.id)); disegna(); if (adattato) adatta(); chiudiSuTelefono(); };
$("comprimi").onclick = () => {
  aperti.clear();
  if (!partenza) aperti.add("0:Animalia");
  impostaZoom(Math.max(zoom, .6));
  disegna();
  $("scorri").scrollTo({ left: 0, top: 0 });
  chiudiSuTelefono();
};
function adatta() {
  const s = $("scorri"), largo = s.clientWidth / mondo.usato, alto = (s.clientHeight - $("testata").offsetHeight) / mondo.alto;
  const z = Math.min(1.2, largo, alto);
  // Un albero molto alto diventerebbe una striscia: sotto la soglia di lettura lo si allarga a tutto schermo.
  z < LONTANO ? impostaZoom(z, Math.min(1, largo)) : impostaZoom(z);
  adattato = true;
  misura();
  s.scrollTo({ left: 0, top: 0 });
}
$("adatta").onclick = adatta;
$("adatta-telefono").onclick = () => { adatta(); apriMenu(null); };
document.querySelectorAll("[data-menu]").forEach(b => b.onclick = () => apriMenu(menuAperto === b.dataset.menu ? null : b.dataset.menu));
document.addEventListener("pointerdown", e => {
  // "Livelli e zoom" resta aperto mentre si esplora l'albero; le altre tendine si chiudono.
  if (menuAperto && (menuAperto !== "vista" || stretto()) && !e.target.closest(".menu")) apriMenu(null);
});
$("apri-confronto").onclick = () => {
  if (confronto?.b) return chiudiConfronto();
  if (confronto) return annullaConfronto();
  confronto = { a: null, b: null };
  mostraConfronto();
  if (stretto()) $("scheda").hidden = true;
  $("cerca").focus();
};
function mostraRighe() {
  $("rami").classList.toggle("senza-righe", !righe);
  $("righe").setAttribute("aria-pressed", String(righe));
  $("colonne").hidden = !righeLivelli;
  $("righe-livelli").setAttribute("aria-pressed", String(righeLivelli));
}
$("righe").onclick = () => { righe = !righe; ricorda.scrivi("righe", righe); mostraRighe(); };
$("righe-livelli").onclick = () => { righeLivelli = !righeLivelli; ricorda.scrivi("righeLivelli", righeLivelli); mostraRighe(); };
mostraRighe();

const TEMI = [["", "Originale"], ["nero", "Nero"], ["bianco", "Bianco"]];
function mostraTema() {
  const nome = TEMI.find(([t]) => t === (document.documentElement.dataset.tema || ""))?.[1] || "Originale";
  $("tema").querySelector("span").textContent = nome;
  $("tema").title = "Cambia tema";
  $("tema").setAttribute("aria-label", `Tema ${nome}: cambia`);
}
$("tema").onclick = () => {
  const radice = document.documentElement, i = TEMI.findIndex(([t]) => t === (radice.dataset.tema || ""));
  const [t] = TEMI[(i + 1) % TEMI.length];
  t ? radice.dataset.tema = t : delete radice.dataset.tema;
  try { t ? localStorage.setItem("tema", t) : localStorage.removeItem("tema"); } catch {}
  mostraTema();
};
mostraTema();
$("cento").onclick = () => ingrandisci(1 / zoom);
function ingrandisci(fattore, cx, cy) {
  const s = $("scorri"), nuovo = Math.min(1.6, Math.max(Math.min(.1, zoom), zoom * fattore));
  cx ??= s.clientWidth / 2; cy ??= s.clientHeight / 2;
  const x = (s.scrollLeft + cx) / scalaX(), y = (s.scrollTop + cy) / zoom;
  impostaZoom(nuovo);
  misura();
  s.scrollLeft = x * zoom - cx;
  s.scrollTop = y * zoom - cy;
}
$("piu").onclick = () => ingrandisci(zoom < LONTANO ? 1.6 : 1.2);
$("meno").onclick = () => ingrandisci(1 / 1.2);
$("scorri").addEventListener("wheel", e => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  const r = $("scorri").getBoundingClientRect();
  ingrandisci(Math.exp(-e.deltaY * .002), e.clientX - r.left, e.clientY - r.top);
}, { passive: false });
$("scorri").addEventListener("pointerdown", e => {
  if (e.pointerType !== "mouse" || e.button || e.target.closest("button")) return;
  const s = $("scorri"), r = s.getBoundingClientRect();
  if (e.clientX - r.left > s.clientWidth || e.clientY - r.top > s.clientHeight) return;   // barre di scorrimento
  const x = e.clientX + s.scrollLeft, y = e.clientY + s.scrollTop;
  s.classList.add("trascina");
  const muovi = m => s.scrollTo(x - m.clientX, y - m.clientY);
  addEventListener("pointermove", muovi);
  addEventListener("pointerup", () => { s.classList.remove("trascina"); removeEventListener("pointermove", muovi); }, { once: true });
});

/* ---------------------------------------------------------------- avvio */
function carica(nuovi) {
  dati = nuovi;
  perId = new Map(dati.specie.map(s => [s.id, s]));
  if (confronto) confronto = { a: confronto.a && perId.get(confronto.a.id), b: confronto.b && perId.get(confronto.b.id) };
  nodiTutti = costruisci(dati.specie)[1];
  lista.forEach(id => perId.has(id) || lista.delete(id));
  disegnaLista();
  ricalcola();
}
chiedi("/api/dati").then(carica)
  .catch(e => { $("conteggio").textContent = "Dati non disponibili"; avvisa(e.message); });
