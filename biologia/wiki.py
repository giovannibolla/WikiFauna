"""Lettura delle voci di it.wikipedia.org: scarica, interpreta il Tassobox, ricava i filtri.

Usato sia da scarica_dati.py (precaricamento) sia da api.py (ricerca live).
"""
import hashlib
import html
import re
import time
from collections import Counter

import requests

from wikichat.config import DATI

API = "https://it.wikipedia.org/w/api.php"
CARTELLA_IMG = DATI / "img"        # servita come /static/img
RANGHI = ["phylum", "classe", "ordine", "famiglia", "genere"]
# Nomi alternativi usati da voci diverse per lo stesso ordine.
SINONIMI = {"Cetartiodactyla": "Artiodactyla", "Cetacea": "Artiodactyla", "Caudata": "Urodela"}
LOTTO = 20  # massimo di estratti che l'API restituisce per richiesta

# Tentativi per richiesta: molti per il precaricamento, pochi (li riduce api.py) quando si aspetta davanti allo schermo.
PAZIENZA = 6

sessione = requests.Session()
sessione.headers["User-Agent"] = "ParenteleAnimali/1.0 (app didattica locale) python-requests"


# ------------------------------------------------------------------ rete

class PausaRichiesta(requests.HTTPError):
    """Wikimedia chiede di fermarsi per un po': insistere allungherebbe solo il blocco."""

    def __init__(self, secondi):
        self.secondi = secondi
        super().__init__(f"troppe richieste, pausa di {secondi} secondi")


def _get(url, **kw):
    """GET con attesa progressiva quando Wikipedia chiede di rallentare."""
    tentativi = PAZIENZA
    for n in range(tentativi):
        try:
            r = sessione.get(url, timeout=30, **kw)
            if r.status_code not in (429, 500, 502, 503, 504):
                r.raise_for_status()
                return r
            attesa = r.headers.get("Retry-After", "")
            attesa = int(attesa) if attesa.isdigit() else 2 ** n
            if attesa > (60 if tentativi > 3 else 12):      # chi usa l'app aspetta poco: oltre, glielo si dice
                raise PausaRichiesta(attesa)
        except (requests.ConnectionError, requests.Timeout):
            if n == tentativi - 1:
                raise
            attesa = 2 ** n
        if n < tentativi - 1:
            time.sleep(attesa)
    raise requests.HTTPError(f"Wikipedia non risponde ({url})")


def _api(parametri):
    """Una richiesta all'API; se la ricerca è momentaneamente sovraccarica riprova."""
    for n in range(PAZIENZA):
        d = _get(API, params=parametri).json()
        if "error" not in d:
            return d
        errore = d["error"].get("info", "errore API")
        if "busy" not in errore + d["error"].get("code", "") or n == PAZIENZA - 1:
            raise requests.HTTPError(errore)
        time.sleep(2 * (n + 1))


def interroga(**parametri):
    """Interroga l'API seguendo le continuazioni. Restituisce (pagine, alias)."""
    parametri = {"action": "query", "format": "json", "formatversion": 2, **parametri}
    pagine, alias, extra = {}, {}, {}
    while True:
        d = _api({**parametri, **extra})
        q = d.get("query", {})
        for voce in q.get("normalized", []) + q.get("redirects", []):
            alias[voce["from"]] = voce["to"]
        for p in q.get("pages", []):
            unita = pagine.setdefault(p["title"], {})
            for k, v in p.items():
                if isinstance(v, list) and isinstance(unita.get(k), list):
                    unita[k] += v
                else:
                    unita[k] = v
        # In una ricerca "continue" porta alla pagina dei risultati successivi: basta la prima.
        if "continue" not in d or "gsroffset" in d["continue"]:
            return pagine, alias
        extra = d["continue"]


def risolvi(titolo, alias):
    for _ in range(5):
        if titolo not in alias:
            break
        titolo = alias[titolo]
    return titolo


