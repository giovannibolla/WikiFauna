"""Costruisce data/wiki.db: testi puliti, indice per parole chiave, nomi e vettori delle introduzioni.

Fase 1 (testi) riparte da zero se interrotta; fase 2 (vettori) riprende da dove era arrivata.
"""
import json
import os
import re
import sqlite3
import sys
import time
import zlib
from contextlib import closing

import numpy as np

from .config import DATI, DB_GREZZO, DB_WIKI
from .embed import Vettorizzatore
from .pulisci import RANGHI, pulisci
from .testo import chiave_nome, radici

PAROLE_PER_PASSAGGIO = 110
LOTTO = 32
RE_BINOMIO = re.compile(r"(?:^|; )([A-Z][a-zë-]+(?: \([A-Z][a-z]+\))? [a-zë-]{3,})")
RE_FRASE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ«\"(•])")

SCHEMA = """
CREATE TABLE voci(
  id INTEGER PRIMARY KEY, titolo TEXT NOT NULL, nome TEXT NOT NULL, revisione INTEGER, data TEXT,
  scheda TEXT NOT NULL, primo INTEGER NOT NULL, ultimo INTEGER NOT NULL);
-- I passaggi di una voce hanno id consecutivi e, in ordine, ricompongono il testo intero.
-- continua = 1 se il passaggio prosegue il capoverso del precedente.
CREATE TABLE passaggi(
  id INTEGER PRIMARY KEY, voce INTEGER NOT NULL, livello INTEGER NOT NULL, sezione TEXT NOT NULL,
  intro INTEGER NOT NULL, continua INTEGER NOT NULL, testo TEXT NOT NULL);
CREATE TABLE nomi(chiave TEXT NOT NULL, esatto TEXT NOT NULL, voce INTEGER NOT NULL, tipo INTEGER NOT NULL);
CREATE TABLE vettori(passaggio INTEGER PRIMARY KEY, vettore BLOB NOT NULL);
CREATE TABLE info(chiave TEXT PRIMARY KEY, valore TEXT NOT NULL);
CREATE VIRTUAL TABLE ricerca USING fts5(titolo, sezione, testo, content='', tokenize='unicode61');
"""


def dividi(testo: str) -> list[tuple[int, str]]:
    """Divide una sezione in passaggi [(continua, testo)] senza sovrapposizioni ne' perdite."""
    passaggi: list[tuple[int, str]] = []
    corrente, parole, continua = "", 0, 0
    for capoverso in testo.split("\n"):
        frasi = RE_FRASE.split(capoverso) if len(capoverso.split()) > PAROLE_PER_PASSAGGIO else [capoverso]
        for i, frase in enumerate(frasi):
            n = len(frase.split())
            if corrente and parole + n > PAROLE_PER_PASSAGGIO:
                passaggi.append((continua, corrente))
                corrente, parole, continua = "", 0, int(i > 0)
            corrente += ("" if not corrente else " " if i else "\n") + frase
            parole += n
    if corrente:
        passaggi.append((continua, corrente))
    return passaggi


def testo_scheda(titolo: str, scheda: dict) -> str:
    """La classificazione in forma leggibile, cosi' e' ricercabile e citabile come le altre sezioni."""
    righe = [f"{k.capitalize()}: {scheda[k]}" for k in
             ("nome", "nome scientifico", "autore", "nomi comuni", "sinonimi", "stato di conservazione") if scheda.get(k)]
    classificazione = "; ".join(f"{r} {scheda[r]}" for r in RANGHI if scheda.get(r))
    if classificazione:
        righe.append(f"Classificazione di {titolo}: {classificazione}")
    if scheda.get("suddivisione"):
        righe.append(scheda["suddivisione"])
    return "\n".join(righe)


def impronta(grezzo: sqlite3.Connection) -> str:
    """Cambia quando si aggiungono o si aggiornano voci: dice se l'indice va rifatto."""
    return str(grezzo.execute("SELECT count(*), total(revisione) FROM voci").fetchone())


def da_rifare() -> bool:
    if not DB_WIKI.exists():
        return True
    if not DB_GREZZO.exists():  # si puo' cancellare per liberare spazio: l'indice resta valido
        return False
    with closing(sqlite3.connect(DB_WIKI)) as db, closing(sqlite3.connect(DB_GREZZO)) as grezzo:
        salvata = db.execute("SELECT valore FROM info WHERE chiave = 'impronta'").fetchone()
        return not salvata or salvata[0] != impronta(grezzo)


