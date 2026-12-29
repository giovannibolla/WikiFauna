# WikiFauna

<p>
  <a href="README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/english-scuro.svg"><img align="right" src="docs/english-chiaro.svg" height="38" alt="English"></picture></a>
  <a href="https://giovannibolla.github.io/WikiFauna/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/apri-scuro.svg"><img src="docs/apri-chiaro.svg" height="38" alt="Apri WikiFauna"></picture></a>
</p>

WikiFauna è un albero delle parentele animali con una chat AI che funziona in locale, sul tuo PC: l'intelligenza
artificiale risponde solo con le voci di Wikipedia in italiano e cita le fonti. Il pulsante apre l'anteprima online:
albero, card, confronto e quiz funzionano come nell'app, mentre la chat mostra 15 risposte dell'AI già registrate. Per
farle le tue domande, installa il progetto.

![L'albero, la chat e la card dell'animale di cui si parla](docs/wikifauna.jpg)

## Schermate

**Ogni risposta si può controllare.** Cliccando una citazione la voce intera si apre sul passaggio usato.

![Risposta sulla velocità del ghepardo con il passaggio citato evidenziato nella voce](docs/fonte.jpg)

**Confronto tra due animali**, per vedere dove si separano i rami: tursiope e squalo bianco hanno in comune solo il phylum.

![Confronto tra tursiope e grande squalo bianco](docs/confronto.jpg)

**Quiz** per gruppo, parentele o stato di conservazione.

![Domanda del quiz: quale foto mostra lo sparviere](docs/quiz.jpg)

**Tre temi**: originale, nero e bianco.

