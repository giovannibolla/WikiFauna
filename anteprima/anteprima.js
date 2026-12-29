"use strict";
/* Anteprima online: al posto del server locale rispondono file già pronti. Va caricato prima di app.js. */
window.ANTEPRIMA = true;
{
const rete = window.fetch.bind(window);
const aspetta = ms => new Promise(fatto => setTimeout(fatto, ms));
const esempi = rete("esempi.json").then(r => r.json());
esempi.catch(() => {});                    // l'errore si mostra quando si apre la chat
window.esempiAnteprima = () => esempi;

/** Ripete una risposta registrata nello stesso formato del server, più in fretta dell'originale. */
function ripeti(e, segnale) {
  const codifica = new TextEncoder();
  return new Response(new ReadableStream({
    async start(flusso) {
      const manda = m => flusso.enqueue(codifica.encode(JSON.stringify(m) + "\n"));
      try {
        manda({ tipo: "fonti", fonti: e.fonti });
        await aspetta(500);
        for (const parola of e.testo.match(/\s*\S+/g)) {
          segnale?.throwIfAborted();
          manda({ tipo: "testo", testo: parola });
          await aspetta(25);
        }
        manda({ tipo: "carte", carte: e.carte || [] });
        manda({ tipo: "fine", troncata: e.troncata });
        flusso.close();
      } catch (errore) { flusso.error(errore); }
    },
  }));
}

window.fetch = async (url, opzioni) => {
  const [, tipo, id] = String(url).match(/^\/api\/(\w+)(?:\/(\d+))?$/) || [];
  if (!tipo) return rete(url, opzioni);
  if (tipo === "dati") return rete("dati.json");
  if (tipo === "stato") return Response.json({ pronto: true });
  if (tipo === "voce") return rete(`voci/${id}.json`);
  if (tipo === "carta") return rete(`carte/${id}.json`);
  const e = tipo === "chat" && (await esempi).find(e => e.domanda === JSON.parse(opzioni.body).domanda);
  return e ? ripeti(e, opzioni.signal) : Response.json({ errore: "Questa funzione c'è solo nell'app installata." }, { status: 404 });
};
}
