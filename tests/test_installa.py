"""Installazione: ripresa dei download, controllo dell'impronta, nessun dato dell'utente sovrascritto."""
import hashlib
import zipfile

import pytest

from wikichat import installa

CONTENUTO = b"0123456789" * 50


class Risposta:
    def __init__(self, corpo, codice):
        self.corpo, self.status_code, self.headers = corpo, codice, {"Content-Length": str(len(corpo))}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, _):
        yield self.corpo


def servi(monkeypatch, contenuto):
    chieste = []

    def get(url, headers, **_):
        chieste.append(headers.get("Range"))
        if not headers:
            return Risposta(contenuto, 200)
        inizio = int(headers["Range"][6:-1])
        return Risposta(contenuto[inizio:], 206) if inizio < len(contenuto) else Risposta(b"", 416)
    monkeypatch.setattr(installa.requests, "get", get)
    return chieste


@pytest.mark.parametrize("gia_scaricato, richieste", [
    (b"", [None]), (CONTENUTO[:120], ["bytes=120-"]), (CONTENUTO, ["bytes=500-"]), (b"rovinato", ["bytes=8-", None])])
def test_download_riprende_e_controlla(tmp_path, monkeypatch, gia_scaricato, richieste):
    if gia_scaricato:
        (tmp_path / "f.parziale").write_bytes(gia_scaricato)
    chieste = servi(monkeypatch, CONTENUTO)
    installa.scarica("https://esempio/f", tmp_path / "f", hashlib.sha256(CONTENUTO).hexdigest())
    assert (tmp_path / "f").read_bytes() == CONTENUTO and chieste == richieste


def test_un_file_diverso_viene_rifiutato(tmp_path, monkeypatch):
    servi(monkeypatch, b"altro")
    with pytest.raises(SystemExit):
        installa.scarica("https://esempio/f", tmp_path / "f", "0" * 64)
    assert not list(tmp_path.iterdir())


def test_i_dati_dell_utente_restano(tmp_path, monkeypatch):
    monkeypatch.setattr(installa, "DATI", tmp_path / "data")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "animali.json").write_text("mio")
    with zipfile.ZipFile(tmp_path / "p.zip", "w") as z:
        for nome in ("wiki.db", "animali.json", "img/a.jpg", "LICENZE.txt"):
            z.writestr(nome, "nuovo")
    installa.installa_dati(tmp_path / "p.zip")
    assert (tmp_path / "data" / "animali.json").read_text() == "mio"
    assert (tmp_path / "data" / "wiki.db").read_text() == "nuovo" and (tmp_path / "data" / "img" / "a.jpg").exists()
    assert not (tmp_path / "data" / "estrazione").exists() and (tmp_path / "p.zip").exists()
