"""Albero e chat insieme: scelta della card, card offline, aggiunta di specie con e senza internet. Mai in rete."""
import json
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from biologia import dati, wiki
from test_wikichat import FORMICA, LUPO, motore, niente_ollama_vero  # noqa: F401
from wikichat import server
from wikichat.carte import carta

LEONE = {"id": "Panthera leo", "nome": "Leone", "scientifico": "Panthera leo", "rango": "specie",
         "classificazione": {"phylum": "Chordata", "classe": "Mammalia", "ordine": "Carnivora", "famiglia": "Felidae",
                             "genere": "Panthera"},
         "collegamenti": {}, "gruppo": "Mammiferi", "stato": "VU", "aree": ["Africa"], "dieta": "Carnivoro",
         "testo": "Il leone.", "url": "https://it.wikipedia.org/wiki/Panthera_leo", "file": None, "immagine": None}


@pytest.fixture
def client(motore, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dati, "FILE", tmp_path / "animali.json")
    monkeypatch.setattr(wiki, "CARTELLA_IMG", tmp_path / "img")
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "a.jpg").write_bytes(b"foto")
    taxa = {n: {"rango": "x"} for n in ["Animalia", *LEONE["classificazione"].values()]}
    dati.FILE.write_text(json.dumps({"aggiornato": "2026-12-01", "specie": [LEONE], "taxa": taxa}), encoding="utf-8")
    monkeypatch.setattr(wiki, "scarica_voci", senza_internet)
    return TestClient(server.crea_app(motore), base_url="http://127.0.0.1")


def senza_internet(*_):
    raise requests.ConnectionError("rete spenta")


def pagina(titolo, testo):
    return {"title": titolo, "extract": f"{titolo} e' un animale.", "revisions": [{"slots": {"main": {"content": testo}}}]}


def salvate():
    return {s["id"]: s for s in json.loads(dati.FILE.read_text(encoding="utf-8"))["specie"]}


def test_pagina_e_file(client):
    assert "chat.js" in client.get("/").text
    for nome in ("app.js", "chat.js", "chat.css", "style.css", "quiz.js", "altre.js"):
        assert client.get(f"/static/{nome}").headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/static/img/a.jpg").headers["cache-control"]
    d = client.get("/api/dati").json()
    assert d["specie"][0]["linea"] == ["Chordata", "Mammalia", "Carnivora", "Felidae", "Panthera"]


FONTI = [{"voce": 1}, {"voce": 2}, {"voce": 2}]


@pytest.mark.parametrize("domanda, risposta, attese", [
    ("Cosa mangia il lupo?", "Cervi [1].", [1]),
    ("Cosa mangia il lupo?", "Le formiche [2][3], i cervi [1].", [1, 2]),         # vince l'animale chiesto
    ("Chi raccoglie semi?", "Le formiche [2], non i lupi [1]. Sono sociali [2, 3].", [2, 1]),   # poi il piu' citato
    ("Che differenza c'è tra lupo e formica?", "Il lupo caccia, la formica raccoglie [1].", [1, 2]),    # non citata, ma chiesta
    ("Cosa mangia più spesso il lupo?", "Soprattutto formiche, dice il lupo [1].", [1]),       # non chiede un primato
    ("Qual è l'animale più grande tra le formiche?", "Il lupo grigio è il più grande [2].", [1, 2]),
    ("Quanto costa un lupo?", "Non trovo questa informazione nelle voci scaricate.", [1]),
    ("Capitale della Francia?", "Non trovo questa informazione nelle voci scaricate.", []),
    ("Chi raccoglie semi?", "Le formiche.", [1]),                                 # senza citazioni: la prima fonte
    ("Chi raccoglie semi?", "Le formiche [9].", [1]),                             # fonte inventata dal modello
])
def test_protagonisti(motore, domanda, risposta, attese):  # noqa: F811
    assert [c["voce"] for c in motore.protagonisti(domanda, [], FONTI, risposta)] == attese


def test_protagonista_di_una_domanda_di_seguito(motore):  # noqa: F811
    carte = motore.protagonisti("e quanto pesa?", ["Parlami del lupo"], FONTI, "Pesa 40 kg [1].")
    assert [c["titolo"] for c in carte] == ["Canis lupus"]


def test_dopo_un_primato_si_parla_dell_animale_trovato(motore):  # noqa: F811
    assert motore.riferimento("Qual è l'animale più grande tra le formiche?", "Canis lupus") == "Canis lupus"
    assert motore.riferimento("Cosa mangia più spesso il lupo?", "Formicidae") == "Cosa mangia più spesso il lupo?"
    assert motore.riferimento("Cosa mangia il lupo?", "Formicidae") == "Cosa mangia il lupo?"
    assert motore.riferimento("Capitale della Francia?", "") == "Capitale della Francia?"
    assert motore.argomento("e quanto pesa?", ["Canis lupus"]) == "Lupo grigio"


def test_il_primato_va_a_chi_e_nominato_per_primo(motore):  # noqa: F811
    carte = motore.protagonisti("Qual è l'insetto più grande?", [], FONTI, "La formica batte il lupo grigio [1].")
    assert carte[0]["titolo"] == "Formicidae"


def test_card_offline(client):
    c = client.get("/api/carta/1").json()
    assert (c["nome"], c["scientifico"], c["rango"], c["stato"]) == ("Lupo grigio", "Canis lupus", "specie", "LC")
    assert c["linea"] == [None, "Mammalia", None, "Canidae", "Canis"]
    assert c["aree"] == ["Asia", "Europa"] and c["testo"].startswith("Il lupo grigio")
    gruppo = client.get("/api/carta/2").json()
    assert (gruppo["specie"], gruppo["rango"], gruppo["nome"]) == (False, "famiglia", "Formiche")
    assert client.get("/api/carta/99").status_code == 404


