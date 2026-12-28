"use strict";
/* Quiz a risposta multipla. Le domande nascono dai dati della raccolta: classificazione, nomi, foto e
   stato di conservazione. Dieta e area restano fuori perché sono dedotte dal testo e a volte sbagliate. */

const QUANTE = 10;
const UN = { Mammiferi: "un mammifero", Uccelli: "un uccello", Rettili: "un rettile", Anfibi: "un anfibio", Pesci: "un pesce",
  Insetti: "un insetto", Aracnidi: "un aracnide", Crostacei: "un crostaceo", Molluschi: "un mollusco" };
const ORDINE = 2, FAMIGLIA = 3, GENERE = 4;          // posizioni in specie.linea

let partita = null;

const caso = n => Math.floor(Math.random() * n);
function mescola(v) {
  v = [...v];
  for (let i = v.length - 1; i > 0; i--) { const j = caso(i + 1); [v[i], v[j]] = [v[j], v[i]]; }
  return v;
}
const uno = v => v[caso(v.length)];
const giocabili = () => dati.specie.filter(s => s.immagine && s.nome);
const nomeGruppo = t => dati.taxa[t]?.nome ? `${dati.taxa[t].nome} (${t})` : t;

/** Tre alternative con nomi diversi tra loro, o null se non bastano. */
function tre(candidati, giusta) {
  const nomi = new Set([giusta.nome.toLowerCase()]), v = [];
  for (const s of mescola(candidati)) {
    if (nomi.has(s.nome.toLowerCase())) continue;
    nomi.add(s.nome.toLowerCase());
    if (v.push(s) === 3) return v;
  }
  return null;
}
const conFoto = (giusta, altre) => mescola([giusta, ...altre]).map(s => ({ specie: s, giusta: s === giusta }));

/* Ogni tipo riceve la specie protagonista (del tema scelto) e tutte le specie giocabili. */
const TIPI = {
  gruppo(s, tutte) {
    if (!UN[s.gruppo]) return null;
    const altre = tre(tutte.filter(t => t.gruppo !== s.gruppo), s);
    return altre && { testo: `Quale di questi è ${UN[s.gruppo]}?`, opzioni: conFoto(s, altre), spiega: `${s.nome} è ${UN[s.gruppo]}.` };
  },
  nome(s, tutte) {
    const altre = tre(tutte.filter(t => t.gruppo === s.gruppo && t.linea[GENERE] !== s.linea[GENERE]), s);
    return altre && { testo: "Che animale è questo?", foto: s, spiega: `${s.nome}, nome scientifico ${s.scientifico}.`,
      opzioni: mescola([s, ...altre]).map(t => ({ testo: t.nome, giusta: t === s })) };
  },
  trova(s, tutte) {
    const altre = tre(tutte.filter(t => t.gruppo === s.gruppo && t.linea[GENERE] !== s.linea[GENERE]), s);
    return altre && { testo: `Quale di queste foto mostra: ${s.nome}?`, opzioni: conFoto(s, altre), spiega: `Il nome scientifico è ${s.scientifico}.` };
  },
  appartiene(s, tutte) {
    const r = uno([ORDINE, FAMIGLIA]), t = s.linea[r];
    if (!t) return null;
    const altre = tre(tutte.filter(x => x.gruppo === s.gruppo && x.linea[r] && x.linea[r] !== t), s);
    const dove = (r === ORDINE ? "all'ordine " : "alla famiglia ") + nomeGruppo(t);
    return altre && { testo: `Quale di questi appartiene ${dove}?`, opzioni: conFoto(s, altre), spiega: `${s.nome} appartiene ${dove}.` };
  },
  parente(s, tutte) {
    const f = s.linea[FAMIGLIA], vicini = tutte.filter(t => f && t !== s && t.linea[FAMIGLIA] === f && t.nome !== s.nome);
    if (!vicini.length) return null;
    const g = uno(vicini), altre = tre(tutte.filter(t => t.gruppo === s.gruppo && t.linea[FAMIGLIA] && t.linea[FAMIGLIA] !== f), g);
    return altre && { testo: `Chi è il parente più stretto di: ${s.nome}?`, foto: s, opzioni: conFoto(g, altre),
      spiega: `${s.nome} e ${g.nome} appartengono entrambi alla famiglia ${nomeGruppo(f)}.` };
  },
  intruso(s, tutte) {
    const vicine = tutte.filter(t => t.gruppo === s.gruppo && t.linea[ORDINE]), ordini = new Map();
    vicine.forEach(t => t.linea[ORDINE] !== s.linea[ORDINE] && ordini.set(t.linea[ORDINE], [...(ordini.get(t.linea[ORDINE]) || []), t]));
    const adatti = [...ordini].filter(([, v]) => v.length >= 3);
    if (!s.linea[ORDINE] || !adatti.length) return null;
    const [o, v] = uno(adatti), altre = tre(v, s);
    return altre && { testo: "Tre di questi animali appartengono allo stesso ordine. Qual è l'intruso?", opzioni: conFoto(s, altre),
      spiega: `Gli altri tre sono dell'ordine ${nomeGruppo(o)}; ${s.nome} è dell'ordine ${nomeGruppo(s.linea[ORDINE])}.` };
  },
  stato(s, tutte) {
    if (!["VU", "EN", "CR", "EX"].includes(s.stato)) return null;
    const altre = tre(tutte.filter(t => t.stato && t.stato !== "DD" && t.stato !== s.stato), s);
    return altre && { testo: `Quale di queste specie è classificata «${STATI[s.stato][0]}»?`, opzioni: conFoto(s, altre),
      spiega: [s, ...altre].map(t => `${t.nome}: ${STATI[t.stato][0].toLowerCase()}`).join("; ") + "." };
  },
  qualeStato(s) {
    const possibili = ["LC", "VU", "EN", "CR", "EX"];
    if (!possibili.includes(s.stato)) return null;
    const v = [s.stato, ...mescola(possibili.filter(c => c !== s.stato)).slice(0, 3)].sort((a, b) => possibili.indexOf(a) - possibili.indexOf(b));
    return { testo: `Qual è lo stato di conservazione di: ${s.nome}?`, foto: s, spiega: `${s.nome}: ${STATI[s.stato][0].toLowerCase()}.`,
      opzioni: v.map(c => ({ testo: STATI[c][0], giusta: c === s.stato })) };
  },
};
const COMUNI = ["gruppo", "nome", "trova", "appartiene", "parente", "intruso"];

