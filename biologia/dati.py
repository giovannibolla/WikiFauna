"""Archivio locale (data/animali.json) e costruzione di un albero coerente."""
import json
import os
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from wikichat.config import DATI

from . import wiki

FILE = DATI / "animali.json"
RANGHI = wiki.RANGHI


def carica():
    if FILE.exists():
        return json.loads(FILE.read_text(encoding="utf-8"))
    return {"aggiornato": None, "specie": [], "taxa": {}}


def salva(archivio):
    """Scrive l'archivio senza perdere ciò che nel frattempo ha aggiunto un altro processo
    (l'app può essere aperta mentre scarica_dati.py lavora)."""
    FILE.parent.mkdir(exist_ok=True)
    su_disco, presenti = carica(), {s["id"] for s in archivio["specie"]}
    archivio["specie"] += [s for s in su_disco["specie"] if s["id"] not in presenti]
    for nome, t in su_disco["taxa"].items():
        archivio["taxa"].setdefault(nome, t)
    provvisorio = FILE.with_suffix(".tmp")
    provvisorio.write_text(json.dumps(archivio, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(provvisorio, FILE)


def linee(specie):
    """{id: [phylum, classe, ordine, famiglia, genere]} senza contraddizioni.

    Le voci di Wikipedia a volte omettono un rango o lo indicano in modo diverso dalle altre:
    i vuoti si riempiono con i dati dei parenti, i conflitti si risolvono a maggioranza.
    """
    cl = {s["id"]: dict(s["classificazione"]) for s in specie}

    def prevalente(rango_noto, rango_cercato):
        voti = defaultdict(Counter)
        for c in cl.values():
            if c.get(rango_noto) and c.get(rango_cercato):
                voti[c[rango_noto]][c[rango_cercato]] += 1
        return {k: v.most_common(1)[0][0] for k, v in voti.items()}

    for i in range(len(RANGHI) - 1, 0, -1):         # dal genere verso l'alto
        for superiore in reversed(RANGHI[:i]):
            mappa = prevalente(RANGHI[i], superiore)
            for c in cl.values():
                if c.get(RANGHI[i]) in mappa:
                    c[superiore] = mappa[c[RANGHI[i]]]
    return {k: [c.get(r) for r in RANGHI] for k, c in cl.items()}


def incompleta(s):
    """Specie aggiunta senza internet, oppure con una foto che non si è riusciti a scaricare: si può riprovare."""
    return bool(s.get("locale") or (s.get("file") and not s.get("immagine")))


def per_interfaccia(archivio):
    lin = linee(archivio["specie"])
    specie = []
    for s in archivio["specie"]:
        linea = lin[s["id"]]
        voce = {k: s.get(k) for k in ("id", "nome", "scientifico", "rango", "stato", "aree",
                                      "dieta", "testo", "url", "immagine", "aggiunto")}
        voce["linea"] = linea
        voce["incompleta"] = incompleta(s)
        voce["gruppo"] = wiki.gruppo(dict(zip(RANGHI, linea)))
        specie.append(voce)
    taxa = {n: {k: t.get(k) for k in ("nome", "testo", "url", "immagine")}
            for n, t in archivio["taxa"].items()}
    return {"aggiornato": archivio["aggiornato"], "ranghi": RANGHI, "specie": specie, "taxa": taxa}


def completa(archivio, dillo=lambda *_: None, solo=None, tappa=lambda: None, paziente=False):
    """Scarica le voci dei gruppi e le immagini che ancora mancano.

    Con `solo` (id di alcune specie) le immagini si limitano a quelle specie e ai loro gruppi.
    I generi non ne scaricano una propria: l'interfaccia mostra la foto di una loro specie.
    `tappa` viene chiamata ogni tanto, per salvare i progressi. Con `paziente` si scarica
    un'immagine al secondo e, se Wikimedia chiede una pausa, la si aspetta e si continua.
    """
    collegamenti, ranghi = defaultdict(Counter), {}
    for s in archivio["specie"]:
        for nome, titolo in s.get("collegamenti", {}).items():
            collegamenti[nome][titolo] += 1
    for linea in linee(archivio["specie"]).values():
        ranghi.update({n: r for r, n in zip(RANGHI, linea) if n})
    ranghi["Animalia"] = "regno"

    mancanti = {n: (collegamenti[n].most_common(1)[0][0] if collegamenti[n] else n)
                for n in ranghi if n not in archivio["taxa"]}
    if mancanti:
        voci = wiki.scarica_voci(mancanti.values(), lambda a, b: dillo(f"  gruppi {a}/{b}"))
        for nome, titolo in mancanti.items():
            p = voci.get(titolo)
            # Un omonimo (per esempio una pagina di disambiguazione) non parla del gruppo.
            if p and wiki.leggi_tassobox(wiki.testo_wiki(p)):
                archivio["taxa"][nome] = wiki.leggi_taxon(nome, ranghi[nome], p)
            else:
                archivio["taxa"][nome] = {"rango": ranghi[nome]}

    if solo:
        lin = linee(archivio["specie"])
        candidati = [s for s in archivio["specie"] if s["id"] in solo]
        candidati += [archivio["taxa"][n] for n in {n for i in solo for n in lin[i] if n}]
    else:
        candidati = [*archivio["specie"], *archivio["taxa"].values()]
    da_fare = [v for v in candidati
               if v.get("file") and not v.get("immagine") and v.get("rango") != "genere"]
    info = wiki.info_immagini(v["file"] for v in da_fare) if da_fare else {}
    dillo(f"  immagini da scaricare: {len(info)}")

    in_pausa = []

    def una(nome):
        if in_pausa and not wiki.immagine_locale(nome):
            return nome, None
        try:
            if paziente and not wiki.immagine_locale(nome):
                time.sleep(1)
            return nome, wiki.salva_immagine(nome, info[nome])
        except wiki.PausaRichiesta as e:
            if paziente:
                dillo(f"  Wikimedia: {e}. Aspetto e riprendo da solo.")
                time.sleep(e.secondi + 5)
                return una(nome)
            if not in_pausa:
                in_pausa.append(e)
                dillo(f"  ! Wikimedia: {e}. Riesegui lo script più tardi per le immagini che mancano.")
            return nome, None
        except (wiki.requests.RequestException, OSError) as e:
            dillo(f"  ! {nome}: {e}")
            return nome, None

    per_file = defaultdict(list)
    for v in da_fare:
        per_file[v["file"]].append(v)
    with ThreadPoolExecutor(1 if paziente else 2) as pool:     # pochi download insieme, per rispetto dei server
        for i, (nome, img) in enumerate(pool.map(una, info), 1):
            for v in per_file[nome] if img else []:
                v["immagine"] = img
            if i % 25 == 0:
                dillo(f"  immagini {i}/{len(info)}")
                tappa()
    return not in_pausa


def aggiungi(archivio, animali):
    """Aggiunge le specie trovate con la ricerca live. L'archivio passato viene modificato."""
    for a in animali:
        a["aggiunto"] = date.today().isoformat()
        archivio["specie"].append(a)
    completa(archivio, solo={a["id"] for a in animali})
