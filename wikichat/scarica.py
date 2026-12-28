"""Scarica da Wikipedia il wikitesto di tutte le voci del regno scelto (niente immagini).

Percorre le voci che usano il template Tassobox e tiene quelle con regno = Animalia.
Si puo' interrompere e rilanciare: riparte dall'ultimo blocco salvato.
"""
import gzip
import http.client
import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter

from .config import CONFIG, DATI, DB_GREZZO

AGENTE = "WikiAnimalOffline/0.1 (progetto personale, richieste sequenziali)"
VOCI_PER_BLOCCO = 50
PAUSA = 1.0  # secondi tra i blocchi, per non superare i limiti di Wikipedia
RE_REGNO = re.compile(r"\|\s*regno\s*=([^\n|}]*(?:\|[^\n\]|}]*\]\])?)", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS voci(
  id INTEGER PRIMARY KEY, titolo TEXT NOT NULL, revisione INTEGER, data TEXT,
  redirect TEXT NOT NULL, wikitesto BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS stato(chiave TEXT PRIMARY KEY, valore TEXT NOT NULL);
"""


def chiedi(parametri: dict) -> dict:
    """Una richiesta all'API, con attese crescenti se il server e' carico o la rete cade."""
    url = f"https://{CONFIG['lingua']}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {**parametri, "format": "json", "formatversion": 2, "maxlag": 5})
    richiesta = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Encoding": "gzip"})
    for tentativo in range(8):
        attesa = min(2 ** tentativo * 2, 60)
        try:
            with urllib.request.urlopen(richiesta, timeout=60) as r:
                corpo = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    corpo = gzip.decompress(corpo)
            risposta = json.loads(corpo)
            if "error" not in risposta:
                return risposta
            motivo = risposta["error"].get("code")
            if motivo not in ("maxlag", "ratelimited", "readonly") and not motivo.startswith("internal_api_error"):
                raise RuntimeError(f"Errore API di Wikipedia: {risposta['error']}")
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            motivo = f"HTTP {e.code}"
            secondi = e.headers.get("Retry-After", "")
            attesa = max(attesa, int(secondi)) if secondi.isdigit() else attesa
        except (OSError, EOFError, http.client.HTTPException, json.JSONDecodeError) as e:
            motivo = type(e).__name__
        print(f"  {motivo}: riprovo tra {attesa} s", flush=True)
        time.sleep(attesa)
    raise RuntimeError("Wikipedia non risponde. Rilancia il comando: riprendera' da qui.")


def blocchi(continua: dict):
    """Genera (pagine, token per il blocco successivo). Un blocco puo' richiedere piu' risposte."""
    base = {
        "action": "query", "generator": "embeddedin", "geititle": CONFIG["template"],
        "geinamespace": 0, "geilimit": VOCI_PER_BLOCCO,
        "prop": "revisions|redirects", "rvprop": "ids|timestamp|content", "rvslots": "main",
        "rdprop": "title", "rdnamespace": 0, "rdlimit": "max",
    }
    pagine: dict[int, dict] = {}
    while True:
        r = chiedi({**base, **continua})
        for p in r.get("query", {}).get("pages", []):
            voce = pagine.setdefault(p["pageid"], {"titolo": p["title"], "redirect": []})
            voce["redirect"] += [x["title"] for x in p.get("redirects", [])]
            if p.get("revisions"):
                voce["rev"] = p["revisions"][0]
        continua = r.get("continue", {})
        if r.get("batchcomplete") or not continua:
            yield pagine, continua
            pagine = {}
            if not continua:
                return


def regno(wikitesto: str) -> str:
    m = RE_REGNO.search(wikitesto)
    # Il punto interrogativo segna un'attribuzione incerta ("? [[Animalia]]", fossili ediacarani): si tiene.
    return re.sub(r"<.*|[\[\]'?]", "", m.group(1)).split("|")[0].strip() if m else ""


def main() -> None:
    DATI.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_GREZZO, timeout=60)
    db.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
    stato = dict(db.execute("SELECT chiave, valore FROM stato"))
    if stato.get("finito"):
        print("Scaricamento gia' completo. Per aggiornare le voci cancella", DB_GREZZO)
        return
    regni = Counter(json.loads(stato.get("regni", "{}")))
    inizio = time.time()
    for pagine, continua in blocchi(json.loads(stato.get("continua", "{}"))):
        for id_, p in pagine.items():
            testo = p.get("rev", {}).get("slots", {}).get("main", {}).get("content")
            if testo is None:
                regni["(testo mancante)"] += 1
                continue
            r = regno(testo)
            regni[r or "(vuoto)"] += 1
            if r.lower() == CONFIG["regno"].lower():
                db.execute("INSERT OR REPLACE INTO voci VALUES(?,?,?,?,?,?)", (
                    id_, p["titolo"], p["rev"]["revid"], p["rev"]["timestamp"],
                    json.dumps(p["redirect"], ensure_ascii=False), zlib.compress(testo.encode("utf-8"), 6)))
        db.executemany("INSERT OR REPLACE INTO stato VALUES(?,?)", [
            ("continua", json.dumps(continua)), ("regni", json.dumps(regni, ensure_ascii=False)),
            *([] if continua else [("finito", time.strftime("%Y-%m-%d"))])])
        db.commit()
        viste = sum(regni.values())
        if viste % 1000 < VOCI_PER_BLOCCO:
            print(f"{viste} voci esaminate, {regni[CONFIG['regno']]} del regno {CONFIG['regno']} "
                  f"({(time.time() - inizio) / 60:.0f} min)", flush=True)
        time.sleep(PAUSA)
    print("Fatto. Voci per regno:", dict(regni.most_common(25)))


if __name__ == "__main__":
    main()
