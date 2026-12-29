"""Ricerca ibrida: nomi delle voci + parole chiave (tutto il testo) + significato (introduzioni)."""
import json
import re
import sqlite3
import threading
from collections import defaultdict

import numpy as np

from .config import CONFIG, DB_WIKI
from .embed import DIMENSIONE, Vettorizzatore
from .testo import PAROLE_VUOTE, chiave_nome, parole, radice, radici

K_RRF = 60
SOGLIA_SIGNIFICATO = 0.45  # sotto questa similarita' un'introduzione non parla della domanda
PASSAGGI_PER_VOCE = 3
# Nomi di voci troppo generici per indicare di quale animale si parla.
NOMI_GENERICI = {chiave_nome(x) for x in (
    "animale", "specie", "genere", "famiglia", "ordine", "classe", "maschio", "femmina", "nome", "mondo", "acqua",
    "terra", "mare", "vita", "nord", "sud", "italia", "africa", "europa", "asia", "america", "australia")}

# Le voci usano un lessico enciclopedico: "cosa mangia" sta sotto "Alimentazione".
SINONIMI = [
    ("mangia mangiano mangiare nutre nutrono cibo dieta alimentazione", "alimentazione dieta nutre ciba prede"),
    ("vive vivono abita abitano trova trovano habitat diffuso dove", "distribuzione habitat diffuso areale"),
    ("pesa pesano peso grande grandi misura misurano lungo lunghezza alto altezza dimensioni",
     "dimensioni peso kg lunghezza cm descrizione"),
    ("riproduce riproducono riproduzione cuccioli cucciolo piccoli uova gravidanza gestazione accoppiamento nascono",
     "riproduzione gestazione cuccioli uova accoppiamento"),
    ("longevita campa campano invecchia anni", "longevita anni vita"),
    ("estinzione estinto minacciato minacce pericolo protetto rischio", "conservazione minacce estinzione stato"),
    ("aspetto colore descrizione fatto", "descrizione aspetto colorazione"),
    ("velenoso veleno pericoloso morso puntura", "veleno velenoso tossina morso"),
    ("nemici predatori predatore caccia cacciano cacciato", "predatori prede caccia"),
    ("comporta comportamento branco sociale carattere", "comportamento sociale gruppo"),
    ("corre corrono veloce veloci velocita rapido", "velocita corsa veloce km h"),
    ("comunica comunicano verso versi canto canta suono suoni", "comunica comunicazione danza vocalizzazioni canto"),
    ("classifica appartiene famiglia ordine classe tassonomia", "classificazione tassonomia famiglia ordine"),
]
ESPANSIONI: dict[str, set[str]] = defaultdict(set)
for _domanda, _lessico in SINONIMI:
    for _p in _domanda.split():
        ESPANSIONI[radice(_p)] |= set(radici(_lessico))


# Nomi di animali che nelle domande sono quasi sempre parole comuni.
# "L'animale piu' veloce" chiede un primato; "cosa mangia piu' spesso il lupo" no.
DA_PRIMATO = {radice(x) for x in "animale specie predatore creatura essere bestia vertebrato".split()}
AMBIGUI = {"razza", "razze", "muscolo", "muscoli"}
ARTICOLI = {"il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "del", "dello", "della", "dei", "degli",
            "delle", "dell", "al", "allo", "alla", "ai", "agli", "alle", "all"}
# Prime parole di molti nomi comuni ("Grande squalo...", "Coda a ventaglio...") che da sole non indicano un animale.
AGGETTIVI = {radice(x) for x in """grande piccolo falso gigante comune vero nero bianco rosso verde blu
    coda testa becco dente denti ala ali occhio zampa corno pelle pelo pelliccia orecchio collo lingua pinna corpo""".split()}
RE_UOMO_OGGETTO = re.compile(
    r"\b(per|contro|con|attacc\w+|aggredi\w+|mord\w+|uccid\w+) (l |gli )?(uomo|uomini)\b")
