"""Avvia Ollama se e' spento e scalda il modello, cosi' la prima domanda dell'utente non aspetta il caricamento."""
import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import llm
from .config import CONFIG, DATI

DOMANDA_DI_PROVA = "Cosa mangia il lupo?"
ATTESA_MASSIMA = 60  # secondi concessi a Ollama per rispondere dopo l'avvio
PAUSA = 0.5
TENTATIVI = 3
SENZA_FINESTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Ollama e' in locale: non deve mai passare da un eventuale proxy di sistema.
_rete = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def risponde() -> bool:
    try:
        with _rete.open(CONFIG["ollama_url"] + "/api/version", timeout=3):
            return True
    except (OSError, ValueError):
        return False


def comando() -> str | None:
    nel_path = shutil.which("ollama")
    if nel_path:
        return nel_path
    installato = Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return str(installato) if installato.is_file() else None


def lancia(programma: str) -> subprocess.Popen:
    """Avvia il solo motore. L'app con l'icona, appena aperta, puo' chiudersi per minuti ad installare un aggiornamento.

    Resta nella console di WikiAnimal: chiudendo la finestra si chiude anche lui."""
    indirizzo = urlsplit(CONFIG["ollama_url"])
    ambiente = {**os.environ, "OLLAMA_HOST": f"{indirizzo.hostname}:{indirizzo.port or 80}"}
    senza_console = sys.platform == "win32" and not ctypes.windll.kernel32.GetConsoleWindow()
    with open(DATI / "ollama.log", "wb") as registro:
        return subprocess.Popen([programma, "serve"], env=ambiente, stdin=subprocess.DEVNULL, stdout=registro,
                                stderr=subprocess.STDOUT, creationflags=SENZA_FINESTRA if senza_console else 0)


def si_sta_aggiornando() -> bool:
    """Durante l'installazione di una nuova versione Ollama non va avviato: i suoi file sono in sostituzione."""
    if sys.platform != "win32":
        return False
    try:
        elenco = subprocess.run(["tasklist", "/FI", "IMAGENAME eq OllamaSetup.exe", "/NH"], capture_output=True,
                                timeout=20, creationflags=SENZA_FINESTRA).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return b"ollamasetup" in elenco.lower()


class Interrotto(llm.ErroreLLM):
    """L'avvio non serve piu': domanda fermata o WikiAnimal in chiusura."""


