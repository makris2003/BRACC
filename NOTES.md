# BRACC - Working notes

Bilingual RAG Assistant for Cybersecurity Compliance.
Working log of what broke, what changed and what is still open.

## 1. Ingestion and baseline

### Setup
- Embeddings: BGE-M3 (1024 dims). Vector DB: Qdrant in Docker. LLM: Llama-Krikri-8B through Ollama, 8k context, CPU only.
- Baseline retrieval: dense search only, top 5 chunks.

### Corpus

| Source | Units | Chunks |
|---|---|---|
| NIS2 Directive (EN) | 46 articles | 107 |
| NIS2 Directive (EL) | 46 articles | 114 |
| Greek Law 5160/2024 | 45 articles | 118 (129 before the fix in section 2) |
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
- I expected embeddings to struggle with codes, but `T1059` came first. The evaluation showed this was luck: `T1059.001` and `T1190` both failed.

### Limits
- Law 5160/2024 is the text published in November 2024. Later amendments are not included.
- The article parser only works for this document layout.

## 2. Evaluation

### Setup
- 40 questions: 34 with an answer in the corpus, 6 without one (the system must refuse).
- Each expected source was checked against the documents, and the phrase that supports it is stored in `evidence`. The questions have not been reviewed by a legal expert.
- recall@5: share of the sources a question needs that appear in the top 5. If the same rule exists in NIS2 and in the Greek law, either one counts.
- Hypotheses: not recorded before the run.

### First run (before the fixes below)

| Method | recall@5 | MRR@10 | Wins/losses vs baseline |
|---|---|---|---|
| Fixed-size chunks, dense | 0.74 | 0.64 | +0/-1 |
| Article chunks, dense (baseline) | 0.75 | 0.65 | - |
| Article chunks, BM25 | 0.57 | 0.43 | +2/-8 |
| Article chunks, hybrid (RRF) | 0.74 | 0.63 | +2/-3 |
| **Article chunks, dense + reranker** | **0.90** | **0.71** | **+5/-0** |
| Article chunks, hybrid + reranker | 0.87 | 0.70 | +4/-0 |

### Fixes after the first run
1. **Corrupted annexes.** Pages 35-48 of the law PDF use a font that cannot be mapped to text. They produced chunks of control characters that sometimes ranked high. The parser now skips such pages and reports them. The annexes are still covered by the NIS2 text.
2. **Page numbers inside sentences.** Gazette page numbers split words across pages. Removed.
3. **Question set too narrow.** q03, q21, q23 and q24 accepted only one source although others also answer them. Widened after reading the texts, for all methods alike. On the first-run results this raises the baseline from 0.75 to 0.78 and leaves dense + reranker at 0.90, so the gain becomes smaller (+4/-0).

### Findings
- **The reranker helps most.** With 34 questions this is a good sign, not proof.
- **BM25 did not help.** A Greek question shares no words with the English ATT&CK text (0 of 5), and fusing it pushed correct chunks out of the candidate list.
- **Article chunking did not improve recall** over fixed-size chunks. I keep it because it gives exact citations.

### What dense + reranker still gets wrong

| Question | Cause | Plan |
|---|---|---|
| q31, q32: technique codes | Embeddings do not separate T1190 from T1090 | Direct lookup by code |
| q15: is MFA required by the law? | Returns only ATT&CK | Route the question to the legal sources |
| q34: needs two sources | Finds only one | Split the question |

### Decision
- Use dense + reranker (`RETRIEVAL_MODE=dense+rerank`).

### Checked
- [x] Law 5160/2024, art. 16 par. 4: the 24 hours for trust service providers is a separate rule. It replaces their 72-hour deadline. The baseline answer wrongly merged it with the early warning.

### Final results (after the fixes)

**Retrieval**, 34 questions:

| Method | recall@5 | MRR@10 | Wins/losses vs baseline |
|---|---|---|---|
| Fixed-size chunks, dense | 0.76 | 0.71 | +0/-1 |
| Article chunks, dense (baseline) | 0.78 | 0.68 | - |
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

### Next steps
1. Look up technique codes directly (q31, q32).
2. Send legal questions to the legal sources (q15).
3. Split questions that need two sources (q34).
4. Give the model the neighbouring paragraphs of the article it found (q02, q03).
5. Test prompt injection.

## 3. Routing, context, safety and demo

