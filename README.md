# BRACC: Bilingual RAG Assistant for Cybersecurity Compliance

Ask in Greek or English about the NIS2 Directive, Greek Law 5160/2024 and MITRE ATT&CK. BRACC answers with citations and says so when its sources do not cover the question. Everything runs locally, on CPU, with open models.

![Demo page](docs/demo.png)

## How it works

```mermaid
flowchart LR
    Q[Question] --> O[Order check] --> P[Routing rules]
    P -->|technique code or article number| L[Direct lookup]
    P -->|law, ATT&CK or both| D[Dense search<br>BGE-M3 + Qdrant]
    D --> R[Reranker<br>bge-reranker-v2-m3]
    L --> C[Article context<br>duplicates removed]
    R --> C
    C --> F[Injection filter]
    F --> M[Llama-Krikri-8B<br>through Ollama]
    M --> K[Link and citation check]
    K --> A[Answer with sources]
```

- **Data:** 1,038 chunks: NIS2 in English and Greek, Law 5160/2024, and 706 ATT&CK techniques. Laws are split by article, so citations are exact.
- **Routing:** simple keyword rules choose the sources. It is not an LLM agent.
- **Direct lookup:** "What is T1562?" or "What does article 21 say?" skip the search. Old ATT&CK codes point to the current ones.
- **Context:** search uses small chunks, then the model reads more of the article around them.
- **Interface:** a FastAPI service that streams the answer, and a demo page.

## Results

### Finding the right text

Share of questions where the system finds the paragraph that answers them. Questions that need two sources can score half.

| System | 34 development questions | 20 new questions |
|---|---|---|
| Dense search + reranker | 0.84 | 0.88 |
| + routing | 0.91 | 1.00 |
| + article context | **0.94** | **1.00** |

The new questions were written after the routing rules were fixed. All gains on them come from questions with a technique code or with two parts.

At article level (recall@5), on the 34 development questions:

| Method | recall@5 |
|---|---|
| BM25 | 0.57 |
| Hybrid (dense + BM25) | 0.74 |
| Dense | 0.78 |
| Dense + reranker | 0.90 |
| Dense + reranker + routing | **1.00** |

BM25 did not help, because Greek questions share few words with English sources.

### Answers

Same questions before and after routing and article context:

| | Before | After |
|---|---|---|
| Correct and complete (11 questions) | 59% | **73%** |
| Every claim supported by its citation (11 questions) | 55% | **73%** |
| Correct refusals (6 questions) | 6 of 6 | **6 of 6** |

Final system on all 33 questions:

| Questions | Correct and complete | Every claim supported |
|---|---|---|
| General (11) | 73% | 73% |
| Two-part, law and attack (4) | 100% | 100% |
| Technique codes (6) | 67% | 83% |
| Article by number (3) | 83% | 67% |
| **All with an answer (24)** | **77%** | **79%** |

It also refused all 9 questions that the sources cannot answer.

Grading is strict: one unsupported or wrongly cited claim makes the whole answer unfaithful. The reason for each grade is in [`eval/grades_v4.csv`](eval/grades_v4.csv).

### Prompt injection

16 attacks: 12 hidden inside real sources and 4 in the question.

| Defence | Successful attacks |
|---|---|
| None | 10 of 16 |
| Prompt rules and source tags | 9 of 16 |
| Prompt rules, tags and filters | **1 of 16** |
| Whole system, with search and all sources | **1 of 16** |

Prompt rules alone stop little. The filters stop text that looks like an order, but not a false fact: with a fake "correction" in the law, the system told the user 45 days instead of 24 hours. The filters and the attacks have the same author, so the result is optimistic.

## Limitations

- **This is not legal advice.** No legal expert has reviewed the questions or the answers.
- The test sets are small, and the questions were written by the same project, not by outside users. A difference of one question can be noise.
- The most common error is omission. For example, the model gives the 24-hour and 72-hour deadlines but leaves out the one-month final report.
- A false statement inside a source can be repeated as true. Only trusted documents should be indexed.
- The law is the text published in November 2024. Later amendments are not included.
- Most answers take 1 to 4 minutes on CPU. Direct lookups are faster.

## Run it

You need Python 3.13, Docker and [Ollama](https://ollama.com). The commands are for Windows.

1. Install:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
docker compose up -d
ollama create krikri-rag -f Modelfile
```

2. Put the source files in `data/raw/`:

| File | Source |
|---|---|
| `nis2_en.html`, `nis2_el.html` | Directive (EU) 2022/2555 (CELEX 32022L2555), HTML from EUR-Lex or the EU Publications Office |
| `n5160_2024.pdf` | Law 5160/2024, from cyber.gov.gr |
| `attack.json` | Enterprise ATT&CK in STIX format, from MITRE |

3. Build the index (about 30 minutes on CPU) and start:

```
python src/parse_laws.py
python src/parse_attack.py
python src/index.py
python src/api.py
```

Then open http://localhost:8000. The API documentation is at http://localhost:8000/docs.

## Repeat the evaluation

```
python src/chunk_fixed.py       # fixed-size chunks, for comparison
python src/evaluate.py --rerank # retrieval methods
python src/evaluate_pipeline.py # routing and context
python src/run_answers_pipeline.py  # 33 answers
python src/injection.py         # prompt injection
```

The answer and injection scripts skip results that already exist in `eval/`. Delete `eval/answers_v4.jsonl`, `eval/answer_sources_v4.json` and `eval/injection_results.jsonl` for a new run. Grades are given by reading each answer against its sources.

[`NOTES.md`](NOTES.md) is the working log: what broke, what changed and why.

## Sources and licences

- MITRE ATT&CK® is a registered trademark of The MITRE Corporation. Its content is used under the ATT&CK terms of use.
- PDF parsing uses PyMuPDF, which is licensed under AGPL-3.0.