RE_LONGEVITA = re.compile(r"\bquant[oi] (anni |tempo |a lungo )?(puo |possono )?(viv|camp)\w+")
LONGEVITA = set(radici("longevita aspettativa vita vivere anni cattivita"))
MASSIME_PRECEDENTI = 10
SUPERLATIVI = 6
MASSIME_CARD = 5
RE_CITAZIONE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def _plurali(p: str) -> set[str]:
    for coda, sostituti in (("cia", ("cie", "ce")), ("gia", ("gie", "ge")), ("ca", ("che",)), ("ga", ("ghe",)),
                            ("co", ("ci", "chi")), ("go", ("gi", "ghi")), ("io", ("i",)), ("a", ("e", "i")),
                            ("o", ("i",)), ("e", ("i",))):
        if p.endswith(coda):
            return {p[:-len(coda)] + x for x in sostituti}
    return set()


def stessa_parola(a: str, b: str) -> bool:
    """Singolare e plurale della stessa parola: esclude coppie con la stessa radice come nutre/nutria."""
    return a == b or b in _plurali(a) or a in _plurali(b)


def superlativo(p: list[str]) -> tuple[str, str] | None:
    """Nome e aggettivo di "l'animale piu' grande" o "il piu' grande animale"."""
    for i, x in enumerate(p[:-1]):
        if x != "piu" or p[i + 1] in PAROLE_VUOTE:
            continue
        if i and p[i - 1] not in PAROLE_VUOTE:
            return p[i - 1], p[i + 1]
        if i + 2 < len(p) and p[i + 2] not in PAROLE_VUOTE:
            return p[i + 2], p[i + 1]
    return None


def di_seguito(domanda: str) -> bool:
    """Vero se la domanda sottintende il soggetto della precedente: "e quanto pesa?", "quali sono i suoi predatori?"."""
    p = parole(domanda)
    if re.match(r"\s*e\s", domanda.lower()) or {"suo", "sua", "suoi", "sue", "loro"} & set(p):
        return True
    testo = " ".join(p)
    if p and p[0] in ("qual", "quale", "quali") and superlativo(p):
        return False
    if ("animali" in p and p[0] != "sono") or "animale piu" in testo or "quali specie" in testo:
        return False
    return sum(x not in PAROLE_VUOTE for x in p) <= 2


APPROFONDIRE = PAROLE_VUOTE | set("""spiega spiegalo spiegati meglio dettaglio dettagli dettagliato dettagliata approfondisci
    approfondire continua prosegui ancora ok si certo grazie informazioni favore puoi potresti bene""".split())
INTERROGATIVI = {"dove", "quando", "quanto", "quanta", "quanti", "quante", "come", "chi", "quale", "quali", "qual"}


def approfondimento(domanda: str) -> bool:
    """Vero per "spiegami meglio", "dimmi di piu'", "perche'?": chiede altro sulla domanda precedente."""
    p = set(parole(domanda))
    return bool(p) and p <= APPROFONDIRE and not p & INTERROGATIVI