function temi() {
  const tutte = giocabili();
  return [
    { nome: "Generale", nota: "Domande su tutti gli animali", specie: tutte, tipi: [...COMUNI, "gruppo", "stato"] },
    { nome: "Parentele", nota: "Famiglie, ordini e intrusi", specie: tutte, tipi: ["appartiene", "parente", "intruso"] },
    { nome: "Specie a rischio", nota: "Stato di conservazione", specie: tutte.filter(s => ["VU", "EN", "CR", "EX"].includes(s.stato)), tipi: ["stato", "qualeStato"] },
    ...GRUPPI.map(g => ({ nome: g, specie: tutte.filter(s => s.gruppo === g), tipi: COMUNI })),
  ].filter(t => t.specie.length >= 4);
}

function domande(tema) {
  const tutte = giocabili(), esito = [], usate = new Set();
  // Prima ogni specie una volta sola; se il tema ne ha poche si ripassa con un altro tipo di domanda.
  for (let giro = 0; giro < 4 && esito.length < QUANTE; giro++) {
    for (const s of mescola(tema.specie)) {
      if (esito.length >= QUANTE) break;
      for (const tipo of mescola(tema.tipi)) {
        // Con meno di dieci specie "gruppo" diventerebbe sempre la stessa domanda.
        const doppia = usate.has(tipo + s.id) || esito.filter(d => d.tipo === tipo).length >= Math.ceil(QUANTE / new Set(tema.tipi).size) + 1;
        const d = !doppia && TIPI[tipo](s, tutte);
        if (!d) continue;
        usate.add(tipo + s.id);
        esito.push({ ...d, tipo, specie: s });
        break;
      }
    }
  }
  return esito;
}

/* ---------------------------------------------------------------- schermate */
function schermo(titoloFinestra, ...contenuto) {
  const f = $("quiz");
  f.replaceChildren(el("div", { class: "testa" }, el("h2", { id: "quiz-titolo", tabindex: "-1" }, titoloFinestra),
    el("button", { class: "tasto quadro", "aria-label": "Chiudi il quiz", onclick: () => f.close() }, "×")), ...contenuto.flat().filter(Boolean));
  if (!f.open) f.showModal();
  f.scrollTop = 0;
}

function scegliTema() {
  partita = null;
  schermo("Scegli un argomento", el("div", { class: "temi" }, temi().map(t => el("button", { class: "tema", onclick: () => inizia(t) },
    el("img", { src: uno(t.specie).immagine.src, alt: "" }),
    el("span", { class: "due" }, el("b", {}, t.nome), el("span", { class: "piccolo" }, t.nota || `${t.specie.length} specie`))))));
}

function inizia(tema) {
  partita = { tema, domande: domande(tema), i: 0, giuste: 0, sbagliate: [] };
  mostraDomanda();
}

