"""Dal wikitesto al testo essenziale: niente immagini, tabelle, note, bibliografia e template di servizio."""
import re

import mwparserfromhell as mw
from mwparserfromhell.nodes import (
    Comment, ExternalLink, Heading, HTMLEntity, Tag, Template, Text, Wikilink)

SEZIONI_ESCLUSE = {
    "note", "bibliografia", "voci correlate", "altri progetti", "collegamenti esterni",
    "galleria d'immagini", "galleria di immagini", "galleria fotografica", "galleria", "immagini",
    "fonti", "riferimenti", "annotazioni", "esplicative", "bibliografiche",
}
TAG_ESCLUSI = {"ref", "references", "gallery", "table", "math", "timeline", "imagemap", "style", "syntaxhighlight",
               "score", "tr", "td", "th"}
SPAZI_DEI_FILE = ("file:", "immagine:", "image:", "media:", "categoria:", "category:")

# Template che racchiudono testo della voce: si tiene il primo parametro.
TEMPLATE_CON_TESTO = {
    "maiuscoletto", "piccolo", "sf", "senza fonte", "citazione necessaria", "chiarire", "centrato", "nowrap",
    "ipa", "latino", "tutto attaccato", "grande", "tooltip", "abbr", "chi", "quando", "dove",
    "nihongo2", "lang-grc", "greco antico", "polytonic", "unicode", "simboli", "non chiaro", "nobr",
    "cn", "ta", "inglese", "francese", "tedesco", "nihongo", "giapponese", "cirillico", "arabo", "sic",
}
# dell'''Anas'' significa apostrofo + corsivo, non grassetto.
RE_ELISIONE = re.compile(
    r"\b((?:[dnsc]?[aeou]ll|[ldcmtsv]|un|quell|quest|sant|bell|tutt|com|dov|anch|mezz))"
    r"'('{2,3}|'{5})(?=[\w\[])", re.I)
RE_TAG_DI_STILE = re.compile(
    r"</?(?:small|big|center|span|div|font|nowiki|onlyinclude|noinclude|includeonly|references|u|b|i|em|strong"
    r"|sup|sub|abbr|cite|blockquote|poem|p|li)\b[^<>]*>", re.I)
APOSTROFO = "\ue000"  # segnaposto: sopravvive alla rimozione degli apici di corsivo e grassetto
RANGHI = ("regno", "sottoregno", "superphylum", "phylum", "subphylum", "superclasse", "classe", "sottoclasse",
          "infraclasse", "superordine", "ordine", "sottordine", "infraordine", "superfamiglia", "famiglia",
          "sottofamiglia", "tribù", "sottotribù", "genere", "sottogenere", "specie", "sottospecie")
STATI = {
    "ex": "estinto", "ew": "estinto in natura", "cr": "in pericolo critico", "en": "in pericolo",
    "vu": "vulnerabile", "nt": "quasi minacciato", "lc": "rischio minimo", "dd": "dati insufficienti",
    "cd": "dipendente dalla conservazione", "lr": "rischio basso", "ne": "non valutato",
    "fossile": "fossile", "dom": "domestico", "estinto": "estinto", "lr/lc": "rischio minimo",
    "lr/nt": "quasi minacciato", "lr/cd": "dipendente dalla conservazione", "pe": "probabilmente estinto",
    "pew": "probabilmente estinto in natura", "critico": "in pericolo critico", "in pericolo": "in pericolo",
    "vulnerabile": "vulnerabile",
}