![Tema nero con la card della volpe rossa e il suo ramo nell'albero](docs/tema-nero.jpg)

> [!IMPORTANT]
> **Puoi chattare con l'AI anche offline.** Una volta scaricato tutto con la preparazione, internet non serve più:
> modello, voci e ricerca funzionano sul tuo PC. La rete serve solo per cercare altre specie e scaricare nuove foto.
>
> **Non serve una GPU dedicata.** Testato su un portatile con processore Intel Core i3 di 11ª generazione (i3-1115G4),
> 8 GB di RAM e senza GPU dedicata: le risposte arrivano di solito in 5-20 secondi.

## Uso

1. Fai doppio clic su `avvia.bat`: l'albero si apre nel browser.
2. Clicca «Chat» nella barra in basso. Se leggi «Preparo il modello…» puoi già scrivere: la risposta arriva appena è pronto.
3. Finita la risposta, a destra si apre la card dell'animale o del gruppo di cui parla. Se parla di più animali, i
   pulsanti sotto la risposta aprono le altre card.
4. Clicca un numero o una fonte per leggere la voce completa nella linguetta «Fonte», sul passaggio citato.

La chat conosce 36.421 voci, l'albero parte da 1.010 specie. Per un animale che non è nell'albero la card viene creata
dai dati offline, senza foto. «Aggiungi all'albero» lo salva nella raccolta; se manca internet, la foto si scarica in
seguito dalla card.

All'apertura WikiFauna avvia Ollama, se è spento, e gli fa una domanda di prova per caricare il modello in memoria. Dopo
15 minuti senza domande Ollama libera la memoria, quindi la domanda successiva è di nuovo più lenta. Chiudendo la finestra
di WikiFauna si chiude anche l'Ollama che ha avviato lei; se era già acceso, resta acceso. Servono Ollama installato e il
modello `gemma4:e2b`. Se la memoria non basta, chiudi altri programmi. I messaggi di Ollama sono in `data/ollama.log`.

## Preparazione (una volta sola, con internet)

1. Installa Python 3.12 e [Ollama](https://ollama.com/download), poi scarica il modello della chat:

```powershell
ollama pull gemma4:e2b
```

2. Fai doppio clic su `prepara.bat`: installa le librerie e scarica modello di ricerca, testi e foto (circa 500 MB da
   scaricare, 1 GB su disco). Si può interrompere e rilanciare: riprende da dove era.

Per ricreare i dati da Wikipedia invece di scaricarli già pronti servono circa due ore:

```powershell
.\prepara.bat --da-wikipedia
```

Dopo una modifica a `pulisci.py` o `indicizza.py`, chiudi WikiFauna e ricostruisci l'indice senza riscaricare nulla:

```powershell
.venv\Scripts\python.exe -X utf8 -m wikichat.indicizza --da-capo
```

## Come funziona

| File | Compito |
|---|---|
| `wikichat/installa.py`, `wikichat/pacchetto.py` | Scaricano i dati pronti alla prima installazione e creano quel pacchetto |
| `wikichat/registra.py`, `wikichat/anteprima.py` | Registrano gli esempi e costruiscono l'anteprima online |
| `wikichat/scarica.py` | Scarica il wikitesto delle voci con `regno = Animalia` in `data/grezzo.db` |
| `wikichat/pulisci.py` | Toglie immagini, tabelle, note e template; estrae la classificazione |
| `wikichat/indicizza.py` | Crea `data/wiki.db`: testi, indice per parole chiave, vettori delle introduzioni |
| `wikichat/cerca.py` | Unisce nome dell'animale, parole chiave e significato (MiniLM) |
| `wikichat/avvio.py` | Avvia Ollama e scalda il modello |
| `wikichat/llm.py` | Passa le fonti trovate a `gemma4:e2b` tramite Ollama |
| `wikichat/carte.py` | Crea le card offline degli animali che non sono nell'albero |
| `wikichat/server.py` | Server locale: chat, voci e pagina |
| `biologia/` | Dati dell'albero: `dati.py` archivio, `wiki.py` lettura delle voci, `api.py` richieste della pagina |
| `web/` | Pagina: `app.js` albero e card, `chat.js` chat e fonti, `altre.js` altre specie, `quiz.js` quiz |

L'albero sta in `data/animali.json` e le sue foto in `data/img`. Per completarlo dall'elenco `biologia/specie.txt`:

```powershell
.venv\Scripts\python.exe -X utf8 -m biologia.scarica_dati
```

Solo le introduzioni sono vettorializzate. Il resto di ogni voce si trova per parole chiave, oppure quando la domanda
nomina l'animale.

`data/grezzo.db` serve solo a ricostruire l'indice: si può cancellare per liberare spazio.

## Impostazioni (`config.json`)

- `cartella_dati`: dove stanno i dati. Per spostarli su un altro disco, sposta la cartella e scrivi qui il percorso,
  per esempio `D:/WikiFauna/data`.
- `passaggi_nel_contesto`: quante fonti legge il modello. Più fonti, risposte più lente.
- `modello_llm`, `porta`, `lunghezza_massima_risposta`.

## Limiti

- La card è scelta in automatico: l'animale nominato nella domanda, altrimenti quello più citato nella risposta.
- Area e dieta nelle card sono dedotte dal testo: possono essere imprecise o mancare.
- Il modello è piccolo e può sbagliare: per le informazioni importanti apri la fonte.
- Tabelle, cladogrammi e formule non vengono conservati.
- Le domande sul perché di qualcosa a volte ricevono una descrizione invece della causa.
- Il modello riceve la singola domanda e il soggetto di cui si parla, non le risposte precedenti.

## Test

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-sviluppo.txt
```

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Anteprima online

GitHub la ricostruisce e la pubblica da solo a ogni modifica inviata (`.github/workflows/anteprima.yml`). Per cambiare gli
esempi modifica `anteprima/domande.txt`, poi con WikiFauna aperta registra le risposte nuove:

```powershell
.venv\Scripts\python -X utf8 -m wikichat.registra
```

Rileggi `anteprima/esempi.json` prima di pubblicare: il modello può sbagliare. Per costruire la pagina in `anteprima/sito`:

```powershell
.venv\Scripts\python -X utf8 -m wikichat.anteprima
```

## Licenze

WikiFauna è un progetto indipendente, non affiliato a Wikipedia o alla Wikimedia Foundation né approvato da loro.

- Codice: MIT, vedi `LICENSE`.
- Testi: autori di Wikipedia in italiano, CC BY-SA 4.0. Ogni voce rimanda alla pagina originale e ai suoi autori.
- Foto: Wikimedia Commons. Autore e licenza di ciascuna sono nella card e, nel pacchetto dati, in `CREDITI-FOTO.csv`.
- Foto principali nelle schermate: leone: [Giles Laurent](https://commons.wikimedia.org/wiki/File:002_The_lion_king_Snyggve_in_the_Serengeti_National_Park_Photo_by_Giles_Laurent.jpg), CC BY-SA 4.0; volpe rossa: [Airwolfhound from Hertfordshire, UK](https://commons.wikimedia.org/wiki/File:Fox_-_British_Wildlife_Centre_%2817429406401%29.jpg), CC BY-SA 2.0; pinguino minore blu: [Takver (www.takver.com)](https://commons.wikimedia.org/wiki/File:Eudyptula_minor_Melbourne.jpg), CC BY-SA 3.0; fagiano: [Lukasz Lukasik](https://commons.wikimedia.org/wiki/File:Phasianus_colchicus_2_tom_%28Lukasz_Lukasik%29.jpg), CC BY-SA 3.0; sparviere: [Charles J. Sharp](https://commons.wikimedia.org/wiki/File:Eurasian_sparrowhawk_%28Accipiter_nisus_nisus%29_male.jpg), CC BY-SA 4.0; tucano: [Charles J. Sharp](https://commons.wikimedia.org/wiki/File:Toco_toucan_%28Ramphastos_toco%29_adult.JPG), CC BY-SA 4.0.
- Modello di ricerca: `paraphrase-multilingual-MiniLM-L12-v2`, Apache 2.0, scaricato da Hugging Face.
