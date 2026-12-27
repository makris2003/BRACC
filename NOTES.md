# BRACC - Working notes

Bilingual RAG Assistant for Cybersecurity Compliance.
Raw log of what broke, what I changed and what I still have to check.

## Day 1 - Ingestion and baseline (27 Dec 2026)

### Setup
- Embeddings: BGE-M3 (1024 dims). Vector DB: Qdrant in Docker. LLM: Llama-Krikri-8B through Ollama, 8k context, CPU only.
- Baseline retrieval: dense search only, top 5 chunks.

### Corpus

| Source | Units | Chunks |
|---|---|---|
| NIS2 Directive (EN) | 46 articles | 107 |
| NIS2 Directive (EL) | 46 articles | 114 |
| Greek Law 5160/2024 | 45 articles | 129 |
| MITRE ATT&CK Enterprise | 706 techniques | 706 |
| **Total** | | **1056** |

Indexing took about 28 minutes on CPU.

### Results
- Smoke test: 5 of 6 questions had a correct source in the top 5. This is a sanity check, not an evaluation.
- Off-topic question (parking fine): the model correctly refused to answer.

### What broke and how I fixed it
1. **Wrong files, no error.** EUR-Lex was down and redirected me to its home page, so I saved the same wrong page twice. The parser reported "0 articles, none missing" as if all was well. I downloaded the text from the EU Publications Office instead, and the parser now stops when it finds no articles.
2. **Missing `.env`.** `ask.py` crashed with a `KeyError`. The variables are now documented in `.env.example`.
3. **Context window.** Ollama gives 4k tokens by default on machines like mine, which may cut off the sources. I created a model variant with 8k (`Modelfile`).

### Known failures
1. **Greek question, English source.** "Πώς κρυπτογραφούν οι επιτιθέμενοι αρχεία για λύτρα;" did not find T1486 (Data Encrypted for Impact).
2. **Right words, wrong article.** "Τι μέτρα πρέπει να λάβει μια βασική οντότητα;" returned the supervision articles (Law art. 24, NIS2 art. 32), not the security measures (Law art. 15, NIS2 art. 21).
3. **Repeated sources.** The same article can fill several of the 5 slots.
4. **Incomplete answer.** For incident reporting the model gave only the 24-hour early warning. It left out the 72-hour notification and the one-month final report, although the right articles were retrieved. This points to the LLM, not to retrieval.

### Surprise
- I expected embeddings to struggle with codes, but `T1059` came first.

### Limits
- Law 5160/2024 is the text published in November 2024. Later amendments are not included.
- The article parser only works for this document layout.

### To check
- [ ] Law 5160/2024, art. 16 par. 4: is the 24-hour deadline for trust service providers a separate rule from the early warning?
- [ ] Compare 3 random chunks with the original documents.

## Day 2 - Evaluation

### Hypotheses, written before running anything
- Article chunking vs fixed size:
- Hybrid vs dense:
- Reranker:

### Results

### Error analysis

### Decision