def _template(t: Template) -> str:
    nome = str(t.name).strip().lower().replace("_", " ")
    if nome.startswith("formatnum:"):
        return nome[len("formatnum:"):]

    def arg(n: str) -> str:
        return testo(t.get(n).value).strip() if t.has(n) else ""

    posizionali = [testo(p.value).strip() for p in t.params if not p.showkey]
    primo = posizionali[0] if posizionali else arg("1")
    if nome == "'":
        return APOSTROFO
    if nome == "!":
        return "|"
    if nome == "spazi":
        return " "
    if nome == "zoo":
        return ", ".join(p for p in posizionali or [arg("autore"), arg("anno")] if p)
    if nome in ("m", "val", "unità", "misura"):
        unita = arg("u") or arg("ul") or arg("um")
        if per := arg("up") or arg("upl"):
            unita += "/" + per
        return " ".join(p for p in [*posizionali, arg("end"), unita] if p)
    if nome in ("converti", "convert"):
        intervallo = len(posizionali) > 3 and posizionali[1] in ("-", "–", "e", "a", "o", "x", "to", "and")
        return " ".join(posizionali[:4 if intervallo else 2])
    if nome == "frazione":
        return "/".join(posizionali)
    if nome == "apici e pedici":
        return arg("b") + arg("p")
    if nome == "link audio":
        return posizionali[1] if len(posizionali) > 1 else ""
    if nome == "cinese":
        return next((p for p in posizionali[1::-1] if p), "")
    if nome == "approfondimento":
        return f"\n{arg('titolo')}\n{arg('contenuto') or arg('testo')}\n"
    if nome in ("m s.l.m.", "m slm"):
        return f"{primo} m s.l.m.".strip()
    if nome == "lang":
        return posizionali[1] if len(posizionali) > 1 else ""
    if nome == "lett":
        return f"lett. «{primo}»" if primo else ""
    if nome in ("citazione", "quote"):
        return "«" + primo + "»" + (f" ({posizionali[1]})" if len(posizionali) > 1 and posizionali[1] else "")
    return primo if nome in TEMPLATE_CON_TESTO else ""


def testo(codice) -> str:
    """Testo leggibile di un frammento di wikitesto gia' analizzato."""
    parti = []
    for n in codice.nodes:
        if isinstance(n, Text):
            parti.append(n.value)
        elif isinstance(n, Wikilink):
            titolo = str(n.title).strip()
            if not titolo.lower().startswith(SPAZI_DEI_FILE):
                parti.append(testo(n.text) if n.text is not None else titolo.lstrip(":"))
        elif isinstance(n, Template):
            parti.append(_template(n))
        elif isinstance(n, HTMLEntity):
            parti.append(n.normalize())
        elif isinstance(n, ExternalLink):
            parti.append(testo(n.title) if n.title is not None else "")
        elif isinstance(n, Tag):
            nome = str(n.tag).strip().lower()
            if nome in ("li", "dt", "dd"):
                parti.append("• " if n.wiki_markup in ("*", "#") else "" if n.wiki_markup else testo(n.contents))
            elif nome in ("br", "hr"):
                parti.append("\n")
            elif nome not in TAG_ESCLUSI and n.contents is not None:
                parti.append(testo(n.contents))
        elif isinstance(n, Heading):
            parti.append(f"\n{testo(n.title)}\n")
        elif not isinstance(n, Comment):
            pass  # argomenti {{{1}}}: non hanno senso fuori da un template
    return "".join(parti)