PROP_VOCE = dict(
    prop="revisions|extracts|pageimages|categories", rvprop="content", rvslots="main",
    exintro=1, explaintext=1, exlimit=LOTTO, piprop="name", pilimit=50,
    cllimit=500, redirects=1,
)


def scarica_voci(titoli, avanzamento=None):
    """{titolo richiesto: pagina} per tutte le voci esistenti."""
    titoli, esito = [t for t in dict.fromkeys(titoli) if t], {}
    for i in range(0, len(titoli), LOTTO):
        lotto = titoli[i:i + LOTTO]
        pagine, alias = interroga(titles="|".join(lotto), **PROP_VOCE)
        for t in lotto:
            p = pagine.get(risolvi(t, alias))
            if p and not p.get("missing"):
                esito[t] = p
        if avanzamento:
            avanzamento(min(i + LOTTO, len(titoli)), len(titoli))
    return esito


# ------------------------------------------------------------------ wikitesto

def testo_wiki(pagina):
    try:
        t = pagina["revisions"][0]["slots"]["main"]["content"]
    except (KeyError, IndexError):
        return ""
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    return re.sub(r"<ref.*?</ref>", "", t, flags=re.S)


def leggi_tassobox(testo):
    """Parametri del template Tassobox, o None se la voce non ce l'ha."""
    m = re.search(r"\{\{\s*tassobox\s*(?=[|\n}])", testo, re.I)
    if not m:
        return None
    parti, corrente, prof_t, prof_l, i = [], [], 1, 0, m.end()
    while i < len(testo):
        due = testo[i:i + 2]
        if due == "{{":
            prof_t += 1
        elif due == "}}":
            prof_t -= 1
            if prof_t == 0:
                break
        elif due == "[[":
            prof_l += 1
        elif due == "]]":
            prof_l = max(0, prof_l - 1)
        elif testo[i] == "|" and prof_t == 1 and prof_l == 0:
            parti.append("".join(corrente))
            corrente = []
            i += 1
            continue
        else:
            corrente.append(testo[i])
            i += 1
            continue
        corrente.append(due)
        i += 2
    parti.append("".join(corrente))
    campi = {}
    for p in parti:
        nome, uguale, valore = p.partition("=")
        if uguale and valore.strip():
            campi[nome.strip().lower()] = valore.strip()
    return campi


def senza_template(t):
    precedente = None
    while precedente != t:
        precedente, t = t, re.sub(r"\{\{[^{}]*\}\}", "", t)
    return t


