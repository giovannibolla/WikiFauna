"""Anteprima online: la pagina si costruisce da quella dell'app e gli esempi registrati sono completi."""
import json
import re

from wikichat import anteprima
from wikichat.config import RADICE


def test_la_pagina_usa_percorsi_relativi_e_carica_gli_script_in_ordine():
    html = anteprima.pagina((RADICE / "web" / "index.html").read_text(encoding="utf-8"))
    assert '"/static' not in html
    script = re.findall(r'<script src="static/([\w-]+)\.js"', html)
    assert script[:2] == ["anteprima", "app"] and script[-2:] == ["chat", "anteprima-chat"]


def test_gli_esempi_corrispondono_alle_domande_e_citano_fonti_esistenti():
    esempi = json.loads((anteprima.CARTELLA / "esempi.json").read_text(encoding="utf-8"))
    domande = (anteprima.CARTELLA / "domande.txt").read_text(encoding="utf-8").split("\n")
    assert [e["domanda"] for e in esempi] == [d for d in domande if d]
    for e in esempi:
        citate = {int(n) for gruppo in re.findall(r"\[([\d, ]+)\]", e["testo"]) for n in gruppo.split(",")}
        assert citate and max(citate) <= len(e["fonti"]) and e["carte"] and not e["troncata"], e["domanda"]