def rifinisci(t: str) -> str:
    """Ripara spazi, punteggiatura e parentesi rimaste vuote dopo aver tolto note e template."""
    t = re.sub(r"__[A-Z]+__", "", t.replace("\xa0", " ").replace("\u200b", ""))
    t = re.sub(r"'{2,}", "", t).replace(APOSTROFO, "'")
    t = re.sub(r"\[\[(?:File|Immagine|Image):[^\[\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"[ \t]+", " ", t)
    for _ in range(2):
        t = re.sub(r"([(\[])\s*(?:[,;:]\s*)+", r"\1", t)
        t = re.sub(r"(?:\s*[,;:])*\s*([)\]])", r"\1", t)
        t = re.sub(r" ?\(\)| ?\[\]", "", t)
    t = re.sub(r" +([,.;:!?)])", r"\1", t)
    t = re.sub(r"^\s*[*#]+\s*", "• ", t, flags=re.M)
    t = re.sub(r"(•[ \t]*)+", "• ", t)
    righe = (r.strip() for r in t.split("\n"))
    return "\n".join(r for r in righe if re.search(r"\w", r) and r[0] not in "|{!")


def _scheda(t: Template) -> dict:
    def valore(chiave: str) -> str:
        if not t.has(chiave):
            return ""
        righe = rifinisci(testo(t.get(chiave).value)).split("\n")
        return righe[0].strip(" ,") if righe else ""

    scheda = {"nome": valore("nome"), "nome scientifico": valore("trinome") or valore("binome")}
    scheda["autore"] = ", ".join(x for x in (valore("triautore") or valore("biautore"),
                                             valore("tridata") or valore("bidata")) if x)
    scheda["stato di conservazione"] = STATI.get(valore("statocons").lower(), "")
    scheda |= {r: valore(r) for r in RANGHI}
    if not scheda["autore"]:
        # Sopra la specie l'autore sta nel campo del rango, sulla seconda riga: "Felidae<br>Fischer, 1817".
        rango = next((r for r in reversed(RANGHI) if scheda[r]), "")
        righe = rifinisci(testo(t.get(rango).value)).split("\n") if rango else []
        if len(righe) > 1 and re.search(r"\b(1[789]|20)\d\d\b", righe[1]):
            scheda["autore"] = righe[1]
    if t.has("sinonimi"):
        scheda["sinonimi"] = rifinisci(testo(t.get("sinonimi").value)).replace("• ", "").replace("\n", "; ")
    if t.has("nomicomuni"):
        scheda["nomi comuni"] = rifinisci(testo(t.get("nomicomuni").value)).replace("• ", "").replace("\n", ", ")
    if t.has("suddivisione_testo"):
        elenco = rifinisci(testo(t.get("suddivisione_testo").value))
        if elenco:
            scheda["suddivisione"] = f"{valore('suddivisione') or 'Suddivisione'}:\n{elenco}"
    return {k: v for k, v in scheda.items() if v}


def pulisci(wikitesto: str) -> tuple[dict, list[tuple[int, str, str]]]:
    """Restituisce la scheda di classificazione e le sezioni [(livello, titolo, testo)].

    La prima sezione e' l'introduzione (livello 1, titolo vuoto).
    """
    w = re.sub(r"<!--.*?-->", "", wikitesto, flags=re.S)
    w = re.sub(r"<ref\b[^<>]*/>", "", w, flags=re.I)
    w = re.sub(r"<ref\b[^<>]*>.*?</ref\s*>", "", w, flags=re.S | re.I)
    w = re.sub(r"<gallery\b.*?</gallery\s*>", "", w, flags=re.S | re.I)
    w = RE_ELISIONE.sub(lambda m: m[1] + APOSTROFO + m[2], RE_TAG_DI_STILE.sub("", w))
    # Si divide per titoli prima di analizzare: un corsivo non chiuso non puo' inghiottire le sezioni dopo.
    pezzi = re.split(r"^(={2,6})[ \t]*(.+?)[ \t]*\1[ \t]*$", w, flags=re.M)
    grezze = [(1, "", pezzi[0])] + [
        (len(pezzi[i]), pezzi[i + 1], pezzi[i + 2]) for i in range(1, len(pezzi), 3)]

    scheda: dict = {}
    sezioni = []
    escluso = 0  # livello della sezione esclusa in corso: salta anche le sue sottosezioni
    for livello, titolo, corpo in grezze:
        if escluso and livello > escluso:
            continue
        titolo = rifinisci(testo(mw.parse(titolo, skip_style_tags=True))) if titolo else ""
        escluso = livello if titolo.lower().replace("’", "'") in SEZIONI_ESCLUSE else 0
        if escluso:
            continue
        codice = mw.parse(corpo, skip_style_tags=True)
        if not scheda:
            for t in codice.ifilter_templates(recursive=False):
                if str(t.name).strip().lower() == "tassobox":
                    scheda = _scheda(t)
                    break
        t = rifinisci(testo(codice))
        if t or livello == 1 or titolo:
            sezioni.append((livello, titolo, t))
    # Toglie i titoli rimasti senza contenuto (per esempio sezioni con sola tabella).
    utili = [s for i, s in enumerate(sezioni)
             if s[2] or (i + 1 < len(sezioni) and s[0] > 1 and sezioni[i + 1][0] > s[0])]
    return scheda, utili
