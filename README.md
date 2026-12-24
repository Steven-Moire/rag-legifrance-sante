# RAG Légifrance : Code de la santé publique (projet personnel)

Retrieval and question answering in French over the French Code de la santé publique, Cinquième partie (produits de
santé : médicaments, pharmacies, dispositifs médicaux, ANSM): 668 articles in force, split into 818 chunks.
Goal: a small, readable RAG with a **measured** retrieval quality, not a framework demo.

**Live demo:** https://steven-moire.github.io/rag-legifrance-sante/ (search only, runs in your browser, no key, no server).

Data: Légifrance text (DILA open data, Licence Ouverte 2.0) repackaged on Hugging Face
(`louisbrulenaudet/code-sante-publique`, declared apache-2.0), not the official Légifrance API. The download is pinned to
the dataset commit of 2025-07-11 (`579a5ce`) and checked against a SHA-256. The snapshot is incomplete: of the 668
articles, 530 are legislative (L), 136 regulatory (R) and 2 decrees (D), so the regulatory part is largely missing, and
some legislative articles too (for example L5121-5). This is a demo corpus, not a legal source.

## Two ways to run it
| | Python project (`rag/`) | Browser demo (`docs/`, GitHub Pages) |
|---|---|---|
| Search | `multilingual-e5-large` + Chroma | BM25, `multilingual-e5-small` (ONNX q8, ~118 MB downloaded once) or hybrid (RRF of both) |
| Answer | Claude + one tool `get_article`, if `ANTHROPIC_API_KEY` is set | none: retrieved articles only |
| Runs on | your machine (FastAPI) | the visitor's browser (transformers.js 3.8.1, vendored in `docs/vendor/`) |

## Pipeline (Python project)
Parquet -> articles in force -> one chunk per article (split with 40 words overlap above 300 words; the embedded text
starts with the article number and its hierarchy Partie > Livre > Titre > Chapitre)
-> `multilingual-e5-large` (`passage:` / `query:` prefixes) -> Chroma (cosine) -> top-k -> LLM answer citing articles.

## Design choices (and why)
- **One article = one chunk.** The article is the unit people cite, so the citation is exact and each chunk is self-contained.
- **Hierarchy in the embedded text.** Chapter titles carry the topic ("Publicité", "Pharmacies à usage intérieur").
- **e5 multilingual.** Good on French, open weights (MIT). Prefixes are mandatory for e5.
- **One tool only: `get_article(article)`.** Legal articles point to each other ("l'article L. 5121-8"); the model can
  read the referenced article. At most 2 tool rounds, then the model must answer (tools disabled on the last round).
  No agent loop.
- **No LangChain / LlamaIndex.** About 300 lines of plain Python, easy to explain.
- **Without an API key** the service returns the retrieved articles only. Retrieval is evaluated separately from generation.
- **Demo in the browser.** Free for every visitor and nothing to attack: no server, no key. Text is inserted as plain
  text, never as HTML, and the page has a Content Security Policy.
- **Changing the code:** `RAG_CODE_DATASET` (e.g. `louisbrulenaudet/code-du-travail`), `RAG_ARTICLE_RE`,
  `RAG_DATASET_REVISION` and `RAG_DATASET_SHA256`.

## Run
Python 3.12, Node 20 for the demo scripts.
```
pip install -r requirements.txt
python -m rag.ingest                             # downloads the parquet (~10 MB) and the model (~2 GB), embeds: ~30 min on CPU
python -m rag.evaluate eval/questions.jsonl      # recall@1/3/5 and MRR, writes eval/results.json
uvicorn rag.api:app                              # GET /health, POST /ask {"question": "...", "k": 5}
pytest

# browser demo
python scripts/build_demo.py                     # writes docs/data/chunks.json, emb.json (int8 index), eval_modes.json
npm i --no-save @huggingface/transformers@3.8.1 && node scripts/eval_browser.mjs   # the 3 modes, same code as the page
node --test tests/core.test.mjs
cd docs && python -m http.server                 # then open http://localhost:8000
```
Generation needs `ANTHROPIC_API_KEY` in the environment (default model `claude-sonnet-5-6`, override with
`RAG_LLM_MODEL`). Without it, `/ask` returns the passages only. `/ask` accepts a question of 1 to 500 characters and
`k` from 1 to 20.

