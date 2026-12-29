"""Registra le risposte dell'app alle domande di anteprima/domande.txt: sono gli esempi della chat nell'anteprima online.

Serve WikiFauna aperta. Le risposte si salvano come escono, senza ritocchi; quelle gia' registrate si saltano."""
import json
import time

import requests

from .config import CONFIG, RADICE

CARTELLA = RADICE / "anteprima"


def registra(domanda: str) -> dict:
    esempio, inizio = {"domanda": domanda, "testo": ""}, time.monotonic()
    with requests.post(f"http://127.0.0.1:{CONFIG['porta']}/api/chat", json={"domanda": domanda}, stream=True, timeout=180) as r:
        r.raise_for_status()
        for linea in r.iter_lines():
            m = json.loads(linea)
            if m["tipo"] == "errore":
                raise RuntimeError(m["testo"])
            if m["tipo"] == "testo":
                esempio["testo"] += m["testo"]
            elif m["tipo"] in ("fonti", "carte"):
                esempio[m["tipo"]] = m[m["tipo"]]
            elif m["tipo"] == "fine":
                esempio["troncata"] = m["troncata"]
    return {**esempio, "secondi": round(time.monotonic() - inizio)}


def main() -> None:
    file = CARTELLA / "esempi.json"
    fatti = {e["domanda"]: e for e in json.loads(file.read_text(encoding="utf-8"))} if file.exists() else {}
    domande = [d.strip() for d in (CARTELLA / "domande.txt").read_text(encoding="utf-8").splitlines() if d.strip()]
    for d in domande:
        if d not in fatti:
            fatti[d] = registra(d)
            print(f"\n{d}  ({fatti[d]['secondi']} s, card: {[c['nome'] or c['titolo'] for c in fatti[d].get('carte', [])]})\n{fatti[d]['testo']}", flush=True)
        file.write_text(json.dumps([fatti[d] for d in domande if d in fatti], ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