class Archivio:
    """Le voci salvate, da leggere: basta per tutto cio' che non e' una ricerca."""

    def __init__(self):
        if not DB_WIKI.exists():
            raise FileNotFoundError("Indice assente: esegui prima prepara.bat")
        self.db = sqlite3.connect(f"{DB_WIKI.as_uri()}?mode=ro", uri=True, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.blocco = threading.Lock()

    def voce(self, id_: int) -> dict | None:
        """La voce intera, ricomposta dai passaggi."""
        with self.blocco:
            v = self.db.execute("SELECT * FROM voci WHERE id = ?", (id_,)).fetchone()
            if not v:
                return None
            righe = self.db.execute(
                "SELECT id, livello, sezione, continua, testo FROM passaggi WHERE id BETWEEN ? AND ? ORDER BY id",
                (v["primo"], v["ultimo"])).fetchall()
        return {"id": v["id"], "titolo": v["titolo"], "nome": v["nome"], "data": v["data"][:10],
                "url": f"https://{CONFIG['lingua']}.wikipedia.org/w/index.php?oldid={v['revisione']}",
                "scheda": json.loads(v["scheda"]), "passaggi": [dict(r) for r in righe]}


class Motore(Archivio):
    def __init__(self):
        super().__init__()
        n = self.db.execute("SELECT count(*) FROM vettori").fetchone()[0]
        self.id_vettori = np.empty(n, dtype=np.int64)
        self.vettori = np.empty((n, DIMENSIONE), dtype=np.float32)
        for i, (id_, v) in enumerate(self.db.execute("SELECT passaggio, vettore FROM vettori")):
            self.id_vettori[i] = id_
            self.vettori[i] = np.frombuffer(v, dtype=np.float16)
        self.modello = Vettorizzatore()
        self.numero_voci = self.db.execute("SELECT count(*) FROM voci").fetchone()[0]

    # --- singoli segnali -------------------------------------------------

    def _voci_nominate(self, domanda: str, in_ordine: bool = False) -> tuple[list[int], set[str]]:
        """Voci citate per nome nella domanda (il nome piu' lungo vince) e radici che formano quei nomi.

        Con `in_ordine` la prima voce e' quella nominata per prima, invece di quella con il nome piu' lungo."""
        p = parole(domanda)
        r = [radice(x) for x in p]
        libere = [True] * len(p)
        voci: list[int] = []
        posti: dict[int, int] = {}
        usate: set[str] = set()
        for n in range(min(6, len(p)), 0, -1):
            for i in range(len(p) - n + 1):
                if not all(libere[i:i + n]) or p[i] in PAROLE_VUOTE or p[i + n - 1] in PAROLE_VUOTE:
                    continue
                chiave = " ".join(r[i:i + n])
                if n == 1 and (len(p[i]) < 3 or chiave in NOMI_GENERICI or (p[i] in AMBIGUI and len(p) > 1)):
                    continue
                trovate = self._voci_con_nome(chiave, p[i:i + n])
                if n == 1 and not trovate and i and p[i - 1] in ARTICOLI:
                    trovate = self._voci_con_prima_parola(chiave)
                if not trovate:
                    continue
                voci += [v for v in trovate if v not in voci]
                posti |= {v: min(i, posti.get(v, i)) for v in trovate}
                usate |= set(r[i:i + n]) - (self._radici_delle_sezioni(trovate[0]) if n > 1 else set())
                libere[i:i + n] = [False] * n
        if in_ordine:
            voci.sort(key=posti.get)
        return voci[:4], usate

    def _voci_con_nome(self, chiave: str, forma: list[str]) -> list[int]:
        esatto = " ".join(forma)
        migliori: dict[int, tuple[int, int]] = {}
        for voce, nome, tipo, ampiezza in self.db.execute("""
                SELECT n.voce, n.esatto, n.tipo, v.ultimo - v.primo FROM nomi n JOIN voci v ON v.id = n.voce
                WHERE n.chiave = ?""", (chiave,)):
            nome = " ".join(parole(nome))
            if len(forma) == 1 and not stessa_parola(esatto, nome):
                continue
            ordine = (tipo + 3 * (nome != esatto), -ampiezza)
            migliori[voce] = min(ordine, migliori.get(voce, ordine))
        return sorted(migliori, key=migliori.get)[:2]

    def _voci_con_prima_parola(self, chiave: str) -> list[int]:
        """Per i nomi senza una voce propria: "l'orso" porta a Orso bruno, Orso polare e simili."""
        if chiave in ESPANSIONI or chiave in AGGETTIVI:
            return []
        trovate = self.db.execute("""
            SELECT n.voce FROM nomi n JOIN voci v ON v.id = n.voce WHERE n.chiave >= ? AND n.chiave < ?
            GROUP BY n.voce ORDER BY v.ultimo - v.primo DESC""", (chiave + " ", chiave + "!")).fetchall()
        return [t[0] for t in trovate[:2]] if len(trovate) >= 3 else []

    def _radici_delle_sezioni(self, voce: int) -> set[str]:
        """Argomenti trattati dalla voce che non fanno parte del suo nome: "razze di cavallo" chiede delle razze."""
        v = self.db.execute("SELECT titolo, nome, primo, ultimo FROM voci WHERE id = ?", (voce,)).fetchone()
        sezioni = self.db.execute("SELECT DISTINCT sezione FROM passaggi WHERE id BETWEEN ? AND ?",
                                  (v["primo"], v["ultimo"]))
        return {x for s in sezioni for x in radici(s[0])} - set(radici(f"{v['titolo']} {v['nome']}"))

    def _soggetto(self, precedenti: list[str]) -> tuple[list[int], set[str], str]:
        """Di chi si stava parlando: voci, radici e testo della domanda che ha introdotto il soggetto."""
        for domanda in precedenti[:MASSIME_PRECEDENTI]:
            voci, usate = self._voci_nominate(domanda)
            if voci:
                return voci, usate, domanda
            seguito = di_seguito(domanda)
            if approfondimento(domanda):
                continue
            p = parole(domanda)
            proprie = {radice(x) for x in p if x not in PAROLE_VUOTE} - ESPANSIONI.keys() - NOMI_GENERICI - AGGETTIVI
            rimanda = re.match(r"\s*e\s", domanda.lower()) or {"suo", "sua", "suoi", "sue", "loro"} & set(p)
            # "Parlami del X" introduce un soggetto, anche se X non ha una voce; "e' intelligente?" no.
            con_articolo = any(a in ARTICOLI and radice(b) in proprie for a, b in zip(p, p[1:]))
            if proprie and not rimanda and (con_articolo or not seguito):
                return [], proprie, domanda
            if not seguito:
                break
        return [], set(), ""

    def _di_chi(self, domanda: str, precedenti: list[str]) -> tuple[list[int], set[str], str]:
        """Voci di cui parla la domanda, radici usate per riconoscerle e domanda da cui viene un soggetto sottinteso."""
        nominate, usate = self._voci_nominate(domanda)
        soggetto = ""
        contro_uomo = RE_UOMO_OGGETTO.search(" ".join(parole(domanda)))
        if precedenti and di_seguito(domanda) and (not nominate or contro_uomo):
            voci, radici_soggetto, soggetto = self._soggetto(precedenti)
            nominate = (voci + [v for v in nominate if v not in voci])[:4]
            usate = usate | radici_soggetto
        return nominate, usate, soggetto

    def _parole_chiave(self, termini: set[str], limite: int, intervallo: tuple[int, int] | None = None) -> list[int]:
        if not termini:
            return []
        espressione = " OR ".join(f'"{t}"' for t in sorted(termini))
        dove, valori = "", [espressione]
        if intervallo:
            dove, valori = " AND rowid BETWEEN ? AND ?", [espressione, *intervallo]
        return [r[0] for r in self.db.execute(
            f"SELECT rowid FROM ricerca WHERE ricerca MATCH ?{dove} ORDER BY bm25(ricerca, 6.0, 3.0, 1.0) LIMIT ?",
            (*valori, limite))]

    def _argomento_nel_gruppo(self, soggetto: set[str], argomento: set[str]) -> list[int]:
        """L'argomento chiesto nelle voci affini: "le api" nomina il gruppo, ma la danza e' descritta in Ape europea."""
        if not soggetto or not argomento:
            return []
        titolo = " AND ".join(f'"{x}"' for x in sorted(soggetto))
        sezione = " OR ".join(f'"{x}"' for x in sorted(argomento))
        return [r[0] for r in self.db.execute("""
            SELECT rowid FROM ricerca WHERE ricerca MATCH ? ORDER BY bm25(ricerca, 0.0, 3.0, 1.0) LIMIT 5""",
            (f"titolo : ({titolo}) AND {{sezione testo}} : ({sezione})",))]

    def _superlativi(self, p: list[str]) -> list[int]:
        """Per "l'animale piu' veloce": prima le introduzioni e le voci ampie, dove un primato e' di solito dichiarato."""
        trovato = superlativo(p)
        if not trovato:
            return []
        nome, aggettivo = map(radice, trovato)
        return [r[0] for r in self.db.execute("""
            SELECT p.id FROM ricerca r JOIN passaggi p ON p.id = r.rowid JOIN voci v ON v.id = p.voce
            WHERE ricerca MATCH ? ORDER BY p.intro DESC, v.ultimo - v.primo DESC LIMIT ?""",
            (f'testo : NEAR("piu {aggettivo}" "{nome}", 3)', SUPERLATIVI))]

    def _significato(self, domanda: str, limite: int) -> list[int]:
        if not len(self.id_vettori):
            return []
        similarita = self.vettori @ self.modello([domanda])[0]
        migliori = np.argsort(-similarita)[:limite]
        return [int(self.id_vettori[i]) for i in migliori if similarita[i] >= SOGLIA_SIGNIFICATO]

    def argomento(self, domanda: str, precedenti: list[str]) -> str:
        """L'animale (o la domanda) a cui si riferisce una domanda di seguito; vuoto se la domanda si capisce da sola."""
        if not precedenti or not di_seguito(domanda):
            return ""
        with self.blocco:
            if self._voci_nominate(domanda)[0] and not RE_UOMO_OGGETTO.search(" ".join(parole(domanda))):
                return ""
            voci, _, testo = self._soggetto(precedenti)
            if voci:
                v = self.db.execute("SELECT titolo, nome FROM voci WHERE id = ?", (voci[0],)).fetchone()
                return v["nome"] or v["titolo"]
            return testo.rstrip(" ?!.")

    # --- unione ----------------------------------------------------------

    def cerca(self, domanda: str, precedenti: list[str] | None = None, quanti: int | None = None) -> list[dict]:
        """I passaggi piu' pertinenti. `precedenti`: domande gia' fatte, dalla piu' recente."""
        quanti = quanti or CONFIG["passaggi_nel_contesto"]
        with self.blocco:
            nominate, usate, soggetto = self._di_chi(domanda, precedenti or [])
            base = {radice(p) for p in parole(domanda) if p not in PAROLE_VUOTE}
            if RE_LONGEVITA.search(" ".join(parole(domanda))):  # "quanto vive" non chiede dove vive
                espansi = LONGEVITA
            else:
                espansi = set().union(*(ESPANSIONI.get(radice(p), set()) for p in parole(domanda)))
            punti: dict[int, float] = defaultdict(float)

            for posto, id_ in enumerate(self._parole_chiave(base | (usate if soggetto else set()), 40)):
                punti[id_] += 1 / (K_RRF + posto)
            for posto, id_ in enumerate(self._significato(f"{soggetto} {domanda}".strip(), 40)):
                punti[id_] += 1 / (K_RRF + posto)
            for posto, id_ in enumerate(self._superlativi(parole(domanda))):
                punti[id_] += 3 / (K_RRF + 3 * posto)
            argomento = (base - usate) | espansi
            if nominate and not argomento & self._radici_delle_sezioni(nominate[0]):
                for posto, id_ in enumerate(self._argomento_nel_gruppo(usate, argomento)):
                    punti[id_] += 2 / (K_RRF + 3 * posto)
            # Dentro le voci nominate conta l'argomento chiesto, non il nome dell'animale.
            for ordine, voce in enumerate(nominate):
                primo, ultimo = self.db.execute("SELECT primo, ultimo FROM voci WHERE id = ?", (voce,)).fetchone()
                peso = 3 / (1 + ordine)
                punti[primo] += peso * 0.9 / K_RRF
                for posto, id_ in enumerate(self._parole_chiave(argomento, 6, (primo, ultimo))):
                    punti[id_] += peso / (K_RRF + 6 * posto)

            scelti: list[dict] = []
            per_voce: dict[int, int] = defaultdict(int)
            for id_ in sorted(punti, key=punti.get, reverse=True):
                r = self.db.execute("""
                    SELECT p.id, p.voce, p.sezione, p.testo, v.titolo, v.nome
                    FROM passaggi p JOIN voci v ON v.id = p.voce WHERE p.id = ?""", (id_,)).fetchone()
                if not r["testo"] or per_voce[r["voce"]] >= PASSAGGI_PER_VOCE:
                    continue
                per_voce[r["voce"]] += 1
                scelti.append(dict(r))
                if len(scelti) == quanti:
                    break
            return scelti

    def riferimento(self, domanda: str, protagonista: str) -> str:
        """Cosa ricordare di uno scambio concluso: dopo "Qual e' il felino piu' grande?" si parla della tigre."""
        with self.blocco:
            nominate, usate = self._voci_nominate(domanda)
        cambia = not nominate or self._chiede_un_primato(domanda, nominate, usate)
        return protagonista if protagonista and cambia else domanda

    @staticmethod
    def _chiede_un_primato(domanda: str, nominate: list[int], usate: set[str]) -> bool:
        trovato = superlativo(parole(domanda))
        return bool(trovato) and (not nominate or radice(trovato[0]) in DA_PRIMATO | usate)

    def _anche_nella_risposta(self, nominate: list[int], domanda: str, risposta: str) -> list[int]:
        """Gli animali chiesti che la risposta nomina, anche se non ne cita la voce: uno per ogni nome."""
        d, r = f" {chiave_nome(domanda)} ", f" {chiave_nome(risposta)} "
        visti, esito = set(), []
        for v in nominate:
            nomi = {c for (c,) in self.db.execute("SELECT chiave FROM nomi WHERE voce = ?", (v,)) if f" {c} " in d and f" {c} " in r}
            if nomi and not nomi & visti:
                esito.append(v)
            visti |= nomi
        return esito

    def protagonisti(self, domanda: str, precedenti: list[str], fonti: list[dict], risposta: str) -> list[dict]:
        """Le voci di cui parla la risposta, la principale per prima: sono le card da aprire.

        Di norma e' l'animale nominato nella domanda, se la risposta lo cita; altrimenti la voce piu' citata.
        "Qual e' il felino piu' grande?" nomina pero' il gruppo: la card giusta e' quella dell'animale nella risposta.
        """
        numeri = [int(n) for gruppo in RE_CITAZIONE.findall(risposta) for n in re.findall(r"\d+", gruppo)]
        citate = [fonti[n - 1]["voce"] for n in numeri if 0 < n <= len(fonti)]
        ordine = sorted(dict.fromkeys(citate), key=lambda v: -citate.count(v))   # a parita' vale la prima citata
        trovata = not risposta.lower().lstrip(" *").startswith("non trovo")
        with self.blocco:
            nominate, usate, _ = self._di_chi(domanda, precedenti)
            senza_numeri = RE_CITAZIONE.sub("", risposta).strip()
            if trovata and self._chiede_un_primato(domanda, nominate, usate):
                inizio = re.split(r"(?<=[.!?])\s", senza_numeri)[0]
                primi = [v for v in self._voci_nominate(inizio, in_ordine=True)[0] if v not in nominate][:1]
            else:
                primi = [v for v in nominate if v in citate][:1]
                primi += self._anche_nella_risposta(primi + nominate, domanda, senza_numeri)
            scelte = list(dict.fromkeys(primi + ordine))
            if not scelte:      # nessuna citazione: resta l'animale della domanda, oppure la prima fonte
                scelte = nominate[:1] or [f["voce"] for f in fonti[:1] if trovata]
            righe = [self.db.execute("SELECT id, titolo, nome FROM voci WHERE id = ?", (v,)).fetchone()
                     for v in scelte[:MASSIME_CARD]]
        return [{"voce": r["id"], "titolo": r["titolo"], "nome": r["nome"]} for r in righe]

    def id_voci(self, titoli: list[str]) -> dict[str, int]:
        """{titolo: id} delle voci che esistono nell'archivio."""
        with self.blocco:
            trovate = ((t, self.db.execute("SELECT id FROM voci WHERE titolo = ?", (t,)).fetchone()) for t in titoli)
            return {t: r["id"] for t, r in trovate if r}

