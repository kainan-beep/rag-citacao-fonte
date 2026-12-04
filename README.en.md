# Study RAG for Civil-Service Exams

> A RAG assistant for people preparing for Brazilian public-service exams: it answers from your own study material, in any subject, always citing the source, and updates itself when the material changes.

[![CI](https://github.com/kainan-beep/study-rag-concursos/actions/workflows/ci.yml/badge.svg)](https://github.com/kainan-beep/study-rag-concursos/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Tests](https://img.shields.io/badge/tests-156-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-83%25-brightgreen)

[Português](README.md) · **English**

✅ All 7 stages of the [plan](docs/plan.md) are done: RAG with citations, incremental indexing, LangChain, LLM-as-a-Judge evaluation, memory, agents and an API. The step-by-step story, including what went wrong, is in the [journey](docs/journey.md) (in Portuguese).

### In 30 seconds

| | |
|---|---|
| **Quality** | correct citation in **96%** of the 30 eval questions; off-material → "I don't know" in **100%** |
| **Cost** | **US$ 0.96** per 1,000 questions · typical answer in **0.78 s** |
| **Privacy** | embedding runs on the machine: the material doesn't leave it during indexing |
| **Engineering** | 156 tests with no network · CI on every commit · Docker image tested in CI · `pip-audit` with 0 vulnerabilities |

Every number is sourced: see [Where each number comes from](#where-each-number-comes-from).

**Contents:** [Example](#real-example) · [API](#api) · [Architecture](#architecture) · [Results](#results) · [PoC: cost and latency](#poc-evaluation-cost-latency-and-quality) · [Hashing](#why-hash-based-incremental-indexing) · [Embeddings](#why-you-dont-swap-the-embedding-model-casually) · [Limitations](#rag-limitations-and-how-this-project-handles-them) · [Corporate cloud](#improvement-the-llm-in-a-corporate-cloud-azure-openai-or-aws-bedrock) · [Docker](#docker-the-same-environment-on-my-pc-in-ci-and-on-the-server) · [How to run](#how-to-run)

> The RAG works in Portuguese (the study material is Brazilian law and exam content), so examples below are kept in Portuguese with translations.

## The problem
Exam candidates pile up PDFs, laws, notes and lectures across many subjects and waste time finding where each thing is. The material changes (laws get amended, notes get rewritten). A regular chatbot makes up answers and doesn't say where they came from.

## The solution
- **RAG with mandatory citations:** the prompt requires the answer to cite its source (article, section, paragraph or page), and every answer ships with the list of chunks used. If no chunk is similar to the question, it says "I don't know" without even calling the LLM ([test](tests/test_lc_chain.py#L63)).
- **Hash-based incremental indexing:** only what changed is reprocessed. Edited one section? 1 embedding, not 28 (the whole material).
- **Specialist agents:** a router sends each message to the **explainer**, the **quiz generator** (multiple choice A–E with answer key and source) or the **grader**, which records your mistakes in memory on its own.
- **Per-student memory:** in a new session, the RAG remembers what you got wrong ("Last time you got Art. 5 wrong. Want to review?") and understands follow-up questions ("and what's the penalty?" after talking about racism) ([test 1](tests/test_memory.py#L52), [test 2](tests/test_rewrite.py#L58)).
- **LLM-as-a-Judge evaluation:** 30 questions with answer keys, scores per subject and an objective metric that doesn't depend on an LLM.

```text
AGENTS: who handles each message

  Message: "me faz uma questão sobre crase" (quiz me on crase)
      │
      ▼
  ┌─ ROUTER (cheapest path first) ─────────────────────────────────────────┐
  │ 1. No-LLM shortcut: pending quiz + just "B" → grader                   │
  │ 2. LLM with validated JSON, seeing context ("make another")            │
  │ 3. LLM failed? → "explain": RAG never goes down for it                 │
  └──────────┬─────────────────────────┬─────────────────────────┬─────────┘
             ▼                         ▼                         ▼
  ┌────────────────────┐    ┌────────────────────┐    ┌────────────────────┐
  │ Explainer          │    │ Quiz generator     │    │ Grader             │
  │ RAG with citation  │    │ A–E questions      │    │ compares with      │
  │ + memory           │    │ with answer key    │    │ the answer key     │
  └────────────────────┘    └────────────────────┘    └──────────┬─────────┘
                                                                 ▼
                                               ┌──────────────────────────────────┐
                                               │ Student memory: hits and         │
                                               │ mistakes ("Last time you         │
                                               │ missed Art. 5. Review it?")      │
                                               └──────────────────────────────────┘

Result: 20 out of 20 messages to the right agent, including slang, injection and "make another".
```

## Real example

```text
$ python -m src.cli ask "Como a Constituição protege os dados pessoais e qual princípio
  de segurança garante que só quem tem autorização acesse a informação?"
  (How does the Constitution protect personal data, and which security principle ensures
   only authorized people access information?)

A Constituição protege os dados pessoais ao assegurar, nos termos da lei, o direito à
proteção dos dados pessoais, inclusive nos meios digitais
[Art. 5º — direito-constitucional/cf88-arts-1-6.txt].

O princípio de segurança que garante que só quem tem autorização acessa a informação é
a confidencialidade [parágrafo 2 — informatica/aula-seguranca-informacao.txt].

Citações:
  - [informatica] parágrafo 2 — informatica/aula-seguranca-informacao.txt
  - [direito-constitucional] Art. 5º — direito-constitucional/cf88-arts-1-6.txt
```

One question, **two sources of different kinds** (a law and a lecture transcript), each claim with its own citation.

## API

`python -m src.cli serve` starts the API at `http://127.0.0.1:8000`. Interactive docs, generated from the Pydantic contracts, live at **`/docs`**.

| Endpoint | Input | Output |
|---|---|---|
| `POST /ask` | `question` (3 to 500 chars), optional `subject` and `user_id` | answer, citations, agent and how the question was understood |
| `POST /quiz` | `topic`, optional `user_id` | a multiple-choice question **without the answer key**, plus a `quiz_id` |
| `POST /grade` | `quiz_id` + `choice`, **or** `answer` (a free-form claim) | verdict, explanation with source and the correct option |
| `GET /health` | — | status, indexed chunks and RAG model |

```text
API: the answer key never leaves the server

   Client (app)                          Server (FastAPI)
     │                                              │
     │ 1. POST /quiz {"topic": "crase"}             │  picks a question and KEEPS the key
     │ ───────────────────────────────────────────► │
     │ 2. 200: question + A–E + quiz_id             │  the key is not sent
     │ ◄─────────────────────────────────────────── │
     │ 3. POST /grade {quiz_id, "choice": "C"}      │  grades it only once
     │ ───────────────────────────────────────────► │
     │ 4. 200: verdict + explanation + reference    │  records the hit or miss in memory
     │ ◄─────────────────────────────────────────── │

When something goes wrong, the API answers with a stable code instead of crashing:
  422 invalid input · 404 already graded · 500 unexpected error (logged)
  502 invalid LLM output · 503 LLM quota exhausted
```

```python
import httpx

quiz = httpx.post(
    "http://127.0.0.1:8000/quiz", json={"topic": "crase", "user_id": "aluno-demo"}
).json()
httpx.post("http://127.0.0.1:8000/grade", json={"quiz_id": quiz["quiz_id"], "choice": "C"}).json()
# response shape: {"verdict": "correto" | "errado", "explanation": "...", "reference": "## Crase", "correct_choice": "C", ...}
```

- **The answer key never leaves the server:** `/quiz` returns only the question; the right answer shows up in `/grade`, and each quiz can be graded once ([test](tests/test_api.py#L67)).
- **Invalid input → 422** naming the field and the reason ([test](tests/test_api.py#L61)).
- **LLM failures don't take the API down:** invalid output → 502 `llm_invalid_output`; quota exhausted → 503 `llm_quota_exceeded`; unexpected error → 500, with the traceback in the log ([test](tests/test_api.py#L113)).

## Architecture

The system does two things, at two different moments:

```text
① INDEXING: runs on index, or by itself when the watcher sees a saved file

  data/<subject>/   law · notes · lecture · PDF
            │
            ▼
  ┌───────────────────┐
  │ 1. Ingestion      │  reads the files; the folder sets the subject
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 2. Chunking       │  splits by structure: law → article, notes → section,
  └─────────┬─────────┘  lecture → paragraph, PDF → page
            ▼
  ┌───────────────────┐
  │ 3. Hash           │  SHA-256 + date + model: same as last time? skip
  └─────────┬─────────┘  (edited 1 section → 1 updated, 17 skipped)
            ▼
  ┌───────────────────┐
  │ 4. Embedding      │  text → 1024 numbers (multilingual-e5-large)
  └─────────┬─────────┘  runs on the machine: the text never leaves it
            ▼
  ┌───────────────────┐
  │ 5. Vector store   │  sqlite-vec: stores vectors and finds the nearest ones
  └───────────────────┘
```

```text
② RAG: runs for every student question

  "Quais são os Poderes da União?" (what are the branches of government?)
            │
            ▼
  ┌───────────────────┐
  │ 1. Query          │  the question becomes numbers with the SAME model as the chunks
  └─────────┬─────────┘  (another model = another ruler: not comparable)
            ▼
  ┌───────────────────┐
  │ 2. Retrieval      │  takes the 3 nearest chunks from the vector store
  └─────────┬─────────┘
            │
            ├── no chunk within distance 0.184? ──► "Não sei com base no material."
            │                                        (I don't know; no LLM call)
            ▼
  ┌───────────────────┐
  │ 3. Prompt         │  rules + chunks (as data, not orders) + question
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 4. LLM            │  Qwen3.8-27B on Groq (or Gemini), temperature 0
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 5. Grounding      │  answer with [Art. 2º — file]; the citation list
  └───────────────────┘  comes from retrieval, not from the model
```

The link between them is the **vector store**: stage ① writes the chunks into it, and stage ② searches them.

| Stage | Technical term | What it does, in plain words | Where in the code |
|---|---|---|---|
| ① | **Ingestion** | Reads each subject's files, text or PDF | [`ingest/loader.py`](src/ingest/loader.py) |
| ① | **Chunking** | Cuts the material into pieces that make sense on their own: an article, a section, a page | [`ingest/chunkers.py`](src/ingest/chunkers.py) |
| ① | **Incremental indexing** | Takes a "fingerprint" (SHA-256 hash) of each chunk; if it matches last time's, skips it | [`ingest/incremental.py`](src/ingest/incremental.py) |
| ① | **Embedding** | Turns text into a list of numbers; texts with similar meaning become similar numbers. Runs on the machine itself (`multilingual-e5-large`); Gemini is optional | [`embeddings.py`](src/embeddings.py) |
| ① | **Vector store** | Stores those numbers and quickly finds the most similar ones | [`retrieval/store.py`](src/retrieval/store.py) |
| ② | **Query embedding** | The question goes through the same process and becomes numbers too | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Retrieval** (similarity search) | Finds the 3 chunks closest to the question; if none is below the threshold calibrated for the model, answers "I don't know" | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Prompt** | Builds the message for the model: rules, chunks (as data, not orders) and the question | [`prompts/answer.md`](prompts/answer.md) |
| ② | **LLM** | The model (Gemini by default, or an open model on Groq) writes the answer using only the chunks it got | [`lc/chain.py`](src/lc/chain.py) |
| ② | **Grounding** (citation) | The answer cites the source inline, and the citation list is built from the chunks used, not by the model | [`lc/chain.py`](src/lc/chain.py) |

The three data paths (indexing, asking and evaluating), each with its own diagram, are in **[docs/architecture.md](docs/architecture.md)**.

### Why these choices

| Choice | Why | Evidence |
|---|---|---|
| **Split by structure** (article, section, page), not by size | Citations stay exact and a chunk never mixes two articles. A huge article is split by clauses, always with its opening text | Splitting Art. 5 raised correct citations from 89% to 96% ([limitations](docs/rag-limitations.md)) |
| **3 passages per question** (k = 3) | Fits the right article and its neighbors while keeping the prompt small: input is 76% of the cost | A fixed k is a known limitation; the next step is a dynamic k ([limitations](docs/rag-limitations.md)) |
| **"I don't know" threshold of 0.184** | Midpoint between the worst in-material question (0.182) and the best off-topic one (0.187), measured with the current model | [`python -m src.cli calibrate`](eval/results/threshold-intfloat_multilingual-e5-large.json) and [test](tests/test_embeddings.py#L64) |
| **Local embedding** `multilingual-e5-large` | Text never leaves the machine (copyrighted material), no API quota. Reads up to 512 tokens: a whole page; smaller models cut at 128 | [decision 0005](docs/decisions/0005-local-embeddings.md) |
| **Temperature 0** for the RAG | The same question gets the same answer, so eval runs are comparable | [`lc/chain.py`](src/lc/chain.py) |

## Results

| What | Number |
|---|---|
| Re-indexing with no changes | **0 embedding calls** (28 chunks skipped) |
| Editing 1 section with the folder watcher on | **1 updated, 17 skipped** (measured when the material had 18 chunks, before the PDF), and the next question already uses the new text |
| Questions outside the material | "I don't know" **without calling the LLM** |
| Dependency vulnerabilities (`pip-audit`) | **0**, with no ignores (Chroma was replaced by sqlite-vec, see [decision 0003](docs/decisions/0003-chromadb-server-vulns.md)) |
| Tests | **156**, run in ~4 s without any API calls, 83% coverage |
| LLM-as-a-Judge evaluation (30 questions) | correctness **4.67** · citation **4.67** · faithfulness **4.93** (1–5 scale). Qwen RAG and a gpt-oss judge, from another model family, on Groq ([decision 0004](docs/decisions/0004-groq-for-eval.md), [report](docs/assets/eval-report.md), [run history](#where-each-number-comes-from)) |
| Correct citation, measured without an LLM | **89% → 96%** after splitting Art. 5 · off-material questions → "I don't know" in **100%** |
| Wrong "I don't know" answers | **2** out of 27 in-material questions: retrieval brought Art. 5 passages, but not the right clause ([limitations](docs/rag-limitations.md)) |
| Router (which agent handles it) | **20 out of 20** messages to the right agent, including 10 hard ones (slang, injection, "make another", answers with justification) that depend on conversation context ([cases](eval/router_cases.jsonl), [result](eval/results/router-2026-12-04.json)) |
| Judge × human agreement | **75%** identical scores and **79%** within 1 point, **on 8 answers** checked by hand ([details](docs/judge-agreement.md)) |

## PoC evaluation: cost, latency and quality

**How it was measured:** the command `python -m src.cli poc --limit 10` asked the RAG (model **Qwen3.8-27B**, running on Groq, with the local embedding) 10 real eval questions and recorded the time and tokens of each one. Groq's API reports the tokens of every call itself, and the command saves everything to [`eval/results/poc-2026-12-04.json`](eval/results/poc-2026-12-04.json).

| What | Number | Where it comes from |
|---|---|---|
| Input tokens per question | **911** (average) | Average of the `tokens_in` column in the [run file](eval/results/poc-2026-12-04.json) |
| Output tokens per question | **57** (average) | Average of the `tokens_out` column in the same file |
| Input price | **US$ 0.80** per 1M tokens | [Groq model table](https://console.groq.com/docs/models), row `qwen/qwen3.8-27b`, checked 2026-12-04 |
| Output price | **US$ 4.00** per 1M tokens | Same table |
| **Cost of 1,000 questions** | **US$ 0.96** | Math below |
| **Typical latency (p50)** | **0.78 s** | `p50_total_s` field in the run file |
| Slowest latency (p95) | **3.2 s** | `p95_total_s` field |
| Retrieval time | **55 ms** | `avg_retrieval_s` field |
| **Quality** | correctness **4.67** and faithfulness **4.93**, on a 1-5 scale | [Eval report](docs/assets/eval-report.md): 30 questions graded by another model (gpt-oss-120b) |

```text
COST: US$ 0.96 per 1,000 questions (Qwen3.8-27B on Groq)
  input    ██████████████████████████████            US$ 0.73 (76%) · 911 tokens × US$ 0.80/million
  output   █████████▌                                US$ 0.23 (24%) ·  57 tokens × US$ 4.00/million

LATENCY (bars on the same scale)
  search   ▌                                         55 ms   (embedding + store, on the machine)
  p50      █████████▌                                0.78 s  (half the questions are faster)
  p95      ████████████████████████████████████████  3.2 s   (the slowest ones)

Lesson: input is almost all retrieved passages; sending fewer passages saves more
than shortening the answer. Almost all of the time is the LLM call.
```

**The cost math**, step by step:

```
input:  911 tokens × US$ 0.80 ÷ 1,000,000 = US$ 0.000728 per question
output:  57 tokens × US$ 4.00 ÷ 1,000,000 = US$ 0.000230 per question
total:                                       US$ 0.000958 per question
× 1,000 questions                          ≈ US$ 0.96
```

**How to read the latency:**
- **p50 = 0.78 s:** half of the questions were answered in under 0.78 s. That is the typical experience.
- **p95 = 3.2 s:** the time of the slowest questions. With 10 measurements, it is the worst one (question 10, whose LLM call took 3.2 s).
- **Retrieval barely counts:** 55 ms, because it runs on the computer itself. Almost all the time is the LLM call (1.0 s on average).
- **Watch the free quota:** in an earlier run, two questions waited 12 s and 14 s for Groq's limit (HTTP 429) and p95 went to 15 s. The wait comes from the quota, not the model: a paid tier removes it.

**What the numbers teach:**
- **Cost:** input is 76% of the cost, and it is mostly the passages sent along with the question. The proof: once the "I don't know" threshold was calibrated for the local model, weak passages stopped reaching the prompt, input fell from 1,170 ([before](eval/results/poc-2026-12-04-before-threshold-fix.json)) to 911 tokens ([after](eval/results/poc-2026-12-04.json)) and the cost from **US$ 1.20 to US$ 0.96** per 1,000 questions, with correct citations unchanged (96%).
- **Latency:** streaming (text appearing as it is generated) and caching repeated questions make it feel faster.
- **Quality:** any change to cut cost (a smaller model, fewer passages) must pass the 30-question eval again before it counts.

The math is tested: [cost math](tests/test_poc.py#L38), [retrieval timed apart from the LLM](tests/test_poc.py#L15), [tokens read from the API response](tests/test_groq_client.py#L71).

## Why hash-based incremental indexing?

Each chunk gets a **fingerprint**: the SHA-256 of its text, plus its version date and the embedding model. Before processing, the system compares it with last time's. Same: skip; changed: redo just that chunk; gone: delete it.

```text
Each chunk gets a fingerprint (SHA-256). Unchanged? Nothing is redone.

  COST                  QUALITY               INTEGRITY             MAINTENANCE
  ────                  ───────               ─────────             ───────────
  0 embeddings on       seconds from save     a crash never marks   re-running is
  re-index with no      to the new answer     old text as new       never expensive
  changes
                        no deleted chunks     run 10 times =        watcher indexes
  1 edited section      in search             run once              on save
  = 1 embedding,
  not 28                no vectors from 2     rebuilds if the       clear log: "1
                        models mixed          store vanishes        updated, 17
  cost follows the                                                  skipped"
  change, not the       no duplicates
  collection size

Honest limit: the hash detects change; it doesn't protect against someone who can edit data/.
```

<details>
<summary><b>Details of each benefit</b></summary>

### 💰 Cost
The sample material has **28 chunks**: 14 from the law (Arts. 1–4 and 6 whole, plus Art. 5 split into 9 parts), 5 note sections, 6 lecture paragraphs and 3 PDF pages.

| Without hash (re-index everything) | With hash (only what changed) |
|---|---|
| Edit 1 section → 28 embeddings | Edit 1 section → **1 embedding** |
| Run again with no changes → 28 embeddings (4 requests) | Run again with no changes → **0 embeddings, 0 requests** |
| Cost grows with the **size** of the collection | Cost grows with the size of the **change** |

An *embedding* is one chunk's vector; a *request* is one trip to the API, carrying up to 50 chunks. Quotas and billing count both.

### 🎯 Answer quality
- **Always up to date:** with the watcher on, editing an article updates the store in seconds, and the next question uses the new text ([test](tests/test_incremental.py#L57)).
- **No "ghosts":** whatever is deleted from the material leaves the store ([test](tests/test_incremental.py#L72)).
- **No mixed vectors:** changing the embedding model forces re-indexing; mixing models would silently degrade search ([test](tests/test_incremental.py#L132)).
- **No duplicates:** chunk IDs are stable (`file::Art. 5º`), so re-indexing replaces instead of copying ([test](tests/test_incremental.py#L105)).

### 🛡️ Data integrity
- **Failures never leave wrong data:** the vector store is written **before** the registry, so a crash means redoing work, never "already updated" for stale text ([test](tests/test_incremental.py#L92)).
- **Idempotent:** running once or ten times gives the same result ([test](tests/test_incremental.py#L105)).
- **Self-healing:** if the vector database (`vectors-local.db`) is deleted, the system notices and rebuilds ([test](tests/test_incremental.py#L180)).
- **An unreadable file deletes nothing:** a corrupt PDF or a file in another encoding is reported and skipped ([test 1](tests/test_incremental.py#L152), [test 2](tests/test_incremental.py#L206)).
- **Strong hash:** SHA-256 (LangChain's Indexing API defaults to SHA-1, which LangChain itself warns is not collision-resistant).

> **Honest limit:** the hash detects change; it does not protect against an attacker who can edit the files in `data/`. Protection against malicious content in chunks lives in the prompt (chunks are data, not orders).

### 😌 Maintainer quality of life
- **Safe to run anytime** ([test](tests/test_incremental.py#L48)); the log says exactly what changed; the folder watcher indexes on save ([test](tests/test_watcher.py#L23)).

</details>

## Why you don't swap the embedding model casually

Each embedding model builds its own **vector space**, a kind of map of meanings. On Gemini's map, "crase" lands in one spot; on `multilingual-e5-large`'s, somewhere else, and even the size differs (3072 numbers vs 1024). Measuring the distance between a vector from one map and a vector from the other gives a meaningless result.

That is why **the question must be embedded by the same model that indexed the documents**. If they differ, nothing errors out: the system confidently returns the wrong passages. It is a **silent loss**, the worst kind of RAG failure.

How the project guards against it:
- The model is part of each chunk's fingerprint: change the model and everything is reindexed ([test](tests/test_incremental.py#L132)). LangChain's `index()` API, in its default mode, does not notice the change ([test](tests/test_langchain_indexing_api.py#L56)).
- **Local embeddings by default** (fastembed + `multilingual-e5-large`): the text never leaves the machine during indexing, which allows copyrighted material in `data/private/`. Gemini is still available with `EMBED_PROVIDER=gemini`. Each provider has its own database (`vectors.db` and `vectors-local.db`), so the two spaces never mix ([test](tests/test_embeddings.py#L33)).
- At question time, the retrieved passages still go into the prompt of the LLM that writes the answer. For nothing to leave the machine, the LLM would also need to be local.

### Example: what a model swap causes if nothing follows it

A question makes a **round trip** through the same map: documents are embedded on the way in (indexing) and the question on the way back (search). If only one side changes model, or if something calibrated on the old model stays in place, the comparison stops making sense. An example measured in this project shows how bad it gets.

The RAG answers "I don't know" when no passage is close enough to the question. That "close enough" is a ruler (a distance threshold) measured **with a specific model**. With Gemini, the threshold was 0.35. But each model spreads its vectors differently:

```text
Each embedding model measures distance with its own ruler

Each question is compared with the nearest passage of the material. Smaller distance
means more similar. The threshold (┃) separates "in the material" from "I don't know".

  distance →      0.0       0.1       0.2       0.3       0.4
                  ┼─────────┼─────────┼─────────┼─────────┼─────

  Gemini                              ▓▓▓▓▓▓▓▓▓      ┃   ░░░░░
  threshold 0.35                      material ≤ 0.28    off ≥ 0.39

  e5 (local)                  ▓▓▓▓▓▓┃░░░●░░          ┆
  threshold 0.184    material ≤ 0.182
                                     off ≥ 0.187
                                        └ "carrot cake": 0.225
                                                     └ if Gemini's ruler (0.35) were kept

  ▓ in-material questions   ░ off-topic questions   ┃ measured threshold   ┆ other model's ruler

With Gemini's ruler on the local model, "carrot cake" (0.225) would fall below 0.35 and pass
as "in the material". No error would show up: the RAG would just start answering what is
not in the material.
```

- **What the swap would cause:** on the local model, "carrot cake recipe" is 0.225 away from the nearest passage. With the old ruler (0.35), the question would pass as "in the material" and go to the LLM instead of getting "I don't know".
- **Why it matters:** nothing errors out. It is the same **silent loss** as using different models on the way in and back: everything seems to work, but answers get worse with no warning.
- **The lesson:** swapping the embedding model is not swapping one part. **Everything that depends on it must be redone together:** the vectors (reindex), the question (same model) and the rulers (recalibrate).
- **How the project enforces it:** the threshold is **per model**. `python -m src.cli calibrate` measures the distance of the 27 in-material questions and 13 off-topic ones and stores the midpoint ([result](eval/results/threshold-intfloat_multilingual-e5-large.json)). A model without a measured threshold **fails immediately**, with a message saying to calibrate ([test](tests/test_embeddings.py#L56)), and a test reproduces the carrot-cake case ([test](tests/test_embeddings.py#L74)).
- **Honest limit:** with the local model, the gap between the two groups is narrow (0.182 vs 0.187). More calibration questions would add safety; it is listed under limitations.

## RAG limitations (and how this project handles them)

RAG isn't magic: it trades "the model makes things up" for "the model answers with whatever retrieval brings", and retrieval makes mistakes too. Each limitation below shows what is **already done** (✓) and the **next step** (→).

| Limitation | Already done (✓) | Next step (→) |
|---|---|---|
| Retrieval can bring the wrong passage | split by structure, subject filter, eval measures citations | hybrid search (keyword + vector) and reranking |
| The "I don't know" threshold depends on the embedding model | threshold calibrated per model; uncalibrated model fails right away | e5's margin is narrow (0.005): more calibration questions |
| 3 passages may not be enough for broad questions | configurable k; the judge flags incomplete answers | dynamic k by question type |
| Uneven chunks (Art. 5: 13,464 characters) | long articles split by clauses, keeping the opening text | measure tokens per chunk; 2 Art. 5 questions still fail |
| The LLM can still make things up | "only from the passages", "I don't know" without the LLM, judge measures faithfulness | more human scores to calibrate the judge |
| Malicious document ("ignore the rules") | passages treated as data, delimited, with a test | suspicious-content filter at ingestion |
| Outdated material | incremental indexing + folder watcher | — |
| Depends on external services | local embedding; swappable `LLMClient`; retry on 429/503 | LLM in a corporate cloud (Azure OpenAI / Bedrock) or local (Ollama) |
| Questions that aren't search ("how many articles are there?") | — | router sends them to a structured query (SQL) |

**Real evidence, before and after:** in the first evaluation, all 3 failures were questions about Art. 5. Retrieval ranked the right article first, but at 13,464 characters its vector was "diluted" (distance 0.36–0.40, above the 0.35 threshold Gemini used). I split long articles into groups of clauses, each keeping the article's opening text, and merged a 74-character paragraph into the previous one. Result: correct citations **89% → 96%**, failures **3 → 1**, without touching the threshold. The one still failing then ("house at night", distance 0.377) was logged as a next step; with the local embedding there are 2 failures, both on Art. 5. Details in [docs/rag-limitations.md](docs/rag-limitations.md).

## Where each number comes from

| Number | What it is | How to check |
|---|---|---|
| **28 chunks** | The whole sample material | `python -m src.cli index` → `sync: ... 28 ignorados` |
| **0 embeddings** on re-index | Nothing changed, so nothing goes to the API | same log; [test](tests/test_incremental.py#L48) |
| **0.35** (Gemini's "I don't know" threshold) | Calibrated on Gemini: relevant chunks at 0.20–0.28, off-topic at 0.39–0.43 | [journey, stage 1](docs/journey.md) |
| **0.184** (local model's "I don't know" threshold) | Midpoint between 0.182 (worst in-material question) and 0.187 (best off-topic one) | `python -m src.cli calibrate` → [result](eval/results/threshold-intfloat_multilingual-e5-large.json) |
| **US$ 0.96**, **0.78 s**, **3.2 s** | PoC cost of 1,000 questions, p50 and p95 | `python -m src.cli poc` → [result](eval/results/poc-2026-12-04.json) |
| Correctness **4.53 → 4.80 → 4.73 → 4.67**; correct citation **89% → 96%**; wrong "I don't know" **3 → 1 → 2** | 30-question eval runs: before and after splitting Art. 5 (Gemini), after switching to the local embedding, and after renaming "tutor" to "RAG" in the prompt | [`eval/results/`](eval/results/) and the [report](docs/assets/eval-report.md) |
| **75% / 79%** agreement | Judge scores vs. a human's, on 8 answers | [`eval/human_scores.jsonl`](eval/human_scores.jsonl), [details](docs/judge-agreement.md) |
| **156 tests**, **83%** coverage | Run with a fake LLM and embedding, no network | `pytest` |

## The journey, stage by stage

1. **Plain RAG, no framework.** Split the law by article, not by size, so citations are exact. Gemini's default model no longer accepted new users; model names became configuration. Calibrated "I don't know" with real distances.
2. **Incremental indexing.** Per-chunk hashes and a SQLite registry: re-indexing with no changes costs 0 embeddings. `pip-audit` found 4 unpatched vulnerabilities in Chroma: replaced it with sqlite-vec, changing one code file. A weak-point review fixed 6 silent failures.
3. **LangChain + PDFs.** Before using a ready-made integration, I read the installed code: the package was being sunset and had no `delete()`. Used only the core, and compared my indexing with LangChain's Indexing API **by running `index()` in tests**.
4. **LLM-as-a-Judge.** Gemini's free quota (20/day) couldn't cover the eval, so the judge moved to Groq with a model from another family. The eval confirmed a suspicion: oversized Art. 5 was "diluted". Splitting it raised correct citations from **89% to 96%**. Checked the judge by hand: **75%** agreement on 8 answers.
5. **Memory.** The RAG remembers mistakes and opens sessions offering a review. Follow-up questions failed retrieval; rewriting them with the history moved the right chunk from 3rd to 1st place.
6. **Router + agents.** Explainer, quiz generator and grader, with every LLM output validated. Answering "B" to a quiz never hits the LLM. A review with hard messages found 4 context bugs ("make another" without a topic, answers with justification not graded, and more); with conversation context, the router reached **20/20**.
7. **API.** Pydantic contracts, stable error codes and the answer key kept server-side. Tests caught a design bug: grading didn't record the mistake for the right student when the client omitted `user_id`.
8. **Local embedding.** To use copyrighted material without sending it to an API, embedding moved onto the machine. The swap showed in practice that everything depending on the model must follow it, including the "I don't know" threshold; recalibrating became the `calibrate` command. The PoC cost dropped from US$ 1.20 to US$ 0.96 per 1,000 questions.

## Technical decisions

Beyond the choices in [Why these choices](#why-these-choices):

- **Vector store behind a small interface:** swapping Chroma for sqlite-vec touched one code file (`store.py`).
- **Own incremental indexing instead of LangChain's Indexing API:** compared with [tests that run `index()` for real](tests/test_langchain_indexing_api.py). See [langchain-comparison.md](docs/langchain-comparison.md).
- **Explicit router instead of an autonomous agent:** the flow is always "one decision, one specialist"; a router is cheaper, predictable and testable.
- **Retrieved chunks are data, not orders:** prompt-injection protection ([test](tests/test_lc_chain.py#L71)).

## How to run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env        # add the LLM key (GEMINI_API_KEY; or GROQ_API_KEY with RAG_PROVIDER=groq)
python -m src.cli index            # index data/ (the first run downloads the embedding model, 2.2 GB)
python -m src.cli ask "Quais são os fundamentos da República?"
python -m src.cli chat --user ana  # chat with memory and agents (use fictitious names)
python -m src.cli serve            # start the API (docs at http://127.0.0.1:8000/docs)
python -m src.cli eval             # LLM-as-a-Judge on the 30 questions (public-only index)
python -m src.cli poc              # cost, tokens and latency of 10 questions
python -m src.cli calibrate        # measure the "I don't know" threshold for the embedding model
pytest                             # 156 tests, no API calls
```

## Improvement: the LLM in a corporate cloud (Azure OpenAI or AWS Bedrock)

**Where the project is today:** embedding runs on the machine, so the material doesn't leave it during indexing. But on every question, the 3 retrieved passages go in the prompt to the LLM, which today is Gemini or Groq, on free plans of public APIs. That's fine for a portfolio. Not for a company with student data.

**What a corporate cloud changes:** the same kind of model, but contracted inside the company's own cloud account, with a contract and data-use rules.

```text
  Today (portfolio)                         Improvement (company)
  ─────────────────                         ─────────────────────
  question + 3 passages                     question + 3 passages
        │                                         │
        ▼                                         ▼
  public API (Gemini / Groq)                company's cloud account
  free plan, standard terms                 (Azure OpenAI or AWS Bedrock)
                                            · contract with the cloud provider
                                            · data doesn't go to the model's maker
                                            · region chosen by the company
                                            · configurable retention
```

**What each one promises, per the official documentation (checked on 2026-12-04):**

| | Azure OpenAI | AWS Bedrock |
|---|---|---|
| Training on your data | Prompts and completions don't train models without your permission ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | The data-protection page doesn't mention training; confirm in the contract ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Does the model's maker see the data? | No: "NOT available to OpenAI" ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | No: model providers have no access to prompts and completions ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Where data is processed | Standard deployment: in the chosen geography; "Global" deployment: any geography ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Option to process strictly within one region ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |
| Retention | Kept for abuse monitoring; a modified option exists, with approval ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Configurable, including no retention ("none" mode) ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |

**The link to LGPD** (Brazil's data protection law; text checked against the official source on 2026-12-04): [art. 46](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) requires technical and administrative security measures to protect personal data, applied from the product's design phase on (§ 2). [Art. 33](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) allows international transfers only in listed cases, such as when the controller proves safeguards through contractual clauses (item II). A contract with the provider, a chosen region and data kept out of training are exactly what a company uses to comply. That's why a company prefers Azure OpenAI or Bedrock over a public API, even at a higher price.

**Things to check before choosing:**
- **Region:** not every model runs inside the São Paulo region; some only through global routing, which leaves the country. Check the region table ([Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)).
- **"Global" is cheaper but spreads data:** Azure's global deployment may process in any geography. For student personal data, prefer regional.
- **Marketing isn't a contract:** the signed terms are what count. The table above summarizes documentation; it doesn't replace legal review.

**What it would take in code:** the project already has the `LLMClient` interface ([decision 0004](docs/decisions/0004-groq-for-eval.md) switched the judge's provider without touching anything else). It would need one new class (e.g. `BedrockClient`) and `RAG_PROVIDER=bedrock` in `.env`. Then rerun the 30-question eval and the PoC, because a new model can change quality, cost and latency.

## Docker: the same environment on my PC, in CI and on the server

**The problem Docker solves:** the project runs on my Windows machine with Python 3.13, but servers are usually Linux, with another Python version and other system libraries. `sqlite-vec` and `fastembed` use native code (compiled per system), so "works on my machine" doesn't mean it works on the server.

**What a container is:** a box with everything the program needs (OS, Python, libraries and code), described in one file, the [`Dockerfile`](Dockerfile). Anyone with Docker runs the same box, on any machine.

```text
  Without Docker                           With Docker
  ──────────────                           ───────────
  my PC: Windows, Python 3.13              my PC   ─┐
  server: Linux, Python 3.11, other        CI      ─┼─► the SAME image: Linux,
          library versions                 server   ┘   Python 3.12, pinned versions
  → "works here, breaks there"             → tested once, runs the same everywhere
```

**Why it matters:**
- **Compatibility:** the server doesn't need Python or the right libraries, only Docker. Versions are pinned in `requirements.txt` and in the base image (`python:3.12-slim-bookworm`).
- **Proof in CI:** on every commit, GitHub builds the image on a clean Linux and checks that the dependencies load ([`ci.yml`](.github/workflows/ci.yml), `docker` job). If an update breaks on Linux, it shows up before reaching the server.
- **Repeatable deploys:** shipping a new version means swapping the image; rolling back means using the previous one.

**How the image is designed:**

| Choice | Why | Proof |
|---|---|---|
| No `.env` and no `data/private/` in the image | An image can be shared; secrets and copyrighted material can't | [`.dockerignore`](.dockerignore) and [test](tests/test_docker.py#L13) |
| Unprivileged user (`rag`), not root | If someone exploits the API, they don't own the container | [test](tests/test_docker.py#L19) and CI (`whoami`) |
| Embedding model (2.2 GB) in a volume, outside the image | The image stays small and the model downloads once | `FASTEMBED_CACHE_PATH=/cache` in the [`Dockerfile`](Dockerfile) |
| Dependencies installed before the code | Changing code doesn't reinstall everything (layer cache): faster builds | `COPY` order in the [`Dockerfile`](Dockerfile) |
| API on `0.0.0.0` only inside the container; `-p 127.0.0.1:8000:8000` outside | The API has no login: it stays reachable only from this machine | `--host` [test](tests/test_cli.py#L96) |

```powershell
docker build -t study-rag .
docker run --env-file .env -p 127.0.0.1:8000:8000 -v rag-model:/cache study-rag
```

On the first run, the container downloads the model into the `rag-model` volume, indexes `data/` and starts the API at `http://127.0.0.1:8000/docs`.

## Data
In the repository, only free material: Brazilian legislation (not copyrighted, Law 9,610/98, art. 8, IV) and synthetic texts written for this project. Copyrighted material (course handouts and PDFs) stays only in `data/private/`, ignored by Git; it is indexed only with `--include-private`, and the eval, PoC and calibration use a public-only index. Details in [data/README.md](data/README.md).

## Transparency
Built with the help of an LLM, with outputs tested.
