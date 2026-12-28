"use strict";
/* Chat con il modello locale. Le fonti e le card si aprono nella barra di destra, disegnata da app.js.
   Il blocco tiene separati i nomi di questo file da quelli degli altri script. */
{
const finestra = $("chat"), messaggi = $("chat-messaggi"), modulo = $("chat-modulo"), campo = $("chat-domanda"), invia = $("chat-invia");
const vuota = $("chat-vuota");
let storia = [];        // scambi conclusi, inviati al server come contesto
let richiesta = null;   // AbortController della risposta in corso
let ultimaCard = 0, ultimaFonte = 0;

/* ---------- apertura ---------- */

function mostraChat(aperta) {
  finestra.hidden = !aperta;
  $("apri-chat").setAttribute("aria-expanded", String(aperta));
  if (aperta) { aggiornaStato(); campo.focus(); } else $("apri-chat").focus();
}
$("apri-chat").onclick = () => mostraChat(finestra.hidden);
$("chat-chiudi").onclick = () => mostraChat(false);
finestra.addEventListener("keydown", e => {
  if (e.key === "Escape") { e.stopPropagation(); mostraChat(false); }
});
/** Su telefono la chat copre la barra laterale: scegliendo una fonte o una card le si lascia il posto. */
const faiPosto = () => stretto() && mostraChat(false);

/* ---------- risposta: Markdown minimo e citazioni, senza mai usare innerHTML ---------- */

function inLinea(testo, fonti) {
  const pezzi = document.createDocumentFragment();
  for (const parte of testo.split(/(\*\*[^\s].*?\*\*(?!\*)|\*[^*\s][^*]*\*|(?:\s?\[\d+(?:\s*,\s*\d+)*\])+[.,;:]?)/)) {
    if (/^\s?\[\d/.test(parte)) {
      // La punteggiatura resta attaccata alla citazione quando la riga va a capo.
      const gruppo = el("span", { class: "gruppo" });
      for (const n of parte.match(/\d+/g).map(Number)) {
        const fonte = fonti[n - 1];
        if (!fonte) continue;    // il modello ha citato una fonte inesistente
        gruppo.append(el("button", { type: "button", class: "cita", title: etichetta(fonte), "aria-label": `Fonte ${n}: ${etichetta(fonte)}`,
          onclick: () => apriFonte(fonte) }, String(n)));
      }
      gruppo.append(parte.match(/[.,;:]?$/)[0]);
      pezzi.append(gruppo);
    } else if (/^\*\*.+\*\*$/.test(parte)) pezzi.append(el("strong", {}, inLinea(parte.slice(2, -2), fonti)));
    else if (/^\*.+\*$/.test(parte)) pezzi.append(el("em", {}, inLinea(parte.slice(1, -1), fonti)));
    else pezzi.append(parte);
  }
  return pezzi;
}

/** Porta `vecchio` allo stato di `nuovo` toccando solo ciò che cambia: durante la scrittura non si perdono
    clic, fuoco e testo selezionato. */
function aggiorna(vecchio, nuovo) {
  const figli = [...nuovo.childNodes];
  figli.forEach((n, i) => {
    const v = vecchio.childNodes[i];
    if (!v) vecchio.append(n);
    else if (v.isEqualNode(n)) return;
    else if (v.nodeType === 3 && n.nodeType === 3) v.data = n.data;
    else if (v.nodeType === 1 && v.tagName === n.tagName && v.className === n.className && v.tagName !== "BUTTON") aggiorna(v, n);
    else v.replaceWith(n);
  });
  while (vecchio.childNodes.length > figli.length) vecchio.lastChild.remove();
}

function mostraRisposta(destinazione, testo, fonti) {
  const contenitore = el("div");
  let elenco = null;
  for (const riga of testo.split("\n")) {
    const voce = riga.match(/^\s*(?:([-*•])|(\d+)[.)])\s+(.*)/);
    if (voce) {
      const tipo = voce[1] ? "UL" : "OL";
      if (elenco?.tagName !== tipo) contenitore.append(elenco = el(tipo, { start: voce[2] }));
      elenco.append(el("li", {}, inLinea(voce[3], fonti)));
    } else if (riga.trim()) {
      elenco = null;
      contenitore.append(el("p", {}, inLinea(riga.replace(/^#+\s*/, ""), fonti)));
    }
  }
  aggiorna(destinazione, contenitore);
}

const nomeDi = v => v.nome && v.nome !== v.titolo ? `${v.nome} (${v.titolo})` : v.titolo;
const etichetta = f => nomeDi(f) + (f.sezione ? `, ${f.sezione}` : "");

function elencoFonti(testo, fonti) {
  const citate = new Set([...testo.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)].flatMap(m => m[1].match(/\d+/g).map(Number)));
  const voci = fonti.map((f, i) => [f, i + 1]).filter(([, n]) => citate.has(n));
  return voci.length > 0 && el("ol", { class: "fonti", "aria-label": "Fonti" }, voci.map(([f, n]) => el("li", {},
    el("button", { type: "button", onclick: () => apriFonte(f) }, el("span", { class: "numero" }, String(n)),
      el("span", {}, nomeDi(f), f.sezione && el("span", { class: "sezione" }, " " + f.sezione))))));
}

/* ---------- card ---------- */

/** Il nodo dell'albero che corrisponde a una voce di Wikipedia, se c'è. */
function nodoDi(carta) {
  if (perId.has(carta.titolo)) return nodiTutti.get(SPECIE + ":" + carta.titolo);
  const gruppi = [...nodiTutti.values()].filter(n => !n.specie);
  // Più gruppi possono rimandare alla stessa voce (l'ordine dei pinguini e la sua unica famiglia): prima il nome esatto.
  return gruppi.find(n => n.nome === carta.titolo) || gruppi.findLast(n => taxon(n).url === carta.url);
}

/** Apre la card di una voce. Se la scelta non viene da un clic, filtri e confronto restano come sono. */
async function apriCarta(carta, { cliccata = false } = {}) {
  const mia = ++ultimaCard, nodo = nodoDi(carta);
  if (nodo) { mostraScheda(nodo); return seguiNellAlbero(nodo.id, cliccata); }
  try {
    const dettagli = await chiediAlServer(`/api/carta/${carta.voce}`);
    if (mia === ultimaCard) mostraCardFuori(dettagli, cliccata);
  } catch (e) { avvisa(e.message); }
}
const elencoCard = carte => el("div", { class: "card-citate", role: "group", "aria-label": "Card" }, carte.map(c =>
  el("button", { type: "button", class: "tasto", title: "Apri la card di " + nomeDi(c), onclick: () => { faiPosto(); apriCarta(c, { cliccata: true }); } }, c.nome || c.titolo)));

/* ---------- conversazione ---------- */

async function* righeDi(risposta) {
  const flusso = risposta.body.pipeThrough(new TextDecoderStream()).getReader();
  let resto = "";
  for (;;) {
    const { value, done } = await flusso.read();
    if (done) break;
    const parti = (resto + value).split("\n");
    resto = parti.pop();
    for (const p of parti) if (p) yield JSON.parse(p);
  }
}

const inFondo = () => messaggi.scrollHeight - messaggi.scrollTop - messaggi.clientHeight < 60;
const vaiInFondo = () => { messaggi.scrollTop = messaggi.scrollHeight; };

async function domandaAlModello(domanda) {
  vuota.hidden = true;
  $("chat-nuova").hidden = false;
  const attesa = el("p", { class: "attesa" }, "Cerco nelle voci…"), contenitore = el("div", { class: "risposta" }, attesa);
  messaggi.append(el("div", { class: "domanda" }, domanda), contenitore);
  vaiInFondo();

  $("chat-annuncio").textContent = "Risposta in preparazione";
  setTimeout(aggiornaStato, 1500);   // se Ollama era spento sta ripartendo: lo si dice in alto
  const mia = richiesta = new AbortController();
  invia.textContent = "Ferma";
  const inizio = Date.now();
  let fonti = [], carte = [], testo = "", nota = "", errore = false, fase = "Cerco nelle voci";
  const orologio = setInterval(() => { attesa.textContent = `${fase}… ${Math.round((Date.now() - inizio) / 1000)} s`; }, 1000);
  try {
    const r = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" }, signal: mia.signal,
      body: JSON.stringify({ domanda, storia: storia.slice(-10) }),
    });
    if (!r.ok) throw new Error(`Il server ha risposto con un errore (${r.status}).`);
    let finita = false;
    for await (const m of righeDi(r)) {
      if (m.tipo === "fonti") { fonti = m.fonti; fase = "Il modello legge le fonti"; }
      else if (m.tipo === "carte") carte = m.carte;
      else if (m.tipo === "errore") throw new Error(m.testo);
      else if (m.tipo === "fine") { finita = true; if (m.troncata) nota = "Risposta interrotta: ha raggiunto la lunghezza massima."; }
      else if (m.tipo === "testo") {
        const segui = inFondo();
        testo += m.testo;
        mostraRisposta(contenitore, testo, fonti);
        if (segui) vaiInFondo();
      }
    }
    if (!finita) throw new Error("La risposta si è interrotta prima della fine.");
  } catch (e) {
    if (e.name === "AbortError") nota = "Risposta fermata.";
    else {
      errore = true;
      nota = e instanceof TypeError ? "Il server locale non risponde. Controlla che la finestra di avvio sia ancora aperta." : e.message;
    }
  } finally {
    clearInterval(orologio);
    attesa.remove();
    if (richiesta === mia) {
      richiesta = null;
      invia.textContent = "Invia";
    }
  }
  aggiornaStato();                       // Ollama può essere ripartito, o essersi fermato, durante la risposta
  if (!contenitore.isConnected) return;  // nel frattempo è iniziata una nuova chat
  const segui = inFondo();
  $("chat-annuncio").textContent = [testo.replace(/[*[\]]/g, " "), nota].filter(Boolean).join(" ");
  if (nota) contenitore.append(el("p", { class: errore ? "errore" : "attesa" }, nota));
  if (testo) {
    contenitore.append(elencoFonti(testo, fonti) || "");
    if (!errore) storia.push({ domanda, risposta: testo, protagonista: carte[0]?.titolo || "" });
  }
  if (carte.length && !errore) {
    contenitore.append(elencoCard(carte));
    apriCarta(carte[0]);
  }
  if (segui) vaiInFondo();
}

modulo.addEventListener("submit", e => {
  e.preventDefault();
  if (richiesta) return richiesta.abort();
  const domanda = campo.value.trim();
  if (!domanda) return;
  campo.value = "";
  adattaCampo();
  domandaAlModello(domanda);
});
campo.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!richiesta) modulo.requestSubmit();   // Invio non deve fermare la risposta in corso
  }
});
function adattaCampo() {
  campo.style.height = "auto";
  campo.style.height = `${campo.scrollHeight + 2}px`;
}
campo.addEventListener("input", adattaCampo);