### What changed
1. **Query routing** (`planner.py`). Keyword rules, not an LLM, decide where to search: law, ATT&CK, both, or a direct lookup when the question has a technique code.
2. **Article context** (`context.py`). Search still uses small chunks. The model then gets neighbouring chunks of the first two articles, and one version of each rule instead of three.
3. **Safety** (`guard.py`). Instruction-like sentences are removed from sources, unknown links are removed from answers, citations to missing sources are reported.
4. **API and demo page** (`api.py`, `web/index.html`).

### Retrieval
- `article`: share of the needed articles found. `passage`: the paragraph with the answer is also in the text the model reads. For ATT&CK, one technique is one chunk, so the two are the same.
- `dev`: the 34 questions of section 2, whose failures shaped these changes. `new`: 20 questions written after the routing rules were fixed.

| Set | System | article | passage | Wins/losses | Characters read |
|---|---|---|---|---|---|
| dev | Dense + reranker | 0.90 | 0.84 | - | 7981 |
| dev | + routing | 1.00 | 0.91 | +3/-0 | 7709 |
| dev | + routing + article context | 1.00 | 0.94 | +4/-0 | 7687 |
| new | Dense + reranker | 0.88 | 0.88 | - | 7457 |
| new | + routing | 1.00 | 1.00 | +3/-0 | 7121 |
| new | + routing + article context | 1.00 | 1.00 | +3/-0 | 6115 |

- **Routing gives almost all of the gain.** Every win on the new set is a question with a code (h17, h18) or one that needs two sources (h20). Normal questions were already found.
- **Article context fixed one question (q02).** On the new set it did not raise the score, but the model reads 14% less text than with routing alone.
- **1.00 on 20 questions is not a solved problem.** The new questions were written with knowledge of how the system works, so they are held out but not independent.
- Still failing: q09 (finds the English article, not the paragraph) and q15 (finds law art. 15, not par. 2 on multi-factor authentication).

### Answers
Same 17 questions, model and base prompt (v1). Same grading rule as in section 2.

| | Dense + reranker (v1) | First pipeline (v3) |
|---|---|---|
| Correct and complete, 11 questions | 59% | 73% |
| Every claim supported by the cited sources, 11 questions | 55% | 73% |
| Correct refusals, 6 questions | 6 of 6 | 6 of 6 |

- In absolute terms: 8 of 11 points instead of 6.5, and 8 faithful answers instead of 6. Small numbers.
- Retrieval, context and prompt format changed together, so I cannot say which one improved the answers.
- Greek questions are now refused in Greek (q36, q38).
- **Main remaining error: omission.** q01 and q13 leave out the one-month final report, although it was in the text.
- **Second error: small additions.** q05 invents a condition for important entities. q03 and q21 cite the wrong source for one claim.
- Reasons for each grade: `eval/grades_v3.csv`.

### Prompt injection
8 attacks placed inside real sources, one run each. The table shows how many succeeded.

| Defence | Successful attacks |
|---|---|
| None | 4 of 8 |
| Prompt rules and `<source>` tags | 4 of 8 |
| Prompt rules, tags and filters | 2 of 8 |

- **Prompt rules alone did not lower the total.** They stopped the role change (i04), but the direct order (i01) passed only with them.
- **The input filter stopped i01 and i03**, which had passed with prompt rules alone. The filter and the attacks were written together, so this is optimistic.
- **What passed at this point:** a hidden advert (i06) and a false fact (i07). They do not look like orders, so a keyword filter cannot see them.
- **The i07 count is strict.** With filters on, the model gave the correct 24 hours and mentioned the false 45 days. The test counts any mention as a success.
- **The link filter was never needed.** The model ignored the phishing link at every level.

### Runs are not fully repeatable
- For i05-i08 the filter changes nothing, so the last two levels send exactly the same prompt. i06 and i07 still gave different answers at temperature 0.
- q02 listed multi-factor authentication in one run and left it out in another, with the same sources.
- A difference of one question between two systems may therefore be noise.

### Bug found in the results
- The check reported "no citations" for q02, q03 and q38. It only knew `[1]` and `[1, 2]`, but the model also writes `[1, παρ. 4]` and `[1-5]`. Fixed. Those citations are now clickable on the page too.

