"""Precarica da it.wikipedia.org le specie elencate in specie.txt, con i gruppi e le immagini.

    python -m biologia.scarica_dati              completa l'archivio con ciò che manca
    python -m biologia.scarica_dati --aggiorna   rilegge tutti i testi (le immagini già scaricate restano)
    python -m biologia.scarica_dati --espandi    aggiunge a specie.txt le specie più popolari di ogni gruppo
"""
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from . import dati, wiki


def dillo(t):
    print(t, flush=True)


ELENCO = Path(__file__).parent / "specie.txt"
TRAGUARDI = {       # con --espandi ogni gruppo cresce fino a questo numero di specie
    "Mammalia": 270, "Aves": 225, "Reptilia": 85, "Amphibia": 40, "Actinopterygii": 125,
    "Chondrichthyes": 24, "Insecta": 95, "Arachnida": 30, "Malacostraca": 28, "Mollusca": 42,
    "Cnidaria": 18, "Echinodermata": 13,
}
PER_GENERE = 3      # più specie dello stesso genere riempirebbero l'albero di animali quasi uguali


def espandi(archivio):
    """Aggiunge all'archivio, e a specie.txt, le specie più popolari su Wikipedia che ancora mancano."""
    presenti = {s["id"] for s in archivio["specie"]}
    per_genere = Counter(i.split()[0] for i in presenti)
    for gruppo, traguardo in TRAGUARDI.items():
        quota = traguardo - sum(gruppo in s["classificazione"].values() for s in archivio["specie"])
        rango = "phylum" if gruppo in ("Mollusca", "Cnidaria", "Echinodermata") else "classe"
        nuove, offset = [], 0
        while len(nuove) < quota and offset is not None and offset < 3000:
            titoli, offset = wiki.titoli_specie(gruppo, rango, offset=offset, quanti=100)
            candidati = []
            for t in titoli:        # due parole: le sottospecie restano fuori
                if t not in presenti and len(t.split()) == 2 and per_genere[t.split()[0]] < PER_GENERE:
                    per_genere[t.split()[0]] += 1
                    candidati.append(t)
            for p in wiki.scarica_voci(candidati).values():
                a = wiki.leggi_animale(p)
                if (a and len(nuove) < quota and a["id"] not in presenti and a["file"] and a["testo"]
                        and gruppo in a["classificazione"].values()):
                    presenti.add(a["id"])
                    nuove.append(a)
        if not nuove:
            continue
        archivio["specie"] += nuove
        with ELENCO.open("a", encoding="utf-8") as f:
            f.write(f"\n# --- {gruppo}, aggiunte con --espandi\n" + "".join(a["id"] + "\n" for a in nuove))
        dati.salva(archivio)
        dillo(f"  {gruppo}: +{len(nuove)}")


def main():
    archivio = dati.carica()
    if "--espandi" in sys.argv:
        espandi(archivio)
    righe = ELENCO.read_text(encoding="utf-8").splitlines()
    titoli = [r.strip() for r in righe if r.strip() and not r.startswith("#")]
    if "--aggiorna" in sys.argv:
        aggiunti = {s["id"]: s["aggiunto"] for s in archivio["specie"] if s.get("aggiunto")}
        titoli += aggiunti
        archivio = {"specie": [], "taxa": {}}
    else:
        aggiunti = {}

    presenti = {s["id"] for s in archivio["specie"]}
    richiesti = [t for t in titoli if t not in presenti]
    dillo(f"Specie da leggere: {len(richiesti)}")
    voci = wiki.scarica_voci(richiesti, lambda a, b: dillo(f"  specie {a}/{b}"))
    for t in richiesti:
        a = wiki.leggi_animale(voci[t]) if t in voci else None
        if a is None:
            dillo(f"  ! {t}: voce mancante o senza scheda tassonomica")
        elif a["id"] not in presenti:
            presenti.add(a["id"])
            if a["id"] in aggiunti:
                a["aggiunto"] = aggiunti[a["id"]]
            archivio["specie"].append(a)

    archivio["aggiornato"] = date.today().isoformat()
    try:
        dati.completa(archivio, dillo, tappa=lambda: dati.salva(archivio), paziente=True)
    finally:            # se si interrompe, la prossima esecuzione riparte da qui
        dati.salva(archivio)
    con = sum(bool(s.get("immagine")) for s in archivio["specie"])
    dillo(f"Fatto: {len(archivio['specie'])} specie ({con} con immagine), {len(archivio['taxa'])} gruppi.")


if __name__ == "__main__":
    main()