## Results (28 questions)
| Method | recall@1 | recall@3 | recall@5 | MRR |
|---|---|---|---|---|
| Keywords BM25 (browser) | 0.36 | 0.57 | 0.68 | 0.50 |
| Semantic e5-small q8 (browser) | 0.36 | 0.61 | 0.71 | 0.52 |
| **Hybrid RRF (browser)** | 0.39 | 0.71 | **0.86** | 0.57 |
| Semantic e5-small float32 (Python reference) | 0.39 | 0.61 | 0.68 | 0.53 |
| Semantic e5-large (Python project, chunk-level) | 0.39 | 0.64 | 0.79 | 0.53 |

Browser rows: `node scripts/eval_browser.mjs` (same code as the page), ranking over articles. e5-small float32:
`python scripts/build_demo.py`. Last row: `python -m rag.evaluate`, ranking over chunks. The browser rows and the last
row were re-run on 2026-12-22 on a second machine with identical numbers; the float32 row was not re-run.

One question is worth 3.6 points, so these gaps are hints, not proof. The hybrid beats the larger model alone on this
set, which is plausible (legal text has exact terms) but not demonstrated. Misses of the Python project are listed in
`eval/results.json`. Typical failures: definition questions ("qu'est-ce qu'une officine ?") where several articles
talk about the same object, and questions whose answer sits in an article that only says "défini par décret".

## What is verified, what is not
| Part | Status |
|---|---|
| Retrieval metrics above | measured, reproduced on two machines |
| `pytest` | 20 tests pass. The tool-loop tests use a **fake** client: they check the code's logic (tool dispatch, round limit, refusal handling), not the model |
| `node --test tests/core.test.mjs` | 4 tests pass (JS keyword search gives the same recall as the Python build script) |
| Demo page | run in **Microsoft Edge 159 (Chromium), headless**, served locally: the 3 modes, FR/EN, light/dark (remembered), 390 px wide viewport, `?q=` with HTML in it (shown as text), no CSP violation. Model download about 40 s on this connection |
| Demo page, not tested | Firefox, Safari, real phones, slow connections, accessibility audit |
| `uvicorn rag.api:app`, `/health`, `/ask` without key | run locally: 818 chunks, `/ask` returns the top-5 articles |
| Answer generation with Claude and the `get_article` tool | **not evaluated**: never run against the real API |
| Docker image | **not built**: see the comments in `Dockerfile` (unprivileged user, store and model mounted in a volume, the model downloads on first start) |

## Limits
- The 28 questions were generated with Claude after reading the beginning of each target article, and still have to
  be reviewed by the author: the score is optimistic on wording and says nothing about real users. On 28 questions,
  every number above has a wide margin of error.
- The corpus is an incomplete open-data copy (see Data above), not the Légifrance API.
- In semantic and hybrid modes the visitor's browser downloads the model from Hugging Face and the inference engine
  from jsDelivr. The question itself never leaves the browser.
- Not legal advice, not a validated GxP system (no audit trail, no access control).

## License
Code: [MIT](LICENSE). Data: Légifrance / DILA, Licence Ouverte 2.0 (source to cite when reused), via the Hugging Face
dataset above. Models: `intfloat/multilingual-e5-large` and `intfloat/multilingual-e5-small`, MIT; the page loads the
ONNX conversion `Xenova/multilingual-e5-small`, whose model card declares no license of its own. transformers.js:
Apache-2.0 (`docs/vendor/TRANSFORMERS_LICENSE`).
