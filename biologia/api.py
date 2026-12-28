"""Le richieste dell'albero: dati, ricerca di altre specie e aggiunta alla raccolta (anche senza internet)."""
import copy
import sys
import threading
from datetime import date

import requests
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse

from wikichat.carte import carta, per_archivio
from wikichat.cerca import Motore

from . import dati, wiki

wiki.PAZIENZA = 2           # chi usa l'app preferisce un errore chiaro a un minuto di attesa
ATTESA_ACCETTABILE = 90     # secondi: fino a qui il browser mostra il conto alla rovescia e riprova da solo


def errore(testo: str, codice: int, **altro) -> JSONResponse:
    return JSONResponse({"errore": testo, **altro}, codice)


def senza_rete(_, e: requests.RequestException) -> JSONResponse:
    print(f"Wikipedia: {e}", file=sys.stderr)
    if isinstance(e, wiki.PausaRichiesta):
        attesa = f"{e.secondi} secondi" if e.secondi < 90 else f"{round(e.secondi / 60)} minuti"
        return errore(f"Wikipedia ha ricevuto troppe richieste da questo computer. Riprova tra {attesa}.", 503, attesa=e.secondi)
    return errore("Wikipedia non risponde. Controlla la connessione e riprova tra poco.", 502)


class Raccolta:
    """L'archivio dell'albero in memoria, riletto se scarica_dati.py lo ha aggiornato nel frattempo."""

    def __init__(self, motore: Motore):
        self.motore = motore
        self.blocco = threading.Lock()
        self.archivio, self.letto_il = None, None

    def attuale(self) -> dict:
        modificato = dati.FILE.stat().st_mtime if dati.FILE.exists() else 0
        if modificato != self.letto_il:
            self.archivio, self.letto_il = dati.carica(), modificato
        return self.archivio

    def aggiungi(self, titoli: list[str]) -> tuple[list[str], bool]:
        """Aggiunge le specie; restituisce i loro id e se sono state prese dall'archivio offline."""
        with self.blocco:
            try:
                archivio, ids = self._da_wikipedia(titoli)
                offline = False
            except requests.RequestException as e:
                if isinstance(e, wiki.PausaRichiesta) and e.secondi <= ATTESA_ACCETTABILE:
                    raise
                archivio, ids = self._da_offline(titoli)
                if not ids:
                    raise
                offline = True
            if archivio is not None:
                dati.salva(archivio)
                self.archivio, self.letto_il = archivio, dati.FILE.stat().st_mtime
            return ids, offline

    def _da_wikipedia(self, titoli: list[str]) -> tuple[dict | None, list[str]]:
        letti = {a["id"]: a for a in map(wiki.leggi_animale, wiki.scarica_voci(titoli).values()) if a}
        archivio = copy.deepcopy(self.attuale())
        # Le specie incomplete si rifanno da capo, insieme ai gruppi che hanno portato con se' senza internet.
        da_rifare = [s for s in archivio["specie"] if s["id"] in letti and dati.incompleta(s)]
        for s in da_rifare:
            archivio["specie"].remove(s)
            for nome in s["classificazione"].values():
                if archivio["taxa"].get(nome, {}).get("locale"):
                    del archivio["taxa"][nome]
        presenti = {s["id"] for s in archivio["specie"]}
        nuovi = [a for i, a in letti.items() if i not in presenti]
        if nuovi:
            dati.aggiungi(archivio, nuovi)
            for s in da_rifare:
                letti[s["id"]]["aggiunto"] = s.get("aggiunto")
        return archivio if nuovi else None, list(letti)

    def _da_offline(self, titoli: list[str]) -> tuple[dict | None, list[str]]:
        """Le stesse specie prese dall'archivio della chat: tutto tranne la foto."""
        archivio = copy.deepcopy(self.attuale())
        presenti = {s["id"] for s in archivio["specie"]}
        voci = self.motore.id_voci([t for t in titoli if t not in presenti])
        nuovi = [per_archivio(c) for c in (carta(self.motore.voce(v)) for v in voci.values())
                 if c["specie"] and (c["linea"][0] or c["linea"][1])]
        if not nuovi:
            return None, []
        for a in nuovi:
            a["aggiunto"] = date.today().isoformat()
            archivio["specie"].append(a)
        ranghi = {n: r for linea in dati.linee(archivio["specie"]).values() for r, n in zip(wiki.RANGHI, linea) if n}
        mancanti = [n for n in ranghi if n not in archivio["taxa"]]
        gruppi = self.motore.id_voci(mancanti)
        for n in mancanti:
            c = carta(self.motore.voce(gruppi[n])) if n in gruppi else None
            archivio["taxa"][n] = {"rango": ranghi[n], "locale": True, **(
                {k: c[k] for k in ("nome", "testo", "url")} if c and not c["specie"] else {})}
        return archivio, [a["id"] for a in nuovi]


def crea_rotte(motore: Motore) -> APIRouter:
    rotte, raccolta = APIRouter(prefix="/api"), Raccolta(motore)

    @rotte.get("/dati")
    def tutti():
        return JSONResponse(dati.per_interfaccia(raccolta.attuale()))

    @rotte.get("/carta/{id_}")
    def carta_offline(id_: int):
        v = motore.voce(id_)
        if v is None:
            raise HTTPException(404, "Voce non trovata")
        return carta(v)

    @rotte.post("/leggi")
    def leggi(pagine: list = Body(), taxon: str = Body("")):
        """Ricava le schede dalle voci che il browser ha appena cercato su Wikipedia, senza usare la rete."""
        if len(pagine) > 50:
            return errore("Richiesta non valida.", 400)
        presenti, trovate = {s["id"] for s in raccolta.attuale()["specie"]}, []
        for p in pagine:
            a = wiki.leggi_animale(p) if isinstance(p, dict) and p.get("title") else None
            if a and (taxon in ("", "Animalia") or taxon in a["classificazione"].values()):
                trovate.append({**{k: a[k] for k in ("id", "nome", "scientifico", "rango")}, "presente": a["id"] in presenti,
                                "miniatura": p.get("thumbnail", {}).get("source") if a["file"] else None})
        return {"risultati": trovate}

    @rotte.post("/aggiungi")
    def aggiungi(titoli: list[str] = Body(embed=True)):
        if not 1 <= len(titoli) <= 20 or not all(0 < len(t) < 200 and "|" not in t for t in titoli):
            return errore("Puoi aggiungere da 1 a 20 specie per volta.", 400)
        ids, offline = raccolta.aggiungi(titoli)
        if not ids:
            return errore("Questa voce di Wikipedia non descrive una specie animale.", 404)
        return JSONResponse({"ids": ids, "offline": offline, "dati": dati.per_interfaccia(raccolta.attuale())})

    return rotte
