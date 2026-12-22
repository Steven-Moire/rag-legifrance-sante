# RAG Légifrance : Code de la santé publique (projet personnel)

Question answering in French over the French Code de la santé publique, Cinquième partie (produits de santé :
médicaments, pharmacies, dispositifs médicaux, ANSM): 668 articles in force, split into 818 chunks.
Goal: a small, readable RAG with a **measured** retrieval quality, not a framework demo.

Data: Légifrance text (DILA open data, Licence Ouverte 2.0) repackaged on Hugging Face
(`louisbrulenaudet/code-sante-publique`, declared apache-2.0, snapshot of July 2025), not the official Légifrance API. The snapshot is incomplete: of the 668 articles, 530 are
legislative (L), 136 regulatory (R) and 2 decrees (D), so the regulatory part is largely missing, and some
legislative articles too (for example L5121-5). This is a demo corpus, not a legal source.

## Pipeline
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
- **Changing the code:** `RAG_CODE_DATASET` (e.g. `louisbrulenaudet/code-du-travail`) and `RAG_ARTICLE_RE`.

## Run
Python 3.12.
```
pip install -r requirements.txt
python -m rag.ingest                             # downloads the parquet (~10 MB) and the model (~2 GB), embeds: ~30 min on CPU
python -m rag.evaluate eval/questions.jsonl      # recall@1/3/5 and MRR, writes eval/results.json
uvicorn rag.api:app                              # GET /health, POST /ask {"question": "..."}
pytest
```
Generation needs `ANTHROPIC_API_KEY` in the environment (default model `claude-sonnet-5-6`, override with
`RAG_LLM_MODEL`). Without it, `/ask` returns the passages only.

## Results (`python -m rag.evaluate`, 28 questions, CPU)
| recall@1 | recall@3 | recall@5 | MRR |
|---|---|---|---|
| 0.39 | 0.64 | 0.79 | 0.53 |

Re-run on 2026-12-22 on a second machine (Windows, Python 3.12, chromadb 1.5.9, sentence-transformers 6.3.0) with the
same Chroma store: identical numbers and the same 10 misses.

Misses are listed in `eval/results.json`. Typical failures: definition questions ("qu'est-ce qu'une officine ?") where
several articles talk about the same object, and questions whose answer sits in an article that only says "défini par décret".
Next steps worth trying, each measured on the same questions: hybrid search with BM25 on article numbers and keywords,
a cross-encoder reranker, shorter hierarchy in the embedded text.

## What is verified, what is not
| Part | Status |
|---|---|
| Retrieval metrics above | measured, reproduced on two machines |
| `pytest` (chunking, metrics, tool loop) | 11 tests pass. The tool-loop tests use a **fake** client: they check the code's logic (tool dispatch, round limit, refusal handling), not the model |
| `uvicorn rag.api:app`, `/health`, `/ask` without key | run locally: 818 chunks, `/ask` returns the top-5 articles |
| Answer generation with Claude and the `get_article` tool | **not evaluated**: never run against the real API |
| Docker image | **not built**: see the comments in `Dockerfile` (store and model are mounted in a volume, the model downloads on first start) |

## Limits
- The 28 questions were written by one person (me, with Claude's help) after reading the beginning of each target
  article: the score is optimistic on wording and says nothing about real users. Recall@5 of 0.79 on 28 questions has
  a wide margin of error.
- The corpus is an incomplete open-data copy (see Data above), not the Légifrance API.
- Not legal advice, not a validated GxP system (no audit trail, no access control).

## License
Code: [MIT](LICENSE). Data: Légifrance / DILA, Licence Ouverte 2.0 (source to cite when reused), via the
Hugging Face dataset above. Embedding model: `intfloat/multilingual-e5-large`, MIT.
