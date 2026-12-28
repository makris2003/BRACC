# BRACC - Working notes

Bilingual RAG Assistant for Cybersecurity Compliance.
Working log of what broke, what changed and what is still open.

## Day 1 - Ingestion and baseline (27 Dec 2026)

### Setup
- Embeddings: BGE-M3 (1024 dims). Vector DB: Qdrant in Docker. LLM: Llama-Krikri-8B through Ollama, 8k context, CPU only.
- Baseline retrieval: dense search only, top 5 chunks.

### Corpus

| Source | Units | Chunks |
|---|---|---|
| NIS2 Directive (EN) | 46 articles | 107 |
| NIS2 Directive (EL) | 46 articles | 114 |
| Greek Law 5160/2024 | 45 articles | 118 (129 before the Day 2 fix) |
| MITRE ATT&CK Enterprise | 706 techniques | 706 |
| **Total** | | **1045** (1056 before the fix) |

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
- I expected embeddings to struggle with codes, but `T1059` came first. Day 2 showed this was luck: `T1059.001` and `T1190` both failed.

### Limits
- Law 5160/2024 is the text published in November 2024. Later amendments are not included.
- The article parser only works for this document layout.

## Day 2 - Evaluation (28 Dec 2026)

### Setup
- 40 questions: 34 with an answer in the corpus, 6 without one (the system must refuse).
- Each expected source was checked against the documents, and the phrase that supports it is stored in `evidence`. The questions have not been reviewed by a legal expert.
- recall@5: share of the sources a question needs that appear in the top 5. If the same rule exists in NIS2 and in the Greek law, either one counts.
- Hypotheses: not recorded before the run.

### First run (before the fixes below)

| Method | recall@5 | MRR@10 | Wins/losses vs Day 1 |
|---|---|---|---|
| Fixed-size chunks, dense | 0.74 | 0.64 | +0/-1 |
| Article chunks, dense (Day 1) | 0.75 | 0.65 | - |
| Article chunks, BM25 | 0.57 | 0.43 | +2/-8 |
| Article chunks, hybrid (RRF) | 0.74 | 0.63 | +2/-3 |
| **Article chunks, dense + reranker** | **0.90** | **0.71** | **+5/-0** |
| Article chunks, hybrid + reranker | 0.87 | 0.70 | +4/-0 |

### Fixes after the first run
1. **Corrupted annexes.** Pages 35-48 of the law PDF use a font that cannot be mapped to text. They produced chunks of control characters that sometimes ranked high. The parser now skips such pages and reports them. The annexes are still covered by the NIS2 text.
2. **Page numbers inside sentences.** Gazette page numbers split words across pages. Removed.
3. **Question set too narrow.** q03, q21, q23 and q24 accepted only one source although others also answer them. Widened after reading the texts, for all methods alike. On the first-run results this raises the Day 1 baseline from 0.75 to 0.78 and leaves dense + reranker at 0.90, so the gain becomes smaller (+4/-0).

### Findings
- **The reranker helps most.** With 34 questions this is a good sign, not proof.
- **BM25 did not help.** A Greek question shares no words with the English ATT&CK text (0 of 5), and fusing it pushed correct chunks out of the candidate list.
- **Article chunking did not improve recall** over fixed-size chunks. I keep it because it gives exact citations.

### What dense + reranker still gets wrong

| Question | Cause | Plan (Day 3) |
|---|---|---|
| q31, q32: technique codes | Embeddings do not separate T1190 from T1090 | Direct lookup by code |
| q15: is MFA required by the law? | Returns only ATT&CK | Route the question to the legal sources |
| q34: needs two sources | Finds only one | Split the question |

### Decision
- Use dense + reranker (`RETRIEVAL_MODE=dense+rerank`).

### Checked
- [x] Law 5160/2024, art. 16 par. 4: the 24 hours for trust service providers is a separate rule. It replaces their 72-hour deadline. The Day 1 answer wrongly merged it with the early warning.

### Final results (after the fixes)

**Retrieval**, 34 questions:

| Method | recall@5 | MRR@10 | Wins/losses vs Day 1 |
|---|---|---|---|
| Fixed-size chunks, dense | 0.76 | 0.71 | +0/-1 |
| Article chunks, dense (Day 1) | 0.78 | 0.68 | - |
| Article chunks, BM25 | 0.57 | 0.45 | +1/-8 |
| Article chunks, hybrid (RRF) | 0.74 | 0.65 | +1/-3 |
| **Article chunks, dense + reranker** | **0.90** | **0.75** | **+4/-0** |
| Article chunks, hybrid + reranker | 0.87 | 0.74 | +3/-0 |

**Answers**, 17 questions, Llama-Krikri-8B, same sources for both prompts:

| | Prompt v1 | Prompt v2 |
|---|---|---|
| Correct and complete (half points allowed), 11 questions | 59% | 64% |
| Every claim supported by the cited sources, 11 questions | 55% | 36% |
| Correct refusals, 6 questions | 6 of 6 | 6 of 6 |

Grading rule: one unsupported or misattributed claim makes the whole answer unfaithful. The reasons are in `eval/grades_v1.csv` and `eval/grades_v2.csv`.

### What the answers show
- **Retrieval is ahead of generation.** The right article is usually there, but the 8B model drops deadlines, mixes rules for different groups or cites the wrong article.
- **Asking for more detail backfired.** Prompt v2 gave longer answers with more unsupported claims. The 72-hour deadline is still missing, although it was in the sources. I keep v1.
- **Refusals work.** The model never invented an answer to the 6 trap questions, but it refused two Greek questions in English.
- **recall@5 is measured per article, not per passage.** For q02 the right article was found, but not the paragraph with the list of measures. For q03, art. 24 was found but not its par. 6. The real quality is therefore lower than 0.90 suggests.

### Speed (CPU only)
- Retrieval with reranking: about 40 seconds per question.
- Answer: about 2 to 3 minutes per question.

### Next (Day 3)
1. Look up technique codes directly (q31, q32).
2. Send legal questions to the legal sources (q15).
3. Split questions that need two sources (q34).
4. Give the model the neighbouring paragraphs of the article it found (q02, q03).
5. Test prompt injection.