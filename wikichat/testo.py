"""Normalizzazione dell'italiano condivisa da indice e ricerca: devono usare le stesse regole."""
import re
import unicodedata

RE_PAROLA = re.compile(r"[^\W_]+")

PAROLE_VUOTE = frozenset("""
a ad al allo alla ai agli alle da dal dallo dalla dai dagli dalle di del dello della dei degli delle d
in nel nello nella nei negli nelle su sul sullo sulla sui sugli sulle con col per tra fra e ed o od ma se
il lo la i gli le l un uno una che chi cui cosa cos come dove dov quando quanto quanta quanti quante quale
quali qual perche non si ci vi ne mi ti me te io tu lui lei noi voi loro essi esse esso essa questo questa
questi queste quello quella quelli quelle suo sua suoi sue mio mia tuo tua c e' sono sei siamo siete era erano
essere stato stata stati state ha hanno ho hai abbiamo avere fa fanno fare puo possono piu meno molto molti
molte anche solo invece poi dimmi parlami spiegami raccontami descrivi elenca vorrei sapere sai esiste
esistono tipo circa ogni tutti tutte tutto tutta altro altri altre
""".split())


def senza_accenti(testo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", testo) if not unicodedata.combining(c))


def parole(testo: str) -> list[str]:
    return RE_PAROLA.findall(senza_accenti(testo).lower())


# Plurali troppo corti per la regola generale.
BREVI = {"oche": "oca", "api": "ape"}


def radice(parola: str) -> str:
    """Toglie la desinenza, cosi' singolare e plurale coincidono: lupo/lupi, formica/formiche."""
    if parola in BREVI:
        return BREVI[parola]
    if len(parola) < 4 or parola[-1] not in "aeio":
        return parola
    r = parola[:-1]
    if len(r) > 3 and r[-1] == "i":
        r = r[:-1]
    if len(r) > 3 and r[-2:] in ("ch", "gh"):
        r = r[:-1]
    return r


def radici(testo: str) -> list[str]:
    return [radice(p) for p in parole(testo)]


def chiave_nome(nome: str) -> str:
    return " ".join(radici(nome))