const credito = s => el("span", { class: "credito" }, `Foto: ${s.immagine.autore || "Wikimedia Commons"}, ${s.immagine.licenza}`);

function mostraDomanda() {
  const { domande: tutte, i, giuste, tema } = partita, d = tutte[i], immagini = !!d.opzioni[0].specie;
  schermo(tema.nome,
    el("div", { class: "passo" }, el("progress", { max: tutte.length, value: i, "aria-label": "Avanzamento" }), el("span", {}, `Domanda ${i + 1} di ${tutte.length}`), el("span", { id: "quiz-punti" }, `Punti: ${giuste}`)),
    el("p", { class: "domanda", id: "domanda" }, d.testo),
    d.foto && el("img", { class: "soggetto" + (immagini ? " piccola" : ""), src: d.foto.immagine.src, alt: "Animale della domanda" }),
    // Finché non si risponde, nomi e testi alternativi non devono svelare la soluzione.
    el("div", { class: "opzioni" + (immagini ? "" : " testuali"), role: "group", "aria-labelledby": "domanda" }, d.opzioni.map((o, n) =>
      el("button", { class: "opzione", onclick: () => rispondi(n) }, o.specie && el("img", { src: o.specie.immagine.src, alt: `Foto ${n + 1}` }),
        el("span", { class: "dida" }, el("span", { class: "numero" }, String(n + 1)), o.testo && el("b", {}, o.testo))))),
    el("div", { class: "piede" }, el("p", { id: "quiz-esito", role: "status" }),
      el("button", { id: "avanti", class: "tasto pieno", hidden: true, onclick: avanti }, i + 1 < tutte.length ? "Avanti" : "Vedi il risultato")));
  $("quiz-titolo").focus({ preventScroll: true });
}

function rispondi(n) {
  const d = partita.domande[partita.i];
  if (d.risposta != null) return;
  d.risposta = n;
  const bene = d.opzioni[n].giusta;
  bene ? partita.giuste++ : partita.sbagliate.push(d);
  document.querySelectorAll("#quiz .opzione").forEach((b, j) => {
    const o = d.opzioni[j];
    b.disabled = true;
    b.classList.add(o.giusta ? "giusta" : j === n ? "errata" : "spenta");
    b.querySelector(".numero").textContent = o.giusta ? "✓" : j === n ? "✗" : j + 1;
    if (o.specie) b.querySelector(".dida").append(el("span", { class: "due" }, el("b", { title: o.specie.nome }, o.specie.nome), credito(o.specie)));
  });
  if (d.foto) document.querySelector("#quiz .soggetto").after(credito(d.foto));
  $("quiz-esito").replaceChildren(el("b", { class: bene ? "bene" : "male" }, bene ? "Giusto! " : "Sbagliato. "), d.spiega);
  $("quiz-punti").textContent = `Punti: ${partita.giuste}`;
  $("avanti").hidden = false;
  $("avanti").focus();
}

function avanti() {
  if (++partita.i < partita.domande.length) return mostraDomanda();
  const { giuste, domande: d, sbagliate, tema } = partita, quota = giuste / d.length;
  schermo(tema.nome,
    el("p", { class: "punteggio" }, `${giuste} su ${d.length}`),
    el("p", {}, quota === 1 ? "Tutte giuste!" : quota >= .7 ? "Ottimo risultato." : quota >= .4 ? "Buona base: riprova per migliorare." : "Esplora l'albero e riprova."),
    sbagliate.length > 0 && [el("h3", {}, "Da ripassare"), el("ul", { class: "parenti" }, sbagliate.map(x => el("li", {},
      el("button", { onclick: () => { $("quiz").close(); scegli(SPECIE + ":" + x.specie.id); } },
        el("img", { class: "foto", src: x.specie.immagine.src, alt: "" }), el("span", {}, el("b", {}, x.specie.nome), el("br"), el("span", { class: "piccolo" }, x.spiega))))))],
    el("div", { class: "piede" }, el("button", { class: "tasto", onclick: scegliTema }, "Cambia argomento"), el("button", { class: "tasto pieno", onclick: () => inizia(tema) }, "Gioca ancora")));
}

$("apri-quiz").onclick = () => partita && partita.i < partita.domande.length ? $("quiz").showModal() : scegliTema();   // riprende la partita interrotta
$("quiz").addEventListener("keydown", e => {
  const d = partita?.domande[partita.i];
  if (d && d.risposta == null && /^[1-4]$/.test(e.key) && d.opzioni[e.key - 1]) { e.preventDefault(); rispondi(e.key - 1); }
});