def scheda(titolo, **campi):
    return carta({"id": 1, "titolo": titolo, "nome": titolo, "passaggi": [], "scheda": {
        "phylum": "Arthropoda", "classe": "Malacostraca", "ordine": "Decapoda", **campi}})


@pytest.mark.parametrize("titolo, campi, specie, rango", [
    ("Brachyura", {"nome scientifico": "Brachyura", "infraordine": "Brachyura"}, False, "infraordine"),
    ("Odontoceti", {"nome scientifico": "Odontoceti"}, False, "gruppo"),
    ("Homaridae", {"famiglia": "Homaridae", "genere": "Homarus", "specie": "H. gammarus", "nome scientifico": "Homarus gammarus"},
     False, "famiglia"),                                             # la specie tipo non fa della famiglia una specie
    ("Homarus", {"genere": "Homarus"}, False, "genere"),
    ("Homarus (zoologia)", {"genere": "Homarus"}, False, "genere"),
    ("Homarus gammarus", {"genere": "Homarus", "specie": "H. gammarus"}, True, "specie"),
    ("Okapia", {"genere": "Okapia", "nome scientifico": "Okapia johnstoni"}, True, "specie"),     # genere con una sola specie
    ("Pantera della Florida", {"genere": "Puma", "sottospecie": "P. c. coryi", "nome scientifico": "Puma concolor coryi"},
     True, "sottospecie"),
])
def test_specie_e_gruppi_si_distinguono(titolo, campi, specie, rango):
    c = scheda(titolo, **campi)
    assert (c["specie"], c["rango"]) == (specie, rango)
    if rango in ("famiglia", "infraordine", "gruppo"):
        assert c["linea"][4] is None


def test_aggiunta_senza_internet_e_foto_in_seguito(client, monkeypatch):
    r = client.post("/api/aggiungi", json={"titoli": ["Canis lupus"]}).json()
    assert r["offline"] and r["ids"] == ["Canis lupus"]
    assert {s["id"] for s in r["dati"]["specie"]} == {"Panthera leo", "Canis lupus"}
    assert salvate()["Canis lupus"]["locale"]

    # Ancora senza internet: la foto non arriva e lo si dice, senza doppioni.
    assert client.post("/api/aggiungi", json={"titoli": ["Canis lupus"]}).status_code == 502
    assert len(salvate()) == 2

    monkeypatch.setattr(wiki, "scarica_voci", lambda titoli, *_: {
        t: pagina(t, LUPO.replace("|nome=", "|immagine=Lupo.jpg\n|nome=")) for t in titoli if t == "Canis lupus"})
    monkeypatch.setattr(wiki, "info_immagini", lambda nomi: {n: {} for n in nomi})

    def foto_negata(*_):
        raise wiki.PausaRichiesta(60)
    monkeypatch.setattr(wiki, "salva_immagine", foto_negata)
    r = client.post("/api/aggiungi", json={"titoli": ["Canis lupus"]}).json()
    assert [s["incompleta"] for s in r["dati"]["specie"] if s["id"] == "Canis lupus"] == [True]     # si puo' riprovare
    monkeypatch.setattr(wiki, "salva_immagine", lambda nome, info: {"src": "/static/img/a.jpg"})
    r = client.post("/api/aggiungi", json={"titoli": ["Canis lupus"]}).json()
    assert not r["offline"] and len(salvate()) == 2
    assert not any(s["incompleta"] for s in r["dati"]["specie"])
    assert "locale" not in salvate()["Canis lupus"] and salvate()["Canis lupus"]["immagine"]["src"] == "/static/img/a.jpg"


def test_aggiunta_impossibile(client, monkeypatch):
    assert client.post("/api/aggiungi", json={"titoli": ["Formicidae"]}).status_code == 502      # un gruppo, non una specie
    assert client.post("/api/aggiungi", json={"titoli": []}).status_code == 400
    assert client.post("/api/aggiungi", json={"titoli": ["a|b"]}).status_code == 400
    def pausa(*_):
        raise wiki.PausaRichiesta(20)
    monkeypatch.setattr(wiki, "scarica_voci", pausa)
    r = client.post("/api/aggiungi", json={"titoli": ["Canis lupus"]})       # pausa breve: riprova il browser
    assert (r.status_code, r.json()["attesa"]) == (503, 20) and len(salvate()) == 1


def test_richieste_da_altri_siti_non_modificano_la_raccolta(client):
    corpo = json.dumps({"titoli": ["Canis lupus"]})
    client.post("/api/aggiungi", content=corpo, headers={"content-type": "text/plain"})
    assert len(salvate()) == 1


def test_leggi_voci_cercate_dal_browser(client):
    r = client.post("/api/leggi", json={"pagine": [pagina("Canis lupus", LUPO), pagina("Formicidae", FORMICA), "x"], "taxon": ""})
    assert [(x["id"], x["presente"]) for x in r.json()["risultati"]] == [("Canis lupus", False)]


def test_i_nomi_usati_dalla_pagina_esistono():
    """Ogni id richiesto dagli script deve esistere nella pagina o essere creato da uno script."""
    import re
    web = Path(server.RADICE) / "web"
    script = "".join(f.read_text(encoding="utf-8") for f in web.glob("*.js"))
    ids = set(re.findall(r'id="([\w-]+)"', (web / "index.html").read_text(encoding="utf-8"))) | set(re.findall(r'\bid: "([\w-]+)"', script))
    assert not set(re.findall(r'\$\("([\w-]+)"\)', script)) - ids