def pulisci(t):
    t = senza_template(t or "")
    t = re.sub(r"\[\[(?:File|Immagine|Image):[^\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<br\s*/?>.*", "", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", t).strip(" \u200e†?.,;")


def taxon(valore):
    """'[[Felidae|x]]' -> ('Felidae', titolo della voce collegata)."""
    pulito = re.sub(r"\(.*?\)", "", pulisci(valore)).strip()
    if not pulito:
        return None
    nome = pulito.split()[0].strip("\"',")
    if not re.fullmatch(r"[A-Z][a-zë-]+", nome):
        return None
    m = re.search(r"\[\[([^\]|#]+)", senza_template(valore))
    return nome, (m.group(1).strip() if m else nome)


def maiuscola(s):
    return s[:1].upper() + s[1:] if s else s


# ------------------------------------------------------------------ filtri

STATI = {"LC", "NT", "VU", "EN", "CR", "EW", "EX", "DD"}


def stato_conservazione(box):
    s = pulisci(box.get("statocons", "")).upper()
    if s.startswith("LR"):  # vecchie categorie IUCN 2.3
        return {"LR/CD": "NT", "LR/NT": "NT", "LR/LC": "LC"}.get(s.replace(" ", ""))
    if s in ("FOSSILE", "FOSSIL", "PREISTORICO"):
        return "EX"
    return s if s in STATI else None


def gruppo(cl):
    phylum, classe = cl.get("phylum"), cl.get("classe")
    diretto = {
        "Mammalia": "Mammiferi", "Aves": "Uccelli", "Reptilia": "Rettili",
        "Sauropsida": "Rettili", "Amphibia": "Anfibi", "Insecta": "Insetti",
        "Arachnida": "Aracnidi",
    }.get(classe)
    if diretto:
        return diretto
    if classe in ("Malacostraca", "Branchiopoda", "Maxillopoda", "Ostracoda", "Copepoda",
                  "Hexanauplia", "Thecostraca", "Crustacea"):
        return "Crostacei"
    if phylum == "Mollusca":
        return "Molluschi"
    if phylum == "Chordata" and classe not in (
            None, "Ascidiacea", "Leptocardii", "Thaliacea", "Appendicularia", "Cephalochordata"):
        return "Pesci"
    return "Altri invertebrati"


def sezioni(testo, schema):
    """Testo delle sezioni il cui titolo corrisponde a `schema` (sottosezioni comprese)."""
    pezzi, livello = [], None
    for riga in testo.split("\n"):
        m = re.match(r"^(=+)\s*(.*?)\s*=+\s*$", riga)
        if m:
            n = len(m.group(1))
            if livello is None or n <= livello:
                livello = n if re.search(schema, m.group(2), re.I) else None
            continue
        if livello is not None:
            pezzi.append(riga)
    return "\n".join(pezzi)


AREE = {
    "Africa": r"\bafric|madagascar|\bsahara|marocco|egitto|etiopia|kenya|tanzania|namibia|congo\b|nigeria|senegal|mauritius|algeria|tunisia",
    "Asia": r"\basia|\basiatic|eurasia|paleartic|\bcina\b|\bcinese|\bindia\b|giappon|siberia|indonesia|borneo|sumatra|malesia|filippine|himalaya|mongolia|medio oriente|vietnam|thailandia|turchia|\biran\b|arabia|sri lanka|birmania|myanmar|nepal",
    "Europa": r"\beuropa\b|europe[oaie] (?:centr|merid|setten|occid|orient)|eurasia|paleartic|\bitalia\b|\balpi\b|francia|spagna|scandinavia|germania|balcan|gran bretagna|grecia|penisola iberica|portogallo|corsica|sardegna|sicilia",
    "Nord America": r"nord\s?-?america|america (?:del nord|settentrionale)|nordamerican|stati uniti|canada|messico|alaska|california|florida|\bamericas?he\b|neartic|groenlandia",
    "Centro e Sud America": r"sud\s?-?america|america (?:del sud|meridionale|latina|centrale)|sudamerican|centro\s?america|amazzoni|brasil|argentin|\bcile\b|\bperù|colombia|venezuela|ecuador|gal[aá]pagos|\bande\b|patagonia|neotropic|costa rica|panama|guyana|caraibi",
    "Oceania": r"oceania|australia|nuova zelanda|nuova guinea|tasmania|polinesia|melanesia",
    "Antartide": r"antartid|antartic",
    "Artico": r"\bartide\b|\bartic[oaie]\b|circolo polare|groenlandia|svalbard",
    "Oceano Atlantico": r"\batlantic[oaie]\b",
    "Oceano Pacifico": r"\bpacific[oa]\b|indo-?pacific",
    "Oceano Indiano": r"oceano indiano|indo-?pacific|\bpacifico e indiano|oceani indiano",
    "Mar Mediterraneo": r"mar mediterraneo|\bmediterraneo\b|mar tirreno|adriatico",
}
MARINE = {"Oceano Atlantico", "Oceano Pacifico", "Oceano Indiano", "Mar Mediterraneo"}
COSMOPOLITA = r"cosmopolit|(?:in|di) tutto il mondo|in tutti (?:i continenti|gli oceani|i mari)|tutti gli oceani|tutti i mari|ovunque nel mondo"
ESCLUSE = (r"introdott|introduzion|importat|estint[oiae]|scompars|acclimat|alloct|allevat|invasiv|fossil"
           r"|un tempo|epoca storica|pleistocen|\bzoo\b|giardini zoologici|cattività|assente|evolut|domesticat|naturalist|scopert|scienziat")
ECCEZIONI = r"\b(?:tranne|eccetto|eccezione|esclus[aoei]|salvo|a parte)\b[^.;)]*"
FAUNA = {
    "africana": "Africa", "asiatica": "Asia", "europea": "Europa", "oceaniana": "Oceania",
    "australiana": "Oceania", "nordamericana": "Nord America",
    "sudamericana": "Centro e Sud America", "centroamericana": "Centro e Sud America",
    "antartica": "Antartide", "artica": "Artico",
}


def frasi(t):
    return re.split(r"(?<=[.;!?])\s+|\n+", t)


def aree(testo, introduzione, categorie, marino):
    trovate = set()
    for c in categorie:
        m = re.search(r"Fauna (\w+)(.*)", c)
        if m and m.group(1).lower() in FAUNA:
            trovate.add(FAUNA[m.group(1).lower()])
        elif m and m.group(1) == "endemica":        # "Fauna endemica dell'Australia"
            trovate.update(n for n, schema in AREE.items() if n not in MARINE and re.search(schema, m.group(2), re.I))
    # Le categorie "Fauna ..." sono curate a mano: se ci sono, si aggiunge solo l'incipit,
    # perché la sezione sull'areale spesso racconta la distribuzione storica.
    da_categorie = bool(trovate)
    sezione = pulisci_lungo(sezioni(testo, r"distribu|habitat|areale|diffusion"))
    for fonte in ((introduzione,) if da_categorie and not marino else (sezione, introduzione)):
        utili = [f for f in frasi(fonte) if not re.search(ESCLUSE, f, re.I)]
        # L'areale è descritto all'inizio: più avanti si parla spesso di altri luoghi.
        t = re.sub(ECCEZIONI, "", " ".join(utili)[:1200], flags=re.I)
        if re.search(COSMOPOLITA, t, re.I):
            trovate.add("Tutto il mondo")
        for nome, schema in AREE.items():
            if nome in MARINE and not marino:
                continue
            if re.search(schema, t, re.I):
                trovate.add(nome)
        if trovate:
            break
    return [a for a in [*AREE, "Tutto il mondo"] if a in trovate]


def pulisci_lungo(t):
    t = senza_template(t)
    t = re.sub(r"\[\[(?:File|Immagine|Image):(?:[^\[\]]|\[\[[^\]]*\]\])*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    return re.sub(r"<[^>]+>|'{2,}", "", t)


DIETA_ESPLICITA = [
    ("Onnivoro", r"onnivor\w+"),
    ("Erbivoro", r"(?:erbivor|folivor|frugivor|granivor|nettarivor|fitofag|vegetarian|xilofag)\w+"),
    ("Insettivoro", r"(?:insettivor|mirmecofag|entomofag)\w+"),
    ("Carnivoro", r"(?:carnivor|piscivor|ittiofag|necrofag|ematofag)\w+|(?:abil[ei]|attiv[oaie]|vorac[ei]|formidabil[ei]|temibil[ei]) (?:predator[ei]|cacciator[ei])"),
    ("Plancton e particelle", r"(?:filtrator|sospensivor|planctofag|planctivor)\w+"),
]
# L'aggettivo vale solo se riferito all'animale ("è un carnivoro", "dieta onnivora"),
# non se nomina altri animali ("caccia grandi erbivori", "teme i carnivori").
SOGGETTO = r"(?:\bè\b|\bsono\b|animal[ei]|specie|dieta|regime|alimentazione|abitudini|mammifer[oi]|uccell[oi]|rettil[ei]|pesc[ei]|insett[oi]|organism[oi])(?:(?!\bnon\b|\baltri\b|\baltre\b|\bgli erbiv|\bgrandi\b)[^.;:]){0,45}?\b"
PREDATO = r"predator[ie]|predat[oaie]\b|pred[ae] (?:di|da|per)\b|cacciat[oaie] d|nemic|minacci|parassit"
MANGIA = r"\b(?:nutr\w+|ciba\w*|cibo|aliment\w+|diet[ae]|mangia\w*|divora\w*|bruca\w*|cattura\w*|pascola\w*|succhia\w*|filtra\w*)\b"

CIBI = {
    "Insettivoro": r"insett|larve|formiche|termiti|ragni|mosche|zanzare|coleotter|bruchi|cavallette|grilli",
    "Carnivoro": r"\bpesc[ie]\b|carogn|mammifer|uccell|roditor|\brane\b|anfibi|rettil|crostace|mollusch|calamar|\bprede?\b|cefalopod|\bvermi\b|gamber|granch|lucertol|sangue|lumach",
    "Erbivoro": r"\berb[ae]\b|fogli[ae]|frutt|\bsemi\b|germogli|radic[ei]|cortecci|nettare|polline|vegetal|bacche|\balghe\b|foglie|piante|tuberi|bambù|brucare|pascol|graminac|ghiande|linfa|legno",
    "Plancton e particelle": r"(?<!aero)plancton|krill|filtra",
}


def dieta(testo, introduzione):
    """Dieta prevalente dedotta dal testo: prima dagli aggettivi espliciti, poi dai cibi citati."""
    def utili(t):
        return [f for f in frasi(t) if re.search(MANGIA, f, re.I) or not re.search(PREDATO, f, re.I)]

    sezione = " ".join(utili(pulisci_lungo(sezioni(testo, r"aliment|dieta|nutri|\bcibo"))))
    corpo = pulisci_lungo(re.sub(r"(?s)^.*?\n(?=[^|\n{}]*''')", "", testo, count=1))
    nutre = " ".join(f for f in frasi(corpo) if re.search(MANGIA, f, re.I) and not re.search(PREDATO, f, re.I))
    for fonte in (sezione, nutre, introduzione):
        prime = []
        for nome, schema in DIETA_ESPLICITA:
            m = re.search(SOGGETTO + "(?:" + schema + ")", fonte, re.I)
            if m:
                prime.append((m.end(), nome))
        if prime:
            return min(prime)[1]
        if fonte is introduzione:
            break
        # Solo ciò che segue il verbo: "si nutre di X", non "la sua carne", "gli insetti lo pungono"...
        cibi = " ".join(f[m.end():] for f in frasi(fonte) if (m := re.search(MANGIA, f, re.I)))
        voti = Counter({n: len(re.findall(s, cibi, re.I)) for n, s in CIBI.items()})
        totale = sum(voti.values())
        if totale < 2:
            continue
        animali = voti["Insettivoro"] + voti["Carnivoro"]
        if voti["Plancton e particelle"] > totale * 0.5:
            return "Plancton e particelle"
        if voti["Erbivoro"] >= totale * 0.7:
            return "Erbivoro"
        if animali >= totale * 0.7:
            return "Insettivoro" if voti["Insettivoro"] > animali * 0.6 else "Carnivoro"
        return "Onnivoro"
    return None


# ------------------------------------------------------------------ voci

def riassunto(pagina, massimo=900):
    t = re.sub(r"\s*\(\s*[,;.\s]*\)", "", pagina.get("extract") or "")
    t = re.sub(r"[ \t]+", " ", t)
    paragrafi = [p.strip() for p in t.split("\n") if p.strip()]
    esito = ""
    for p in paragrafi:
        if esito and len(esito) + len(p) > massimo:
            break
        esito += ("\n" if esito else "") + p
    if len(esito) > massimo * 1.5:
        taglio = esito[:massimo].rfind(". ")
        esito = esito[:taglio + 1] if taglio > 200 else esito[:massimo] + "…"
    return esito


def file_immagine(pagina, box):
    valore = (box or {}).get("immagine", "")
    m = re.search(r"(?:File|Immagine|Image)\s*:\s*([^|\]\n]+)", valore, re.I)
    nome = m.group(1) if m else pulisci(valore)
    if not re.search(r"\.(jpe?g|png|gif|tiff?|webp|svg)$", nome.strip(), re.I):
        nome = pagina.get("pageimage", "")
    nome = maiuscola(html.unescape(nome).strip().replace("_", " "))
    # "Missing Arachnida.png" e simili sono cartelli "immagine mancante", non foto.
    return None if not nome or re.match(r"(missing|no[ -]?image|immagine mancante)\b", nome, re.I) else nome


def url_voce(titolo):
    return "https://it.wikipedia.org/wiki/" + requests.utils.quote(titolo.replace(" ", "_"))


def nome_comune(box, scientifico):
    n = pulisci(box.get("nome", ""))
    if len(n) > 1 and n.lower() != scientifico.lower():
        return maiuscola(n)
    return None


def nome_dal_testo(testo, scientifico):
    """Nome italiano in grassetto nell'incipit, quando la scheda riporta solo quello latino."""
    parti = scientifico.lower().split()
    for m in re.finditer(r"(?<!')'''([^'\n\[\]{}|=]{3,45})'''(?!')", testo.split("\n==")[0]):
        n = m.group(1).strip()
        if n[0].islower() and not any(p in n.lower().split() for p in parti):
            return maiuscola(n)
    return None


def leggi_animale(pagina):
    """Scheda di una specie o sottospecie, oppure None se la voce non lo è."""
    testo = testo_wiki(pagina)
    box = leggi_tassobox(testo)
    if not box or not (box.get("specie") or box.get("binome") or box.get("trinome")):
        return None
    regno = taxon(box.get("regno", ""))
    if regno and regno[0] not in ("Animalia", "Metazoa"):
        return None
    classificazione, collegamenti = {}, {}
    for r in RANGHI:
        t = taxon(box.get(r, ""))
        if t:
            t = (SINONIMI.get(t[0], t[0]), SINONIMI.get(t[0], t[1]))
            classificazione[r], collegamenti[t[0]] = t
    trinome = re.sub(r"\(.*?\)", "", pulisci(box.get("trinome", ""))).strip()
    binome = re.sub(r"\(.*?\)", "", pulisci(box.get("binome", ""))).strip()
    sottospecie = bool(trinome and len(trinome.split()) >= 3)
    scientifico = re.sub(r"\s+", " ", trinome if sottospecie else binome)
    if len(scientifico.split()) < 2:
        if not re.fullmatch(r"[A-Z][a-zë-]+ [a-zë-]+", pagina["title"]):
            return None
        scientifico = pagina["title"]
    classificazione.setdefault("genere", scientifico.split()[0])
    if not classificazione.get("phylum") and not classificazione.get("classe"):
        return None
    if not regno and classificazione.get("phylum") is None:
        return None
    intro = pagina.get("extract") or ""
    categorie = [c["title"] for c in pagina.get("categories", [])]
    g = gruppo(classificazione)
    marino = g in ("Pesci", "Crostacei", "Molluschi", "Altri invertebrati") or bool(
        re.search(r"\bmarin[oaie]\b|cetace|\bpelagic|\boceanic", intro, re.I))
    return {
        "id": pagina["title"],
        "nome": nome_comune(box, scientifico) or nome_dal_testo(testo, scientifico),
        "scientifico": scientifico,
        "rango": "sottospecie" if sottospecie else "specie",
        "classificazione": classificazione,
        "collegamenti": collegamenti,
        "gruppo": g,
        "stato": stato_conservazione(box),
        "aree": aree(testo, intro, categorie, marino),
        "dieta": dieta(testo, intro),
        "testo": riassunto(pagina),
        "url": url_voce(pagina["title"]),
        "file": file_immagine(pagina, box),
    }


def leggi_taxon(nome, rango, pagina):
    box = leggi_tassobox(testo_wiki(pagina)) or {}
    return {
        "rango": rango,
        "nome": nome_comune(box, nome) if box and not box.get("binome") else None,
        "testo": riassunto(pagina, 600),
        "url": url_voce(pagina["title"]),
        "file": file_immagine(pagina, box),
    }


# ------------------------------------------------------------------ immagini

def _solo_testo(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def info_immagini(nomi, larghezza=500):
    """{nome file: {url, autore, licenza, pagina}}"""
    nomi, esito = list(dict.fromkeys(n for n in nomi if n)), {}
    for i in range(0, len(nomi), 50):
        lotto = nomi[i:i + 50]
        pagine, alias = interroga(
            titles="|".join("File:" + n for n in lotto), prop="imageinfo",
            iiprop="url|extmetadata", iiurlwidth=larghezza,
            iiextmetadatafilter="Artist|LicenseShortName")
        for n in lotto:
            p = pagine.get(risolvi("File:" + n, alias), {})
            ii = (p.get("imageinfo") or [None])[0]
            if not ii or not ii.get("thumburl"):
                continue
            meta = ii.get("extmetadata", {})
            esito[n] = {
                "url": ii["thumburl"],
                "autore": _solo_testo(meta.get("Artist", {}).get("value"))[:120],
                "licenza": _solo_testo(meta.get("LicenseShortName", {}).get("value")),
                "pagina": ii.get("descriptionurl", ""),
            }
    return esito


TIPI = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp"}


def _base(nome):
    return hashlib.sha1(nome.encode()).hexdigest()[:16]


def immagine_locale(nome):
    return next(CARTELLA_IMG.glob(_base(nome) + ".*"), None)


def salva_immagine(nome, info):
    """Scarica la miniatura in data/img e restituisce {src, autore, licenza, pagina}."""
    credito = {k: info[k] for k in ("autore", "licenza", "pagina")}
    esistente = immagine_locale(nome)
    if esistente is None:
        r = _get(info["url"])
        estensione = TIPI.get(r.headers.get("Content-Type", "").split(";")[0])
        if not estensione:
            return None
        CARTELLA_IMG.mkdir(parents=True, exist_ok=True)
        esistente = CARTELLA_IMG / (_base(nome) + estensione)
        esistente.write_bytes(r.content)
    return {"src": "/static/img/" + esistente.name, **credito}


# ------------------------------------------------------------------ ricerca per gruppo

def titoli_specie(taxon="", rango="", q="", offset=0, quanti=100):
    """Titoli di specie di un gruppo, dalle voci più popolari. Restituisce (titoli, prossimo offset).

    Il gruppo si cerca nel testo della scheda ("|classe=[[Insecta]]"): un semplice collegamento
    porterebbe anche gli animali che gli insetti li mangiano.

    Le voci di it.wikipedia sugli animali hanno come titolo il nome scientifico: quelle con un solo
    termine sono generi, famiglie e così via, e si scartano già qui senza scaricarle.
    """
    ricerca = f"{q} hastemplate:Tassobox" + (f' insource:"{rango} {taxon}"' if taxon else "")
    d = _api({
        "action": "query", "format": "json", "formatversion": 2, "list": "search",
        "srsearch": ricerca.strip(), "srlimit": quanti, "sroffset": offset, "srnamespace": 0,
        "srprop": "", "srinfo": "", "srsort": "relevance",
        **({} if q else {"srqiprofile": "popular_inclinks_pv"})})       # visite e collegamenti
    titoli = [v["title"] for v in d["query"]["search"]]
    return ([t for t in titoli if re.fullmatch(r"[A-Z][a-zë-]+( [a-zë-]+){1,2}", t)],
            d.get("continue", {}).get("sroffset"))
