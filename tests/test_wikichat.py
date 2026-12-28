"""Prove senza rete, senza Ollama e senza modello di ricerca."""
import json
import socket
import sqlite3
import threading
import zlib
from contextlib import closing

import numpy as np
import pytest
from fastapi.testclient import TestClient

from wikichat import avvio, cerca, indicizza, llm, scarica, server
from wikichat.pulisci import pulisci
from wikichat.testo import chiave_nome, radice

LUPO = """{{Tassobox
|nome=Lupo grigio
|statocons=LC
|didascalia=''corsivo non chiuso
|regno=[[Animalia]]
|classe=[[Mammalia]]
|famiglia=[[Canidae]]
|specie='''C. lupus'''
|biautore=[[Linneo|Linnaeus]]
|binome=Canis lupus
|bidata=[[1758]]
}}
Il '''lupo grigio''' (''Canis lupus'' {{zoo|Linnaeus|1758}}) e' un canide.<ref>Nota</ref> Pesa {{M|40|ul=kg}}.

== Distribuzione ==
[[File:Lupo.jpg|thumb|Un [[lupo]] nella neve]]
Vive in Eurasia, dall{{'}}''Europa'' all'''Asia''.

== Alimentazione ==
{| class="wikitable"
| tabella da scartare
|}
Caccia soprattutto cervi e cinghiali.

== Note ==
<references/>
=== Annotazioni ===
da scartare
"""
FORMICA = """{{Tassobox|nome=Formiche|regno=[[Animalia]]|famiglia='''Formicidae'''}}
Le '''formiche''' sono insetti sociali.

== Alimentazione ==
Raccolgono semi e melata.
"""


@pytest.mark.parametrize("a, b", [("lupo", "lupi"), ("formica", "formiche"), ("coniglio", "conigli"),
                                  ("scimmia", "scimmie"), ("volpe", "volpi"), ("ago", "ago"), ("oca", "oche"), ("ape", "api")])
def test_singolare_e_plurale_coincidono(a, b):
    assert radice(a) == radice(b)


def test_pulizia_tiene_il_testo_e_scarta_i_fronzoli():
    scheda, sezioni = pulisci(LUPO)
    assert scheda["nome"] == "Lupo grigio" and scheda["famiglia"] == "Canidae"
    assert scheda["autore"] == "Linnaeus, 1758" and scheda["stato di conservazione"] == "rischio minimo"
    assert sezioni == [
        (1, "", "Il lupo grigio (Canis lupus Linnaeus, 1758) e' un canide. Pesa 40 kg."),
        (2, "Distribuzione", "Vive in Eurasia, dall'Europa all'Asia."),
        (2, "Alimentazione", "Caccia soprattutto cervi e cinghiali."),
    ]


def test_divisione_in_passaggi_senza_perdite():
    testo = "\n".join(" ".join(f"Frase {i} del capoverso {c} con alcune parole." for i in range(40)) for c in range(3))
    passaggi = indicizza.dividi(testo)
    ricomposto = passaggi[0][1] + "".join((" " if continua else "\n") + t for continua, t in passaggi[1:])
    assert ricomposto == testo
    assert max(len(t.split()) for _, t in passaggi) <= indicizza.PAROLE_PER_PASSAGGIO


@pytest.mark.parametrize("wikitesto, atteso", [
    ("|regno=[[Animalia]]\n", "Animalia"), ("| regno = [[Animalia|Animali]] |x=", "Animalia"),
    ("|sottoregno=[[Eumetazoa]]", ""), ("|regno=\n|classe=X", ""), ("|regno='''Animalia'''}}", "Animalia"),
    ("|regno=? [[Animalia]]\n", "Animalia"), ("|regno=[[Animalia]]<br />?\n", "Animalia")])
def test_regno(wikitesto, atteso):
    assert scarica.regno(wikitesto) == atteso


class FintoModello:
    """Vettori ricavati dalle parole: bastano a verificare il percorso, non la qualita'."""

    def __call__(self, testi):
        v = np.zeros((len(testi), 384), dtype=np.float32)
        for i, t in enumerate(testi):
            for p in chiave_nome(t).split():
                v[i, sum(map(ord, p)) % 384] += 1
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


