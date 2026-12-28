"""Crea il pacchetto dati da allegare a una Release di GitHub: testi, indice, albero e foto con i loro crediti."""
import csv
import hashlib
import io
import json
import zipfile

from .config import DATI, DB_WIKI, RADICE

LICENZE = """WikiAnimal data package

Texts (wiki.db, animali.json): Italian Wikipedia contributors, CC BY-SA 4.0
https://creativecommons.org/licenses/by-sa/4.0/ - cleaned, split into passages and indexed.
Each article keeps its title and revision id, which lead to the original page and its authors.

Photos (img/): Wikimedia Commons, resized. Each one has its own author and licence: see CREDITI-FOTO.csv.
"""


def crediti(albero: dict) -> str:
    foto = {v["immagine"]["src"]: v["immagine"] for v in [*albero["specie"], *albero["taxa"].values()] if v.get("immagine")}
    testo = io.StringIO()
    righe = csv.writer(testo, lineterminator="\n")
    righe.writerow(["file", "autore", "licenza", "originale"])
    for src, f in sorted(foto.items()):
        righe.writerow([src.rsplit("/", 1)[-1], f["autore"] or "vedi pagina originale", f["licenza"], f["pagina"]])
    return testo.getvalue()


def main() -> None:
    destinazione = RADICE / "release" / "wikianimal-dati.zip"
    destinazione.parent.mkdir(exist_ok=True)
    albero = json.loads((DATI / "animali.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(destinazione, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("LICENZE.txt", LICENZE)
        z.writestr("CREDITI-FOTO.csv", crediti(albero))
        z.write(DATI / "animali.json", "animali.json")
        z.write(DB_WIKI, "wiki.db")
        for f in sorted((DATI / "img").iterdir()):
            z.write(f, f"img/{f.name}", zipfile.ZIP_STORED)
    with destinazione.open("rb") as f:
        impronta = hashlib.file_digest(f, "sha256").hexdigest()
    print(f"{destinazione}\n{destinazione.stat().st_size / 1e6:.0f} MB\nDa scrivere in installa.py:\n{impronta}")


if __name__ == "__main__":
    main()
