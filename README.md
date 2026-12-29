# WikiFauna

<p>
  <a href="README.it.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/italiano-scuro.svg"><img align="right" src="docs/italiano-chiaro.svg" height="38" alt="Italiano"></picture></a>
  <a href="https://giovannibolla.github.io/WikiFauna/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/open-scuro.svg"><img src="docs/open-chiaro.svg" height="38" alt="Open WikiFauna"></picture></a>
</p>

WikiFauna is an animal tree of life with an AI chat that runs locally, on your PC: the AI answers only from Italian
Wikipedia and cites its sources. The button opens the online preview: the tree, the cards, the comparison and the quiz
work as in the app, while the chat shows 15 pre-recorded AI answers. To ask it your own questions, install the project.
The interface and the content are in Italian.

![The tree, the chat and the card of the animal being discussed](docs/wikifauna.jpg)

| | |
|---|---|
| ![Cheetah speed answer with the cited passage highlighted in the article](docs/fonte.jpg)<br>Every citation opens the full article at the passage used | ![Black theme with the red fox card and its branch in the tree](docs/tema-nero.jpg)<br>Three themes: original, black and white |
| ![Comparison between a bottlenose dolphin and a great white shark](docs/confronto.jpg)<br>Compare two animals to see where their branches split | ![Quiz question asking which photo shows a sparrowhawk](docs/quiz.jpg)<br>Quiz by group, relationships or conservation status |

> [!IMPORTANT]
> **Chat with the AI even offline.** Once the setup has downloaded everything, no internet connection is needed: the
> model, the articles and the search all run on your PC.
>
> **No dedicated GPU needed.** Tested on a laptop with an 11th-generation Intel Core i3 (i3-1115G4), 8 GB of RAM and no
> dedicated GPU: answers usually take 5 to 20 seconds.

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

## How it works

Search combines animal names, keywords (SQLite FTS5) and meaning (multilingual MiniLM embeddings of the introductions).
The best five passages go to the model, which must answer from them and cite them. The server is FastAPI and listens only
on `127.0.0.1`; the page is plain HTML, CSS and JavaScript.

| Folder | Contents |
|---|---|
| `wikichat/` | Download, cleaning, indexing, search, chat, server |
| `biologia/` | Tree data and Wikipedia species parser |
| `web/` | The page |
| `anteprima/` | The online preview: sample questions, recorded answers and the scripts that replace the server |
| `tests/` | Tests, with no network and no model needed |

The [Italian README](README.it.md) covers settings, rebuilding the data and tests.

## Limits

- The model is small and can be wrong: open the source for anything important.
- The card is chosen automatically and can miss on vague questions.
- Range and diet are inferred from the article text and can be imprecise.

## Licences

WikiFauna is an independent project, not affiliated with or endorsed by Wikipedia or the Wikimedia Foundation.

- Code: MIT, see `LICENSE`.
- Texts: Italian Wikipedia contributors, CC BY-SA 4.0. Every article links to the original page and its authors.
- Photos: Wikimedia Commons. Author and licence of each one are shown in its card and listed in `CREDITI-FOTO.csv` in the
  data package.
- Main photos in the screenshots: lion: [Giles Laurent](https://commons.wikimedia.org/wiki/File:002_The_lion_king_Snyggve_in_the_Serengeti_National_Park_Photo_by_Giles_Laurent.jpg), CC BY-SA 4.0; red fox: [Airwolfhound from Hertfordshire, UK](https://commons.wikimedia.org/wiki/File:Fox_-_British_Wildlife_Centre_%2817429406401%29.jpg), CC BY-SA 2.0; little penguin: [Takver (www.takver.com)](https://commons.wikimedia.org/wiki/File:Eudyptula_minor_Melbourne.jpg), CC BY-SA 3.0; pheasant: [Lukasz Lukasik](https://commons.wikimedia.org/wiki/File:Phasianus_colchicus_2_tom_%28Lukasz_Lukasik%29.jpg), CC BY-SA 3.0; sparrowhawk: [Charles J. Sharp](https://commons.wikimedia.org/wiki/File:Eurasian_sparrowhawk_%28Accipiter_nisus_nisus%29_male.jpg), CC BY-SA 4.0; toucan: [Charles J. Sharp](https://commons.wikimedia.org/wiki/File:Toco_toucan_%28Ramphastos_toco%29_adult.JPG), CC BY-SA 4.0.
- Search model: `paraphrase-multilingual-MiniLM-L12-v2`, Apache 2.0, downloaded from Hugging Face.
