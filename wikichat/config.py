"""Configurazione: valori di config.json, con percorsi risolti rispetto alla cartella del progetto."""
import json
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
CONFIG = json.loads((RADICE / "config.json").read_text(encoding="utf-8-sig"))


def _percorso(valore: str) -> Path:
    p = Path(valore).expanduser()
    return p if p.is_absolute() else RADICE / p


DATI = _percorso(CONFIG["cartella_dati"])
MODELLO_RICERCA = _percorso(CONFIG["cartella_modello_ricerca"])
DB_GREZZO = DATI / "grezzo.db"  # wikitesto originale: serve solo a ricostruire l'indice
DB_WIKI = DATI / "wiki.db"      # testi puliti + indici: e' cio' che usa la chat