def fase_testi() -> None:
    if DB_WIKI.exists():
        try:
            os.replace(DB_WIKI, DB_WIKI)  # fallisce subito, e non alla fine, se la chat tiene aperto l'indice
        except PermissionError:
            sys.exit("L'indice e' in uso: chiudi WikiAnimal e rilancia.")
    provvisorio = DB_WIKI.with_suffix(".parziale")
    provvisorio.unlink(missing_ok=True)
    grezzo = sqlite3.connect(DB_GREZZO)
    grezzo.execute("BEGIN")  # conteggio, impronta e voci dalla stessa istantanea
    db = sqlite3.connect(provvisorio)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
    totale = grezzo.execute("SELECT count(*) FROM voci").fetchone()[0]
    inizio, id_passaggio, errori = time.time(), 0, []
    for n, (id_, titolo, revisione, data, redirect, w) in enumerate(grezzo.execute(
            "SELECT id, titolo, revisione, data, redirect, wikitesto FROM voci ORDER BY id"), 1):
        try:
            scheda, sezioni = pulisci(zlib.decompress(w).decode("utf-8"))
        except Exception as e:  # una voce malformata non deve fermare le altre
            errori.append(f"{titolo}: {type(e).__name__} {e}")
            continue
        redirect = json.loads(redirect)
        nome = scheda.get("nome", "")
        primo = id_passaggio + 1
        titolo_fts = " ".join(radici(" ".join([titolo, nome, *redirect])))
        if scheda:
            sezioni.insert(1 if sezioni and sezioni[0][0] == 1 else 0,
                           (2, "Classificazione", testo_scheda(titolo, scheda)))
        # Se l'introduzione manca, si vettorializza la prima sezione disponibile al suo posto.
        ha_intro = any(livello == 1 and testo for livello, _, testo in sezioni)
        for posto, (livello, sezione, testo) in enumerate(sezioni):
            intro = int(livello == 1 or (not ha_intro and posto == 0))
            for continua, pezzo in dividi(testo) or [(0, "")]:
                id_passaggio += 1
                db.execute("INSERT INTO passaggi VALUES(?,?,?,?,?,?,?)",
                           (id_passaggio, id_, livello, sezione, intro, continua, pezzo))
                if pezzo:
                    db.execute("INSERT INTO ricerca(rowid, titolo, sezione, testo) VALUES(?,?,?,?)",
                               (id_passaggio, titolo_fts, " ".join(radici(sezione)), " ".join(radici(pezzo))))
        db.execute("INSERT INTO voci VALUES(?,?,?,?,?,?,?,?)", (
            id_, titolo, nome, revisione, data, json.dumps(scheda, ensure_ascii=False), primo, id_passaggio))
        comuni = [c.strip() for c in scheda.get("nomi comuni", "").split(",")]
        sinonimi = RE_BINOMIO.findall(scheda.get("sinonimi", ""))
        nomi = {(chiave_nome(x), " ".join(x.lower().split()), id_, tipo)
                for tipo, gruppo in enumerate([[titolo], [nome], [*redirect, *comuni, *sinonimi]]) for x in gruppo}
        db.executemany("INSERT INTO nomi VALUES(?,?,?,?)", [x for x in nomi if x[0]])
        if n % 2000 == 0 or n == totale:
            print(f"Testi: {n}/{totale} voci ({(time.time() - inizio) / 60:.1f} min)", flush=True)
    db.execute("CREATE INDEX nomi_chiave ON nomi(chiave)")
    db.execute("INSERT INTO ricerca(ricerca) VALUES('optimize')")
    db.execute("INSERT INTO info VALUES('impronta', ?)", (impronta(grezzo),))
    db.commit()
    db.close()
    grezzo.close()
    os.replace(provvisorio, DB_WIKI)
    print(f"Passaggi: {id_passaggio}. Voci non analizzabili: {len(errori)}", *errori[:20], sep="\n  ")


def fase_vettori() -> None:
    db = sqlite3.connect(DB_WIKI)
    mancanti = db.execute("""
        SELECT p.id, v.titolo, v.nome, p.testo FROM passaggi p JOIN voci v ON v.id = p.voce
        WHERE p.intro = 1 AND p.testo <> '' AND p.id NOT IN (SELECT passaggio FROM vettori)
        ORDER BY length(p.testo)""").fetchall()  # lunghezze simili nello stesso lotto: meno riempimento
    if mancanti:
        modello = Vettorizzatore()
        inizio = time.time()
        for i in range(0, len(mancanti), LOTTO):
            lotto = mancanti[i:i + LOTTO]
            vettori = modello([
                f"{titolo}{f' ({nome})' if nome and nome != titolo else ''}. {testo}" for _, titolo, nome, testo in lotto])
            db.executemany("INSERT INTO vettori VALUES(?,?)", [
                (r[0], v.astype(np.float16).tobytes()) for r, v in zip(lotto, vettori)])
            db.commit()
            fatti = i + len(lotto)
            if i // LOTTO % 50 == 0 or fatti == len(mancanti):
                print(f"Vettori: {fatti}/{len(mancanti)} ({(time.time() - inizio) / 60:.1f} min)", flush=True)
    db.execute("INSERT OR REPLACE INTO info VALUES('pronto', ?)", (time.strftime("%Y-%m-%d"),))
    db.commit()
    db.close()


def main() -> None:
    if not DB_GREZZO.exists() and not DB_WIKI.exists():
        sys.exit("Prima scarica le voci: python -m wikichat.scarica")
    DATI.mkdir(parents=True, exist_ok=True)
    if "--da-capo" in sys.argv or da_rifare():
        fase_testi()
    fase_vettori()
    print("Indice pronto.")


if __name__ == "__main__":
    main()