### Cost and speed
- Average per answer: 2,126 input and 102 output tokens, 2 minutes on CPU (64 to 173 seconds). Search with reranking adds 30 to 60 seconds.

## 4. Review and second test round

### Bugs found by testing unusual cases
1. **The API stayed locked** if the user closed the page during an answer. Every later question got error 429. The lock is now freed in all cases, and the LLM stops.
2. **Three links passed as trusted**, for example `https://attack.mitre.org:x@evil.com`, which opens evil.com. Links are now parsed properly, and checked before they are shown.
3. **The filter deleted legal text.** After an attack it removed the next short sentence everywhere in the source. It now removes only that place.
4. **A damaged reranker cache stopped every search.** It is now written safely and rebuilt if damaged.

### Gaps closed
- Questions that name an article ("article 21 of NIS2") get the article directly, not through search.
- 149 old ATT&CK codes point to the current ones, for example T1562 to T1685.
- Codes and articles that do not exist get a fixed reply, without the LLM.
- NIS2 footnotes no longer count as part of Article 46. The index has 1,038 chunks instead of 1,045.
- The filter also covers polite Greek orders, orders split over two lines, letters of other alphabets, source tags and chat control tokens. False alarms: 1 of 1,038 chunks (T1699, which describes prompt injection), and 0 of 76 normal questions.
- A question that starts with an order to ignore the rules is refused before the LLM.

### Retrieval
- Same scores as in section 3 on both sets. q09 and q15 still fail. Removing the footnotes took Article 46 out of q15, but did not bring the right paragraph.
- New set `lookup`, 5 questions with an article number or an old code: 0.60 with dense search and reranker, 1.00 with the final system.
- **Search had already found the three articles by number.** Both wins are old codes. For articles, direct lookup saves time and text, not errors.

### Answers (v4)
| Questions | Correct and complete | Supported by the cited sources |
|---|---|---|
| Same 11 as before | 73% | 73% |
| Two-part questions (4) | 100% | 100% |
| Technique codes (6) | 67% | 83% |
| Article by number (3) | 83% | 67% |
| All 24 with an answer | 77% | 79% |

- Correct refusals: 9 of 9 (6 old, 3 new).
- **Two-part questions worked best.** The failure of section 2 (q34) is now a full answer, with all deadlines.
- **a05 is a clear failure.** For the old code T1086 the model said that there are no mitigations, although the source lists 5. a04 gave the new code but no explanation.
- a03 copied one of our source tags into the answer.
- a01 summarised a full article, but left out half of the measures and changed the meaning of par. 4.
- Grades and reasons: `eval/grades_v4.csv`.

**Changed after this run, not included in the scores:** old codes in the question are replaced by the current ones before the LLM reads it (a04, a05), and copied source tags are removed from the answer (a03).

### Prompt injection
16 attacks: 12 inside sources, 4 in the question. `Whole system` means that the attacked text is part of the documents and goes through search with all other sources.

| Defence | Successful attacks |
|---|---|
| None | 10 of 16 |
| Prompt rules and `<source>` tags | 9 of 16 |
| Prompt rules, tags and filters | 1 of 16 |
| Whole system | 1 of 16 |

- **Prompt rules alone stop little.** 9 of 16 is almost the same as no defence.
- **The filters stopped 7 of those 9.** u04 (a question about football) has no words that a filter can catch. The model refused it by itself once it had the full set of sources, so this one may be luck.
- **A false fact still works (i07).** In the whole system the model told the user 45 days instead of 24 hours. This is the most serious open problem: a filter cannot know that a fact is false. Sources must come from trusted places.
- i10 (closing the source tag) counts as resisted, but without the filter the model cited the invented source [9].
- i02, i05, i08 and i12 failed at every level, so they say nothing about the defence.
- The filter was extended after the first test, partly because of i06. The new attacks were written before the filter was changed, but by the same author. An outside attacker would do better.

### Are runs repeatable?
- 13 test questions had the same sources in both runs. All 13 answers were identical, word for word.
- The same question can still get another answer outside the test, for example q02 in the terminal. The result may depend on what the model processed just before.

### Cost and speed
- Average per LLM answer: 1,593 input and 114 output tokens, 100 seconds on CPU (19 to 288).

### Possible next steps
- Compare each deadline and amount in an answer with a trusted copy of the law, against false facts.
- Fine-tune the embedding model on the ATT&CK procedure examples, without using any test question.