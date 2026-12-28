"""Prima installazione: scarica il modello di ricerca e i dati gia' pronti, controllandone l'impronta."""
import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

import requests

from . import avvio, llm
from .config import CONFIG, DATI, MODELLO_RICERCA

MODELLO = ("https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/resolve/"
           "faf4aa4225822f3bc6376869cb1164e8e3feedd0/")
FILE_MODELLO = {
    "tokenizer.json": "fa685fc160bbdbab64058d4fc91b60e62d207e8dc60b9af5c002c5ab946ded00",
    "model_optimized.onnx": "634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99",
}
PACCHETTO = "https://github.com/giovannibolla/WikiAnimal/releases/download/dati-1/wikianimal-dati.zip"
IMPRONTA_PACCHETTO = "38055f1ff9515a9536330ea3df6417d56239e631f54aa6bd65670cef20329bb4"
ESSENZIALI = ("wiki.db", "animali.json", "img")


def impronta(file: Path) -> str:
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def scarica(url: str, file: Path, attesa: str) -> None:
    """Scarica in un file provvisorio: se si interrompe, la volta dopo riprende da li'."""
    parziale = file.with_name(file.name + ".parziale")
    parziale.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        fatti = parziale.stat().st_size if parziale.exists() else 0
        with requests.get(url, stream=True, timeout=60, headers={"Range": f"bytes={fatti}-"} if fatti else {}) as r:
            if r.status_code != 416:            # 416: il provvisorio era gia' completo
                r.raise_for_status()
                if r.status_code != 206:
                    fatti = 0
                totale = fatti + int(r.headers.get("Content-Length", 0))
                with parziale.open("ab" if fatti else "wb") as f:
                    for pezzo in r.iter_content(1 << 20):
                        f.write(pezzo)
                        fatti += len(pezzo)
                        print(f"\r  {file.name}: {fatti / 1e6:.0f} di {totale / 1e6:.0f} MB", end="", flush=True)
                print()
        if impronta(parziale) == attesa:
            parziale.replace(file)
            return
        parziale.unlink()       # rovinato: si ricomincia una volta da capo
    sys.exit(f"{file.name} non corrisponde al file atteso: riprova piu' tardi.")


def installa_modello() -> None:
    for nome, attesa in FILE_MODELLO.items():
        if not (MODELLO_RICERCA / nome).exists():
            scarica(MODELLO + nome, MODELLO_RICERCA / nome, attesa)


def installa_dati(pacchetto: Path | None = None) -> None:
    """Aggiunge solo cio' che manca: le specie aggiunte da chi usa l'app non vengono mai sovrascritte."""
    if all((DATI / x).exists() for x in ESSENZIALI):
        return
    scaricato = DATI / "wikianimal-dati.zip"
    if pacchetto is None:
        if not scaricato.exists():
            scarica(PACCHETTO, scaricato, IMPRONTA_PACCHETTO)
        pacchetto = scaricato
    print("  Estraggo i dati...", flush=True)
    DATI.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pacchetto) as z:
        # wiki.db per ultimo e con un nome provvisorio: se si interrompe, non resta un archivio a meta'.
        for nome in sorted(z.namelist(), key=lambda n: n == "wiki.db"):
            if not (DATI / nome).exists():
                z.extract(nome, DATI / "estrazione")
                (DATI / nome).parent.mkdir(exist_ok=True)
                (DATI / "estrazione" / nome).replace(DATI / nome)
    for cartella in (DATI / "estrazione" / "img", DATI / "estrazione"):
        if cartella.exists():
            cartella.rmdir()
    scaricato.unlink(missing_ok=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dati", type=Path, metavar="ZIP", help="usa un pacchetto dati gia' scaricato")
    p.add_argument("--solo-modello", action="store_true", help="non scaricare i dati: verranno ricreati da Wikipedia")
    scelte = p.parse_args()
    try:
        installa_modello()
        if not scelte.solo_modello:
            installa_dati(scelte.dati)
    except (requests.RequestException, OSError, zipfile.BadZipFile) as e:
        sys.exit(f"\nInstallazione interrotta: {e}\nControlla connessione e spazio su disco, poi rilancia prepara.bat.")
    if avvio.comando() is None:
        print("\nManca Ollama: installalo da https://ollama.com/download")
    elif avvio.risponde() and llm.stato()["pronto"]:
        return
    print(f"\nSe non l'hai gia' fatto, scarica il modello della chat con:  ollama pull {CONFIG['modello_llm']}")


if __name__ == "__main__":
    main()