@pytest.fixture
def motore(tmp_path, monkeypatch):
    grezzo = sqlite3.connect(tmp_path / "grezzo.db")
    grezzo.executescript(scarica.SCHEMA)
    for id_, titolo, redirect, w in [(1, "Canis lupus", ["Lupo", "Lupi"], LUPO), (2, "Formicidae", ["Formica"], FORMICA)]:
        grezzo.execute("INSERT INTO voci VALUES(?,?,?,?,?,?)", (
            id_, titolo, 100 + id_, "2026-12-01T00:00:00Z", json.dumps(redirect), zlib.compress(w.encode())))
    grezzo.commit()
    grezzo.close()
    monkeypatch.setattr(indicizza, "DB_GREZZO", tmp_path / "grezzo.db")
    monkeypatch.setattr(indicizza, "DB_WIKI", tmp_path / "wiki.db")
    monkeypatch.setattr(cerca, "DB_WIKI", tmp_path / "wiki.db")
    monkeypatch.setattr(indicizza, "Vettorizzatore", FintoModello)
    monkeypatch.setattr(cerca, "Vettorizzatore", FintoModello)
    indicizza.fase_testi()
    indicizza.fase_vettori()
    m = cerca.Motore()
    yield m
    m.db.close()


def test_ricerca_per_nome_comune_e_argomento(motore):
    primo = motore.cerca("Cosa mangiano i lupi?")[0]
    assert (primo["titolo"], primo["sezione"]) == ("Canis lupus", "Alimentazione")


def test_domanda_di_seguito_eredita_il_soggetto(motore):
    primo = motore.cerca("E cosa mangiano?", ["e dove vivono?", "Che cos'è una formica?", "Cos'è un lupo?"])[0]
    assert (primo["titolo"], primo["sezione"]) == ("Formicidae", "Alimentazione")


def test_un_nuovo_argomento_non_eredita_il_soggetto():
    assert cerca.di_seguito("e quanto pesa?") and cerca.di_seguito("Quali sono i suoi predatori naturali più temibili?")
    for domanda in ("Uccelli incapaci di volare in Nuova Zelanda", "Quali animali volano?", "È vero che i pinguini non volano?"):
        assert not cerca.di_seguito(domanda)


def test_nutre_non_e_la_nutria():
    assert cerca.stessa_parola("lupi", "lupo") and cerca.stessa_parola("formiche", "formica")
    assert not cerca.stessa_parola("nutre", "nutria") and not cerca.stessa_parola("foresta", "forestia")


def test_l_uomo_come_oggetto_non_cambia_il_soggetto(motore):
    assert motore.cerca("È pericoloso per l'uomo?", ["Cosa mangia il lupo?"])[0]["titolo"] == "Canis lupus"


def test_l_indice_si_rifa_solo_se_cambiano_le_voci(motore):
    assert not indicizza.da_rifare()
    with closing(sqlite3.connect(indicizza.DB_GREZZO)) as db:
        db.execute("UPDATE voci SET revisione = revisione + 1")
        db.commit()
    assert indicizza.da_rifare()


def test_la_domanda_di_seguito_nomina_il_soggetto(motore):
    assert "lupo" in motore.argomento("e quanto pesa?", ["Cosa mangia il lupo?"]).lower()
    assert motore.argomento("Cosa mangia il lupo?", ["Chi ha vinto i mondiali?"]) == ""
    testo = llm.messaggi("e quanto pesa?", [], "Lupo grigio")[1]["content"]
    assert "Domanda: A proposito di «Lupo grigio»: quanto pesa?" in testo


def test_il_soggetto_resiste_a_domande_senza_animale(motore):
    for intermedia in ("Spiegami meglio", "Ha la coda lunga?", "è intelligente?", "come caccia?"):
        assert "lupo" in motore.argomento("e quanto vive?", [intermedia, "Cosa mangia il lupo?"]).lower(), intermedia


def test_approfondimento():
    for domanda in ("Spiegami meglio", "Dimmi di più", "Perché?", "Puoi approfondire?"):
        assert cerca.approfondimento(domanda), domanda
    for domanda in ("e dove?", "e quanto pesa?", "Cosa mangia il lupo?", "?"):
        assert not cerca.approfondimento(domanda), domanda


def test_ricerca_regge_caratteri_speciali(motore):
    for domanda in ('"', "* OR NEAR(", "🦆", "l'", "a" * 2000):
        motore.cerca(domanda)


@pytest.fixture(autouse=True)
def niente_ollama_vero(monkeypatch):
    """I test non devono mai avviare il programma vero."""
    monkeypatch.setattr(avvio, "risponde", lambda: True)
    monkeypatch.setattr(avvio, "lancia", lambda programma: pytest.fail("un test ha provato ad avviare Ollama"))


class FintaRisposta:
    def __init__(self, righe):
        self.righe, self.chiusa = [json.dumps(r).encode() + b"\n" for r in righe], False

    def apri(self, messaggi, massimo=None):
        self.massimo = massimo

    def riga(self):
        return self.righe.pop(0) if self.righe else b""

    def chiudi(self):
        self.chiusa = True


def chatta(motore, monkeypatch, righe):
    finta = FintaRisposta(righe)
    monkeypatch.setattr(llm, "Risposta", lambda: finta)
    client = TestClient(server.crea_app(motore), base_url="http://127.0.0.1")
    r = client.post("/api/chat", json={"domanda": "Cosa mangia il lupo?"})
    assert finta.chiusa
    return [json.loads(x) for x in r.text.splitlines()]


