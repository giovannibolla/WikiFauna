"""Card costruite dall'archivio offline, per gli animali e i gruppi che non sono nell'albero."""
import re

from biologia import wiki

from .pulisci import RANGHI as TUTTI_I_RANGHI

CODICI = {
    "estinto": "EX", "fossile": "EX", "estinto in natura": "EW", "in pericolo critico": "CR", "in pericolo": "EN",
    "vulnerabile": "VU", "quasi minacciato": "NT", "dipendente dalla conservazione": "NT", "rischio minimo": "LC",
    "dati insufficienti": "DD",
}


def _testo(passaggi: list[dict]) -> str:
    """Ricompone i passaggi con i titoli nella forma "== Titolo ==", quella attesa dalle regole di wiki.py."""
    t, sezione = "", ""
    for p in passaggi:
        if p["sezione"] != sezione:
            sezione = p["sezione"]
            t += f"\n{'=' * p['livello']} {sezione} {'=' * p['livello']}\n"
        elif t:
            t += " " if p["continua"] else "\n"
        t += p["testo"]
    return t


def _linea(scheda: dict) -> dict:
    """Classificazione con gli stessi nomi usati dall'albero."""
    linea = {}
    for r in wiki.RANGHI:
        if t := wiki.taxon(scheda.get(r, "")):
            linea[r] = wiki.SINONIMI.get(t[0], t[0])
    return linea


def _pulito(nome: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\(.*?\)|†", "", nome)).strip()


def _e_specie(scheda: dict, titolo: str, scientifico: str) -> bool:
    """Molte voci su famiglie e generi compilano anche i campi della specie, per esempio con la specie tipo."""
    sopra = [r for r in TUTTI_I_RANGHI if r not in ("genere", "sottogenere", "specie", "sottospecie")]
    if any((t := wiki.taxon(scheda.get(r, ""))) and t[0] == titolo for r in sopra):
        return False
    if re.fullmatch(r"[A-Z][a-zë-]+( [a-zë-]+){1,2}", titolo) or scheda.get("sottospecie"):
        return True
    return len(scientifico.split()) > 1 and bool(scheda.get("genere") or scientifico.split()[0] == titolo)


def carta(voce: dict) -> dict:
    """La card di una voce, con gli stessi campi delle specie e dei gruppi dell'albero ma senza foto."""
    scheda, titolo = voce["scheda"], voce["titolo"]
    nome_latino, scientifico = _pulito(titolo), _pulito(scheda.get("nome scientifico", ""))
    linea = _linea(scheda)
    intro = _testo([p for p in voce["passaggi"] if not p["sezione"]])
    base = {"id": titolo, "voce": voce["id"], "nome": voce["nome"] if voce["nome"] != titolo else None,
            "testo": wiki.riassunto({"extract": intro}), "url": wiki.url_voce(titolo), "immagine": None}
    if not _e_specie(scheda, nome_latino, scientifico):
        rango = next((r for r in TUTTI_I_RANGHI if (t := wiki.taxon(scheda.get(r, ""))) and t[0] == nome_latino), "gruppo")
        if rango != "gruppo":       # sotto il proprio rango la scheda puo' citare solo un esempio
            sotto = TUTTI_I_RANGHI[TUTTI_I_RANGHI.index(rango) + 1:]
            linea = {r: n for r, n in linea.items() if r not in sotto}
        return {**base, "specie": False, "scientifico": nome_latino, "rango": rango,
                "linea": [linea.get(r) for r in wiki.RANGHI]}

    if len(scientifico.split()) < 2:
        scientifico = nome_latino
    if re.fullmatch(r"[A-Z][a-zë-]+", genere := scientifico.split()[0]):
        linea.setdefault("genere", genere)
    gruppo, testo = wiki.gruppo(linea), _testo(voce["passaggi"])
    marino = gruppo in ("Pesci", "Crostacei", "Molluschi", "Altri invertebrati") or bool(
        re.search(r"\bmarin[oaie]\b|cetace|\bpelagic|\boceanic", intro, re.I))
    return {**base, "specie": True, "scientifico": scientifico,
            "rango": "sottospecie" if len(scientifico.split()) == 3 else "specie",
            "linea": [linea.get(r) for r in wiki.RANGHI], "gruppo": gruppo,
            "stato": CODICI.get(scheda.get("stato di conservazione", "")),
            "aree": wiki.aree(testo, intro, [], marino), "dieta": wiki.dieta(testo, intro)}


def per_archivio(c: dict) -> dict:
    """La card di una specie nella forma salvata in animali.json. "locale" ricorda che mancano foto e dati online."""
    classificazione = {r: n for r, n in zip(wiki.RANGHI, c["linea"]) if n}
    return {k: c[k] for k in ("id", "nome", "scientifico", "rango", "gruppo", "stato", "aree", "dieta", "testo", "url")} | {
        "classificazione": classificazione, "collegamenti": {n: n for n in classificazione.values()},
        "file": None, "locale": True}
