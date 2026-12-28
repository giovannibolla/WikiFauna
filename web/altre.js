"use strict";
/* Finestra "Ricerca altre specie": sfoglia Wikipedia per gruppo e aggiunge le specie scelte. */

const DOVE = [["", "Tutti gli animali"], ["Mammalia", "Mammiferi"], ["Aves", "Uccelli"], ["Reptilia", "Rettili"], ["Amphibia", "Anfibi"],
  ["Actinopterygii", "Pesci ossei"], ["Chondrichthyes", "Squali e razze"], ["Insecta", "Insetti"], ["Arachnida", "Aracnidi"],
  ["Malacostraca", "Crostacei"], ["Mollusca", "Molluschi"], ["Cnidaria", "Cnidari"], ["Echinodermata", "Echinodermi"]];
const MASSIMO = 20;              // specie per volta: ognuna richiede voce, gruppi e immagini

let trovate = [], scelte = new Set(), prossimo = null, giro = 0;

function apriAltre(taxon = "") {
  const f = $("altre"), voci = [...DOVE];
  if (taxon === "Animalia") taxon = "";
  const nodo = [...nodiTutti.values()].find(n => !n.specie && n.nome === taxon);
  if (nodo && !voci.some(v => v[0] === taxon)) voci.splice(1, 0, [taxon, titolo(nodo) === taxon ? taxon : `${titolo(nodo)} (${taxon})`]);
  f.replaceChildren(
    el("div", { class: "testa" }, el("h2", { id: "altre-titolo" }, "Ricerca altre specie"),
      el("button", { class: "tasto quadro", "aria-label": "Chiudi", onclick: () => f.close() }, "×")),
    el("form", { class: "cerca-altre", onsubmit: e => { e.preventDefault(); nuovaRicerca(); } },
      el("label", {}, "Gruppo", el("select", { id: "altre-dove", onchange: nuovaRicerca }, voci.map(([v, t]) => el("option", { value: v, selected: v === taxon }, t)))),
      el("label", {}, "Nome (facoltativo)", el("input", { id: "altre-nome", type: "search", autocomplete: "off" })),
      el("button", { class: "tasto" }, "Cerca")),
    el("div", { id: "altre-esiti", class: "altre-esiti" }),
    el("div", { class: "piede" }, el("p", { id: "altre-stato", role: "status" }),
      el("button", { id: "altre-ancora", class: "tasto", type: "button", onclick: () => cercaAltre() }, "Mostra altre"),
      el("button", { id: "altre-aggiungi", class: "tasto pieno", type: "button", onclick: aggiungiScelte }, "Aggiungi")));
  f.showModal();
  nuovaRicerca();
}

function nuovaRicerca() {
  trovate = []; scelte.clear(); prossimo = 0;
  $("altre-esiti").replaceChildren();
  cercaAltre();
}

async function cercaAltre() {
  const mio = ++giro, taxon = $("altre-dove").value, testo = $("altre-nome").value.trim(), valido = () => mio === giro;
  let nuove = 0;
  statoAltre("Cerco su Wikipedia…", true);
  try {
    // Alcune pagine di risultati contengono quasi solo specie già presenti: se serve si prosegue.
    for (let n = 0; n < 4 && nuove < 12 && prossimo != null; n++) {
      const r = await conPausa(() => cercaWikipedia({ testo, taxon, offset: prossimo }), t => statoAltre(t, true), valido);
      if (!valido()) return;
      const visti = new Set(trovate.map(s => s.id));
      // Sfogliando si propongono solo specie; le sottospecie si trovano cercandole per nome.
      const buone = r.risultati.filter(s => !s.presente && !visti.has(s.id) && (testo || s.rango === "specie"))
        .sort((a, b) => !a.miniatura - !b.miniatura);
      trovate.push(...buone);
      nuove += buone.length;
      prossimo = r.prossimo;
      $("altre-esiti").append(...buone.map(carta));
    }
    statoAltre(trovate.length ? null : prossimo ? "Ancora niente di nuovo: prova con «Mostra altre»." : "Nessuna specie nuova trovata.");
  } catch (e) {
    if (!valido()) return;
    statoAltre(e.message);
    $("altre-ancora").textContent = "Riprova";
  }
}

function carta(s) {
  const vuota = () => el("span", { class: "foto" }, s.scientifico[0]);
  const img = s.miniatura && el("img", { class: "foto", src: s.miniatura, alt: "", loading: "lazy" });
  if (img) img.onerror = () => img.replaceWith(vuota());
  return el("label", { class: "carta" },
    el("input", { type: "checkbox", onchange: e => {
      if (e.target.checked && scelte.size >= MASSIMO) { e.target.checked = false; return statoAltre(`Puoi aggiungerne al massimo ${MASSIMO} per volta.`); }
      e.target.checked ? scelte.add(s.id) : scelte.delete(s.id);
      statoAltre();
    } }), img || vuota(),
    el("span", { class: "due" }, el("b", { title: s.nome || s.scientifico }, s.nome || s.scientifico), el("i", { class: "lat" }, s.scientifico)));
}

function statoAltre(testo, occupato = false) {
  const n = scelte.size;
  $("altre-stato").textContent = testo ?? (n ? `${n} ${n === 1 ? "specie scelta" : "specie scelte"}` : "Scegli le specie da aggiungere all'albero.");
  $("altre-aggiungi").textContent = n ? `Aggiungi ${n} specie` : "Aggiungi";
  $("altre-aggiungi").disabled = occupato || !n;
  $("altre-ancora").disabled = occupato;
  $("altre-ancora").textContent = "Mostra altre";
  $("altre-ancora").hidden = prossimo == null;
}

async function aggiungiScelte() {
  const n = scelte.size, mio = ++giro;
  statoAltre(`Scarico ${n === 1 ? "voce e immagini" : `voci e immagini di ${n} specie`}…`, true);
  $("altre-esiti").inert = true;
  try {
    const { ids } = await conPausa(() => aggiungiSpecie([...scelte]), t => statoAltre(t, true), () => mio === giro);
    ids.forEach(id => antenati(nodiTutti.get(SPECIE + ":" + id)).slice(0, -1).forEach(a => aperti.add(a.id)));
    if (mio === giro) $("altre").close();
    scegli(SPECIE + ":" + ids[0]);
    avvisa(ids.length === 1 ? "Specie aggiunta alla raccolta." : `${ids.length} specie aggiunte alla raccolta.`);
  } catch (e) { mio === giro ? statoAltre(e.message) : avvisa("Specie non aggiunte: " + e.message); }
  finally { $("altre-esiti").inert = false; }
}

$("altre").addEventListener("close", () => giro++);