class Avvio:
    def __init__(self):
        self.fase = ""          # come procede l'avvio di Ollama, vuota se non e' in corso
        self.scaldando = False  # il modello si sta caricando
        self.errore = ""        # perche' Ollama non e' partito
        self.processo: subprocess.Popen | None = None  # solo se Ollama l'ha avviato WikiAnimal
        self._in_chiusura = False
        self._falliti = 0
        self._blocco = threading.Lock()  # un avvio alla volta: resta preso per tutta l'attesa
        self._lancio = threading.Lock()  # tra lancio e chiusura: resta preso un istante

    def assicura_ollama(self, risposta: llm.Risposta | None = None) -> None:
        """Ritorna quando Ollama risponde, avviandolo se serve. Chi arriva durante l'avvio ne aspetta l'esito."""
        falliti = self._falliti
        if risponde():
            self.errore = ""
            return
        with self._blocco:
            if self._falliti != falliti:  # l'avvio che si aspettava e' appena fallito: ripeterlo allunga solo l'attesa
                raise llm.ErroreLLM(self.errore)
            self.fase, self.errore = "Avvio Ollama…", ""
            try:
                self._avvia_e_attendi(risposta)
            except Interrotto:
                raise
            except llm.ErroreLLM as e:
                self.errore = str(e)
                self._falliti += 1
                raise
            finally:
                self.fase = ""

    def _avvia_e_attendi(self, risposta: llm.Risposta | None) -> None:
        lanci, scadenza = 0, time.monotonic() + ATTESA_MASSIMA
        while not risponde():
            if self._in_chiusura or (risposta and risposta.chiusa):
                raise Interrotto("Domanda fermata.")
            if urlsplit(CONFIG["ollama_url"]).hostname not in ("127.0.0.1", "localhost"):
                raise llm.ErroreLLM(f"Ollama non risponde all'indirizzo {CONFIG['ollama_url']}.")
            if time.monotonic() > scadenza:
                raise llm.ErroreLLM("Ollama non si avvia. Prova ad aprirlo dal menu Start.")
            if self.processo is None or self.processo.poll() is not None:  # mai avviato, oppure si e' chiuso
                if si_sta_aggiornando():
                    self.fase = "Ollama si sta aggiornando…"
                    scadenza = time.monotonic() + ATTESA_MASSIMA
                    time.sleep(PAUSA)
                    continue
                self.fase = "Avvio Ollama…"
                if lanci < 3:
                    lanci += 1
                    self._lancia()
                    if lanci == 3:
                        scadenza = min(scadenza, time.monotonic() + ATTESA_MASSIMA / 4)
            time.sleep(PAUSA)

    def _lancia(self) -> None:
        programma = comando()
        if not programma:
            raise llm.ErroreLLM("Ollama non è installato su questo PC.")
        with self._lancio:
            if self._in_chiusura:
                raise Interrotto("WikiAnimal si sta chiudendo.")
            try:
                self.processo = lancia(programma)
            except OSError as e:
                raise llm.ErroreLLM("Non riesco ad avviare Ollama. Prova ad aprirlo dal menu Start.") from e

    def chiudi(self) -> None:
        """Chiude Ollama solo se l'ha avviato WikiAnimal, e impedisce a domande rimaste in sospeso di riaccenderlo."""
        with self._lancio:
            self._in_chiusura = True
        if self.processo is None:
            return
        try:
            self.processo.wait(3)  # con Ctrl+C si sta gia' chiudendo da solo
        except subprocess.TimeoutExpired:
            if sys.platform == "win32":  # /T: anche il processo che tiene il modello in memoria
                subprocess.run(["taskkill", "/PID", str(self.processo.pid), "/T", "/F"], capture_output=True,
                               creationflags=SENZA_FINESTRA)
            else:
                self.processo.terminate()

    def scalda(self, via: threading.Event | None = None) -> None:
        """Fa una domanda di prova: carica il modello in memoria. Va eseguito in un thread.

        Ollama si accende subito, il modello si carica dopo `via`: leggere insieme indice e modello rallenta il disco."""
        self.scaldando = True
        risposta = llm.Risposta()
        try:
            self.assicura_ollama()
            if via:
                via.wait()
            self.chiedi(risposta, llm.messaggi(DOMANDA_DI_PROVA, []), massimo=1)  # conta il caricamento, non il testo
            while risposta.riga():
                pass
        except Exception as e:  # la chat deve funzionare anche senza riscaldamento
            print(f"Modello non preparato: {e or type(e).__name__}", file=sys.stderr, flush=True)
        finally:
            risposta.chiudi()
            self.scaldando = False

    def chiedi(self, risposta: llm.Risposta, messaggi: list[dict], massimo: int | None = None) -> None:
        """Invia la domanda. Se Ollama si spegne prima di rispondere (per esempio si aggiorna), lo riavvia e la ripete."""
        for rimasti in reversed(range(TENTATIVI)):
            self.assicura_ollama(risposta)
            try:
                return risposta.apri(messaggi, massimo)
            except llm.OllamaAssente:
                if risposta.chiusa or not rimasti:
                    raise

    def stato(self) -> dict:
        """Per la pagina: `attesa` vuol dire che basta aspettare."""
        if self.fase or self.scaldando:
            return {"pronto": False, "attesa": True, "motivo": self.fase or "Preparo il modello…"}
        s = llm.stato()
        if not s["ollama"] and (self.fase or self.scaldando):  # l'avvio e' cominciato durante il controllo, che e' lento
            return {**s, "attesa": True, "motivo": self.fase or "Preparo il modello…"}
        if not s["ollama"] and self.errore:
            s["motivo"] = self.errore
        return {**s, "attesa": False}
