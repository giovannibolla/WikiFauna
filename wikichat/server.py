"""Server locale: albero degli animali con la chat, risposte in streaming e lettura delle voci. Ascolta solo su questo PC."""
import json
import sys
import threading
import webbrowser

import anyio
import requests
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from biologia import api, wiki

from . import llm
from .avvio import DOMANDA_DI_PROVA, Avvio
from .cerca import Motore, approfondimento
from .config import CONFIG, RADICE

NIENTE_FONTI = "Non trovo questa informazione nelle voci scaricate."


class Scambio(BaseModel):
    domanda: str = Field(max_length=2000)
    risposta: str = Field(max_length=20000)
    protagonista: str = Field(default="", max_length=300)  # titolo della card aperta con quella risposta


class Richiesta(BaseModel):
    domanda: str = Field(min_length=1, max_length=2000)
    storia: list[Scambio] = Field(default=[], max_length=50)


class File(StaticFiles):
    def __init__(self, memoria: str, **opzioni):
        super().__init__(**opzioni)
        self.memoria = memoria

    def file_response(self, *argomenti, **opzioni):
        risposta = super().file_response(*argomenti, **opzioni)
        risposta.headers["Cache-Control"] = self.memoria
        return risposta


def riga(tipo: str, **dati) -> str:
    return json.dumps({"tipo": tipo, **dati}, ensure_ascii=False) + "\n"


async def in_thread(funzione, *argomenti):
    """Come run_in_threadpool, ma se il browser si scollega non aspetta la fine del thread."""
    return await anyio.to_thread.run_sync(funzione, *argomenti, abandon_on_cancel=True)


def crea_app(motore: Motore, avvio: Avvio | None = None) -> FastAPI:
    avvio = avvio or Avvio()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # Rifiuta richieste arrivate con un altro nome host (siti esterni che puntano a 127.0.0.1).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_exception_handler(requests.RequestException, api.senza_rete)
    app.include_router(api.crea_rotte(motore))

    @app.get("/")
    def pagina():
        return FileResponse(RADICE / "web" / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/stato")
    def stato():
        return {**avvio.stato(), "voci": motore.numero_voci, "modello": CONFIG["modello_llm"]}

    @app.get("/api/voce/{id_}")
    def voce(id_: int):
        v = motore.voce(id_)
        if v is None:
            raise HTTPException(404, "Voce non trovata")
        return v

    @app.post("/api/chat")
    async def chat(r: Richiesta):
        storia = [s.model_dump() for s in r.storia]
        domanda, dettagli = r.domanda.strip(), False
        while storia and approfondimento(domanda):  # "spiegami meglio": si rifa' la domanda a cui si riferisce
            domanda, dettagli = storia.pop()["domanda"], True

        async def flusso():
            risposta, testo_intero = llm.Risposta(), ""
            try:
                precedenti = [await run_in_threadpool(motore.riferimento, s["domanda"], s["protagonista"])
                              for s in reversed(storia)]
                fonti = await run_in_threadpool(motore.cerca, domanda, precedenti)
                argomento = await run_in_threadpool(motore.argomento, domanda, precedenti)
                yield riga("fonti", fonti=fonti)
                if not fonti:
                    yield riga("testo", testo=NIENTE_FONTI)
                    yield riga("fine", troncata=False)
                    return
                await in_thread(avvio.chiedi, risposta, llm.messaggi(domanda, fonti, argomento, dettagli))
                while linea := await in_thread(risposta.riga):
                    pezzo = json.loads(linea)
                    if pezzo.get("error"):
                        raise llm.ErroreLLM(f"Ollama si è interrotto: {pezzo['error'][:300]}")
                    if testo := pezzo.get("message", {}).get("content"):
                        testo_intero += testo
                        yield riga("testo", testo=testo)
                    if pezzo.get("done"):
                        carte = await run_in_threadpool(motore.protagonisti, domanda, precedenti, fonti, testo_intero)
                        yield riga("carte", carte=[{**c, "url": wiki.url_voce(c["titolo"])} for c in carte])
                        yield riga("fine", troncata=pezzo.get("done_reason") == "length")
                        return
                raise llm.ErroreLLM("La risposta si è interrotta prima della fine.")
            except llm.ErroreLLM as e:
                yield riga("errore", testo=str(e))
            except Exception as e:
                print(f"Errore durante la risposta: {type(e).__name__}: {e}", file=sys.stderr)
                yield riga("errore", testo="Si è verificato un errore imprevisto. Riprova.")
            finally:
                risposta.chiudi()  # se la pagina viene chiusa o si preme Ferma, Ollama smette di generare

        return StreamingResponse(flusso(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})

    # Il nome delle foto dipende dal contenuto: non cambiano mai. Il resto si ricontrolla a ogni apertura.
    app.mount("/static/img", File("public, max-age=31536000, immutable", directory=wiki.CARTELLA_IMG, check_dir=False))
    app.mount("/static", File("no-cache", directory=RADICE / "web"))
    return app


def main() -> None:
    import uvicorn
    print("Carico l'indice...", flush=True)
    avvio = Avvio()
    try:
        indice_aperto = threading.Event()
        threading.Thread(target=avvio.scalda, args=(indice_aperto,), daemon=True).start()
        try:
            motore = Motore()
        except FileNotFoundError as e:
            sys.exit(str(e))
        indice_aperto.set()
        threading.Thread(target=motore.cerca, args=(DOMANDA_DI_PROVA,), daemon=True).start()  # scalda anche la ricerca
        indirizzo = f"http://127.0.0.1:{CONFIG['porta']}"
        print(f"WikiAnimal e' pronta su {indirizzo}  (Ctrl+C per chiudere)", flush=True)
        if "--senza-browser" not in sys.argv:
            threading.Timer(1, webbrowser.open, [indirizzo]).start()
        uvicorn.run(crea_app(motore, avvio), host="127.0.0.1", port=CONFIG["porta"], log_level="warning",
                    timeout_graceful_shutdown=2)  # chiudendo non si aspetta la fine di una risposta in corso
    finally:
        avvio.chiudi()


if __name__ == "__main__":
    main()
