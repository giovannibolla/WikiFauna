# WikiAnimal

[Italiano](README.it.md)

An animal tree of life with a local AI chat that answers only from Italian Wikipedia and cites its sources.
After setup it works offline. The interface and the content are in Italian.

![The tree, the chat and the card of the animal being discussed](docs/wikianimal.jpg)

## Features

- **Tree**: 1,010 species with photos, from kingdom to species, with filters, comparison, a quiz and a personal list.
- **Chat**: a small local model (`gemma4:e2b` through Ollama) answers from 36,421 articles stored on your PC.
- **Cards**: when an answer ends, the card of the animal it talks about opens and the animal is highlighted in the tree.
- **Sources**: click a citation to read the full article, opened at the passage that was used.
- **More animals**: a species missing from the tree gets a card built from the offline data, and can be added to the tree.

Internet is only needed for setup, for searching new species on Wikipedia and for downloading their photos.

## Setup (Windows)

1. Install Python 3.12 and [Ollama](https://ollama.com/download), then get the chat model:

```powershell
ollama pull gemma4:e2b
```

2. Double-click `prepara.bat`. It installs the libraries and downloads the search model, the texts and the photos
   (about 500 MB to download, 1 GB on disk). You can stop it and run it again: it resumes.
3. Double-click `avvia.bat`. The page opens in the browser and Ollama starts by itself if it is not running.

It was built and tested on a dual-core laptop with 8 GB of RAM and no GPU, where answers usually take 5 to 20 seconds.

## How it works

Search combines animal names, keywords (SQLite FTS5) and meaning (multilingual MiniLM embeddings of the introductions).
The best five passages go to the model, which must answer from them and cite them. The server is FastAPI and listens only
on `127.0.0.1`; the page is plain HTML, CSS and JavaScript.

| Folder | Contents |
|---|---|
| `wikichat/` | Download, cleaning, indexing, search, chat, server |
| `biologia/` | Tree data and Wikipedia species parser |
| `web/` | The page |
| `tests/` | Tests, with no network and no model needed |

The [Italian README](README.it.md) covers settings, rebuilding the data and tests.

## Limits

- The model is small and can be wrong: open the source for anything important.
- The card is chosen automatically and can miss on vague questions.
- Range and diet are inferred from the article text and can be imprecise.

## Licences

- Code: MIT, see `LICENSE`.
- Texts: Italian Wikipedia contributors, CC BY-SA 4.0. Every article links to the original page and its authors.
- Photos: Wikimedia Commons. Author and licence of each one are shown in its card and listed in `CREDITI-FOTO.csv` in the
  data package. The screenshot includes the lion photo by Giles Laurent, CC BY-SA 4.0.
- Search model: `paraphrase-multilingual-MiniLM-L12-v2`, Apache 2.0, downloaded from Hugging Face.
