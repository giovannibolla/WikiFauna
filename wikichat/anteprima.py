"""Costruisce in anteprima/sito la pagina dimostrativa per GitHub Pages: la stessa dell'app, senza server.

Le richieste al server diventano file gia' pronti; la chat ripete le risposte registrate da registra.py."""
import json
import shutil

from biologia import dati

from .carte import carta
from .cerca import Archivio
from .config import DATI, RADICE

CARTELLA = RADICE / "anteprima"
SITO = CARTELLA / "sito"
INDIRIZZO = "https://giovannibolla.github.io/WikiFauna/"
TITOLO = "WikiFauna: anteprima"
DESCRIZIONE = "Albero delle parentele di 1.010 animali, con una chat AI che risponde solo da Wikipedia e funziona anche offline."
TESTA = f"""<title>{TITOLO}</title>
<meta name="description" content="{DESCRIZIONE}">
<meta property="og:type" content="website">
<meta property="og:url" content="{INDIRIZZO}">
<meta property="og:title" content="WikiFauna">
<meta property="og:description" content="{DESCRIZIONE}">
<meta property="og:image" content="{INDIRIZZO}static/copertina.jpg">
<meta name="twitter:card" content="summary_large_image">"""


def sostituisci(testo: str, vecchio: str, nuovo: str) -> str:
    if testo.count(vecchio) != 1:
        raise ValueError(f"index.html e' cambiato: non trovo {vecchio!r}")
    return testo.replace(vecchio, nuovo)


def pagina(html: str) -> str:
    html = sostituisci(html, "<title>Parentele animali</title>", TESTA)
    html = sostituisci(html, "</head>", '<link rel="stylesheet" href="/static/anteprima.css">\n</head>')
    # Prima di app.js, che appena caricato chiede gia' i dati.
    html = sostituisci(html, '<script src="/static/app.js">', '<script src="/static/anteprima.js"></script>\n<script src="/static/app.js">')
    html = sostituisci(html, "</body>", '<script src="/static/anteprima-chat.js"></script>\n</body>')
    return html.replace('"/static/', '"static/')   # il sito sta in una sottocartella: servono percorsi relativi


def scrivi(nome: str, contenuto) -> None:
    file = SITO / nome
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(contenuto, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    if SITO.exists():
        shutil.rmtree(SITO)
    shutil.copytree(RADICE / "web", SITO / "static")
    (SITO / "static" / "index.html").unlink()
    for nome in ("anteprima.js", "anteprima-chat.js", "anteprima.css"):
        shutil.copy(CARTELLA / nome, SITO / "static")
    shutil.copy(RADICE / "docs" / "wikifauna.jpg", SITO / "static" / "copertina.jpg")
    (SITO / "index.html").write_text(pagina((RADICE / "web" / "index.html").read_text(encoding="utf-8")), encoding="utf-8")

    albero = dati.per_interfaccia(dati.carica())
    for v in [*albero["specie"], *albero["taxa"].values()]:
        if foto := v["immagine"]:
            foto["src"] = foto["src"].removeprefix("/")
    scrivi("dati.json", albero)
    shutil.copytree(DATI / "img", SITO / "static" / "img")

    esempi, archivio = json.loads((CARTELLA / "esempi.json").read_text(encoding="utf-8")), Archivio()
    for e in esempi:
        for f in e["fonti"]:
            scrivi(f"voci/{f['voce']}.json", archivio.voce(f["voce"]))
        for c in e.get("carte", []):
            scrivi(f"carte/{c['voce']}.json", carta(archivio.voce(c["voce"])))
    scrivi("esempi.json", esempi)
    file = [f for f in SITO.rglob("*") if f.is_file()]
    print(f"{SITO}: {len(esempi)} domande, {len(file)} file, {sum(f.stat().st_size for f in file) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
