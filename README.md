# Pydurma web

A web page to merge several editions (or OCR outputs) of a **Tibetan, Sanskrit or Chinese** text with [Pydurma](https://github.com/WeBuddhist/Pydurma), and download the result. It runs Pydurma itself in the browser with [Pyodide](https://pyodide.org): no server, and the texts never leave the user's computer.

**Page:** https://webuddhist.github.io/pydurma-web/

1. **Choose the language** (each language keeps its own editions and result) and its options.
2. **Add the editions:** text files (UTF-8, or GB18030 / Big5 / UTF-16, converted automatically), a .zip of text files, or pasted text. The first edition is the base: its reading is kept when the editions are split evenly.
3. **Merge:** the merged text, with the places where the editions differ highlighted (select one to see every edition's reading), a table of the differences, and warnings when something makes the merge less reliable (an edition much shorter than the others, Sanskrit editions in different scripts, only 2 editions). For Chinese, editions mixing simplified and traditional characters or using Japanese forms (仏 for 佛) are detected and compared ignoring that difference. Differences only in spelling or punctuation can be hidden on the page.
4. **Download**, made with Pydurma's serializers:

| Button | Serializer |
|---|---|
| Plain text | `PlainTextSerializer` |
| Markdown with notes | `MdSerializer` |
| Word with notes | the notes of `MdSerializer` as Word footnotes (`DocxSerializer` needs pandoc, which can't run in a browser, so the file is made with the [docx](https://docx.js.org) library) |
| Alignment table (CSV) | `CSVSerializer`, with the edition names as header |
| HFML | `HFMLSerializer` |
| TEI XML | `TEISerializer`: the critical apparatus (`<app>`, `<lem>`, `<rdg>`) |
| CollateX JSON (OPEN-be) | `CollateXJSONSerializer`: the whole alignment, which [OPEN-be](https://github.com/OpenPhilologyAdmin/OPEN-be) can import |

## Files

| | |
|---|---|
| `site/` | the page: `index.html`, `style.css`, `app.js`, `worker.js` (runs Pyodide and Pydurma in a background thread), `docx-export.js` (Word export), `examples.js` ("Try an example") |
| `py/pydurma_web.py` | the Python entry point: collates the editions, checks them and makes all the exports |
| `py/fast_diff_match_patch.py`, `py/opencc/` | stand-ins for two libraries Pyodide can't load (C/C++ extensions) |
| `py/exports_fallback/` | temporary copies of the TEI and CollateX JSON serializers ([Pydurma issue #11](https://github.com/WeBuddhist/Pydurma/issues/11)), used only while Pydurma doesn't have them; delete it once they are in Pydurma |
| `make_opencc_tables.py` | makes the OpenCC conversion tables for the stand-in |
| `build.py` | builds the site, with Pydurma bundled |

The stand-ins:

- **fast-diff-match-patch** is replaced by Google's pure-Python [diff-match-patch](https://pypi.org/project/diff-match-patch/). It finds diffs of the same size, but can place an ambiguous insertion differently (e.g. which of two identical characters was inserted), so results can differ very slightly from the Python package (on the Bodhicaryāvatāra with 3 editions: 7 characters of 22,433 in Chinese, 94 of 76,724 in Sanskrit, with no loss of accuracy).
- **OpenCC**: Pydurma's Chinese normalizer converts one character at a time, so a table of single-character conversions made with the real OpenCC gives exactly the same result.

Pydurma's tests all pass with both stand-ins.

## Build and run locally

Next to a checkout of [WeBuddhist/Pydurma](https://github.com/WeBuddhist/Pydurma):

```bash
pip install opencc                                   # for the conversion tables
python build.py --pydurma ../Pydurma/src/Pydurma     # -> _site
cd _site && python -m http.server 8000
```

Then open http://localhost:8000. (Opening `index.html` directly from the disk doesn't work: browsers don't allow workers from `file://`.)

## Publishing

`.github/workflows/pages.yml` builds the page with the current `main` of WeBuddhist/Pydurma and publishes it on GitHub Pages at every push. To pick up a new version of Pydurma, run the workflow by hand (Actions > Build and publish the page > Run workflow). It needs, once, **Settings > Pages > Source: GitHub Actions**.

## Limits

- The first visit downloads Python (about 10 MB, then cached by the browser). A whole book with 3 editions takes a few seconds (the Bodhicaryāvatāra: 1 s in Chinese, 6 s in Sanskrit and Tibetan).
- The exports come from Pydurma's serializers, so the footnote exports also list differences only in spelling or punctuation (the footnote serializers compare the raw text).
- Known Pydurma limits: when the editions are split evenly the base edition's reading (and spelling) is kept; with 2 editions there is no majority; an edition missing a long passage makes the merge less reliable there.

## License

MIT, like Pydurma.