$("chat-nuova").onclick = () => {
  richiesta?.abort();
  storia = [];
  messaggi.replaceChildren(vuota);
  vuota.hidden = false;
  $("chat-nuova").hidden = true;
  campo.focus();
};

/* ---------- fonte: la voce completa, aperta sul passaggio citato ---------- */

const chiediAlServer = chiedi;       // di app.js

async function apriFonte(fonte) {
  const mia = ++ultimaFonte;
  let v;
  try { v = await chiediAlServer(`/api/voce/${fonte.voce}`); }
  catch (e) { return avvisa(e.message); }
  if (mia !== ultimaFonte) return;   // nel frattempo è stata aperta un'altra fonte

  const d = el("div", { class: "dentro voce" }, el("h2", { class: v.nome && v.nome !== v.titolo ? "" : "lat" }, v.nome || v.titolo),
    v.nome && v.nome !== v.titolo && el("p", { class: "sotto lat" }, v.titolo));
  let citato = null, sezione = "", capoverso = null;
  for (const p of v.passaggi) {
    if (p.sezione !== sezione) {
      sezione = p.sezione;
      d.append(el(p.livello > 2 ? "h4" : "h3", {}, sezione));
    }
    p.testo.split("\n").forEach((riga, i) => {
      if (!riga) return;
      if (i || !p.continua || !capoverso) d.append(capoverso = el("p"));
      else capoverso.append(" ");
      const pezzo = el("span", { class: p.id === fonte.id && "citato" }, riga);
      if (p.id === fonte.id) citato ??= pezzo;
      capoverso.append(pezzo);
    });
  }
  d.append(el("p", { class: "piccolo licenza" }, `Testo di Wikipedia, versione del ${v.data.split("-").reverse().join("/")}, licenza CC BY-SA 4.0. `,
    el("a", { href: v.url, target: "_blank", rel: "noopener noreferrer" }, "Voce originale e autori (richiede internet)")));
  $("fonte").replaceChildren(d);
  faiPosto();
  mostraLinguetta("fonte");
  $("fonte").focus({ preventScroll: true });
  $("fonte").scrollTop = 0;
  if (citato) $("fonte").scrollTop = citato.getBoundingClientRect().top - $("fonte").getBoundingClientRect().top - 60;
}

/* ---------- stato del modello ---------- */

let prossimoStato = 0;
async function aggiornaStato() {
  const s = $("chat-stato");
  clearTimeout(prossimoStato);
  let testo, d = {};
  try {
    d = await (await fetch("/api/stato")).json();
    testo = d.pronto ? "" : d.motivo;
  } catch { testo = "Il server locale non risponde."; }
  if (s.textContent !== testo) s.textContent = testo;   // riscriverlo uguale lo farebbe rileggere agli screen reader
  s.hidden = !testo;
  s.classList.toggle("errore", !d.pronto && !d.attesa);
  if (d.attesa || (richiesta && !d.pronto)) prossimoStato = setTimeout(aggiornaStato, 1000);
}
aggiornaStato();
addEventListener("focus", aggiornaStato);
}
