"use strict";
/* Anteprima online: nella chat si sceglie tra domande registrate, invece di scrivere. Va caricato dopo chat.js. */
{
const APP = "https://github.com/giovannibolla/WikiFauna";
const messaggi = $("chat-messaggi"), modulo = $("chat-modulo"), vuota = $("chat-vuota"), fatte = new Set();
const app = testo => el("a", { href: APP, target: "_blank", rel: "noopener" }, testo);

document.body.prepend(el("p", { class: "fascia" }, el("span", {}, el("b", {}, "Anteprima di WikiFauna."), " La chat mostra risposte registrate."), " ",
  app("Installa l'app per fare le tue domande")));

const elenco = el("div", { class: "proposte", role: "group", "aria-label": "Domande di esempio" });
const nota = el("p", { class: "piccolo nota-esempi" });
vuota.textContent = "Scegli una domanda: vedrai la risposta che l'AI ha dato davvero sul PC di prova, con le sue fonti. Nell'app installata scrivi quello che vuoi, anche offline.";

function proponi(esempi) {
  const restano = esempi.filter(e => !fatte.has(e.domanda));
  elenco.replaceChildren(...restano.map(e => el("button", { type: "button", class: "tasto", onclick: () => chiediEsempio(e, esempi) }, e.domanda)));
  messaggi.append(elenco);
}

function chiediEsempio(e, esempi) {
  fatte.add(e.domanda);
  elenco.remove();
  nota.remove();
  $("chat-domanda").value = e.domanda;
  modulo.requestSubmit();
  // chat.js rimette "Invia" quando la risposta è finita.
  const osserva = new MutationObserver(() => {
    if ($("chat-invia").textContent !== "Invia") return;
    osserva.disconnect();
    setTimeout(() => {                     // dopo che chat.js ha aggiunto fonti e card
      if (!messaggi.querySelector(".risposta")) return;      // nel frattempo si è premuto "Nuova chat"
      nota.textContent = `Risposta registrata e non ritoccata. Sul PC di prova ha richiesto ${e.secondi} secondi.`;
      messaggi.append(nota);
      proponi(esempi);
    });
  });
  osserva.observe($("chat-invia"), { childList: true });
}

window.esempiAnteprima().then(esempi => {
  proponi(esempi);
  $("chat-nuova").addEventListener("click", () => { fatte.clear(); proponi(esempi); });
  if (!stretto()) $("apri-chat").click();
}, () => { vuota.textContent = "Gli esempi non sono disponibili. Ricarica la pagina."; });
}