def test_chat_invia_fonti_testo_e_fine(motore, monkeypatch):
    m = chatta(motore, monkeypatch, [{"message": {"content": "Cervi [1]."}}, {"done": True, "done_reason": "stop"}])
    assert [x["tipo"] for x in m] == ["fonti", "testo", "carte", "fine"]
    assert [(c["titolo"], c["url"]) for c in m[2]["carte"]] == [("Canis lupus", "https://it.wikipedia.org/wiki/Canis_lupus")]
    assert m[0]["fonti"][0]["titolo"] == "Canis lupus"


def test_chat_segnala_una_risposta_interrotta(motore, monkeypatch):
    m = chatta(motore, monkeypatch, [{"message": {"content": "Cer"}}])
    assert m[-1]["tipo"] == "errore"


def test_voce_completa_e_host_estranei(motore):
    client = TestClient(server.crea_app(motore), base_url="http://127.0.0.1")
    v = client.get("/api/voce/1").json()
    assert [p["sezione"] for p in v["passaggi"]] == ["", "Classificazione", "Distribuzione", "Alimentazione"]
    assert client.get("/api/voce/99").status_code == 404
    assert client.get("/api/voce/1", headers={"host": "esterno.example"}).status_code == 400


def test_ferma_interrompe_anche_mentre_il_modello_sta_ancora_leggendo(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as finto_ollama:  # accetta e non risponde mai
        monkeypatch.setitem(llm.CONFIG, "ollama_url", f"http://127.0.0.1:{finto_ollama.getsockname()[1]}")
        risposta = llm.Risposta()
        esito = []

        def attendi():
            try:
                risposta.apri([])
            except llm.ErroreLLM as e:
                esito.append(e)

        t = threading.Thread(target=attendi)
        t.start()
        presa, _ = finto_ollama.accept()
        with presa:
            assert presa.recv(65536)
            risposta.chiudi()
            presa.settimeout(3)
            while presa.recv(65536):  # b"" = l'altro capo ha chiuso
                pass
        t.join(3)
        assert not t.is_alive() and esito


def test_superlativo():
    from wikichat.cerca import superlativo
    from wikichat.testo import parole
    assert superlativo(parole("Qual è l'animale più grande del mondo?")) == ("animale", "grande")
    assert superlativo(parole("Qual è il più grande felino vivente?")) == ("felino", "grande")
    assert superlativo(parole("Cosa mangia il lupo?")) is None
    assert superlativo(parole("Qual è il più grande?")) is None
    assert not cerca.di_seguito("Qual è l'uccello più veloce?")
    assert cerca.di_seguito("Qual è il più grande?")


class FintoProcesso:
    def __init__(self, acceso):
        self.acceso = acceso

    def poll(self):
        return None if self.acceso else 1


def finto_ollama_spento(monkeypatch, parte=True):
    """Ollama spento; `lancia` lo accende se `parte`. Restituisce le accensioni e i lanci."""
    acceso, lanci = [], []

    def lancia(programma):
        lanci.append(programma)
        if parte:
            acceso.append(True)
        return FintoProcesso(acceso)

    monkeypatch.setattr(avvio, "PAUSA", 0.01)
    monkeypatch.setattr(avvio, "risponde", lambda: bool(acceso))
    monkeypatch.setattr(avvio, "si_sta_aggiornando", lambda: False)
    monkeypatch.setattr(avvio, "comando", lambda: "ollama")
    monkeypatch.setattr(avvio, "lancia", lancia)
    return acceso, lanci


def test_ollama_spento_viene_avviato_una_volta_sola(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch)
    a = avvio.Avvio()
    insieme = [threading.Thread(target=a.assicura_ollama) for _ in range(5)]
    for t in insieme:
        t.start()
    for t in insieme:
        t.join(5)
    assert lanci == ["ollama"] and not a.fase


def test_ollama_che_non_parte_spiega_il_motivo(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch, parte=False)
    monkeypatch.setattr(avvio, "ATTESA_MASSIMA", 0.4)
    monkeypatch.setattr(llm, "stato", lambda: {"pronto": False, "ollama": False, "motivo": "spento"})
    a = avvio.Avvio()
    with pytest.raises(llm.ErroreLLM):
        a.assicura_ollama()
    assert len(lanci) == 3 and "non si avvia" in a.stato()["motivo"] and not a.stato()["attesa"]
    monkeypatch.setattr(avvio, "comando", lambda: None)
    with pytest.raises(llm.ErroreLLM, match="non è installato"):
        a.assicura_ollama()


def test_non_si_avvia_ollama_mentre_si_aggiorna(monkeypatch):
    acceso, lanci = finto_ollama_spento(monkeypatch)
    a, fasi, controlli = avvio.Avvio(), [], iter([True, True, True])

    def si_aggiorna():
        fasi.append(a.fase)
        assert not lanci
        return next(controlli, False)

    monkeypatch.setattr(avvio, "si_sta_aggiornando", si_aggiorna)
    a.assicura_ollama()
    assert lanci == ["ollama"] and "Ollama si sta aggiornando…" in fasi


def test_ollama_su_un_altro_computer_non_viene_avviato(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch)
    monkeypatch.setitem(llm.CONFIG, "ollama_url", "http://192.0.2.1:11434")
    with pytest.raises(llm.ErroreLLM):
        avvio.Avvio().assicura_ollama()
    assert not lanci


def test_riscaldamento(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch)
    a, durante = avvio.Avvio(), []
    finta = FintaRisposta([{"done": True}])
    finta.riga = lambda leggi=finta.riga: durante.append(a.stato()) or leggi()
    monkeypatch.setattr(llm, "Risposta", lambda: finta)
    a.scalda()
    assert lanci and finta.massimo == 1 and finta.chiusa
    assert durante[0] == {"pronto": False, "attesa": True, "motivo": "Preparo il modello…"} and not a.scaldando


def test_se_ollama_si_spegne_la_domanda_viene_ripetuta(motore, monkeypatch):
    acceso, lanci = finto_ollama_spento(monkeypatch)
    prove = []

    def apri(self, messaggi, massimo=None):
        prove.append(1)
        if len(prove) == 1:  # si spegne mentre carica il modello
            acceso.clear()
            raise llm.OllamaAssente("spento")

    monkeypatch.setattr(FintaRisposta, "apri", apri)
    m = chatta(motore, monkeypatch, [{"message": {"content": "Cervi [1]."}}, {"done": True}])
    assert len(prove) == 2 and len(lanci) == 2 and m[-1]["tipo"] == "fine"


def test_dopo_ferma_la_domanda_non_viene_ripetuta(monkeypatch):
    finta = FintaRisposta([])

    def apri(messaggi, massimo=None):
        assert not finta.chiusa, "ripetuta dopo Ferma"
        finta.chiudi()
        raise llm.OllamaAssente("connessione chiusa")

    finta.apri = apri
    with pytest.raises(llm.OllamaAssente):
        avvio.Avvio().chiedi(finta, [])


def test_riscaldamento_fallito_non_blocca_la_chat(monkeypatch):
    def apri(self, messaggi, massimo=None):
        raise llm.ErroreLLM("memoria insufficiente")

    monkeypatch.setattr(FintaRisposta, "apri", apri)
    monkeypatch.setattr(llm, "Risposta", lambda: FintaRisposta([]))
    a = avvio.Avvio()
    a.scalda()
    assert not a.scaldando


def test_chi_aspetta_un_avvio_fallito_non_lo_ripete(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch, parte=False)
    monkeypatch.setattr(avvio, "ATTESA_MASSIMA", 0.4)
    a, errori = avvio.Avvio(), []

    def prova():
        try:
            a.assicura_ollama()
        except llm.ErroreLLM as e:
            errori.append(str(e))

    insieme = [threading.Thread(target=prova) for _ in range(4)]
    for t in insieme:
        t.start()
    for t in insieme:
        t.join(5)
    assert len(lanci) == 3 and len(errori) == 4 and all("non si avvia" in e for e in errori)


def test_dopo_la_chiusura_ollama_non_viene_riacceso(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch)
    a = avvio.Avvio()
    a.chiudi()
    with pytest.raises(llm.ErroreLLM):
        a.assicura_ollama()
    with pytest.raises(llm.ErroreLLM):
        a._lancia()  # chiusura arrivata tra il controllo e il lancio
    assert not lanci


def test_una_domanda_fermata_non_avvia_ollama(monkeypatch):
    _, lanci = finto_ollama_spento(monkeypatch)
    finta = FintaRisposta([])
    finta.chiudi()
    a = avvio.Avvio()
    with pytest.raises(llm.ErroreLLM):
        a.chiedi(finta, [])
    assert not lanci and not a.errore


def test_un_vecchio_errore_sparisce_quando_ollama_torna(monkeypatch):
    a = avvio.Avvio()
    a.errore = "Ollama non si avvia."
    a.assicura_ollama()
    assert not a.errore


def test_stato_mostra_un_avvio_cominciato_durante_il_controllo(monkeypatch):
    a = avvio.Avvio()

    def controllo_lento():
        a.fase = "Avvio Ollama…"
        return {"pronto": False, "ollama": False, "motivo": "spento"}

    monkeypatch.setattr(llm, "stato", controllo_lento)
    s = a.stato()
    assert s["attesa"] and s["motivo"] == "Avvio Ollama…"
